# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import frappe
from frappe.tests.utils import FrappeTestCase


class TestAIAssistantAuditLog(FrappeTestCase):
	def test_audit_log_indexes_defined(self):
		meta = frappe.get_meta("AI Assistant Audit Log")
		for fieldname in ("user", "session", "tool_name"):
			self.assertEqual(meta.get_field(fieldname).search_index, 1, fieldname)

