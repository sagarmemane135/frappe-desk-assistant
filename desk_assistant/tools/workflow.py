# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import frappe
from frappe.model.db_query import DatabaseQuery
from frappe.model.workflow import get_transitions, get_workflow_name

from desk_assistant.tools.guard import desk_path, guard_doctype, max_rows

VALID_MODES = frozenset({"overview", "pending_approvals", "schema", "document"})


def get_workflow_summary(doctype: str) -> dict | None:
	"""Return lightweight active Workflow metadata for a DocType, or None if none is active."""
	wf_name = get_workflow_name(doctype)
	if not wf_name or not frappe.db.exists("Workflow", wf_name):
		return None
	wf = frappe.get_cached_doc("Workflow", wf_name)
	state_field = wf.workflow_state_field or "workflow_state"
	states = [s.state for s in (wf.states or []) if s.state]
	return {
		"name": wf.name,
		"state_field": state_field,
		"states": states,
	}


def run(args: dict) -> dict:
	"""Read-only workflow awareness: active workflows, schema/transitions, document status,
	and documents pending the current user's approval."""
	doctype = str(args.get("doctype") or "").strip()
	name = str(args.get("name") or "").strip()
	mode = str(args.get("mode") or "").strip().lower()

	if not mode:
		if doctype and name:
			mode = "document"
		elif doctype:
			mode = "schema"
		else:
			mode = "overview"

	if mode not in VALID_MODES:
		return {
			"error": "invalid",
			"message": "mode must be one of: overview, pending_approvals, schema, document.",
		}

	if mode == "document":
		return _document_workflow(doctype, name)
	if mode == "schema":
		return _workflow_schema(doctype)
	if mode == "pending_approvals":
		return _pending_approvals(doctype=doctype, limit=args.get("limit"))
	return _workflow_overview()


def _user_roles() -> set[str]:
	return set(frappe.get_roles(frappe.session.user) or [])


def _active_workflows(doctype: str = "") -> list:
	filters = {"is_active": 1}
	if doctype:
		filters["document_type"] = doctype
	names = frappe.get_all("Workflow", filters=filters, pluck="name", ignore_permissions=True)
	out = []
	for wf_name in names:
		try:
			wf = frappe.get_cached_doc("Workflow", wf_name)
		except Exception:
			continue
		if not wf.document_type:
			continue
		if guard_doctype(wf.document_type, "read"):
			continue
		out.append(wf)
	return out


def _workflow_overview() -> dict:
	roles = _user_roles()
	workflows = []
	for wf in _active_workflows():
		actionable = sorted(
			{
				t.state
				for t in (wf.transitions or [])
				if t.state and (not t.allowed or t.allowed in roles)
			}
		)
		workflows.append(
			{
				"doctype": wf.document_type,
				"workflow_name": wf.name,
				"state_field": wf.workflow_state_field or "workflow_state",
				"states": [s.state for s in (wf.states or []) if s.state],
				"my_actionable_states": actionable,
			}
		)
	return {
		"mode": "overview",
		"total_active_workflows": len(workflows),
		"workflows": workflows,
	}


def _workflow_schema(doctype: str) -> dict:
	err = guard_doctype(doctype, "read")
	if err:
		return err
	wf_name = get_workflow_name(doctype)
	if not wf_name or not frappe.db.exists("Workflow", wf_name):
		return {
			"mode": "schema",
			"doctype": doctype,
			"has_workflow": False,
			"message": f"No active Workflow is configured for {doctype}.",
		}
	wf = frappe.get_cached_doc("Workflow", wf_name)
	roles = _user_roles()
	return {
		"mode": "schema",
		"doctype": doctype,
		"has_workflow": True,
		"workflow_name": wf.name,
		"state_field": wf.workflow_state_field or "workflow_state",
		"states": [
			{
				"state": s.state,
				"doc_status": str(s.doc_status),
				"allow_edit": s.allow_edit,
			}
			for s in (wf.states or [])
		],
		"transitions": [
			{
				"state": t.state,
				"action": t.action,
				"next_state": t.next_state,
				"allowed_role": t.allowed,
				"can_current_user_act": (not t.allowed) or (t.allowed in roles),
			}
			for t in (wf.transitions or [])
		],
	}


