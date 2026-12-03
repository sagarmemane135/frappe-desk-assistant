# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import frappe
from frappe.tests.utils import FrappeTestCase


class TestUserAISettings(FrappeTestCase):
	def test_validates_base_url_scheme(self):
		doc = frappe.get_doc(
			{
				"doctype": "User AI Settings",
				"user": "Administrator",
				"provider": "openai",
				"base_url": "file:///etc/passwd",
			}
		)
		with self.assertRaises(frappe.ValidationError):
			doc.validate()

