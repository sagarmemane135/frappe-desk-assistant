# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")


def normalize_slug(raw: str) -> str:
	text = re.sub(r"[^a-z0-9]+", "-", str(raw or "").strip().lower()).strip("-")
	return text[:63]


class AIAnalyticsSkill(Document):
	def before_validate(self):
		if not self.slug and self.title:
			self.slug = normalize_slug(self.title)
		elif self.slug:
			self.slug = normalize_slug(self.slug)

	def validate(self):
		if not self.slug or not SLUG_RE.match(self.slug):
			frappe.throw(_("Slug must contain lowercase letters, numbers, and hyphens only."))
