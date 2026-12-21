# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

from datetime import date, timedelta
import re

import frappe
from frappe.model.db_query import DatabaseQuery
from frappe.utils import getdate

from desk_assistant.tools.guard import desk_path, guard_doctype, max_rows
from desk_assistant.tools.query import (
	IDENT,
	_readable_fields,
	_sanitize_filters,
	_unknown_field,
)
from desk_assistant.utils.security import SECRET_FIELDNAMES, is_blocked_doctype, is_doctype_tool_allowed

ALLOWED_OPS = frozenset({"count", "sum", "avg", "min", "max", "count_distinct"})
ALL_GRANULARITIES = frozenset({"year", "quarter", "month", "day"})
COMPARE_MODES = frozenset({"previous_period", "previous_year"})
ALIAS_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
MAX_METRICS = 8
MAX_GROUP_BY = 4
MAX_PARENT_NAMES = 5000


def run(args: dict) -> dict:
	"""Permission-safe exact counts, sums, averages, min/max, group-bys, date trends,
	child-table rollups (via parent_doctype + parent_filters), and period-over-period comparisons."""
	doctype = (args.get("doctype") or "").strip()
	parent_doctype = (args.get("parent_doctype") or "").strip()
	compare_period = str(args.get("compare_period") or "").strip().lower()
	if compare_period and compare_period not in COMPARE_MODES:
		return {
			"error": "invalid",
			"message": "compare_period must be 'previous_period' or 'previous_year'.",
		}

	if parent_doctype:
		perr = _guard_child_table(doctype, parent_doctype)
		if perr:
			return perr
	else:
		err = guard_doctype(doctype)
		if err:
			return err

	res = _run_single(doctype, args, parent_doctype=parent_doctype)
	if res.get("error") or not compare_period:
		return res

	# Period-over-period comparison when a `between` date filter is present
	filter_key = "parent_filters" if parent_doctype else "filters"
	raw_filters = args.get(filter_key)
	shifted, current_range, prev_range = _shift_date_between_filter(raw_filters, compare_period)
	if shifted is None:
		return res

	prev_args = dict(args)
	prev_args[filter_key] = shifted
	prev_args.pop("compare_period", None)
	prev_res = _run_single(doctype, prev_args, parent_doctype=parent_doctype)
	if prev_res.get("error"):
		return res

	comparison = {
		"mode": compare_period,
		"current_range": current_range,
		"previous_range": prev_range,
		"previous_rows": prev_res.get("rows") or [],
	}
	# Compute exact metric deltas for non-grouped (scalar KPI) queries
	if not res.get("group_by"):
		cur_row = (res.get("rows") or [{}])[0] or {}
		prev_row = (prev_res.get("rows") or [{}])[0] or {}
		deltas = {}
		for k, v in cur_row.items():
			if isinstance(v, (int, float)):
				pv = prev_row.get(k)
				pv_num = float(pv) if isinstance(pv, (int, float)) else 0.0
				cv_num = float(v)
				diff = cv_num - pv_num
				pct = round((diff / pv_num) * 100.0, 2) if pv_num else None
				deltas[k] = {
					"current": cv_num,
					"previous": pv_num,
					"delta": round(diff, 2),
					"delta_pct": pct,
				}
		comparison["deltas"] = deltas
	res["comparison"] = comparison
	return res


def _guard_child_table(doctype: str, parent_doctype: str) -> dict | None:
	perr = guard_doctype(parent_doctype, "read")
	if perr:
		return perr
	if not doctype or not frappe.db.exists("DocType", doctype):
		return {"error": "not_found", "doctype": doctype}
	child_meta = frappe.get_meta(doctype)
	if not child_meta.istable:
		return {
			"error": "invalid",
			"message": f"'{doctype}' is not a child table DocType. Omit parent_doctype to query it directly.",
		}
	parent_meta = frappe.get_meta(parent_doctype)
	table_targets = {df.options for df in parent_meta.get_table_fields() if df.options}
	if doctype not in table_targets:
		return {
			"error": "invalid",
			"message": f"'{doctype}' is not a child table of '{parent_doctype}'.",
		}
	return None


