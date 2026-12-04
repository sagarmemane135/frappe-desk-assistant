# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import cint

from desk_assistant.utils.security import is_blocked_doctype, is_doctype_tool_allowed

MAX_DISCOVER = 25


def run(args: dict) -> dict:
	"""Discover readable DocTypes and/or permitted Reports matching a keyword or module."""
	kind = str(args.get("kind") or "all").strip().lower()
	if kind not in ("doctype", "report", "all"):
		kind = "all"
	keyword = str(args.get("query") or args.get("keyword") or args.get("txt") or "").strip()
	module = str(args.get("module") or "").strip()
	ref_doctype = str(args.get("ref_doctype") or "").strip()
	try:
		limit = max(1, min(MAX_DISCOVER, int(args.get("limit") or 15)))
	except (TypeError, ValueError):
		limit = 15

	out: dict = {"kind": kind}
	if kind in ("doctype", "all"):
		out["doctypes"] = suggest_doctypes(keyword=keyword, module=module, limit=limit)
	if kind in ("report", "all"):
		out["reports"] = suggest_reports(
			keyword=keyword, module=module, ref_doctype=ref_doctype, limit=limit
		)
	return out


def suggest_doctypes(
	keyword: str = "",
	module: str = "",
	limit: int = 12,
	include_child_tables: bool = True,
) -> list[dict]:
	"""Return readable, non-blocked, allowlist-permitted DocTypes matching keyword/module."""
	filters: dict = {}
	if module:
		filters["module"] = ["like", f"%{module}%"]
	if not include_child_tables:
		filters["istable"] = 0

	tokens = [t.lower() for t in keyword.replace("_", " ").replace("-", " ").split() if t]
	or_filters = None
	if tokens:
		or_filters = []
		for tok in tokens[:5]:
			or_filters.append(["DocType", "name", "like", f"%{tok}%"])
			or_filters.append(["DocType", "module", "like", f"%{tok}%"])

	rows = frappe.get_all(
		"DocType",
		filters=filters,
		or_filters=or_filters,
		fields=["name", "module", "issingle", "istable", "is_submittable"],
		order_by="name asc",
		limit_page_length=200,
	)

	scored = []
	kw_lower = keyword.lower().strip()
	for row in rows:
		dt = row.get("name") or ""
		if not dt or is_blocked_doctype(dt) or not is_doctype_tool_allowed(dt):
			continue
		if not frappe.has_permission(dt, "read"):
			continue
		score = _match_score(dt, row.get("module") or "", kw_lower, tokens)
		scored.append(
			(
				score,
				{
					"name": dt,
					"module": row.get("module") or "",
					"is_single": bool(cint(row.get("issingle"))),
					"is_child_table": bool(cint(row.get("istable"))),
					"is_submittable": bool(cint(row.get("is_submittable"))),
				},
			)
		)
	scored.sort(key=lambda pair: (-pair[0], pair[1]["is_child_table"], pair[1]["name"]))
	return [item for _, item in scored[:limit]]


def suggest_reports(
	keyword: str = "",
	module: str = "",
	ref_doctype: str = "",
	limit: int = 12,
) -> list[dict]:
	"""Return enabled, permitted Reports matching keyword/module/ref_doctype."""
	filters: dict = {"disabled": 0}
	if module:
		filters["module"] = ["like", f"%{module}%"]
	if ref_doctype:
		filters["ref_doctype"] = ["like", f"%{ref_doctype}%"]

	tokens = [t.lower() for t in keyword.replace("_", " ").replace("-", " ").split() if t]
	or_filters = None
	if tokens:
		or_filters = []
		for tok in tokens[:5]:
			or_filters.append(["Report", "name", "like", f"%{tok}%"])
			or_filters.append(["Report", "ref_doctype", "like", f"%{tok}%"])

	rows = frappe.get_all(
		"Report",
		filters=filters,
		or_filters=or_filters,
		fields=["name", "ref_doctype", "report_type", "module"],
		order_by="name asc",
		limit_page_length=200,
	)

	scored = []
	kw_lower = keyword.lower().strip()
	for row in rows:
		name = row.get("name") or ""
		ref = row.get("ref_doctype") or ""
		if not name:
			continue
		if ref and (is_blocked_doctype(ref) or not is_doctype_tool_allowed(ref)):
			continue
		if not frappe.has_permission("Report", "read", name):
			continue
		if ref and not frappe.has_permission(ref, "report"):
			continue
		try:
			doc = frappe.get_cached_doc("Report", name)
			if not doc.is_permitted():
				continue
		except Exception:
			frappe.clear_messages()
			continue
		score = _match_score(name, ref, kw_lower, tokens)
		scored.append(
			(
				score,
				{
					"name": name,
					"ref_doctype": ref,
					"report_type": row.get("report_type") or "",
					"module": row.get("module") or "",
				},
			)
		)
	scored.sort(key=lambda pair: (-pair[0], pair[1]["name"]))
	return [item for _, item in scored[:limit]]


def _match_score(primary: str, secondary: str, kw_lower: str, tokens: list[str]) -> int:
	if not kw_lower:
		return 1
	p = primary.lower()
	s = secondary.lower()
	score = 0
	if p == kw_lower:
		score += 100
	elif p.startswith(kw_lower):
		score += 60
	elif kw_lower in p:
		score += 40
	for tok in tokens:
		if tok in p:
			score += 15
		elif tok in s:
			score += 5
	return score
