# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import now_datetime


class TestPhase3BI(FrappeTestCase):
	def setUp(self):
		frappe.db.set_single_value("AI Assistant Settings", "enabled", 1)

	def test_saved_widget_pin_live_refresh_and_delete(self):
		from desk_assistant.api.widgets import (
			delete_widget,
			list_widgets,
			refresh_widget,
			save_widget,
		)

		saved = save_widget(
			title="ToDo Status Breakdown",
			widget_type="Chart",
			visual_spec={"type": "bar", "title": "ToDo Status", "labels": ["Open"], "values": [1]},
			tool_name="aggregate",
			tool_args={
				"doctype": "ToDo",
				"group_by": "status",
				"metrics": [{"op": "count", "alias": "total"}],
			},
		)
		self.assertTrue(saved["name"])
		self.assertTrue(saved["has_live_query"])

		widgets = list_widgets()
		self.assertIn(saved["name"], {w["name"] for w in widgets})

		# Live zero-token refresh runs aggregate directly without any LLM call
		refreshed = refresh_widget(saved["name"])
		self.assertTrue(refreshed["ok"])
		self.assertEqual(refreshed["widget_type"], "Chart")
		self.assertIn("datasets", refreshed["visual_spec"])

		deleted = delete_widget(saved["name"])
		self.assertTrue(deleted["ok"])
		self.assertFalse(frappe.db.exists("AI Saved Widget", saved["name"]))

		# Static widget (empty tool_name / tool_args) must store NULL for JSON column, not ""
		static = save_widget(
			title="Static Chart",
			widget_type="Chart",
			visual_spec={"type": "bar", "title": "Static", "labels": ["A", "B"], "values": [1, 2]},
			tool_name="",
			tool_args="",
		)
		self.assertTrue(static["name"])
		self.assertFalse(static["has_live_query"])
		delete_widget(static["name"])

	def test_create_read_only_snapshot(self):
		from desk_assistant.api.widgets import create_snapshot

		res = create_snapshot(
			title="Q1 Snapshot",
			content='```kpi\n{"title":"Q1","cards":[{"label":"Items","value":"42"}]}\n```',
		)
		self.assertTrue(res["ok"])
		self.assertTrue(res["desk_path"].startswith("/app/ai-analytics-snapshot/"))
		doc = frappe.get_doc("AI Analytics Snapshot", res["name"])
		self.assertEqual(doc.title, "Q1 Snapshot")
		self.assertIn("```kpi", doc.summary_markdown)

	def test_scheduled_digest_due_logic_and_execution(self):
		from desk_assistant.utils.digests import is_digest_due, run_digest

		skill = frappe.get_doc(
			{
				"doctype": "AI Analytics Skill",
				"title": "Digest Unit Test Skill",
				"slug": "digest-unit-test-skill",
				"description": "Test skill",
				"prompt_template": "Summarize ToDos.",
				"enabled": 1,
			}
		).insert(ignore_permissions=True)

		digest = frappe.get_doc(
			{
				"doctype": "AI Scheduled Digest",
				"title": "Weekly Digest Test",
				"skill": skill.name,
				"frequency": "Weekly",
				"enabled": 1,
				"run_as_user": "Administrator",
				"recipients": "admin@example.com",
			}
		).insert(ignore_permissions=True)

		# Never run -> due immediately
		self.assertTrue(is_digest_due(digest))

		# Ran 2 days ago on Weekly -> not due
		digest.last_run_on = now_datetime() - timedelta(days=2)
		self.assertFalse(is_digest_due(digest))

		# Ran 8 days ago on Weekly -> due
		digest.last_run_on = now_datetime() - timedelta(days=8)
		self.assertTrue(is_digest_due(digest))

		with (
			patch(
				"desk_assistant.api.chat._complete",
				return_value={"text": "### Summary\nAll good.", "provider": "mock", "model": "mock"},
			),
			patch("frappe.sendmail") as mock_mail,
		):
			out = run_digest(digest.name)
			self.assertTrue(out["ok"])
			self.assertTrue(frappe.db.exists("AI Analytics Snapshot", out["snapshot"]))
			mock_mail.assert_called_once()

		digest.reload()
		self.assertEqual(digest.last_snapshot, out["snapshot"])
		self.assertEqual(digest.last_status, "Sent")