def _shift_date(d: date, mode: str, span_days: int) -> date:
	if mode == "previous_year":
		try:
			return d.replace(year=d.year - 1)
		except ValueError:
			# Feb 29 -> Feb 28
			return d.replace(year=d.year - 1, day=28)
	return d - timedelta(days=span_days)


def _shift_date_between_filter(raw_filters, mode: str):
	if not isinstance(raw_filters, list):
		return None, None, None
	for idx, item in enumerate(raw_filters):
		if not isinstance(item, (list, tuple)) or len(item) < 3:
			continue
		if len(item) == 4:
			dt, field, op, val = item
		else:
			dt, field, op, val = None, item[0], item[1], item[2]
		if str(op or "").strip().lower() != "between":
			continue
		if not isinstance(val, (list, tuple)) or len(val) != 2:
			continue
		try:
			start_d = getdate(val[0])
			end_d = getdate(val[1])
		except Exception:
			continue
		span_days = max(1, (end_d - start_d).days + 1)
		p_start = _shift_date(start_d, mode, span_days)
		p_end = _shift_date(end_d, mode, span_days)
		shifted = list(raw_filters)
		new_val = [p_start.isoformat(), p_end.isoformat()]
		shifted[idx] = [dt, field, "between", new_val] if dt else [field, "between", new_val]
		return shifted, [start_d.isoformat(), end_d.isoformat()], new_val
	return None, None, None


