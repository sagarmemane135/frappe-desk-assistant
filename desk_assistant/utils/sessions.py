# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import json

import frappe
from frappe import _
from frappe.utils import add_days, cint, now_datetime

from desk_assistant.permissions import user_is_assistant_manager
from desk_assistant.utils.citations import from_session_messages

HISTORY_CAP = 20
CONTENT_CAP = 8000
STORE_CAP = 20000
TOOL_PAYLOAD_CAP = 4000
DEFAULT_PAGE_SIZE = 80


def ensure_session(name: str | None) -> str:
	name = (name or "").strip()
	if name and frappe.db.exists("AI Chat Session", name):
		row = _session_meta(name)
		if row.get("status") == "Closed":
			frappe.db.set_value("AI Chat Session", name, "status", "Open")
		return name
	return _create()


def history_for_model(session: str) -> list[dict]:
	if not session or not frappe.db.exists("AI Chat Session", session):
		return []
	_session_meta(session)
	rows = frappe.db.sql(
		"""
		SELECT role, content
		FROM `tabAI Chat Message`
		WHERE parent = %s AND parenttype = 'AI Chat Session' AND role IN ('user', 'assistant')
		ORDER BY idx DESC
		LIMIT %s
		""",
		(session, HISTORY_CAP),
		as_dict=True,
	)
	rows.reverse()
	out = []
	for r in rows:
		content = (r.get("content") or "").strip()[:CONTENT_CAP]
		if content:
			out.append({"role": r.get("role"), "content": content})
	return out


def append_user_message(session: str, user_text: str) -> int:
	"""O(1) direct row append so user prompts survive aborts without loading full history."""
	idxs = _append_rows(
		session,
		[{"role": "user", "content": (user_text or "")[:STORE_CAP]}],
		title_candidate=user_text,
	)
	if not frappe.flags.in_test:
		frappe.db.commit()
	return idxs[0] if idxs else 0


def truncate_from_idx(session: str, from_idx: int) -> bool:
	"""Delete the user message at `from_idx` and all subsequent rows so an edited/retried turn branches cleanly."""
	target = cint(from_idx)
	if not session or target <= 0 or not frappe.db.exists("AI Chat Session", session):
		return False
	_session_meta(session)
	frappe.db.sql(
		"""
		DELETE FROM `tabAI Chat Message`
		WHERE parent = %s AND parenttype = 'AI Chat Session' AND idx >= %s
		""",
		(session, target),
	)
	if not frappe.flags.in_test:
		frappe.db.commit()
	return True


def pop_last_turn(session: str, expected_user_text: str | None = None) -> bool:
	"""Remove the latest user turn and its tool/assistant rows so Retry replaces it cleanly."""
	if not session or not frappe.db.exists("AI Chat Session", session):
		return False
	_session_meta(session)
	rows = frappe.db.sql(
		"""
		SELECT idx, role, content
		FROM `tabAI Chat Message`
		WHERE parent = %s AND parenttype = 'AI Chat Session'
		ORDER BY idx DESC
		LIMIT 25
		""",
		(session,),
		as_dict=True,
	)
	target_idx = None
	expected = (expected_user_text or "").strip()[:STORE_CAP]
	for row in rows:
		if row.get("role") == "user":
			if expected and (row.get("content") or "").strip() != expected:
				return False
			target_idx = cint(row.get("idx"))
			break
	if target_idx is None:
		return False
	frappe.db.sql(
		"""
		DELETE FROM `tabAI Chat Message`
		WHERE parent = %s AND parenttype = 'AI Chat Session' AND idx >= %s
		""",
		(session, target_idx),
	)
	if not frappe.flags.in_test:
		frappe.db.commit()
	return True


def append_assistant_reply(
	session: str,
	assistant_text: str,
	provider: str = "",
	model: str = "",
	tool_rows: list[dict] | None = None,
	is_interrupted: bool = False,
) -> None:
	"""O(1) direct row append for tool rows and assistant reply."""
	rows = _format_tool_rows(tool_rows)
	content = (assistant_text or "")[:STORE_CAP]
	if is_interrupted and not content:
		content = _("(Stopped)")
	rows.append({"role": "assistant", "content": content})
	_append_rows(session, rows, provider=provider, model=model)
	if not frappe.flags.in_test:
		frappe.db.commit()


