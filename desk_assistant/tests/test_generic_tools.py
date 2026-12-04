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