def _run_single(doctype: str, args: dict, *, parent_doctype: str = "") -> dict:
	readable, by_name = _readable_fields(doctype)

	# 1. Parse and validate group_by fields
	group_fields, gerr = _parse_group_by(doctype, args.get("group_by"), readable)
	if gerr:
		return gerr

	# 2. Optional date bucketing (year / quarter / month / day — comma-free for DatabaseQuery sanitizer)
	date_selects: list[str] = []
	date_groups: list[str] = []
	date_alias = None
	date_mode = ""
	date_field = str(args.get("date_field") or "").strip().strip("`")
	granularity = str(args.get("date_granularity") or "").strip().lower()
	if date_field and not granularity and args.get("compare_period"):
		date_field = ""
	if date_field or granularity:
		if not date_field or not granularity:
			return {
				"error": "invalid",
				"message": "Set both date_field and date_granularity (year, quarter, month, or day).",
			}
		if not IDENT.match(date_field) or date_field not in readable:
			return _unknown_field(doctype, date_field)
		df = by_name.get(date_field)
		if df and df.fieldtype not in ("Date", "Datetime") and date_field not in ("creation", "modified"):
			return {
				"error": "invalid_field",
				"field": date_field,
				"message": f"{date_field} is not a Date or Datetime field.",
			}
		if granularity not in ALL_GRANULARITIES:
			return {
				"error": "invalid",
				"message": "date_granularity must be one of: year, quarter, month, day.",
			}
		date_mode = granularity
		date_alias = granularity
		if granularity == "year":
			date_selects = [f"YEAR(`{date_field}`) as `year`"]
			date_groups = [f"YEAR(`{date_field}`)"]
		elif granularity == "quarter":
			date_selects = [f"YEAR(`{date_field}`) as `_da_year`", f"QUARTER(`{date_field}`) as `_da_part`"]
			date_groups = [f"YEAR(`{date_field}`)", f"QUARTER(`{date_field}`)"]
		elif granularity == "month":
			date_selects = [f"YEAR(`{date_field}`) as `_da_year`", f"MONTH(`{date_field}`) as `_da_part`"]
			date_groups = [f"YEAR(`{date_field}`)", f"MONTH(`{date_field}`)"]
		else:
			date_selects = [f"DATE(`{date_field}`) as `day`"]
			date_groups = [f"DATE(`{date_field}`)"]

	# 3. Parse and validate metrics
	metric_specs, metric_aliases, merr = _parse_metrics(doctype, args.get("metrics"), readable)
	if merr:
		return merr

	# 4. Sanitize filters & or_filters
	filters, ferr = _sanitize_filters(doctype, args.get("filters"), "filters")
	if ferr:
		return ferr
	or_filters, oerr = _sanitize_filters(doctype, args.get("or_filters"), "or_filters")
	if oerr:
		return oerr

	# 4b. Optional child-table parent scoping (enforces full user/role permissions on parent_doctype)
	parent_truncated = False
	if parent_doctype:
		pfilters, pferr = _sanitize_filters(
			parent_doctype, args.get("parent_filters"), "parent_filters"
		)
		if pferr:
			return pferr
		pquery = DatabaseQuery(parent_doctype, user=frappe.session.user)
		try:
			parent_rows = pquery.execute(
				fields=["name"],
				filters=pfilters,
				limit=MAX_PARENT_NAMES + 1,
				ignore_permissions=False,
				user=frappe.session.user,
				as_list=True,
			)
		except frappe.PermissionError:
			frappe.clear_messages()
			return {"error": "permission_denied", "doctype": parent_doctype}
		except Exception as exc:
			frappe.clear_messages()
			return {"error": "aggregate_failed", "doctype": parent_doctype, "message": str(exc)[:240]}
		parent_truncated = len(parent_rows) > MAX_PARENT_NAMES
		parent_names = [row[0] for row in parent_rows[:MAX_PARENT_NAMES] if row and row[0]]
		if not parent_names:
			return {
				"doctype": doctype,
				"parent_doctype": parent_doctype,
				"rows": [],
				"truncated": False,
				"group_by": ([date_alias] if date_alias else []) + group_fields,
			}
		filters = list(filters or [])
		filters.append(["parenttype", "=", parent_doctype])
		filters.append(["parent", "in", parent_names])

	# 5. Assemble select fields, group_by clause, and order_by
	select_fields: list[str] = []
	group_clauses: list[str] = []
	valid_order_targets = set(group_fields) | set(metric_aliases)
	if date_selects and date_alias:
		select_fields.extend(date_selects)
		group_clauses.extend(date_groups)
		valid_order_targets.add(date_alias)
	for gf in group_fields:
		select_fields.append(gf)
		group_clauses.append(f"`{gf}`")
	select_fields.extend(metric_specs)

	group_by_sql = ", ".join(group_clauses) if group_clauses else None
	compound_date = date_mode in ("month", "quarter")
	order_by = _clean_order_by(
		args.get("order_by"),
		valid_order_targets,
		date_alias,
		metric_aliases,
		compound_date=compound_date,
	)

	try:
		requested = int(args.get("limit") or (20 if group_clauses else 1))
	except (TypeError, ValueError):
		requested = 20 if group_clauses else 1
	limit = min(max(1, requested), max_rows())

	query = DatabaseQuery(doctype, user=frappe.session.user)
	try:
		rows = query.execute(
			fields=select_fields,
			filters=filters,
			or_filters=or_filters,
			group_by=group_by_sql,
			order_by=order_by,
			limit=limit + 1 if group_clauses else 1,
			ignore_permissions=bool(parent_doctype),
			user=frappe.session.user,
			as_list=False,
		)
	except frappe.PermissionError:
		frappe.clear_messages()
		return {"error": "permission_denied", "doctype": doctype}
	except Exception as exc:
		frappe.clear_messages()
		return {"error": "aggregate_failed", "doctype": doctype, "message": str(exc)[:240]}

	truncated = bool(group_clauses and len(rows) > limit)
	rows = rows[:limit]
	link_field = group_fields[0] if len(group_fields) == 1 else None
	link_df = by_name.get(link_field) if link_field else None
	link_target = (
		link_df.options
		if (
			link_df
			and link_df.fieldtype == "Link"
			and link_df.options
			and not is_blocked_doctype(link_df.options)
			and is_doctype_tool_allowed(link_df.options)
			and frappe.has_permission(link_df.options, "read")
		)
		else None
	)

	for row in rows:
		if not isinstance(row, dict):
			continue
		for secret in SECRET_FIELDNAMES:
			row.pop(secret, None)
		if compound_date:
			yr = row.pop("_da_year", None)
			part = row.pop("_da_part", None)
			if yr is not None and part is not None:
				if date_mode == "month":
					row["month"] = f"{int(yr):04d}-{int(part):02d}"
				else:
					row["quarter"] = f"{int(yr):04d}-Q{int(part)}"
			else:
				row[date_mode] = None
		elif date_mode == "day" and row.get("day") is not None:
			row["day"] = str(row["day"])
		if link_target and row.get(link_field):
			row["desk_path"] = desk_path(link_target, row[link_field])

	out = {
		"doctype": doctype,
		"rows": rows,
		"truncated": truncated or parent_truncated,
		"group_by": ([date_alias] if date_alias else []) + group_fields,
	}
	if parent_doctype:
		out["parent_doctype"] = parent_doctype
	return out


