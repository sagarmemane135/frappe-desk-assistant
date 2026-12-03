# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import frappe
from frappe.tests.utils import FrappeTestCase


class TestAIChatSession(FrappeTestCase):
	def test_track_changes_disabled(self):
		self.assertEqual(frappe.get_meta("AI Chat Session").track_changes, 0)

