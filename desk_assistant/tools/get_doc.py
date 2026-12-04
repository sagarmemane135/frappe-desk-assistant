# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import cint

from desk_assistant.utils.security import SECRET_FIELDNAMES
from desk_assistant.tools.guard import desk_path, guard_doctype

PASSWORD_TYPES = frozenset({"Password"})
MAX_CHILD_ROWS = 30
KEEP_BASE_FIELDS = frozenset({"name", "doctype", "docstatus", "owner", "creation", "modified"})


def run(args: dict) -> dict:
	doctype = (args.get("doctype") or "").strip()
	name = (args.get("name") or "").strip()
	err = guard_doctype(doctype)
	if err:
		return err
	meta = frappe.get_meta(doctype)
	if not name:
		if meta.issingle:
			name = doctype
		else:
			return {"error": "invalid", "message": "Set a document name."}
	try:
		if not frappe.has_permission(doctype, ptype="read", doc=name):
			return {"error": "permission_denied", "doctype": doctype, "name": name}
		doc = frappe.get_doc(doctype, name)
	except frappe.DoesNotExistError:
		frappe.clear_messages()
		return {"error": "not_found", "doctype": doctype, "name": name}
	except frappe.PermissionError:
		frappe.clear_messages()
		return {"error": "permission_denied", "doctype": doctype, "name": name}
	doc.apply_fieldlevel_read_permissions()
	data = strip_secrets(doc.as_dict())
	requested_fields = args.get("fields")
	if isinstance(requested_fields, list) and requested_fields:
		wanted = {str(f).strip() for f in requested_fields if str(f).strip()} | set(KEEP_BASE_FIELDS)
		data = {k: v for k, v in data.items() if k in wanted}
	data = _slim_doc(data)
	data["desk_path"] = desk_path(doctype, name)
	return {"doctype": doctype, "name": name, "doc": data}


def _slim_doc(data: dict) -> dict:
	"""Drop empty/null noise and bound large child tables so get_doc stays within tool size limits."""
	out = {}
	for key, val in data.items():
		if val in (None, ""):
			continue
		if isinstance(val, list):
			total = len(val)
			out[key] = val[:MAX_CHILD_ROWS]
			if total > MAX_CHILD_ROWS:
				out[f"_{key}_total"] = total
				out[f"_{key}_truncated"] = True
		else:
			out[key] = val
	return out


def strip_secrets(data: dict) -> dict:
	doctype = data.get("doctype")
	if not doctype or not isinstance(data, dict):
		return data
	for name in SECRET_FIELDNAMES:
		data.pop(name, None)
	meta = frappe.get_meta(doctype)
	for df in meta.fields:
		if df.fieldtype in PASSWORD_TYPES or (cint(df.hidden) and df.fieldtype != "Table"):
			data.pop(df.fieldname, None)
		elif df.fieldtype == "Table" and isinstance(data.get(df.fieldname), list):
			data[df.fieldname] = [
				strip_secrets(row) if isinstance(row, dict) else row for row in data[df.fieldname]
			]
	return data
