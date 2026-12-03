# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit

from desk_assistant.permissions import user_can_use_assistant, user_is_assistant_manager
from desk_assistant.providers.base import DEFAULT_BASE_URLS, DEFAULT_MODELS, ProviderError
from desk_assistant.providers.models import list_models as fetch_models
from desk_assistant.providers.resolve import _password
from desk_assistant.utils.security import validate_base_url


@frappe.whitelist()
def get_provider_defaults() -> dict:
	_assert_settings_access()
	return {"base_urls": dict(DEFAULT_BASE_URLS), "models": dict(DEFAULT_MODELS)}


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=30, seconds=60, methods=["POST"])
def list_models(
	provider: str | None = None,
	base_url: str | None = None,
	api_key: str | None = None,
	source: str | None = None,
	settings_doctype: str | None = None,
	settings_name: str | None = None,
	settings_user: str | None = None,
	profile_name: str | None = None,
) -> dict:
	_assert_settings_access()
	provider = (provider or "").strip()
	if not provider:
		return {"ok": False, "models": [], "message": _("Select a provider first.")}

	is_manager = user_is_assistant_manager()
	key = _usable_key(api_key)
	if not key:
		key = _saved_key(source, settings_doctype, settings_name, settings_user, profile_name)
	if provider == "ollama" and not key:
		key = "ollama"
	if not key:
		return {
			"ok": False,
			"models": [],
			"message": _(
				"This form's API key is hidden after Save. Fetch models uses the saved key for the User on this form. Paste again only if you have not saved yet."
			),
		}

	raw_url = (base_url or "").strip() or DEFAULT_BASE_URLS.get(provider) or ""
	url = validate_base_url(raw_url, provider=provider, allow_private=is_manager)
	try:
		models = fetch_models(provider, key, url)
	except ProviderError as exc:
		return {"ok": False, "models": [], "message": str(exc)}

	return {
		"ok": True,
		"models": models,
		"base_url": url or DEFAULT_BASE_URLS.get(provider) or "",
		"default_model": DEFAULT_MODELS.get(provider) or "",
	}


def _assert_settings_access() -> None:
	if user_can_use_assistant() or user_is_assistant_manager():
		return
	frappe.throw(_("Desk Assistant is not enabled for this user."), frappe.PermissionError)


def _usable_key(api_key: str | None) -> str:
	key = (api_key or "").strip()
	if not key or set(key) <= {"*"}:
		return ""
	return key


def _saved_key(
	source: str | None,
	doctype: str | None = None,
	name: str | None = None,
	user: str | None = None,
	profile_name: str | None = None,
) -> str:
	"""Read the encrypted key strictly within the caller's authorized scope."""
	is_manager = user_is_assistant_manager()
	source = (source or "user").strip()
	doctype = (doctype or "").strip()
	name = _lookup_name(name)
	user = (user or "").strip()
	profile_name = _lookup_name(profile_name)

	if source == "site" or doctype == "AI Assistant Settings":
		if not is_manager:
			frappe.throw(
				_("Only AI Assistant Managers can access site default credentials."),
				frappe.PermissionError,
			)
		return _password("AI Assistant Settings", "AI Assistant Settings", "default_api_key")

	if profile_name:
		parent = frappe.db.get_value("User AI Model Profile", profile_name, "parent")
		if not parent:
			return ""
		if not is_manager and parent != frappe.session.user:
			frappe.throw(_("You can only access your own saved providers."), frappe.PermissionError)
		key = _password("User AI Model Profile", profile_name, "api_key")
		if key:
			return key

	for candidate in (name, user):
		if not candidate:
			continue
		if not is_manager and candidate != frappe.session.user:
			frappe.throw(_("You can only access your own AI settings."), frappe.PermissionError)
		key = _password("User AI Settings", candidate, "api_key")
		if key:
			return key

	if name or user:
		return ""
	return _password("User AI Settings", frappe.session.user, "api_key")


def _lookup_name(name: str | None) -> str:
	name = (name or "").strip()
	if not name or name in {"undefined", "null"} or name.startswith("new-"):
		return ""
	return name
