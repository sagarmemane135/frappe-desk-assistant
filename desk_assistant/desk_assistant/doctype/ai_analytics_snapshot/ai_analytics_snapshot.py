# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe.utils import now_datetime


class AIAnalyticsSnapshot(Document):
	def before_insert(self):
		if not self.created_by_user:
			self.created_by_user = frappe.session.user
		if not self.created_on:
			self.created_on = now_datetime()
