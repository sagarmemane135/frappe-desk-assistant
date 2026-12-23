# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import json

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cint, now_datetime

from desk_assistant.permissions import assert_can_use_assistant, user_is_assistant_manager
from desk_assistant.tools.runner import run_tool

ALLOWED_LIVE_TOOLS = frozenset({"aggregate", "run_report", "query"})
ALLOWED_WIDGET_TYPES = frozenset({"Chart", "KPI", "Table"})


def _parse_json(raw):
	if raw in (None, ""):
		return None
	if isinstance(raw, (dict, list)):
		return raw
	try:
		return json.loads(raw)
	except (TypeError, json.JSONDecodeError):
		return None


@frappe.whitelist()
def list_widgets(limit: int | str | None = 50) -> list[dict]:
	"""Return the current user's own widgets plus shared widgets."""
	assert_can_use_assistant()
	if not frappe.db.exists("DocType", "AI Saved Widget"):
		return []
	lim = max(1, min(100, cint(limit) or 50))
	user = frappe.session.user
	rows = frappe.get_list(
		"AI Saved Widget",
		fields=[
			"name",
			"title",
			"widget_type",
			"user",
			"tool_name",
			"tool_args",
			"visual_spec",
			"last_refreshed_on",
			"modified",
		],
		order_by="modified desc",
		limit_page_length=lim,
	)
	out = []
	for r in rows:
		out.append(
			{
				"name": r["name"],
				"title": r["title"],
				"widget_type": r["widget_type"],
				"user": r["user"],
				"is_owner": r["user"] == user or user_is_assistant_manager(user),
				"tool_name": r.get("tool_name") or "",
				"has_live_query": bool(r.get("tool_name") in ALLOWED_LIVE_TOOLS and r.get("tool_args")),
				"visual_spec": _parse_json(r.get("visual_spec")),
				"last_refreshed_on": str(r.get("last_refreshed_on") or ""),
			}
		)
	return out


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=30, seconds=60, methods=["POST"])
def save_widget(
	title: str | None = None,
	widget_type: str = "Chart",
	visual_spec: str | dict | None = None,
	tool_name: str | None = None,
	tool_args: str | dict | None = None,
) -> dict:
	"""Pin a private Chart, KPI, or Table widget (optionally backed by a zero-token live tool query)."""
	assert_can_use_assistant()
	clean_title = str(title or "").strip()[:140]
	if not clean_title:
		frappe.throw(_("Widget title is required."))
	wtype = str(widget_type or "Chart").strip()
	if wtype not in ALLOWED_WIDGET_TYPES:
		frappe.throw(_("Invalid widget type."))

	parsed_visual = _parse_json(visual_spec)
	if parsed_visual is None:
		frappe.throw(_("Visual specification is required."))

	tname = str(tool_name or "").strip()
	targs = _parse_json(tool_args)
	if tname and tname not in ALLOWED_LIVE_TOOLS:
		tname = ""
		targs = None

	doc = frappe.get_doc(
		{
			"doctype": "AI Saved Widget",
			"title": clean_title,
			"widget_type": wtype,
			"user": frappe.session.user,
			"tool_name": tname or "",
			"tool_args": json.dumps(targs, default=str) if targs is not None else None,
			"visual_spec": json.dumps(parsed_visual, default=str),
			"last_refreshed_on": now_datetime(),
		}
	)
	doc.insert()
	return {
		"name": doc.name,
		"title": doc.title,
		"widget_type": doc.widget_type,
		"has_live_query": bool(doc.tool_name and doc.tool_args),
	}


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=30, seconds=60, methods=["POST"])
def delete_widget(name: str | None = None) -> dict:
	assert_can_use_assistant()
	wname = str(name or "").strip()
	if not wname or not frappe.db.exists("AI Saved Widget", wname):
		frappe.throw(_("Widget not found."))
	doc = frappe.get_doc("AI Saved Widget", wname)
	if doc.user != frappe.session.user and not user_is_assistant_manager():
		frappe.throw(_("You can only delete your own widgets."), frappe.PermissionError)
	doc.delete()
	return {"ok": True, "name": wname}


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=30, seconds=60, methods=["POST"])
def refresh_widget(name: str | None = None) -> dict:
	"""Re-run a pinned widget's underlying read-only tool as frappe.session.user (zero LLM tokens)."""
	assert_can_use_assistant()
	wname = str(name or "").strip()
	if not wname or not frappe.db.exists("AI Saved Widget", wname):
		frappe.throw(_("Widget not found."))
	doc = frappe.get_doc("AI Saved Widget", wname)
	doc.check_permission("read")
	if doc.tool_name not in ALLOWED_LIVE_TOOLS:
		return {
			"ok": False,
			"message": _("This widget is a static snapshot (no live query attached)."),
			"visual_spec": _parse_json(doc.visual_spec),
		}
	targs = _parse_json(doc.tool_args) or {}
	result = run_tool(doc.tool_name, targs)
	if isinstance(result, dict) and result.get("error"):
		return {
			"ok": False,
			"error": result.get("error"),
			"message": result.get("message") or result.get("error"),
		}

	visual = _parse_json(doc.visual_spec) or {}
	updated_visual = _hydrate_visual_from_tool(doc.widget_type, visual, result)
	refreshed_at = now_datetime()
	if doc.user == frappe.session.user or user_is_assistant_manager():
		frappe.db.set_value(
			"AI Saved Widget",
			doc.name,
			{
				"visual_spec": json.dumps(updated_visual, default=str),
				"last_refreshed_on": refreshed_at,
			},
			update_modified=False,
		)
	return {
		"ok": True,
		"name": doc.name,
		"widget_type": doc.widget_type,
		"visual_spec": updated_visual,
		"last_refreshed_on": str(refreshed_at),
		"row_count": len(result.get("rows") or []) if isinstance(result, dict) else 0,
	}


