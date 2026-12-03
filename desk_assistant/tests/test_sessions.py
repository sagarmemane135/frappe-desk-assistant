# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from desk_assistant.providers.base import LLMConfig


class TestSessions(FrappeTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self._prev_enabled = frappe.db.get_single_value("AI Assistant Settings", "enabled")
		frappe.db.set_single_value("AI Assistant Settings", "enabled", 1)

	def tearDown(self):
		frappe.set_user("Administrator")
		if frappe.db.exists("DocType", "AI Assistant Settings"):
			frappe.db.set_single_value("AI Assistant Settings", "enabled", self._prev_enabled)
		super().tearDown()

	def test_send_persists_and_passes_history(self):
		from desk_assistant.api.chat import get_open_session, send

		cfg = LLMConfig(
			provider="openai",
			model="gpt-4o",
			api_key="sk-must-not-leak",
			base_url="https://api.openai.com/v1",
			max_tokens=256,
			source="user",
		)
		with (
			patch("desk_assistant.api.chat.resolve_llm_config", return_value=cfg),
			patch(
				"desk_assistant.api.chat.run_agent",
				return_value={"text": "you have System Manager", "provider": "openai", "model": "gpt-4o"},
			),
		):
			first = send(message="what are my roles")
		self.assertTrue(first.get("session"))
		self.assertNotIn("sk-must-not-leak", frappe.as_json(first))
		session = first["session"]
		doc = frappe.get_doc("AI Chat Session", session)
		self.assertEqual(doc.user, "Administrator")
		roles = [row.role for row in doc.messages]
		self.assertEqual(roles[:2], ["user", "assistant"])

		with (
			patch("desk_assistant.api.chat.resolve_llm_config", return_value=cfg),
			patch(
				"desk_assistant.api.chat.run_agent",
				return_value={"text": "yes", "provider": "openai", "model": "gpt-4o"},
			) as agent,
		):
			second = send(message="am I in System Manager", session=session)
		self.assertEqual(second["session"], session)
		self.assertEqual(second["message"], "yes")
		history = agent.call_args.kwargs.get("history") or []
		self.assertTrue(any(row.get("content") == "what are my roles" for row in history))
		self.assertTrue(any("System Manager" in (row.get("content") or "") for row in history))

		opened = get_open_session()
		self.assertEqual(opened["session"], session)
		self.assertGreaterEqual(len(opened["messages"]), 4)

	def test_resume_closed_session_keeps_history(self):
		from desk_assistant.api.chat import resume_session, send

		cfg = LLMConfig(
			provider="openai",
			model="gpt-4o",
			api_key="sk-test",
			base_url="https://api.openai.com/v1",
			max_tokens=256,
			source="user",
		)
		with (
			patch("desk_assistant.api.chat.resolve_llm_config", return_value=cfg),
			patch(
				"desk_assistant.api.chat.run_agent",
				return_value={"text": "first reply", "provider": "openai", "model": "gpt-4o"},
			),
		):
			first = send(message="hello old thread")
		session = first["session"]
		frappe.db.set_value("AI Chat Session", session, "status", "Closed")
		opened = resume_session(session=session)
		self.assertEqual(opened["session"], session)
		self.assertEqual(frappe.db.get_value("AI Chat Session", session, "status"), "Open")
		self.assertTrue(any(row["content"] == "hello old thread" for row in opened["messages"]))

		with (
			patch("desk_assistant.api.chat.resolve_llm_config", return_value=cfg),
			patch(
				"desk_assistant.api.chat.run_agent",
				return_value={"text": "still here", "provider": "openai", "model": "gpt-4o"},
			) as agent,
		):
			again = send(message="remember me", session=session)
		self.assertEqual(again["session"], session)
		history = agent.call_args.kwargs.get("history") or []
		self.assertTrue(any("hello old thread" in (row.get("content") or "") for row in history))
		other = [row["content"] for row in history if row.get("role") == "user"]
		self.assertNotIn("what are my roles", other)

	def test_stream_emits_ndjson_and_persists(self):
		import json

		from desk_assistant.api.chat import stream
		from werkzeug.wrappers import Response

		cfg = LLMConfig(
			provider="openai",
			model="gpt-4o",
			api_key="sk-must-not-leak",
			base_url="https://api.openai.com/v1",
			max_tokens=256,
			source="user",
		)

		def fake_iter(*args, **kwargs):
			yield {"type": "status", "text": "Looking up Desk data…"}
			yield {"type": "delta", "text": "Hel"}
			yield {"type": "delta", "text": "lo"}
			yield {
				"type": "done",
				"result": {
					"text": "Hello",
					"provider": "openai",
					"model": "gpt-4o",
					"tool_rows": [],
				},
			}

		with (
			patch("desk_assistant.api.chat.resolve_llm_config", return_value=cfg),
			patch("desk_assistant.api.chat.iter_agent", side_effect=lambda *a, **k: fake_iter()),
		):
			resp = stream(message="ping")
			self.assertIsInstance(resp, Response)
			self.assertIn("ndjson", resp.mimetype or "")
			body = b"".join(resp.iter_encoded()).decode()
		self.assertNotIn("sk-must-not-leak", body)
		rows = [json.loads(line) for line in body.strip().split("\n") if line.strip()]
		types = [row["type"] for row in rows]
		self.assertEqual(types[0], "session")
		self.assertIn("status", types)
		self.assertEqual(types[-1], "done")
		self.assertEqual(rows[-1]["message"], "Hello")
		session = rows[0]["session"]
		doc = frappe.get_doc("AI Chat Session", session)
		roles = [row.role for row in doc.messages]
		self.assertEqual(roles[-2:], ["user", "assistant"])
		self.assertEqual(doc.messages[-1].content, "Hello")

	def test_tool_writes_audit_log(self):
		from desk_assistant.utils.audit import log_tool

		log_tool(
			None,
			"query",
			{"doctype": "ToDo", "limit": 1},
			{"doctype": "ToDo", "rows": [{"name": "x"}], "truncated": False},
			duration_ms=12,
		)
		name = frappe.db.get_value(
			"AI Assistant Audit Log",
			{"tool_name": "query", "user": "Administrator"},
			"name",
			order_by="creation desc",
		)
		self.assertTrue(name)
		row = frappe.get_doc("AI Assistant Audit Log", name)
		self.assertEqual(row.target_doctype, "ToDo")
		self.assertEqual(row.row_count, 1)
		self.assertNotIn("api_key", frappe.as_json(row.as_dict()))
		row.tool_name = "hacked"
		with self.assertRaises(frappe.ValidationError):
			row.save()

	def test_chat_messages_cannot_be_edited(self):
		from desk_assistant.utils.sessions import append_turn, ensure_session

		session = ensure_session(None)
		append_turn(session, "hello", "world", provider="openai", model="gpt-4o")
		doc = frappe.get_doc("AI Chat Session", session)
		self.assertEqual(doc.messages[0].content, "hello")
		doc.messages[0].content = "tampered"
		with self.assertRaises(frappe.ValidationError):
			doc.save()
		doc.reload()
		doc.messages[0].tool_name = "query"
		doc.messages[0].tool_payload = {"doctype": "ToDo"}
		with self.assertRaises(frappe.ValidationError):
			doc.save()
		doc.reload()
		doc.title = "Renamed"
		doc.save()
		self.assertEqual(frappe.get_doc("AI Chat Session", session).title, "Renamed")

	def test_stream_persists_when_client_stops(self):
		import json

		from desk_assistant.api.chat import stream

		cfg = LLMConfig(
			provider="openai",
			model="gpt-4o",
			api_key="sk-test",
			base_url="https://api.openai.com/v1",
			max_tokens=256,
			source="user",
		)

		def fake_iter_interrupted(*args, **kwargs):
			yield {"type": "status", "text": "Starting…"}
			yield {"type": "delta", "text": "Partial answ"}

		with (
			patch("desk_assistant.api.chat.resolve_llm_config", return_value=cfg),
			patch("desk_assistant.api.chat.iter_agent", side_effect=lambda *a, **k: fake_iter_interrupted()),
		):
			resp = stream(message="user asked something then clicked stop")
			gen = resp.response
			first_line = next(gen)
			session_info = json.loads(first_line.decode().strip())
			session = session_info["session"]
			next(gen)
			next(gen)
			gen.close()

		doc = frappe.get_doc("AI Chat Session", session)
		roles = [row.role for row in doc.messages]
		self.assertEqual(roles[-2:], ["user", "assistant"])
		self.assertEqual(doc.messages[-2].content, "user asked something then clicked stop")
		self.assertEqual(doc.messages[-1].content, "Partial answ")

	def test_public_session_pagination(self):
		from desk_assistant.utils.sessions import append_turn, ensure_session, public_session

		session = ensure_session(None)
		for i in range(4):
			append_turn(session, f"q{i}", f"a{i}", provider="openai", model="gpt-4o")

		page1 = public_session(session, limit=4)
		self.assertEqual(len(page1["messages"]), 4)
		self.assertTrue(page1["has_more"])
		self.assertIsNotNone(page1["oldest_idx"])
		self.assertEqual([m["content"] for m in page1["messages"]], ["q2", "a2", "q3", "a3"])

		page2 = public_session(session, limit=4, before_idx=page1["oldest_idx"])
		self.assertFalse(page2["has_more"])
		self.assertEqual([m["content"] for m in page2["messages"]], ["q0", "a0", "q1", "a1"])

	def test_clean_audit_logs_and_old_sessions(self):
		from frappe.utils import add_days, now_datetime

		from desk_assistant.utils.audit import clean_audit_logs, log_tool
		from desk_assistant.utils.sessions import append_turn, clean_old_sessions, ensure_session

		log_tool(None, "query", {"doctype": "ToDo"}, {"rows": []}, duration_ms=5)
		name = frappe.db.get_value("AI Assistant Audit Log", {"tool_name": "query"}, "name", order_by="creation desc")
		self.assertTrue(name)
		frappe.db.set_value("AI Assistant Audit Log", name, "creation", add_days(now_datetime(), -100), update_modified=False)
		self.assertGreaterEqual(clean_audit_logs(days=90), 1)
		self.assertFalse(frappe.db.exists("AI Assistant Audit Log", name))

		session = ensure_session(None)
		append_turn(session, "old q", "old a")
		frappe.db.set_value(
			"AI Chat Session",
			session,
			{"status": "Closed", "modified": add_days(now_datetime(), -200)},
			update_modified=False,
		)
		self.assertGreaterEqual(clean_old_sessions(days=180), 1)
		self.assertFalse(frappe.db.exists("AI Chat Session", session))

	def test_track_changes_disabled_on_chat_session(self):
		self.assertEqual(frappe.get_meta("AI Chat Session").track_changes, 0)

	def test_retry_replaces_failed_turn_without_duplicate_user(self):
		import json

		from desk_assistant.api.chat import stream
		from desk_assistant.providers.base import ProviderError
		from desk_assistant.utils.sessions import pop_last_turn

		cfg = LLMConfig(
			provider="openai",
			model="gpt-4o",
			api_key="sk-test",
			base_url="https://api.openai.com/v1",
			max_tokens=256,
			source="user",
		)

		def fail_once(*args, **kwargs):
			raise ProviderError("The provider hit a rate limit.")
			yield  # pragma: no cover

		with (
			patch("desk_assistant.api.chat.resolve_llm_config", return_value=cfg),
			patch("desk_assistant.api.chat.iter_agent", side_effect=fail_once),
		):
			resp1 = stream(message="show me ebitda")
			body1 = b"".join(resp1.iter_encoded()).decode()
		rows1 = [json.loads(line) for line in body1.strip().split("\n") if line.strip()]
		session = rows1[0]["session"]
		self.assertEqual(rows1[-1]["type"], "error")

		# Mismatched expected_user_text must NOT delete the last turn
		self.assertFalse(pop_last_turn(session, expected_user_text="some earlier question"))

		seen_history = {}

		def succeed_retry(*args, **kwargs):
			seen_history["history"] = kwargs.get("history")
			yield {"type": "delta", "text": "EBITDA is 120K"}
			yield {
				"type": "done",
				"result": {
					"text": "EBITDA is 120K",
					"provider": "openai",
					"model": "gpt-4o",
					"tool_rows": [],
				},
			}

		with (
			patch("desk_assistant.api.chat.resolve_llm_config", return_value=cfg),
			patch("desk_assistant.api.chat.iter_agent", side_effect=succeed_retry),
		):
			resp2 = stream(message="show me ebitda", session=session, retry=1)
			body2 = b"".join(resp2.iter_encoded()).decode()
		rows2 = [json.loads(line) for line in body2.strip().split("\n") if line.strip()]
		self.assertEqual(rows2[-1]["type"], "done")
		self.assertEqual(seen_history["history"], [])

		doc = frappe.get_doc("AI Chat Session", session)
		self.assertEqual([r.role for r in doc.messages], ["user", "assistant"])
		self.assertEqual(doc.messages[0].content, "show me ebitda")
		self.assertEqual(doc.messages[1].content, "EBITDA is 120K")

	def test_edit_older_user_message_truncates_below_and_regenerates(self):
		import json

		from desk_assistant.api.chat import stream
		from desk_assistant.utils.sessions import append_turn, ensure_session, public_session

		cfg = LLMConfig(
			provider="openai",
			model="gpt-4o",
			api_key="sk-test",
			base_url="https://api.openai.com/v1",
			max_tokens=256,
			source="user",
		)
		session = ensure_session(None)
		idx1 = append_turn(session, "first question", "first answer", provider="openai", model="gpt-4o")
		idx2 = append_turn(session, "second question", "second answer", provider="openai", model="gpt-4o")
		idx3 = append_turn(session, "third question", "third answer", provider="openai", model="gpt-4o")
		self.assertLess(idx1, idx2)
		self.assertLess(idx2, idx3)

		seen_history = {}

		def fake_regen(*args, **kwargs):
			seen_history["history"] = kwargs.get("history")
			yield {"type": "delta", "text": "updated second answer"}
			yield {
				"type": "done",
				"result": {
					"text": "updated second answer",
					"provider": "openai",
					"model": "gpt-4o",
					"tool_rows": [],
				},
			}

		with (
			patch("desk_assistant.api.chat.resolve_llm_config", return_value=cfg),
			patch("desk_assistant.api.chat.iter_agent", side_effect=fake_regen),
		):
			resp = stream(message="edited second question", session=session, from_idx=idx2)
			body = b"".join(resp.iter_encoded()).decode()

		events = [json.loads(line) for line in body.strip().split("\n") if line.strip()]
		self.assertEqual(events[0]["type"], "session")
		self.assertGreater(events[0]["user_idx"], idx1)
		self.assertEqual(events[-1]["type"], "done")
		# Only turn 1 should remain in history before regenerating turn 2
		self.assertEqual(
			seen_history["history"],
			[
				{"role": "user", "content": "first question"},
				{"role": "assistant", "content": "first answer"},
			],
		)
		# Turn 3 must be completely gone, replaced by the edited turn 2 + new answer
		pub = public_session(session)
		self.assertEqual(
			[(m["role"], m["content"]) for m in pub["messages"]],
			[
				("user", "first question"),
				("assistant", "first answer"),
				("user", "edited second question"),
				("assistant", "updated second answer"),
			],
		)

	def test_large_tool_payload_saves_as_valid_json_and_preserves_citations(self):
		import json

		from desk_assistant.utils.sessions import append_turn, ensure_session, public_session

		session = ensure_session(None)
		huge_fields = [{"fieldname": f"field_{i}", "label": "X" * 120} for i in range(60)]
		big_meta_payload = json.dumps({"doctype": "Student Group", "fields": huge_fields})
		self.assertGreater(len(big_meta_payload), 4000)

		big_rows_payload = json.dumps(
			{
				"doctype": "Student Group",
				"rows": [
					{"name": f"SG-{i:03d}", "desk_path": f"/app/student-group/SG-{i:03d}", "note": "Y" * 200}
					for i in range(30)
				],
			}
		)
		self.assertGreater(len(big_rows_payload), 4000)

		append_turn(
			session,
			"how many classes in secondary",
			"There are 30 Form Class student groups.",
			provider="openrouter",
			model="nvidia/nemotron-3.5-lightning:free",
			tool_rows=[
				{"tool_name": "get_meta", "tool_payload": big_meta_payload},
				{"tool_name": "query", "tool_payload": big_rows_payload},
			],
		)
		doc = frappe.get_doc("AI Chat Session", session)
		tool_msgs = [r for r in doc.messages if r.role == "tool"]
		self.assertEqual(len(tool_msgs), 2)
		for row in tool_msgs:
			parsed = json.loads(row.tool_payload)
			self.assertTrue(parsed.get("_truncated"))
		pub = public_session(session)
		self.assertTrue(any(c.get("name") == "SG-000" for c in pub["citations"]))
