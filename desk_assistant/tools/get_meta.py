# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import cint

from desk_assistant.tools.guard import guard_doctype
from desk_assistant.utils.security import is_secret_field

SKIP_TYPES = frozenset(
	{"Password", "HTML", "Button", "Fold", "Heading", "Tab Break", "Column Break", "Section Break"}
)


def run(args: dict) -> dict:
	doctype = (args.get("doctype") or "").strip()
	err = guard_doctype(doctype)
	if err:
		return err
	search = str(args.get("search") or args.get("filter") or "").strip().lower()
	meta = frappe.get_meta(doctype)
	is_admin = frappe.session.user == "Administrator"
	allowed_levels = (
		set(meta.get_permlevel_access("read", user=frappe.session.user) or [0])
		if not is_admin
		else None
	)
	fields = []
	for df in meta.fields:
		if df.fieldtype in SKIP_TYPES or is_secret_field(df.fieldname):
			continue
		if cint(df.hidden) and df.fieldtype != "Table":
			continue
		if allowed_levels is not None and cint(df.permlevel) not in allowed_levels:
			continue
		item = {
			"fieldname": df.fieldname,
			"fieldtype": df.fieldtype,
			"label": df.label or df.fieldname,
		}
		if df.fieldtype in ("Link", "Dynamic Link", "Select", "Table", "Table MultiSelect") and df.options:
			item["options"] = df.options
		if search:
			hay = f"{item['fieldname']} {item['label']} {item.get('options', '')}".lower()
			if search not in hay:
				continue
		priority = (
			(4 if cint(getattr(df, "in_list_view", 0)) else 0)
			+ (3 if cint(getattr(df, "reqd", 0)) else 0)
			+ (3 if cint(getattr(df, "in_standard_filter", 0)) else 0)
			+ (2 if cint(getattr(df, "is_custom_field", 0)) else 0)
			+ (1 if df.fieldtype in ("Link", "Table", "Currency", "Date", "Datetime", "Select") else 0)
		)
		fields.append((priority, len(fields), item))
	total = len(fields)
	if total > 120:
		fields.sort(key=lambda entry: (-entry[0], entry[1]))
	selected = [entry[2] for entry in fields[:120]]
	out = {
		"doctype": doctype,
		"title_field": meta.title_field or "name",
		"is_submittable": bool(meta.is_submittable),
		"is_single": bool(meta.issingle),
		"is_child_table": bool(meta.istable),
		"total_fields": total,
		"fields": selected,
	}
	if total > 120:
		out["truncated"] = True
		out["note"] = "Showing 120 key/custom fields. Pass search='<keyword>' to inspect other fields."
	from desk_assistant.tools.workflow import get_workflow_summary

	wf = get_workflow_summary(doctype)
	if wf:
		out["workflow"] = wf
	return out