def _hydrate_visual_from_tool(widget_type: str, visual: dict, result: dict) -> dict:
	"""Update Chart / Table visual_spec in-place from fresh tool rows."""
	if not isinstance(result, dict):
		return visual
	rows = result.get("rows")
	if not isinstance(rows, list) or not rows:
		return visual

	if widget_type == "Chart" and isinstance(visual, dict):
		group_cols = result.get("group_by") or []
		first_row = rows[0] if isinstance(rows[0], dict) else {}
		label_key = group_cols[0] if group_cols and group_cols[0] in first_row else None
		if not label_key:
			for k, v in first_row.items():
				if k != "desk_path" and not isinstance(v, (int, float)):
					label_key = k
					break
		num_keys = [
			k
			for k, v in first_row.items()
			if k not in ("desk_path", label_key) and isinstance(v, (int, float))
		]
		if label_key and num_keys:
			labels = [str(r.get(label_key) or "") for r in rows[:16]]
			datasets = [
				{"name": k.replace("_", " ").title(), "values": [float(r.get(k) or 0) for r in rows[:16]]}
				for k in num_keys[:6]
			]
			next_spec = dict(visual)
			next_spec["labels"] = labels
			next_spec["full_labels"] = labels
			next_spec["datasets"] = datasets
			next_spec["values"] = datasets[0]["values"]
			return next_spec

	if widget_type == "Table" and isinstance(rows[0], dict):
		cols = [k for k in rows[0].keys() if k != "desk_path"]
		table_rows = [[str(r.get(c) if r.get(c) is not None else "") for c in cols] for r in rows[:50]]
		return {
			"headers": [c.replace("_", " ").title() for c in cols],
			"rows": table_rows,
		}

	return visual


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=30, seconds=60, methods=["POST"])
def create_snapshot(
	title: str | None = None,
	content: str | None = None,
	session: str | None = None,
) -> dict:
	"""Save a read-only shareable AI Analytics Snapshot and return its Desk link."""
	assert_can_use_assistant()
	md = str(content or "").strip()
	if not md:
		frappe.throw(_("Snapshot content is empty."))
	clean_title = str(title or "").strip()[:140] or _("Analytics Snapshot")
	sess = str(session or "").strip()
	if sess and not frappe.db.exists("AI Chat Session", sess):
		sess = ""

	doc = frappe.get_doc(
		{
			"doctype": "AI Analytics Snapshot",
			"title": clean_title,
			"session": sess or None,
			"summary_markdown": md,
			"created_by_user": frappe.session.user,
			"created_on": now_datetime(),
		}
	)
	doc.insert()
	return {
		"ok": True,
		"name": doc.name,
		"title": doc.title,
		"desk_path": f"/app/ai-analytics-snapshot/{doc.name}",
	}
