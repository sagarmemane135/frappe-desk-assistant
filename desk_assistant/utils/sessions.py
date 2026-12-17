# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import json

import frappe
from frappe import _
from frappe.utils import add_days, cint, now_datetime

from desk_assistant.permissions import user_is_assistant_manager
from desk_assistant.utils.citations import from_session_messages
from desk_assistant.utils.images import load_session_image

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
		SELECT role, content, tool_payload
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
	# Attach image bytes for up to the 2 most recent user image turns so follow-ups can reference them.
	image_turns_budget = 2
	image_indices: set[int] = set()
	for pos in range(len(rows) - 1, -1, -1):
		if image_turns_budget <= 0:
			break
		if rows[pos].get("role") == "user" and _user_image_refs(rows[pos].get("tool_payload")):
			image_indices.add(pos)
			image_turns_budget -= 1
	for pos, r in enumerate(rows):
		content = (r.get("content") or "").strip()[:CONTENT_CAP]
		imgs = []
		if pos in image_indices:
			for ref in _user_image_refs(r.get("tool_payload")):
				loaded = load_session_image(
					session,
					ref.get("file_url") or "",
					fallback_name=ref.get("name") or "image",
					fallback_mime=ref.get("mime_type") or "image/png",
				)
				if loaded:
					imgs.append(loaded)
		if content or imgs:
			item: dict = {"role": r.get("role"), "content": content}
			if imgs:
				item["images"] = imgs
			out.append(item)
	return out


def append_user_message(
	session: str,
	user_text: str,
	image_refs: list[dict] | None = None,
) -> int:
	"""O(1) direct row append so user prompts survive aborts without loading full history."""
	row: dict = {"role": "user", "content": (user_text or "")[:STORE_CAP]}
	if image_refs:
		row["tool_payload"] = {"images": image_refs}
	idxs = _append_rows(
		session,
		[row],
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
	image_refs: list[dict] | None = None,
) -> int:
	user_row: dict = {"role": "user", "content": (user_text or "")[:STORE_CAP]}
	if image_refs:
		user_row["tool_payload"] = {"images": image_refs}
	rows = [user_row]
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
		SELECT idx, role, content, tool_payload
		FROM `tabAI Chat Message`
		WHERE parent = %s
		  AND parenttype = 'AI Chat Session'
		  AND role IN ('user', 'assistant')
		  AND (TRIM(COALESCE(content, '')) != '' OR tool_payload IS NOT NULL)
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
	newest_idx = rows[-1]["idx"] if rows else None
	messages = []
	for r in rows:
		item = {"idx": r["idx"], "role": r["role"], "content": r["content"] or ""}
		if r["role"] == "user":
			refs = _user_image_refs(r.get("tool_payload"))
			if refs:
				item["images"] = refs
		messages.append(item)

	if oldest_idx is not None and newest_idx is not None:
		window_tools = frappe.db.sql(
			"""
			SELECT idx, tool_name, content, tool_payload
			FROM `tabAI Chat Message`
			WHERE parent = %s
			  AND parenttype = 'AI Chat Session'
			  AND role = 'tool'
			  AND idx >= %s
			  AND idx <= %s
			ORDER BY idx ASC
			""",
			(session, max(1, oldest_idx - 25), newest_idx),
			as_dict=True,
		)
		if window_tools:
			prev_msg_idx = 0
			for msg in messages:
				cur_idx = cint(msg["idx"])
				if msg["role"] == "assistant":
					turn_traces = [
						_trace_from_db_row(tr)
						for tr in window_tools
						if prev_msg_idx < cint(tr["idx"]) < cur_idx
					]
					if turn_traces:
						msg["tools"] = turn_traces
				prev_msg_idx = cur_idx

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


def list_user_sessions(limit: int = 25) -> list[dict]:
	"""Return recent chat sessions belonging to the current user with message counts."""
	cap = max(1, min(50, cint(limit) or 25))
	sessions = frappe.get_all(
		"AI Chat Session",
		filters={"user": frappe.session.user},
		fields=["name", "title", "status", "modified", "provider", "model"],
		order_by="modified desc",
		limit_page_length=cap,
	)
	if not sessions:
		return []
	names = [row["name"] for row in sessions]
	counts_rows = frappe.db.sql(
		"""
		SELECT parent, COUNT(*) AS cnt
		FROM `tabAI Chat Message`
		WHERE parent IN %s
		  AND parenttype = 'AI Chat Session'
		  AND role IN ('user', 'assistant')
		GROUP BY parent
		""",
		(tuple(names),),
		as_dict=True,
	)
	counts = {r["parent"]: cint(r["cnt"]) for r in counts_rows}
	out = []
	for row in sessions:
		out.append(
			{
				"name": row["name"],
				"title": (row.get("title") or "Chat").strip() or "Chat",
				"status": row.get("status") or "Open",
				"modified": str(row.get("modified") or ""),
				"provider": row.get("provider") or "",
				"model": row.get("model") or "",
				"message_count": counts.get(row["name"], 0),
			}
		)
	return out


