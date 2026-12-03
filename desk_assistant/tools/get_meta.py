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
	meta = frappe.get_meta(doctype)
	is_admin = frappe.session.user == "Administrator"
	allowed_levels = (
		set(meta.get_permlevel_access("read", user=frappe.session.user) or [0])
		if not is_admin
		else None
	)
	fields = []
	for df in meta.fields:
		if df.fieldtype in SKIP_TYPES or cint(df.hidden) or is_secret_field(df.fieldname):
			continue
		if allowed_levels is not None and cint(df.permlevel) not in allowed_levels:
			continue
		item = {
			"fieldname": df.fieldname,
			"fieldtype": df.fieldtype,
			"label": df.label or df.fieldname,
		}
		if df.fieldtype in ("Link", "Dynamic Link", "Select") and df.options:
			item["options"] = df.options
		fields.append(item)
	return {
		"doctype": doctype,
		"title_field": meta.title_field or "name",
		"is_submittable": bool(meta.is_submittable),
		"fields": fields[:120],
	}
