# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import frappe
from frappe.tests.utils import FrappeTestCase

from desk_assistant.providers.base import ProviderError
from desk_assistant.providers.openai import _iter_parsed_stream
from desk_assistant.tools import aggregate, discover, get_doc, get_meta, query, report, runner
from desk_assistant.utils.citations import from_tool_rows


class TestGenericTools(FrappeTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		if frappe.db.exists("DocType", "AI Assistant Settings"):
			self._prev_enabled = frappe.db.get_single_value("AI Assistant Settings", "enabled")
			frappe.db.set_single_value("AI Assistant Settings", "enabled", 1)

	def tearDown(self):
		frappe.set_user("Administrator")
		if frappe.db.exists("DocType", "AI Assistant Settings"):
			frappe.db.set_single_value("AI Assistant Settings", "enabled", self._prev_enabled)
		super().tearDown()

	def test_discover_finds_doctypes_and_hides_blocked(self):
		res = runner.run_tool("discover", {"query": "ToDo", "kind": "doctype"})
		self.assertNotIn("error", res)
		names = [d["name"] for d in res.get("doctypes") or []]
		self.assertIn("ToDo", names)

		secret_res = runner.run_tool("discover", {"query": "User AI Settings", "kind": "doctype"})
		secret_names = [d["name"] for d in secret_res.get("doctypes") or []]
		self.assertNotIn("User AI Settings", secret_names)
		self.assertNotIn("AI Assistant Settings", secret_names)

	def test_discover_reports_and_not_found_suggestions(self):
		res = runner.run_tool("discover", {"query": "Profit", "kind": "report"})
		self.assertNotIn("error", res)
		self.assertIsInstance(res.get("reports"), list)

		nf = query.run({"doctype": "ToDoNonExistentXYZ"})
		self.assertEqual(nf.get("error"), "not_found")

		nf_report = report.run({"report": "NonExistentReportXYZ123"})
		self.assertEqual(nf_report.get("error"), "not_found")

	def test_aggregate_counts_group_by_and_date_buckets(self):
		# Exact total count on ToDo
		total = aggregate.run({"doctype": "ToDo"})
		self.assertNotIn("error", total)
		self.assertEqual(len(total["rows"]), 1)
		self.assertIn("count", total["rows"][0])

		# Group by status with count + count_distinct
		grouped = aggregate.run(
			{
				"doctype": "ToDo",
				"group_by": "status",
				"metrics": [
					{"op": "count", "alias": "total_todos"},
					{"op": "count_distinct", "field": "owner", "alias": "owners"},
				],
				"order_by": "total_todos desc",
			}
		)
		self.assertNotIn("error", grouped)
		self.assertEqual(grouped["group_by"], ["status"])

		# Date-bucketed trend by month and quarter
		trend = aggregate.run(
			{
				"doctype": "ToDo",
				"date_field": "creation",
				"date_granularity": "month",
				"metrics": [{"op": "count", "alias": "created"}],
				"order_by": "month asc",
			}
		)
		self.assertNotIn("error", trend)
		self.assertEqual(trend["group_by"], ["month"])

		q_trend = aggregate.run(
			{
				"doctype": "ToDo",
				"date_field": "creation",
				"date_granularity": "quarter",
				"metrics": [{"op": "count", "alias": "created"}],
			}
		)
		self.assertNotIn("error", q_trend)
		self.assertEqual(q_trend["group_by"], ["quarter"])

	def test_aggregate_rejects_bad_fields_and_sql_injection(self):
		bad_alias = aggregate.run(
			{
				"doctype": "ToDo",
				"metrics": [{"op": "count", "alias": "x; DROP TABLE tabToDo"}],
			}
		)
		self.assertEqual(bad_alias.get("error"), "invalid")

		bad_date = aggregate.run(
			{
				"doctype": "ToDo",
				"date_field": "status",
				"date_granularity": "month",
			}
		)
		self.assertEqual(bad_date.get("error"), "invalid_field")

		secret = aggregate.run(
			{
				"doctype": "User",
				"group_by": "api_secret",
			}
		)
		self.assertEqual(secret.get("error"), "invalid_field")

	def test_query_supports_aggregate_aliases_distinct_and_pagination(self):
		res = query.run(
			{
				"doctype": "ToDo",
				"fields": ["status", "count(name) as todo_count", "count(distinct owner) as owner_count"],
				"group_by": "status",
				"order_by": "todo_count desc",
				"limit": 5,
			}
		)
		self.assertNotIn("error", res)
		self.assertIsInstance(res.get("rows"), list)

		page = query.run({"doctype": "ToDo", "fields": ["name"], "start": 0, "limit": 2})
		self.assertNotIn("error", page)

	def test_get_meta_includes_tables_and_search_filter(self):
		res = get_meta.run({"doctype": "User", "search": "role"})
		self.assertNotIn("error", res)
		self.assertIn("is_single", res)
		self.assertIn("is_child_table", res)
		roles_field = next((f for f in res["fields"] if f["fieldname"] == "roles"), None)
		self.assertIsNotNone(roles_field)
		self.assertEqual(roles_field.get("fieldtype"), "Table")
		self.assertEqual(roles_field.get("options"), "Has Role")

	def test_get_doc_supports_single_doctype_and_field_projection(self):
		single = get_doc.run({"doctype": "Global Defaults"})
		self.assertNotIn("error", single)
		self.assertEqual(single["name"], "Global Defaults")

		proj = get_doc.run({"doctype": "User", "name": "Administrator", "fields": ["email", "first_name"]})
		self.assertNotIn("error", proj)
		self.assertIn("first_name", proj["doc"])
		self.assertNotIn("roles", proj["doc"])

	def test_aggregate_link_citations_extracted(self):
		cites = from_tool_rows(
			[
				{
					"tool_name": "aggregate",
					"tool_payload": {
						"doctype": "ToDo",
						"group_by": ["allocated_to"],
						"rows": [{"allocated_to": "Administrator", "count": 5, "desk_path": "/app/user/Administrator"}],
					},
				}
			]
		)
		self.assertEqual(cites, [{"name": "Administrator", "desk_path": "/app/user/Administrator"}])

	def test_openai_stream_surfaces_midstream_error_and_token_limit(self):
		with self.assertRaises(ProviderError) as ctx:
			list(_iter_parsed_stream([{"error": {"message": "Upstream overloaded"}}]))
		self.assertIn("Upstream overloaded", str(ctx.exception))

		with self.assertRaises(ProviderError) as ctx2:
			list(
				_iter_parsed_stream(
					[{"choices": [{"delta": {"reasoning_content": "thinking..."}, "finish_reason": "length"}]}]
				)
			)
		self.assertIn("ran out of tokens", str(ctx2.exception))

	def test_images_validation_and_provider_payloads(self):
		import base64

		from desk_assistant.providers.anthropic import _anthropic_messages
		from desk_assistant.providers.google import _contents as google_contents
		from desk_assistant.providers.openai import _openai_messages
		from desk_assistant.utils.images import image_note, parse_images

		tiny_png = base64.b64encode(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR").decode("ascii")
		parsed = parse_images([{"name": "shot.png", "data_url": f"data:image/png;base64,{tiny_png}"}])
		self.assertEqual(len(parsed), 1)
		self.assertEqual(parsed[0]["mime_type"], "image/png")
		self.assertEqual(image_note(parsed), "[Image: shot.png]")

		with self.assertRaises(frappe.ValidationError):
			parse_images([{"mime_type": "image/svg+xml", "data": tiny_png}])
		with self.assertRaises(frappe.ValidationError):
			parse_images([{"mime_type": "image/png", "data": tiny_png}] * 5)

		msg = [{"role": "user", "content": "What is in this screenshot?", "images": parsed}]
		oa = _openai_messages(msg)
		self.assertIsInstance(oa[0]["content"], list)
		self.assertEqual(oa[0]["content"][1]["type"], "image_url")
		self.assertTrue(oa[0]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,"))

		an = _anthropic_messages(msg)
		self.assertEqual(an[0]["content"][0]["type"], "image")
		self.assertEqual(an[0]["content"][0]["source"]["media_type"], "image/png")

		gg = google_contents(msg)
		self.assertIn("inlineData", gg[0]["parts"][0])
		self.assertEqual(gg[0]["parts"][0]["inlineData"]["mimeType"], "image/png")

	def test_tool_trace_streaming_and_session_persistence(self):
		import json
		from unittest.mock import patch

		from desk_assistant.api.chat import stream
		from desk_assistant.providers.base import Completion, LLMConfig
		from desk_assistant.utils.sessions import public_session

		cfg = LLMConfig(
			provider="openai",
			model="gpt-4o",
			api_key="sk-test",
			base_url="https://api.openai.com/v1",
			max_tokens=256,
			source="user",
		)
		round_num = {"n": 0}

		def fake_iter_complete(*args, **kwargs):
			round_num["n"] += 1
			if round_num["n"] == 1:
				yield Completion(
					text="",
					tool_calls=[{"id": "call_1", "name": "aggregate", "arguments": {"doctype": "ToDo"}}],
				)
			else:
				yield "There are todos."
				yield Completion(text="There are todos.")

		with (
			patch("desk_assistant.api.chat.resolve_llm_config", return_value=cfg),
			patch("desk_assistant.utils.agent.complete_chat_iter", side_effect=fake_iter_complete),
		):
			resp = stream(message="how many todos?")
			body = b"".join(resp.iter_encoded()).decode()

		events = [json.loads(line) for line in body.strip().split("\n") if line.strip()]
		types = [e["type"] for e in events]
		self.assertIn("tool_start", types)
		self.assertIn("tool_end", types)
		done_ev = next(e for e in events if e["type"] == "done")
		self.assertEqual(len(done_ev["tools"]), 1)
		self.assertEqual(done_ev["tools"][0]["tool"], "aggregate")

		pub = public_session(done_ev["session"])
		assistant_msg = next(m for m in pub["messages"] if m["role"] == "assistant")
		self.assertIn("tools", assistant_msg)
		self.assertEqual(assistant_msg["tools"][0]["tool"], "aggregate")
		self.assertEqual(assistant_msg["tools"][0]["args"].get("doctype"), "ToDo")

	def test_images_persist_across_reload_followup_and_retry(self):
		import base64
		import json
		from unittest.mock import patch

		from desk_assistant.api.chat import stream
		from desk_assistant.providers.base import Completion, LLMConfig
		from desk_assistant.utils.sessions import history_for_model, public_session

		cfg = LLMConfig(
			provider="openai",
			model="gpt-4o",
			api_key="sk-test",
			base_url="https://api.openai.com/v1",
			max_tokens=256,
			source="user",
		)
		tiny_png = base64.b64encode(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR").decode("ascii")
		seen_calls = []

		def fake_iter_complete(config, messages, **kwargs):
			seen_calls.append(messages)
			yield "Looks like a chart."
			yield Completion(text="Looks like a chart.")

		with (
			patch("desk_assistant.api.chat.resolve_llm_config", return_value=cfg),
			patch("desk_assistant.utils.agent.complete_chat_iter", side_effect=fake_iter_complete),
		):
			# 1. Initial turn with uploaded base64 image
			resp1 = stream(
				message="describe this",
				images=json.dumps([{"name": "shot.png", "mime_type": "image/png", "data": tiny_png}]),
			)
			events1 = [json.loads(line) for line in b"".join(resp1.iter_encoded()).decode().splitlines() if line.strip()]
			session = events1[0]["session"]
			user_idx = events1[0]["user_idx"]
			refs = events1[0]["user_images"]
			self.assertEqual(len(refs), 1)
			file_url = refs[0]["file_url"]
			self.assertTrue(file_url.startswith("/private/files/"))

			# 2. Reload via public_session returns the persisted image ref
			pub = public_session(session)
			user_msg = next(m for m in pub["messages"] if m["role"] == "user")
			self.assertEqual(user_msg["images"][0]["file_url"], file_url)

			# 3. Follow-up turn ("next run") receives the previous image in history
			hist = history_for_model(session)
			self.assertEqual(len(hist[0].get("images") or []), 1)
			self.assertEqual(hist[0]["images"][0]["data"], tiny_png)

			# 4. Retry using saved file_url ref reloads bytes and keeps image attached
			resp2 = stream(
				message="describe this in detail",
				session=session,
				from_idx=user_idx,
				images=json.dumps([{"name": "shot.png", "mime_type": "image/png", "file_url": file_url}]),
			)
			events2 = [json.loads(line) for line in b"".join(resp2.iter_encoded()).decode().splitlines() if line.strip()]
			self.assertEqual(events2[0]["user_images"][0]["file_url"], file_url)
			self.assertEqual(len(seen_calls[-1][-1].get("images") or []), 1)
			self.assertEqual(seen_calls[-1][-1]["images"][0]["data"], tiny_png)

	def test_erp_only_scope_guardrail_and_repetition_breaker(self):
		from unittest.mock import patch

		from desk_assistant.api.chat import ERP_ONLY_GUARDRAIL, _system_prompt
		from desk_assistant.providers.base import Completion, LLMConfig
		from desk_assistant.utils.agent import REPETITION_NOTE, iter_agent

		prev = frappe.db.get_single_value("AI Assistant Settings", "erp_only")
		try:
			frappe.db.set_single_value("AI Assistant Settings", "erp_only", 1)
			self.assertIn(ERP_ONLY_GUARDRAIL.strip(), _system_prompt(None))

			frappe.db.set_single_value("AI Assistant Settings", "erp_only", 0)
			self.assertNotIn(ERP_ONLY_GUARDRAIL.strip(), _system_prompt(None))
		finally:
			frappe.db.set_single_value("AI Assistant Settings", "erp_only", prev if prev is not None else 1)

		# Missing metric field returns explicit schema hint
		bad_metric = aggregate.run(
			{"doctype": "ToDo", "metrics": [{"op": "count_distinct", "field_alt": "owner"}]}
		)
		self.assertEqual(bad_metric.get("error"), "invalid_field")
		self.assertIn("exact keys 'op', 'field', and 'alias'", bad_metric.get("message", ""))

		# Streaming repetition-loop breaker stops runaway model output early
		cfg = LLMConfig(
			provider="openrouter",
			model="test:free",
			api_key="sk-test",
			base_url="https://openrouter.ai/api/v1",
			max_tokens=256,
			source="user",
		)
		sentence = "I will aggregate Student Guardian by guardian counting distinct parent students."

		def runaway_gen(*args, **kwargs):
			for _ in range(25):
				yield sentence + "\n\n"
			yield Completion(text=(sentence + "\n\n") * 25)

		with patch("desk_assistant.utils.agent.complete_chat_iter", side_effect=runaway_gen):
			events = list(iter_agent(cfg, "count", "sys", use_tools=False, stream=True))

		done = next(e for e in events if e["type"] == "done")
		final_text = done["result"]["text"]
		self.assertIn(REPETITION_NOTE.strip(), final_text)
		self.assertLessEqual(final_text.count(sentence), 2)

	def test_session_history_list_rename_delete_and_file_cleanup(self):
		from desk_assistant.api.chat import delete_session, list_sessions, rename_session
		from desk_assistant.utils.images import parse_images, save_session_images
		from desk_assistant.utils.sessions import append_turn, ensure_session

		tiny_png = (
			"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII="
		)
		session = ensure_session(None)
		imgs = parse_images([{"name": "hist.png", "mime_type": "image/png", "data": tiny_png}])
		refs = save_session_images(session, imgs)
		append_turn(session, "Initial question", "Initial answer", image_refs=refs)

		sessions = list_sessions(limit=25)
		match = next((row for row in sessions if row["name"] == session), None)
		self.assertIsNotNone(match)
		self.assertEqual(match["message_count"], 2)

		renamed = rename_session(session=session, title="Quarterly Review")
		self.assertEqual(renamed["title"], "Quarterly Review")
		self.assertEqual(frappe.db.get_value("AI Chat Session", session, "title"), "Quarterly Review")

		# Another non-manager user cannot rename or delete this session
		other_user = "da_hist_other@example.com"
		if not frappe.db.exists("User", other_user):
			u = frappe.get_doc(
				{
					"doctype": "User",
					"email": other_user,
					"first_name": "History",
					"enabled": 1,
					"send_welcome_email": 0,
					"roles": [{"role": "AI Assistant User"}],
				}
			)
			u.insert(ignore_permissions=True)
		prev_user = frappe.session.user
		try:
			frappe.set_user(other_user)
			with self.assertRaises(frappe.PermissionError):
				rename_session(session=session, title="Hijacked")
			with self.assertRaises(frappe.PermissionError):
				delete_session(session=session)
		finally:
			frappe.set_user(prev_user)

		file_url = refs[0]["file_url"]
		self.assertTrue(
			frappe.db.exists(
				"File",
				{"file_url": file_url, "attached_to_doctype": "AI Chat Session", "attached_to_name": session},
			)
		)
		deleted = delete_session(session=session)
		self.assertTrue(deleted["ok"])
		self.assertFalse(frappe.db.exists("AI Chat Session", session))
		self.assertEqual(
			frappe.db.count("AI Chat Message", {"parent": session, "parenttype": "AI Chat Session"}),
			0,
		)
		self.assertFalse(
			frappe.db.exists(
				"File",
				{"file_url": file_url, "attached_to_doctype": "AI Chat Session", "attached_to_name": session},
			)
		)

	def test_connection_site_default_mode(self):
		from unittest.mock import patch

		from desk_assistant.api.chat import test_connection
		from desk_assistant.providers.base import Completion

		settings = frappe.get_single("AI Assistant Settings")
		prev_vals = {
			"enabled": settings.enabled,
			"default_provider": settings.default_provider,
			"default_model": settings.default_model,
			"default_base_url": settings.default_base_url,
		}
		seen_cfgs = []

		def fake_complete(cfg, messages, system=None, **kwargs):
			seen_cfgs.append(cfg)
			return Completion(text="pong")

		other_user = "da_site_test_user@example.com"
		if not frappe.db.exists("User", other_user):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": other_user,
					"first_name": "SiteTest",
					"enabled": 1,
					"send_welcome_email": 0,
					"roles": [{"role": "AI Assistant User"}],
				}
			).insert(ignore_permissions=True)

		prev_user = frappe.session.user
		try:
			frappe.db.set_single_value("AI Assistant Settings", "enabled", 1)
			frappe.db.set_single_value("AI Assistant Settings", "default_provider", "openai")
			frappe.db.set_single_value("AI Assistant Settings", "default_model", "gpt-4o-mini")
			frappe.db.set_single_value("AI Assistant Settings", "default_base_url", "https://api.openai.com/v1")

			with (
				patch("desk_assistant.providers.resolve._password", return_value="sk-site-secret"),
				patch("desk_assistant.api.chat.complete_chat", side_effect=fake_complete),
			):
				res = test_connection(use_site_default=1)
			self.assertTrue(res["ok"])
			self.assertEqual(res["provider"], "openai")
			self.assertEqual(res["model"], "gpt-4o-mini")
			self.assertEqual(res["source"], "site")
			self.assertEqual(seen_cfgs[-1].source, "site")

			frappe.set_user(other_user)
			with self.assertRaises(frappe.PermissionError):
				test_connection(use_site_default=1)
		finally:
			frappe.set_user(prev_user)
			for key, val in prev_vals.items():
				frappe.db.set_single_value("AI Assistant Settings", key, val)