def rename_user_session(session: str, title: str) -> dict:
	name = (session or "").strip()
	if not name:
		frappe.throw(_("Pick a chat session."))
	_session_meta(name)
	clean = (title or "").strip().split("\n")[0][:80]
	if not clean:
		frappe.throw(_("Enter a title for this chat."))
	frappe.db.set_value("AI Chat Session", name, "title", clean, update_modified=False)
	if not frappe.flags.in_test:
		frappe.db.commit()
	return {"ok": True, "session": name, "title": clean}


def delete_user_session(session: str) -> dict:
	name = (session or "").strip()
	if not name:
		frappe.throw(_("Pick a chat session."))
	_session_meta(name)
	frappe.db.delete(
		"AI Chat Message",
		filters={"parent": name, "parenttype": "AI Chat Session"},
	)
	attached_files = frappe.get_all(
		"File",
		filters={"attached_to_doctype": "AI Chat Session", "attached_to_name": name},
		pluck="name",
	)
	for fname in attached_files:
		try:
			frappe.delete_doc("File", fname, ignore_permissions=True, force=True)
		except Exception:
			pass
	frappe.db.delete("AI Chat Session", filters={"name": name})
	if not frappe.flags.in_test:
		frappe.db.commit()
	return {"ok": True, "session": name}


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
		old_files = frappe.get_all(
			"File",
			filters={"attached_to_doctype": "AI Chat Session", "attached_to_name": ("in", names)},
			pluck="name",
		)
		for fname in old_files:
			try:
				frappe.delete_doc("File", fname, ignore_permissions=True, force=True)
			except Exception:
				pass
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
		payload = dict(_as_json(raw))
		if isinstance(row.get("trace"), dict):
			payload["_trace"] = row["trace"]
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


def _trace_from_db_row(row: dict) -> dict:
	payload = _as_json(row.get("tool_payload"))
	saved = payload.get("_trace") if isinstance(payload, dict) else None
	if isinstance(saved, dict) and saved.get("tool"):
		return {
			"id": str(saved.get("id") or f"tool_{row.get('idx')}"),
			"tool": str(saved.get("tool") or row.get("tool_name") or "tool"),
			"label": str(saved.get("label") or saved.get("tool") or row.get("tool_name") or "tool"),
			"args": saved.get("args") if isinstance(saved.get("args"), dict) else {},
			"summary": str(saved.get("summary") or row.get("content") or ""),
			"duration_ms": cint(saved.get("duration_ms")),
			"error": str(saved.get("error") or ""),
		}
	tool_name = str(row.get("tool_name") or "tool")
	err = str(payload.get("error") or "") if isinstance(payload, dict) else ""
	return {
		"id": f"tool_{row.get('idx')}",
		"tool": tool_name,
		"label": tool_name,
		"args": {},
		"summary": str(row.get("content") or ""),
		"duration_ms": 0,
		"error": err,
	}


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
		if isinstance(data.get("_trace"), dict):
			trace = data["_trace"]
			compact["_trace"] = {
				"id": str(trace.get("id") or "")[:80],
				"tool": str(trace.get("tool") or "")[:80],
				"label": str(trace.get("label") or "")[:140],
				"args": trace.get("args") if isinstance(trace.get("args"), dict) else {},
				"summary": str(trace.get("summary") or "")[:200],
				"duration_ms": cint(trace.get("duration_ms")),
				"error": str(trace.get("error") or "")[:120],
			}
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
	minimal = {"_truncated": True, "doctype": compact.get("doctype", "")}
	if "_trace" in compact:
		t = dict(compact["_trace"])
		t["args"] = {}
		minimal["_trace"] = t
	return json.dumps(minimal, default=str)


def _user_image_refs(raw) -> list[dict]:
	data = _as_json(raw)
	if not isinstance(data, dict):
		return []
	imgs = data.get("images")
	if not isinstance(imgs, list):
		return []
	out = []
	for item in imgs:
		if isinstance(item, dict) and item.get("file_url"):
			out.append(
				{
					"file_url": str(item["file_url"]),
					"mime_type": str(item.get("mime_type") or "image/png"),
					"name": str(item.get("name") or "image"),
				}
			)
	return out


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
