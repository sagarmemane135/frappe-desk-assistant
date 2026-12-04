# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import re

import frappe
from frappe.model.db_query import DatabaseQuery
from frappe.utils import cint

from desk_assistant.tools.guard import desk_path, guard_doctype, max_rows
from desk_assistant.utils.security import SECRET_FIELDNAMES, is_secret_field

DANGEROUS = re.compile(r";|--|/\*|\*/|\bunion\b|\bselect\b", re.I)
IDENT = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
AGG = re.compile(
	r"^(sum|count|avg|min|max)\((?:(distinct)\s+)?([A-Za-z][A-Za-z0-9_]*|\*)\)(?:\s+as\s+`?([A-Za-z][A-Za-z0-9_]*)`?)?$",
	re.I,
)
LINKED = re.compile(r"^([A-Za-z][A-Za-z0-9_]*)\.([A-Za-z][A-Za-z0-9_]*)$")
ORDER = re.compile(
	r"^`?(?:sum|count|avg|min|max)\((?:[A-Za-z][A-Za-z0-9_]*|\*)\)`?$|^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)?$",
	re.I,
)
SYSTEM_FIELDS = frozenset(
	{
		"name",
		"owner",
		"creation",
		"modified",
		"modified_by",
		"docstatus",
		"idx",
		"parent",
		"parenttype",
		"parentfield",
	}
)
MAX_QUERY_FIELDS = 30
MAX_QUERY_FILTERS = 20


def _readable_fields(doctype: str) -> tuple[set[str], dict]:
	meta = frappe.get_meta(doctype)
	is_admin = frappe.session.user == "Administrator"
	allowed_levels = (
		set(meta.get_permlevel_access("read", user=frappe.session.user) or [0])
		if not is_admin
		else None
	)
	readable = set(SYSTEM_FIELDS)
	by_name = {}
	for df in meta.fields:
		if not df.fieldname:
			continue
		if df.fieldtype == "Password" or is_secret_field(df.fieldname):
			continue
		if cint(df.hidden):
			continue
		if allowed_levels is not None and cint(df.permlevel) not in allowed_levels:
			continue
		readable.add(df.fieldname)
		by_name[df.fieldname] = df
	return readable, by_name


def run(args: dict) -> dict:
	doctype = (args.get("doctype") or "").strip()
	err = guard_doctype(doctype)
	if err:
		return err

	fields = _clean_fields(args.get("fields") or ["name"])[:MAX_QUERY_FIELDS]
	group_fields = _clean_group_by(args.get("group_by"))
	group_by = ", ".join(group_fields) if group_fields else None
	checked = _validate_fields(doctype, fields, group_by)
	if checked.get("error"):
		return checked
	fields = checked["fields"]
	if group_fields:
		readable, _ = _readable_fields(doctype)
		for gf in group_fields:
			if gf not in readable:
				return _unknown_field(doctype, gf)

	limit = min(max(1, _as_int(args.get("limit"), 10)), max_rows())
	start = min(max(0, _as_int(args.get("start"), 0)), 5000)
	filters, ferr = _sanitize_filters(doctype, args.get("filters"), "filters")
	if ferr:
		return ferr
	or_filters, oerr = _sanitize_filters(doctype, args.get("or_filters"), "or_filters")
	if oerr:
		return oerr
	order_by = _clean_order(args.get("order_by"))

	query = DatabaseQuery(doctype, user=frappe.session.user)
	try:
		rows = query.execute(
			fields=fields,
			filters=filters,
			or_filters=or_filters,
			group_by=group_by,
			order_by=order_by,
			limit_start=start,
			limit=limit + 1,
			ignore_permissions=False,
			user=frappe.session.user,
			as_list=False,
		)
	except frappe.PermissionError:
		frappe.clear_messages()
		return {"error": "permission_denied", "doctype": doctype}
	except Exception as exc:
		frappe.clear_messages()
		return {"error": "query_failed", "doctype": doctype, "message": str(exc)[:240]}
	truncated = len(rows) > limit
	rows = rows[:limit]
	for row in rows:
		if not isinstance(row, dict):
			continue
		for secret in SECRET_FIELDNAMES:
			row.pop(secret, None)
		if doctype == "Has Role" and row.get("parent"):
			row["desk_path"] = desk_path("User", row["parent"])
		elif row.get("name"):
			row["desk_path"] = desk_path(doctype, row["name"])
	return {"doctype": doctype, "rows": rows, "truncated": truncated}