def append_turn(
	session: str,
	user_text: str,
	assistant_text: str,
	provider: str = "",
	model: str = "",
	tool_rows: list[dict] | None = None,
) -> int:
	rows = [{"role": "user", "content": (user_text or "")[:STORE_CAP]}]
	rows.extend(_format_tool_rows(tool_rows))
	rows.append({"role": "assistant", "content": (assistant_text or "")[:STORE_CAP]})
	idxs = _append_rows(
		session,
		rows,
		title_candidate=user_text,
		provider=provider,
		model=model,
	)
	if not frappe.flags.in_test:
		frappe.db.commit()
	return idxs[0] if idxs else 0


def public_session(
	session: str | None,
	limit: int = DEFAULT_PAGE_SIZE,
	before_idx: int | None = None,
) -> dict:
	if not session or not frappe.db.exists("AI Chat Session", session):
		return {
			"session": None,
			"title": "",
			"messages": [],
			"has_more": False,
			"oldest_idx": None,
			"citations": [],
		}
	meta = _session_meta(session)
	cap = max(1, min(200, cint(limit) or DEFAULT_PAGE_SIZE))
	params: list = [session]
	idx_clause = ""
	if before_idx is not None and cint(before_idx) > 0:
		idx_clause = "AND idx < %s"
		params.append(cint(before_idx))
	params.append(cap + 1)

	rows = frappe.db.sql(
		f"""
		SELECT idx, role, content
		FROM `tabAI Chat Message`
		WHERE parent = %s
		  AND parenttype = 'AI Chat Session'
		  AND role IN ('user', 'assistant')
		  AND TRIM(COALESCE(content, '')) != ''
		  {idx_clause}
		ORDER BY idx DESC
		LIMIT %s
		""",
		tuple(params),
		as_dict=True,
	)
	has_more = len(rows) > cap
	rows = rows[:cap]
	rows.reverse()
	oldest_idx = rows[0]["idx"] if rows else None
	messages = [{"idx": r["idx"], "role": r["role"], "content": r["content"] or ""} for r in rows]

	tool_rows = frappe.db.sql(
		"""
		SELECT role, tool_payload
		FROM `tabAI Chat Message`
		WHERE parent = %s
		  AND parenttype = 'AI Chat Session'
		  AND role = 'tool'
		ORDER BY idx DESC
		LIMIT 40
		""",
		(session,),
		as_dict=True,
	)
	return {
		"session": session,
		"title": meta.get("title") or "",
		"messages": messages,
		"has_more": has_more,
		"oldest_idx": oldest_idx,
		"citations": from_session_messages(tool_rows),
	}


def latest_open_session() -> str | None:
	rows = frappe.get_all(
		"AI Chat Session",
		filters={"user": frappe.session.user, "status": "Open"},
		order_by="modified desc",
		limit=1,
		pluck="name",
	)
	return rows[0] if rows else None


def close_open_sessions() -> None:
	open_sessions = frappe.get_all(
		"AI Chat Session",
		filters={"user": frappe.session.user, "status": "Open"},
		pluck="name",
	)
	if open_sessions:
		frappe.db.set_value(
			"AI Chat Session",
			{"name": ("in", open_sessions)},
			"status",
			"Closed",
			update_modified=False,
		)


def clean_old_sessions(days: int = 180, batch_size: int = 500) -> int:
	"""Purge Closed sessions older than `days` in bounded batches to avoid table locks."""
	if not frappe.db.exists("DocType", "AI Chat Session"):
		return 0
	days = max(cint(days) or 180, 7)
	batch_size = max(1, min(2000, cint(batch_size) or 500))
	cutoff = add_days(now_datetime(), -days)
	total = 0
	while True:
		names = frappe.get_all(
			"AI Chat Session",
			filters={"status": "Closed", "modified": ("<", cutoff)},
			limit_page_length=batch_size,
			pluck="name",
		)
		if not names:
			break
		frappe.db.delete(
			"AI Chat Message",
			filters={"parent": ("in", names), "parenttype": "AI Chat Session"},
		)
		frappe.db.delete("AI Chat Session", filters={"name": ("in", names)})
		total += len(names)
		if not frappe.flags.in_test:
			frappe.db.commit()
		if len(names) < batch_size:
			break
	return total


def _create() -> str:
	doc = frappe.get_doc(
		{
			"doctype": "AI Chat Session",
			"user": frappe.session.user,
			"status": "Open",
			"title": "Chat",
		}
	)
	doc.insert()
	return doc.name


def _session_meta(session: str) -> dict:
	row = frappe.db.get_value(
		"AI Chat Session",
		session,
		["name", "user", "title", "status", "provider", "model"],
		as_dict=True,
	)
	if not row:
		frappe.throw(_("Chat session not found."), frappe.DoesNotExistError)
	if not user_is_assistant_manager() and row.get("user") != frappe.session.user:
		frappe.throw(_("You can only access your own chat sessions."), frappe.PermissionError)
	return row


