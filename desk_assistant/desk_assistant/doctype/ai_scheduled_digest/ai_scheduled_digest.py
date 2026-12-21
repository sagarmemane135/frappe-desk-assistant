# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import validate_email_address


class AIScheduledDigest(Document):
	def validate(self):
		emails = self.get_recipient_list()
		if not emails:
			frappe.throw(_("Add at least one valid recipient email address."))
		for email in emails:
			validate_email_address(email, throw=True)

	def get_recipient_list(self) -> list[str]:
		raw = str(self.recipients or "").replace("\n", ",")
		return [part.strip() for part in raw.split(",") if part.strip()]
