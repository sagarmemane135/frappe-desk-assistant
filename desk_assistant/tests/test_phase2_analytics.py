# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import json

import frappe
from frappe.tests.utils import FrappeTestCase


class TestPhase2Analytics(FrappeTestCase):
	def test_slash_resolution_uses_site_defined_skills_only(self):
		from desk_assistant.api.skills import get_visible_skills, resolve_skill_from_message

		# Nothing is hardcoded in code: a skill exists only if a site admin created it.
		self.assertFalse(frappe.db.exists("AI Analytics Skill", "unit-test-skill"))
		raw, none = resolve_skill_from_message("/unit-test-skill hello")
		self.assertIsNone(none)
		self.assertEqual(raw, "/unit-test-skill hello")

		frappe.get_doc(
			{
				"doctype": "AI Analytics Skill",
				"title": "Unit Test Skill",
				"slug": "unit-test-skill",
				"description": "test",
				"prompt_template": "Count ToDos.",
				"enabled": 1,
			}
		).insert(ignore_permissions=True)
		self.assertIn("unit-test-skill", {s["slug"] for s in get_visible_skills()})
		cleaned, skill = resolve_skill_from_message("/unit-test-skill for 2026")
		self.assertEqual(skill["slug"], "unit-test-skill")
		self.assertEqual(cleaned, "for 2026")

		frappe.db.set_value("AI Analytics Skill", "unit-test-skill", "enabled", 0)
		self.assertIsNone(resolve_skill_from_message("/unit-test-skill x")[1])

	def test_child_table_aggregation_and_validation(self):
		from desk_assistant.tools import aggregate

		# Valid child table of User: Has Role
		res = aggregate.run(
			{
				"doctype": "Has Role",
				"parent_doctype": "User",
				"parent_filters": [["enabled", "=", 1]],
				"group_by": "role",
				"metrics": [{"op": "count", "alias": "users"}],
				"limit": 5,
			}
		)
		self.assertNotIn("error", res)
		self.assertEqual(res.get("parent_doctype"), "User")
		self.assertTrue(isinstance(res.get("rows"), list))

		# Reject non-child DocType when parent_doctype is given
		bad = aggregate.run(
			{
				"doctype": "ToDo",
				"parent_doctype": "User",
				"metrics": [{"op": "count", "alias": "total"}],
			}
		)
		self.assertEqual(bad.get("error"), "invalid")

	def test_period_over_period_comparison(self):
		from desk_assistant.tools import aggregate

		res = aggregate.run(
			{
				"doctype": "ToDo",
				"filters": [["creation", "between", ["2026-01-01", "2026-12-31"]]],
				"metrics": [{"op": "count", "alias": "total"}],
				"compare_period": "previous_year",
			}
		)
		self.assertNotIn("error", res)
		comp = res.get("comparison")
		self.assertIsNotNone(comp)
		self.assertEqual(comp["mode"], "previous_year")
		self.assertEqual(comp["current_range"], ["2026-01-01", "2026-12-31"])
		self.assertEqual(comp["previous_range"], ["2025-01-01", "2025-12-31"])
		self.assertIn("total", comp.get("deltas") or {})

	def test_screen_context_list_and_report(self):
		from desk_assistant.api.chat import _parse_context, _system_prompt

		list_ctx = json.dumps(
			{
				"view": "list",
				"doctype": "Sales Invoice",
				"filters": [["Sales Invoice", "status", "=", "Overdue"]],
			}
		)
		parsed = _parse_context(list_ctx)
		self.assertEqual(parsed["view"], "list")
		self.assertEqual(parsed["doctype"], "Sales Invoice")
		self.assertEqual(len(parsed["filters"]), 1)

		prompt = _system_prompt(list_ctx)
		self.assertIn("Sales Invoice List View", prompt)
		self.assertIn("Overdue", prompt)

		rep_ctx = json.dumps(
			{
				"view": "report",
				"report": "Profit and Loss Statement",
				"filters": {"company": "Demo Co", "periodicity": "Monthly"},
			}
		)
		rep_prompt = _system_prompt(rep_ctx)
		self.assertIn("Profit and Loss Statement", rep_prompt)
		self.assertIn("Demo Co", rep_prompt)