def _append_rows(
	session: str,
	rows: list[dict],
	*,
	title_candidate: str = "",
	provider: str = "",
	model: str = "",
) -> list[int]:
	meta = _session_meta(session)
	max_idx = cint(
		frappe.db.sql(
			"""
			SELECT COALESCE(MAX(idx), 0)
			FROM `tabAI Chat Message`
			WHERE parent = %s AND parenttype = 'AI Chat Session'
			""",
			(session,),
		)[0][0]
	)
	inserted_idxs: list[int] = []
	for offset, item in enumerate(rows, start=1):
		row_idx = max_idx + offset
		payload = _serialize_tool_payload(item.get("tool_payload"))
		row_doc = frappe.get_doc(
			{
				"doctype": "AI Chat Message",
				"parent": session,
				"parenttype": "AI Chat Session",
				"parentfield": "messages",
				"idx": row_idx,
				"role": item.get("role") or "assistant",
				"content": (item.get("content") or "")[:STORE_CAP],
				"tool_name": (item.get("tool_name") or "")[:140],
				"tool_payload": payload,
			}
		)
		row_doc.db_insert()
		inserted_idxs.append(row_idx)

	updates = {}
	if title_candidate and (not meta.get("title") or meta.get("title") == "Chat"):
		snippet = (title_candidate or "").strip().split("\n")[0]
		updates["title"] = (snippet or "Chat")[:80]
	if provider and provider != meta.get("provider"):
		updates["provider"] = provider[:140]
	if model and model != meta.get("model"):
		updates["model"] = model[:140]
	if updates:
		frappe.db.set_value("AI Chat Session", session, updates)
	else:
		frappe.db.set_value("AI Chat Session", session, "modified", now_datetime(), update_modified=False)
	return inserted_idxs


def _format_tool_rows(tool_rows: list[dict] | None) -> list[dict]:
	out = []
	for row in tool_rows or []:
		raw = row.get("tool_payload") or row.get("content") or ""
		payload = _as_json(raw)
		summary = (row.get("summary") or "").strip()
		if not summary:
			summary = _tool_summary(row.get("tool_name") or row.get("name") or "", payload)
		out.append(
			{
				"role": "tool",
				"content": summary[:1000],
				"tool_name": (row.get("tool_name") or row.get("name") or "")[:140],
				"tool_payload": payload,
			}
		)
	return out


def _tool_summary(tool_name: str, payload: dict) -> str:
	if not isinstance(payload, dict):
		return tool_name or "tool"
	if payload.get("error"):
		return f"{tool_name}: error ({payload.get('error')})"
	if isinstance(payload.get("rows"), list):
		target = payload.get("doctype") or payload.get("report") or ""
		prefix = f"{tool_name}({target})" if target else tool_name
		return f"{prefix}: {len(payload['rows'])} rows"
	if payload.get("doctype") and payload.get("name"):
		return f"{tool_name}({payload['doctype']} {payload['name']})"
	return tool_name or "tool"


def _serialize_tool_payload(raw) -> str | None:
	"""Return a guaranteed-valid JSON string within TOOL_PAYLOAD_CAP for MariaDB JSON CHECK columns."""
	if raw is None or raw == "":
		return None
	data = _as_json(raw) if isinstance(raw, (str, dict)) else {"result": raw}
	dumped = json.dumps(data, default=str)
	if len(dumped) <= TOOL_PAYLOAD_CAP:
		return dumped
	compact: dict = {"_truncated": True}
	if isinstance(data, dict):
		for key in ("doctype", "name", "desk_path", "report", "error"):
			val = data.get(key)
			if val:
				compact[key] = str(val)[:200]
		rows = data.get("rows")
		if isinstance(rows, list):
			compact["row_count"] = len(rows)
			refs = [
				{"name": str(r["name"])[:140], "desk_path": str(r["desk_path"])[:240]}
				for r in rows
				if isinstance(r, dict) and r.get("name") and r.get("desk_path")
			]
			if refs:
				compact["rows"] = refs[:25]
	dumped = json.dumps(compact, default=str)
	if len(dumped) <= TOOL_PAYLOAD_CAP:
		return dumped
	return json.dumps({"_truncated": True, "doctype": compact.get("doctype", "")})


def _as_json(raw):
	if isinstance(raw, dict):
		return raw
	if isinstance(raw, str) and raw.strip():
		try:
			data = json.loads(raw)
		except json.JSONDecodeError:
			return {"raw": raw[:1000]}
		return data if isinstance(data, dict) else {"result": data}
	return {}