def _as_int(value, default: int) -> int:
	try:
		return int(value)
	except (TypeError, ValueError):
		return default


def _validate_filter_field(doctype: str, field: str, target_doctype: str | None = None) -> dict | None:
	if not field or DANGEROUS.search(field):
		return {"error": "invalid_filter", "field": str(field or "")}
	if is_secret_field(field):
		return {"error": "invalid_filter", "field": field, "message": "Secret fields cannot be queried."}
	if target_doctype:
		target_doctype = target_doctype.strip()
		if target_doctype != doctype:
			err = guard_doctype(target_doctype)
			if err:
				return err
		readable, _ = _readable_fields(target_doctype)
		if not IDENT.match(field) or field not in readable:
			return {"error": "invalid_filter", "field": field}
		return None
	linked = LINKED.match(field)
	if linked:
		link_field, target_field = linked.group(1), linked.group(2)
		if is_secret_field(target_field):
			return {"error": "invalid_filter", "field": field, "message": "Secret fields cannot be queried."}
		_, by_name = _readable_fields(doctype)
		df = by_name.get(link_field)
		if not df or df.fieldtype != "Link" or not df.options:
			return {"error": "invalid_filter", "field": field}
		err = guard_doctype(df.options)
		if err:
			return err
		target_readable, _ = _readable_fields(df.options)
		if target_field not in target_readable:
			return {"error": "invalid_filter", "field": field}
		return None
	if not IDENT.match(field):
		return {"error": "invalid_filter", "field": field}
	readable, _ = _readable_fields(doctype)
	if field not in readable:
		return {"error": "invalid_filter", "field": field}
	return None


def _sanitize_filters(doctype: str, filters, label: str):
	if not filters:
		return None, None
	if isinstance(filters, str):
		return None, {"error": "invalid_filter", "message": f"{label} must be a list or object."}
	if isinstance(filters, dict):
		if len(filters) > MAX_QUERY_FILTERS:
			return None, {"error": "invalid_filter", "message": f"Too many {label} (max {MAX_QUERY_FILTERS})."}
		for key in filters:
			err = _validate_filter_field(doctype, str(key))
			if err:
				return None, err
		return filters, None
	if isinstance(filters, list):
		if len(filters) > MAX_QUERY_FILTERS:
			return None, {"error": "invalid_filter", "message": f"Too many {label} (max {MAX_QUERY_FILTERS})."}
		for item in filters:
			if not isinstance(item, (list, tuple)) or len(item) < 2:
				return None, {"error": "invalid_filter", "message": f"Invalid entry in {label}."}
			if len(item) >= 4 and isinstance(item[0], str) and isinstance(item[1], str):
				err = _validate_filter_field(doctype, str(item[1]), target_doctype=str(item[0]))
			else:
				err = _validate_filter_field(doctype, str(item[0]))
			if err:
				return None, err
		return filters, None
	return None, {"error": "invalid_filter", "message": f"{label} must be a list or object."}


def _clean_fields(fields) -> list[str]:
	if isinstance(fields, str):
		fields = [fields]
	out = []
	for raw in fields or []:
		value = str(raw or "").strip().strip("`")
		if value:
			out.append(value)
	return out or ["name"]


def _clean_ident(value) -> str | None:
	value = str(value or "").strip().strip("`")
	if not value:
		return None
	if not IDENT.match(value):
		return None
	return value


