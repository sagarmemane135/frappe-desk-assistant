# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import json

import frappe
from frappe.utils import add_days, cint, now_datetime


def log_tool(
	session: str | None,
	name: str,
	arguments,
	result,
	duration_ms: int = 0,
	token_in: int = 0,
	token_out: int = 0,
) -> None:
	if not frappe.db.exists("DocType", "AI Assistant Audit Log"):
		return
	args = arguments if isinstance(arguments, dict) else {}
	target = str(args.get("doctype") or "").strip()
	if target and not frappe.db.exists("DocType", target):
		target = ""
	error = ""
	row_count = 0
	if isinstance(result, dict):
		if result.get("error"):
			error = str(result.get("error"))[:140]
		rows = result.get("rows")
		if isinstance(rows, list):
			row_count = len(rows)
	try:
		doc = frappe.get_doc(
			{
				"doctype": "AI Assistant Audit Log",
				"user": frappe.session.user,
				"session": session or None,
				"tool_name": (name or "")[:140],
				"target_doctype": target or None,
				"arguments": json.dumps(_safe_args(args), default=str),
				"row_count": row_count,
				"error": error,
				"duration_ms": int(duration_ms or 0),
				"token_in": int(token_in or 0),
				"token_out": int(token_out or 0),
			}
		)
		doc.db_insert()
		if not frappe.flags.in_test:
			frappe.db.commit()
	except Exception:
		frappe.log_error(title="Desk Assistant audit log")


def clean_audit_logs(days: int = 90, batch_size: int = 1000) -> int:
	"""Purge audit logs older than `days` in bounded batches to prevent DB lock contention."""
	if not frappe.db.exists("DocType", "AI Assistant Audit Log"):
		return 0
	days = max(cint(days) or 90, 1)
	batch_size = max(1, min(5000, cint(batch_size) or 1000))
	cutoff = add_days(now_datetime(), -days)
	total = 0
	while True:
		old_logs = frappe.get_all(
			"AI Assistant Audit Log",
			filters={"creation": ("<", cutoff)},
			limit_page_length=batch_size,
			pluck="name",
		)
		if not old_logs:
			break
		frappe.db.delete("AI Assistant Audit Log", filters={"name": ("in", old_logs)})
		total += len(old_logs)
		if not frappe.flags.in_test:
			frappe.db.commit()
		if len(old_logs) < batch_size:
			break
	return total


def _safe_args(args: dict) -> dict:
	clean = {key: value for key, value in args.items() if key not in ("api_key", "password")}
	raw = json.dumps(clean, default=str)
	if len(raw) <= 4000:
		return clean
	return {"_truncated": True, "keys": list(clean.keys())[:30]}
