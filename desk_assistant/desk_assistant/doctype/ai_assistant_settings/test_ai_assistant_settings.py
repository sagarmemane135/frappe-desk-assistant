# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import frappe
from frappe.tests.utils import FrappeTestCase


class TestAIAssistantSettings(FrappeTestCase):
	def test_limits_validation(self):
		doc = frappe.get_single("AI Assistant Settings")
		prev = doc.max_tool_rounds
		try:
			doc.max_tool_rounds = 99
			with self.assertRaises(frappe.ValidationError):
				doc.validate()
		finally:
			doc.max_tool_rounds = prev

