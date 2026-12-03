# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from desk_assistant.permissions import user_is_assistant_manager
from desk_assistant.utils.passwords import ignore_blank_or_dummy_password
from desk_assistant.utils.profiles import profile_label
from desk_assistant.utils.security import validate_base_url


class UserAISettings(Document):
	def before_naming(self):
		user = (self.user or "").strip()
		if user and frappe.db.exists("User AI Settings", user):
			frappe.throw(
				_(
					"User AI Settings for {0} already exists. Open that document and add another row under Saved providers — each user has only one settings document."
				).format(user)
			)

	def validate(self):
		if not self.user:
			self.user = frappe.session.user
		is_manager = user_is_assistant_manager()
		if not is_manager and self.user != frappe.session.user:
			frappe.throw(_("You can only manage your own AI settings."))
		self.provider = (self.provider or "").strip()
		self.model = (self.model or "").strip()
		self.base_url = (self.base_url or "").strip()
		ignore_blank_or_dummy_password(self, "api_key")
		if self.base_url:
			self.base_url = validate_base_url(
				self.base_url,
				provider=self.provider,
				allow_private=is_manager,
			)
		before = self.get_doc_before_save() if not self.is_new() else None
		prev_rows = {r.name: r for r in (before.get("profiles") or []) if r.name} if before else {}
		for row in self.get("profiles") or []:
			row.provider = (row.provider or "").strip()
			row.model = (row.model or "").strip()
			row.base_url = (row.base_url or "").strip()
			ignore_blank_or_dummy_password(row, "api_key")
			if row.base_url:
				row.base_url = validate_base_url(
					row.base_url,
					provider=row.provider,
					allow_private=is_manager,
				)
			prev_row = prev_rows.get(row.name) if row.name else None
			prev_auto = profile_label(prev_row.provider, prev_row.model) if prev_row else ""
			current_name = (row.profile_name or "").strip()
			if not current_name or (
				prev_auto
				and current_name == prev_auto
				and (
					(row.provider or "") != (prev_row.provider or "")
					or (row.model or "") != (prev_row.model or "")
				)
			):
				row.profile_name = profile_label(row.provider, row.model)
		self._sync_active_profile(before=before)

	def _sync_active_profile(self, before=None):
		rows = list(self.get("profiles") or [])
		if not rows:
			return
		if getattr(self.flags, "clear_active_profile", False):
			for row in rows:
				row.is_active = 0
			self.provider = ""
			self.model = ""
			self.base_url = ""
			return
		prev_rows = {r.name: r for r in (before.get("profiles") or []) if r.name} if before else {}
		active = [row for row in rows if cint(row.is_active)]
		if len(active) > 1:
			newly_active = [
				row
				for row in active
				if not (row.name and prev_rows.get(row.name) and cint(prev_rows[row.name].is_active))
			]
			keep = newly_active[-1] if newly_active else active[-1]
			for row in rows:
				row.is_active = 1 if row is keep else 0
			active = [keep]
		if not active:
			if not (self.provider or "").strip() and not (self.model or "").strip():
				return
			rows[0].is_active = 1
			active = [rows[0]]
		row = active[0]
		if before:
			prev_rows = {r.name: r for r in (before.get("profiles") or []) if r.name}
			prev_row = prev_rows.get(row.name) if row.name else None
			top_changed = (
				(self.provider or "") != (before.provider or "")
				or (self.model or "") != (before.model or "")
				or (self.base_url or "") != (before.base_url or "")
			)
			row_changed = (
				prev_row is None
				or (row.provider or "") != (prev_row.provider or "")
				or (row.model or "") != (prev_row.model or "")
				or (row.base_url or "") != (prev_row.base_url or "")
				or cint(row.is_active) != cint(prev_row.is_active)
			)
			if top_changed and not row_changed:
				if not (self.provider or "").strip():
					for item in rows:
						item.is_active = 0
					self.provider = ""
					self.model = ""
					self.base_url = ""
					return
				prev_auto = profile_label(row.provider, row.model)
				row.provider = (self.provider or "").strip()
				row.model = (self.model or "").strip()
				row.base_url = (self.base_url or "").strip()
				current_name = (row.profile_name or "").strip()
				if not current_name or current_name == prev_auto:
					row.profile_name = profile_label(row.provider, row.model)
		self.provider = row.provider or ""
		self.model = row.model or ""
		self.base_url = row.base_url or ""

	def on_update(self):
		if self.user:
			frappe.cache.hdel("bootinfo", self.user)
			frappe.publish_realtime(
				"desk_assistant_status_changed",
				{"user": self.user},
				user=self.user,
			)