def _clean_group_by(value) -> list[str]:
	if not value:
		return []
	raw_items = value if isinstance(value, list) else str(value).split(",")
	out = []
	for item in raw_items:
		ident = _clean_ident(item)
		if ident and ident not in out:
			out.append(ident)
	return out[:4]


def _clean_order(value) -> str | None:
	value = str(value or "").strip()
	if not value:
		return None
	if DANGEROUS.search(value):
		return None
	clauses = []
	for chunk in value.split(",")[:3]:
		parts = chunk.strip().split()
		if not parts:
			continue
		field = parts[0].strip("`")
		direction = (parts[1] if len(parts) > 1 else "asc").lower()
		if direction not in ("asc", "desc"):
			return None
		if not ORDER.match(field):
			return None
		clauses.append(f"{field} {direction}")
	return ", ".join(clauses) if clauses else None


def _validate_fields(doctype: str, fields: list[str], group_by: str | None) -> dict:
	meta = frappe.get_meta(doctype)
	names, by_name = _readable_fields(doctype)
	clean = []
	for field in fields:
		if DANGEROUS.search(field):
			return {"error": "invalid_field", "field": field}
		agg = AGG.match(field)
		if agg:
			fn, distinct_kw, inner, alias = agg.group(1).lower(), agg.group(2), agg.group(3), agg.group(4)
			if distinct_kw and fn != "count":
				return {"error": "invalid_field", "field": field}
			if inner != "*" and inner not in names:
				return {"error": "invalid_field", "field": field}
			if distinct_kw and inner == "*":
				return {"error": "invalid_field", "field": field}
			expr = f"{fn}(distinct {inner})" if distinct_kw else f"{fn}({inner})"
			clean.append(f"{expr} as `{alias}`" if alias else expr)
			continue
		linked = LINKED.match(field)
		if linked:
			link_field, target_field = linked.group(1), linked.group(2)
			if is_secret_field(target_field):
				return {
					"error": "invalid_field",
					"field": field,
					"message": "Secret fields cannot be queried.",
				}
			df = by_name.get(link_field)
			if not df or df.fieldtype != "Link" or not df.options:
				return {"error": "invalid_field", "field": field}
			err = guard_doctype(df.options)
			if err:
				return err
			target_names, _ = _readable_fields(df.options)
			if target_field not in target_names:
				return {"error": "invalid_field", "field": field}
			clean.append(field)
			continue
		if is_secret_field(field):
			return {
				"error": "invalid_field",
				"field": field,
				"message": "Secret fields cannot be queried.",
			}
		df = meta.get_field(field)
		if df and df.fieldtype == "Password":
			return {
				"error": "invalid_field",
				"field": field,
				"message": "Secret fields cannot be queried.",
			}
		if not IDENT.match(field) or field not in names:
			return _unknown_field(doctype, field)
		clean.append(field)
	return {"fields": clean}


def _unknown_field(doctype: str, field: str) -> dict:
	sample = _suggested_fields(doctype)
	return {
		"error": "invalid_field",
		"field": field,
		"message": f"{field} is not a field on this DocType. Use get_meta or one of: {', '.join(sample)}.",
		"suggested_fields": sample,
	}


def _suggested_fields(doctype: str) -> list[str]:
	skip = {
		"Password",
		"HTML",
		"Button",
		"Fold",
		"Heading",
		"Tab Break",
		"Column Break",
		"Section Break",
	}
	readable, _ = _readable_fields(doctype)
	meta = frappe.get_meta(doctype)
	out = ["name"]
	if getattr(meta, "istable", 0):
		out.extend(["parent", "parenttype", "parentfield"])
	for df in meta.fields:
		if df.fieldtype in skip or not df.fieldname or df.fieldname not in readable:
			continue
		if is_secret_field(df.fieldname):
			continue
		if df.fieldname not in out:
			out.append(df.fieldname)
	return out[:24]
