# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import frappe
from frappe.tests.utils import FrappeTestCase


class TestWorkflowTool(FrappeTestCase):
	def _ensure_state(self, name: str):
		if not frappe.db.exists("Workflow State", name):
			frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": name}).insert(
				ignore_permissions=True
			)

	def _ensure_action(self, name: str):
		if not frappe.db.exists("Workflow Action Master", name):
			frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": name}).insert(
				ignore_permissions=True
			)

	def test_workflow_overview_schema_document_and_pending_approvals(self):
		from desk_assistant.tools import get_meta, workflow

		self._ensure_state("Open")
		self._ensure_state("Closed")
		self._ensure_action("Close")

		# Create a temporary active workflow on ToDo using existing `status` field
		wf_name = "Test DA ToDo Workflow"
		if frappe.db.exists("Workflow", wf_name):
			frappe.delete_doc("Workflow", wf_name, force=True, ignore_permissions=True)

		wf = frappe.get_doc(
			{
				"doctype": "Workflow",
				"workflow_name": wf_name,
				"document_type": "ToDo",
				"is_active": 1,
				"workflow_state_field": "status",
				"states": [
					{"state": "Open", "doc_status": "0", "allow_edit": "System Manager"},
					{"state": "Closed", "doc_status": "0", "allow_edit": "System Manager"},
				],
				"transitions": [
					{
						"state": "Open",
						"action": "Close",
						"next_state": "Closed",
						"allowed": "System Manager",
					}
				],
			}
		).insert(ignore_permissions=True)

		todo = frappe.get_doc(
			{"doctype": "ToDo", "description": "DA Workflow Test Item", "status": "Open"}
		).insert(ignore_permissions=True)

		try:
			# 1. get_meta includes workflow summary
			meta_res = get_meta.run({"doctype": "ToDo"})
			self.assertEqual((meta_res.get("workflow") or {}).get("name"), wf.name)
			self.assertEqual((meta_res.get("workflow") or {}).get("state_field"), "status")

			# 2. overview lists the active workflow
			ov = workflow.run({"mode": "overview"})
			self.assertEqual(ov["mode"], "overview")
			self.assertIn("ToDo", {w["doctype"] for w in ov["workflows"]})

			# 3. schema returns states & transitions
			sc = workflow.run({"mode": "schema", "doctype": "ToDo"})
			self.assertTrue(sc["has_workflow"])
			self.assertEqual(sc["workflow_name"], wf.name)
			self.assertTrue(any(t["action"] == "Close" and t["can_current_user_act"] for t in sc["transitions"]))

			# 4. document mode returns current state & available actions
			doc_wf = workflow.run({"mode": "document", "doctype": "ToDo", "name": todo.name})
			self.assertEqual(doc_wf["current_state"], "Open")
			self.assertTrue(doc_wf["desk_path"].startswith("/app/todo/"))
			self.assertIn("Close", {a["action"] for a in doc_wf["my_available_actions"]})

			# 5. pending_approvals finds the Open ToDo with counts
			pend = workflow.run({"mode": "pending_approvals", "doctype": "ToDo", "limit": 20})
			self.assertGreaterEqual(pend["total_pending"], 1)
			self.assertTrue(any(s["doctype"] == "ToDo" and s["state"] == "Open" for s in pend["summary"]))
			self.assertTrue(any(r["name"] == todo.name for r in pend["rows"]))
		finally:
			frappe.delete_doc("ToDo", todo.name, force=True, ignore_permissions=True)
			frappe.delete_doc("Workflow", wf.name, force=True, ignore_permissions=True)
