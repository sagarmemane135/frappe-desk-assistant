# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from desk_assistant.utils.passwords import ignore_blank_or_dummy_password
from desk_assistant.utils.security import clear_allowlist_cache, validate_base_url


class AIAssistantSettings(Document):
	def validate(self):
		self.default_provider = (self.default_provider or "").strip()
		self.default_model = (self.default_model or "").strip()
		self.default_base_url = (self.default_base_url or "").strip()
		ignore_blank_or_dummy_password(self, "default_api_key")
		if self.max_rows is not None and not (1 <= cint(self.max_rows) <= 200):
			frappe.throw(_("Max Rows Per Query must be between 1 and 200."))
		if self.max_tool_rounds is not None and not (1 <= cint(self.max_tool_rounds) <= 16):
			frappe.throw(_("Max Tool Rounds must be between 1 and 16."))
		if self.max_tokens is not None and not (256 <= cint(self.max_tokens) <= 32768):
			frappe.throw(_("Max Tokens must be between 256 and 32768."))
		if self.default_base_url:
			self.default_base_url = validate_base_url(
				self.default_base_url,
				provider=self.default_provider,
				allow_private=True,
			)

	def on_update(self):
		# Grant flag lives in per-user bootinfo; a hard refresh is not enough without this.
		frappe.cache.delete_key("bootinfo")
		clear_allowlist_cache()
		frappe.publish_realtime(
			"desk_assistant_status_changed",
			{"enabled": cint(self.enabled)},
		)