def _parse_group_by(doctype: str, raw, readable: set[str]) -> tuple[list[str], dict | None]:
	if not raw:
		return [], None
	if isinstance(raw, str):
		items = [part.strip().strip("`") for part in raw.split(",") if part.strip()]
	elif isinstance(raw, list):
		items = [str(part or "").strip().strip("`") for part in raw if str(part or "").strip()]
	else:
		return [], {"error": "invalid", "message": "group_by must be a field name or list of field names."}
	out: list[str] = []
	for field in items[:MAX_GROUP_BY]:
		if not IDENT.match(field) or field not in readable:
			return [], _unknown_field(doctype, field)
		if field not in out:
			out.append(field)
	return out, None


def _parse_metrics(doctype: str, raw, readable: set[str]) -> tuple[list[str], list[str], dict | None]:
	if not raw:
		return ["count(name) as `count`"], ["count"], None
	if not isinstance(raw, list):
		return [], [], {"error": "invalid", "message": "metrics must be a list of {op, field, alias} objects."}
	specs: list[str] = []
	aliases: list[str] = []
	used: set[str] = set()
	for idx, item in enumerate(raw[:MAX_METRICS]):
		if isinstance(item, str):
			op = item.strip().lower()
			field = ""
			alias = ""
		elif isinstance(item, dict):
			op = str(item.get("op") or item.get("fn") or "count").strip().lower()
			field = str(item.get("field") or "").strip().strip("`")
			alias = str(item.get("alias") or "").strip().strip("`")
		else:
			return [], [], {"error": "invalid", "message": "Each metric must be an object {op, field, alias}."}
		if op not in ALLOWED_OPS:
			return [], [], {
				"error": "invalid",
				"message": f"Unsupported metric op '{op}'. Use: count, sum, avg, min, max, count_distinct.",
			}
		if op == "count" and (not field or field == "*"):
			expr = "count(name)"
			default_alias = "count"
		else:
			if not field:
				return [], [], {
					"error": "invalid_field",
					"field": "(missing field)",
					"message": (
						"Each metric must use exact keys 'op', 'field', and 'alias' — "
						'e.g. {"op": "count_distinct", "field": "parent", "alias": "total"}.'
					),
				}
			if not IDENT.match(field) or field not in readable:
				return [], [], _unknown_field(doctype, field)
			if op == "count_distinct":
				expr = f"count(distinct `{field}`)"
				default_alias = f"distinct_{field}"
			else:
				expr = f"{op}(`{field}`)"
				default_alias = f"{op}_{field}"
		if alias:
			if not ALIAS_RE.match(alias):
				return [], [], {"error": "invalid", "message": f"Invalid alias '{alias}'."}
			final_alias = alias
		else:
			final_alias = default_alias
		if final_alias in used:
			final_alias = f"{final_alias}_{idx + 1}"
		used.add(final_alias)
		specs.append(f"{expr} as `{final_alias}`")
		aliases.append(final_alias)
	return specs, aliases, None


def _clean_order_by(
	raw,
	valid_targets: set[str],
	date_alias: str | None,
	metric_aliases: list[str],
	*,
	compound_date: bool = False,
) -> str | None:
	text = str(raw or "").strip()
	if not text:
		if compound_date:
			return "`_da_year` asc, `_da_part` asc"
		if date_alias:
			return f"`{date_alias}` asc"
		if metric_aliases:
			return f"`{metric_aliases[0]}` desc"
		return None
	parts = text.split()
	target = parts[0].strip("`")
	direction = (parts[1] if len(parts) > 1 else "desc").lower()
	if direction not in ("asc", "desc"):
		direction = "desc"
	if compound_date and target == date_alias:
		return f"`_da_year` {direction}, `_da_part` {direction}"
	if target in valid_targets:
		return f"`{target}` {direction}"
	if compound_date:
		return "`_da_year` asc, `_da_part` asc"
	if date_alias:
		return f"`{date_alias}` asc"
	return f"`{metric_aliases[0]}` desc" if metric_aliases else None
