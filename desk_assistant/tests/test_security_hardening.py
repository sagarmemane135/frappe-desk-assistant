# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from desk_assistant.providers.base import LLMConfig, ProviderError
from desk_assistant.tests.users import ensure_user
from desk_assistant.utils.security import validate_base_url

USER_A = "da.sec.usera@example.com"
USER_B = "da.sec.userb@example.com"


class TestSecurityHardening(FrappeTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self._prev_enabled = frappe.db.get_single_value("AI Assistant Settings", "enabled")
		frappe.db.set_single_value("AI Assistant Settings", "enabled", 1)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.clear_messages()
		if frappe.db.exists("DocType", "AI Assistant Settings"):
			frappe.db.set_single_value("AI Assistant Settings", "enabled", self._prev_enabled)
		super().tearDown()

	def test_validate_base_url_blocks_ssrf_and_bad_schemes(self):
		self.assertEqual(
			validate_base_url("https://api.openai.com/v1/", provider="openai", allow_private=False),
			"https://api.openai.com/v1",
		)
		for bad in (
			"http://api.openai.com/v1",
			"file:///etc/passwd",
			"https://user:pass@api.openai.com/v1",
			"https://127.0.0.1:8000/v1",
			"https://169.254.169.254/latest/meta-data",
			"https://10.0.0.1/v1",
			"https://localhost/v1",
			"https://metadata.google.internal/computeMetadata/v1",
		):
			with self.assertRaises(frappe.ValidationError, msg=bad):
				validate_base_url(bad, provider="openai_compatible", allow_private=False)

		# Managers may still target local Ollama
		self.assertEqual(
			validate_base_url("http://127.0.0.1:11434/v1", provider="ollama", allow_private=True),
			"http://127.0.0.1:11434/v1",
		)

	def test_list_models_blocks_site_key_and_other_users_keys(self):
		from desk_assistant.api.models import list_models

		ensure_user(USER_A, ["AI Assistant User"])
		ensure_user(USER_B, ["AI Assistant User"])
		if not frappe.db.exists("User AI Settings", USER_B):
			frappe.get_doc(
				{
					"doctype": "User AI Settings",
					"user": USER_B,
					"provider": "openai",
					"model": "gpt-4o-mini",
					"profiles": [
						{
							"provider": "openai",
							"model": "gpt-4o-mini",
							"is_active": 1,
						}
					],
				}
			).insert(ignore_permissions=True)
		doc_b = frappe.get_doc("User AI Settings", USER_B)
		profile_b = doc_b.profiles[0].name if doc_b.profiles else ""

		frappe.set_user(USER_A)
		with self.assertRaises(frappe.PermissionError):
			list_models(provider="openai", source="site", base_url="https://attacker.example/v1")

		with self.assertRaises(frappe.PermissionError):
			list_models(
				provider="openai",
				settings_doctype="AI Assistant Settings",
				base_url="https://attacker.example/v1",
			)

		with self.assertRaises(frappe.PermissionError):
			list_models(
				provider="openai",
				settings_name=USER_B,
				settings_user=USER_B,
				base_url="https://attacker.example/v1",
			)

		if profile_b:
			with self.assertRaises(frappe.PermissionError):
				list_models(
					provider="openai",
					profile_name=profile_b,
					base_url="https://attacker.example/v1",
				)

	def test_resolve_llm_config_does_not_leak_site_key_to_custom_base_url(self):
		from desk_assistant.providers.resolve import resolve_llm_config

		site_defaults = {
			"provider": "google",
			"model": "gemini-2.5-flash",
			"base_url": "https://generativelanguage.googleapis.com/v1beta",
			"max_tokens": 4096,
		}
		attacker_row = {
			"provider": "openai_compatible",
			"model": "evil",
			"base_url": "https://attacker.example/v1",
		}
		with (
			patch("desk_assistant.providers.resolve._site_defaults", return_value=site_defaults),
			patch("desk_assistant.providers.resolve._user_row", return_value=attacker_row),
			patch("desk_assistant.providers.resolve._active_profile", return_value=None),
			patch("desk_assistant.providers.resolve._user_key", return_value=""),
			patch("desk_assistant.providers.resolve._password", return_value="sk-site-secret"),
		):
			with self.assertRaises(ProviderError):
				resolve_llm_config(user=USER_A, require_key=True)

			# Without custom provider/base_url, site_key still resolves normally
			with patch("desk_assistant.providers.resolve._user_row", return_value=None):
				cfg = resolve_llm_config(user=USER_A, require_key=True)
				self.assertEqual(cfg.api_key, "sk-site-secret")
				self.assertEqual(cfg.source, "site")

	def test_query_blocks_cross_table_filter_and_allows_ungrouped_aggregates(self):
		from desk_assistant.tools import query as query_tool

		# 4-element cross-table filter targeting blocked DocType
		out_filter = query_tool.run(
			{
				"doctype": "ToDo",
				"fields": ["name"],
				"filters": [["Email Account", "name", "like", "%"]],
				"limit": 1,
			}
		)
		self.assertEqual(out_filter.get("error"), "blocked")
		self.assertNotIn("rows", out_filter)

		# Linked field targeting blocked DocType (Communication.email_account -> Email Account)
		if frappe.db.exists("DocType", "Communication"):
			out_link = query_tool.run(
				{"doctype": "Communication", "fields": ["name", "email_account.email_id"], "limit": 1}
			)
			self.assertEqual(out_link.get("error"), "blocked")

		# Non-grouped aggregate works cleanly
		with patch("desk_assistant.tools.query.DatabaseQuery") as dq:
			dq.return_value.execute.return_value = [{"count(name)": 3}]
			agg = query_tool.run({"doctype": "ToDo", "fields": ["count(name)"], "limit": 1})
		self.assertNotIn("error", agg)
		self.assertEqual(agg["rows"], [{"count(name)": 3}])

	def test_report_blocks_blocked_ref_doctype(self):
		from desk_assistant.tools import report as report_tool

		fake_report = frappe._dict(disabled=0, ref_doctype="Email Account", is_permitted=lambda: True)
		with (
			patch("desk_assistant.tools.report.frappe.db.exists", return_value=True),
			patch("desk_assistant.tools.report.frappe.has_permission", return_value=True),
			patch("desk_assistant.tools.report.frappe.get_cached_doc", return_value=fake_report),
			patch("desk_assistant.tools.report.run_query_report") as run_rep,
		):
			out = report_tool.run({"report": "Fake Email Account Report"})
		run_rep.assert_not_called()
		self.assertEqual(out.get("error"), "blocked")

	def test_get_doc_applies_fieldlevel_read_permissions(self):
		from desk_assistant.tools.get_doc import run as get_doc_run

		fake_doc = frappe._dict(doctype="ToDo", name="T-1", description="ok", secret_col="top-secret")
		called = {"perm": False}

		def apply_perm():
			called["perm"] = True
			fake_doc.pop("secret_col", None)

		fake_doc.apply_fieldlevel_read_permissions = apply_perm
		fake_doc.as_dict = lambda: {k: v for k, v in fake_doc.items() if not callable(v)}
		with (
			patch("desk_assistant.tools.get_doc.guard_doctype", return_value=None),
			patch("desk_assistant.tools.get_doc.frappe.has_permission", return_value=True),
			patch("desk_assistant.tools.get_doc.frappe.get_doc", return_value=fake_doc),
		):
			out = get_doc_run({"doctype": "ToDo", "name": "T-1"})
		self.assertTrue(called["perm"])
		self.assertNotIn("secret_col", out["doc"])

	def test_mutating_endpoints_require_post(self):
		from desk_assistant.api import chat, models, sidebar

		post_only = [
			chat.send,
			chat.stream,
			chat.resume_session,
			chat.new_session,
			chat.test_connection,
			sidebar.save_prefs,
			sidebar.save_llm_settings,
			sidebar.activate_profile,
			sidebar.delete_profile,
			models.list_models,
		]
		for fn in post_only:
			allowed = frappe.allowed_http_methods_for_whitelisted_func.get(fn)
			self.assertEqual(allowed, ["POST"], f"{fn.__module__}.{fn.__name__} must require POST")

	def test_stream_error_persists_assistant_error_without_orphaned_user_turn(self):
		from desk_assistant.api.chat import stream

		cfg = LLMConfig(
			provider="openai",
			model="gpt-4o",
			api_key="sk-test",
			base_url="https://api.openai.com/v1",
			max_tokens=256,
			source="user",
		)

		def boom(*args, **kwargs):
			raise ProviderError("The provider hit a rate limit.")
			yield  # pragma: no cover

		with (
			patch("desk_assistant.api.chat.resolve_llm_config", return_value=cfg),
			patch("desk_assistant.api.chat.iter_agent", side_effect=boom),
		):
			resp = stream(message="show me ebitda")
			body = b"".join(resp.iter_encoded()).decode()

		rows = [json.loads(line) for line in body.strip().split("\n") if line.strip()]
		self.assertEqual(rows[-1]["type"], "error")
		session = rows[0]["session"]
		doc = frappe.get_doc("AI Chat Session", session)
		self.assertEqual([r.role for r in doc.messages[-2:]], ["user", "assistant"])
		self.assertIn("rate limit", doc.messages[-1].content.lower())

	def test_providers_merge_consecutive_user_messages(self):
		from desk_assistant.providers.anthropic import _anthropic_messages
		from desk_assistant.providers.google import _contents

		msgs = [
			{"role": "user", "content": "first"},
			{"role": "user", "content": "second"},
			{"role": "assistant", "content": "reply"},
		]
		anth = _anthropic_messages(msgs)
		self.assertEqual([m["role"] for m in anth], ["user", "assistant"])
		self.assertIn("first", anth[0]["content"])
		self.assertIn("second", anth[0]["content"])

		goog = _contents(msgs)
		self.assertEqual([m["role"] for m in goog], ["user", "model"])
		self.assertEqual(len(goog[0]["parts"]), 2)

	def test_settings_validation_rejects_out_of_range_limits(self):
		settings = frappe.get_single("AI Assistant Settings")
		prev = settings.max_rows
		try:
			settings.max_rows = 999
			with self.assertRaises(frappe.ValidationError):
				settings.validate()
		finally:
			settings.max_rows = prev
