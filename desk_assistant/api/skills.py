# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import re

import frappe

from desk_assistant.permissions import assert_can_use_assistant, user_is_assistant_manager

SKILL_CMD_RE = re.compile(r"^\s*/([a-z0-9][a-z0-9-]{0,62})(?:\s+([\s\S]*))?$", re.IGNORECASE)

def _user_can_use_skill(skill_role: str | None) -> bool:
	if not skill_role:
		return True
	if user_is_assistant_manager():
		return True
	return skill_role in set(frappe.get_roles(frappe.session.user))


def get_visible_skills() -> list[dict]:
	if not frappe.db.exists("DocType", "AI Analytics Skill"):
		return []
	rows = frappe.get_all(
		"AI Analytics Skill",
		filters={"enabled": 1},
		fields=["name", "slug", "title", "category", "description", "role"],
		order_by="category asc, title asc",
		limit_page_length=100,
		ignore_permissions=True,
	)
	out = []
	for row in rows:
		if not _user_can_use_skill(row.get("role")):
			continue
		out.append(
			{
				"slug": row["slug"],
				"title": row["title"],
				"category": (row.get("category") or "").strip(),
				"description": row.get("description") or "",
			}
		)
	return out


@frappe.whitelist()
def list_skills() -> list[dict]:
	"""Return enabled AI Analytics Skills visible to the current user."""
	assert_can_use_assistant()
	return get_visible_skills()


def resolve_skill_from_message(text: str) -> tuple[str, dict | None]:
	"""If text starts with `/<slug>`, return (cleaned_user_text, skill_dict)."""
	raw = str(text or "")
	match = SKILL_CMD_RE.match(raw)
	if not match or not frappe.db.exists("DocType", "AI Analytics Skill"):
		return raw, None
	slug = match.group(1).lower()
	rest = (match.group(2) or "").strip()
	row = frappe.db.get_value(
		"AI Analytics Skill",
		{"slug": slug, "enabled": 1},
		["slug", "title", "description", "prompt_template", "role"],
		as_dict=True,
	)
	if not row or not _user_can_use_skill(row.get("role")):
		return raw, None
	effective_text = rest or f"Run the {row['title']} analytics skill."
	return effective_text, {
		"slug": row["slug"],
		"title": row["title"],
		"description": row.get("description") or "",
		"prompt_template": row.get("prompt_template") or "",
	}