def _document_workflow(doctype: str, name: str) -> dict:
	err = guard_doctype(doctype, "read")
	if err:
		return err
	if not name:
		return {"error": "invalid", "message": "Provide both doctype and name for mode='document'."}
	if not frappe.db.exists(doctype, name):
		return {"error": "not_found", "doctype": doctype, "name": name}
	try:
		doc = frappe.get_doc(doctype, name)
		doc.check_permission("read")
	except frappe.PermissionError:
		frappe.clear_messages()
		return {"error": "permission_denied", "doctype": doctype, "name": name}

	wf_name = get_workflow_name(doctype)
	if not wf_name or not frappe.db.exists("Workflow", wf_name):
		return {
			"mode": "document",
			"doctype": doctype,
			"name": name,
			"desk_path": desk_path(doctype, name),
			"has_workflow": False,
			"docstatus": doc.docstatus,
			"message": f"No active Workflow is configured for {doctype}.",
		}

	wf = frappe.get_cached_doc("Workflow", wf_name)
	state_field = wf.workflow_state_field or "workflow_state"
	current_state = doc.get(state_field)
	try:
		my_transitions = get_transitions(doc, workflow=wf) or []
	except Exception:
		my_transitions = []

	all_from_state = [
		{
			"action": t.action,
			"next_state": t.next_state,
			"allowed_role": t.allowed,
		}
		for t in (wf.transitions or [])
		if t.state == current_state
	]
	return {
		"mode": "document",
		"doctype": doctype,
		"name": name,
		"desk_path": desk_path(doctype, name),
		"has_workflow": True,
		"workflow_name": wf.name,
		"state_field": state_field,
		"current_state": current_state,
		"docstatus": doc.docstatus,
		"my_available_actions": [
			{"action": t.get("action"), "next_state": t.get("next_state")}
			for t in my_transitions
		],
		"all_transitions_from_state": all_from_state,
	}


def _pending_approvals(doctype: str = "", limit=None) -> dict:
	if doctype:
		err = guard_doctype(doctype, "read")
		if err:
			return err
	try:
		requested = int(limit or 25)
	except (TypeError, ValueError):
		requested = 25
	lim = min(max(1, requested), max_rows())

	roles = _user_roles()
	wfs = _active_workflows(doctype=doctype)
	summary = []
	items = []

	for wf in wfs:
		dt = wf.document_type
		state_field = wf.workflow_state_field or "workflow_state"
		meta = frappe.get_meta(dt)
		if not meta.has_field(state_field):
			continue
		# States where the current user holds an allowed role for at least one transition
		state_actions: dict[str, list[str]] = {}
		for t in wf.transitions or []:
			if not t.state:
				continue
			if not t.allowed or t.allowed in roles:
				state_actions.setdefault(t.state, [])
				if t.action and t.action not in state_actions[t.state]:
					state_actions[t.state].append(t.action)
		if not state_actions:
			continue

		states = list(state_actions.keys())
		try:
			count_rows = DatabaseQuery(dt, user=frappe.session.user).execute(
				fields=[state_field, "count(name) as `count`"],
				filters=[[state_field, "in", states]],
				group_by=f"`{state_field}`",
				ignore_permissions=False,
				user=frappe.session.user,
				as_list=False,
			)
		except Exception:
			frappe.clear_messages()
			continue

		total_for_dt = 0
		for crow in count_rows or []:
			cnt = int(crow.get("count") or 0)
			st = crow.get(state_field)
			if cnt > 0 and st:
				total_for_dt += cnt
				summary.append(
					{
						"doctype": dt,
						"workflow_name": wf.name,
						"state": st,
						"count": cnt,
						"actions": state_actions.get(st) or [],
					}
				)
		if total_for_dt == 0 or len(items) >= lim:
			continue

		remaining = lim - len(items)
		title_field = meta.title_field if (meta.title_field and meta.has_field(meta.title_field)) else None
		fetch_fields = ["name", state_field, "modified"]
		if title_field and title_field not in fetch_fields:
			fetch_fields.append(title_field)
		try:
			doc_rows = DatabaseQuery(dt, user=frappe.session.user).execute(
				fields=fetch_fields,
				filters=[[state_field, "in", states]],
				order_by="modified desc",
				limit=remaining,
				ignore_permissions=False,
				user=frappe.session.user,
				as_list=False,
			)
		except Exception:
			frappe.clear_messages()
			continue

		for r in doc_rows or []:
			st = r.get(state_field)
			item = {
				"doctype": dt,
				"name": r.get("name"),
				"workflow_state": st,
				"available_actions": state_actions.get(st) or [],
				"modified": str(r.get("modified") or "")[:19],
				"desk_path": desk_path(dt, r.get("name")),
			}
			if title_field and r.get(title_field) and r.get(title_field) != r.get("name"):
				item["title"] = r.get(title_field)
			items.append(item)

	return {
		"mode": "pending_approvals",
		"user": frappe.session.user,
		"total_pending": sum(s["count"] for s in summary),
		"summary": summary,
		"rows": items,
		"truncated": sum(s["count"] for s in summary) > len(items),
	}
