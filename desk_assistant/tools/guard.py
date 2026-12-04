# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

from urllib.parse import quote

import frappe
from frappe.desk.utils import slug

from desk_assistant.utils.security import is_blocked_doctype, is_doctype_tool_allowed


def guard_doctype(doctype: str, ptype: str = "read") -> dict | None:
	"""Return an error payload, or None if the user may use this DocType in tools."""
	doctype = (doctype or "").strip()
	if not doctype:
		return {"error": "invalid", "message": "Set a DocType."}
	if not frappe.db.exists("DocType", doctype):
		from desk_assistant.tools.discover import suggest_doctypes

		suggestions = [item["name"] for item in suggest_doctypes(keyword=doctype, limit=6)]
		out = {"error": "not_found", "doctype": doctype}
		if suggestions:
			out["suggestions"] = suggestions
			out["hint"] = f"DocType '{doctype}' does not exist. Try one of: {', '.join(suggestions)}, or call discover."
		return out
	if is_blocked_doctype(doctype):
		return {"error": "blocked", "doctype": doctype}
	if not is_doctype_tool_allowed(doctype):
		return {"error": "not_allowed", "doctype": doctype}
	if not frappe.has_permission(doctype, ptype):
		return {"error": "permission_denied", "doctype": doctype}
	return None


def desk_path(doctype: str, name: str) -> str:
	"""Frappe v15 Desk lives at /app (v16 uses /desk)."""
	return f"/app/{quote(slug(doctype))}/{quote(str(name))}"


def is_desk_href(path: str) -> bool:
	path = (path or "").strip()
	return path.startswith("/app/") or path.startswith("/desk/")


def max_rows() -> int:
	if not frappe.db.exists("DocType", "AI Assistant Settings"):
		return 50
	val = frappe.get_cached_value("AI Assistant Settings", "AI Assistant Settings", "max_rows")
	return max(1, min(200, int(val or 50)))


def max_tool_rounds() -> int:
	if not frappe.db.exists("DocType", "AI Assistant Settings"):
		return 8
	val = frappe.get_cached_value("AI Assistant Settings", "AI Assistant Settings", "max_tool_rounds")
	return max(1, min(16, int(val or 8)))
