# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import cint
from frappe.utils.password import get_decrypted_password

from desk_assistant.permissions import user_is_assistant_manager
from desk_assistant.providers.base import (
	CHAT_PROVIDERS,
	DEFAULT_BASE_URLS,
	DEFAULT_MODELS,
	LLMConfig,
	NO_KEY_MESSAGE,
	ProviderError,
)
from desk_assistant.utils.security import validate_base_url


def resolve_llm_config(
	user: str | None = None,
	require_key: bool = True,
	profile_name: str | None = None,
	site_only: bool = False,
) -> LLMConfig:
	"""User key → site default (only when provider and base_url match site default)."""
	user = user or frappe.session.user
	site = _site_defaults()
	row = None if site_only else _user_row(user)
	profile = (
		None
		if site_only
		else (_profile_row(user, profile_name) if profile_name else _active_profile(user))
	)
	if not site_only and profile_name and not profile:
		raise ProviderError(_("Saved provider not found."))

	user_provider = (profile.get("provider") if profile else "") or (row.get("provider") if row else "") or ""
	user_base_url = (profile.get("base_url") if profile else "") or (row.get("base_url") if row else "") or ""
	site_provider = site.get("provider") or ""
	site_base_url = (site.get("base_url") or DEFAULT_BASE_URLS.get(site_provider) or "").rstrip("/")

	provider = user_provider or site_provider or ""
	same_provider_as_site = not user_provider or user_provider == site_provider
	model = (
		(profile.get("model") if profile else "")
		or (row.get("model") if row else "")
		or (site.get("model") if same_provider_as_site else "")
		or ""
	)
	base_url = user_base_url or (site.get("base_url") if same_provider_as_site else "") or ""

	if not provider:
		if site_only:
			raise ProviderError(_("Set a Default Provider on AI Assistant Settings first."))
		raise ProviderError(_("Set a provider on User AI Settings or AI Assistant Settings."))
	if provider not in CHAT_PROVIDERS:
		raise ProviderError(_("Provider {0} is not supported.").format(provider))

	if not model:
		model = DEFAULT_MODELS.get(provider) or ""
	if not model:
		raise ProviderError(_("Set a model on User AI Settings or AI Assistant Settings."))

	if not base_url:
		base_url = DEFAULT_BASE_URLS.get(provider) or ""
	if not base_url:
		raise ProviderError(_("Set a Base URL for this provider (required for OpenAI-compatible)."))
	base_url = base_url.rstrip("/")
	if provider == "anthropic" and base_url.endswith("/v1"):
		base_url = base_url[:-3].rstrip("/")
	if site_provider == "anthropic" and site_base_url.endswith("/v1"):
		site_base_url = site_base_url[:-3].rstrip("/")

	using_site_endpoint = (
		bool(site_provider)
		and provider == site_provider
		and base_url == site_base_url
	)
	if user_base_url and not using_site_endpoint:
		try:
			base_url = validate_base_url(
				base_url,
				provider=provider,
				allow_private=user_is_assistant_manager(user),
			)
		except frappe.ValidationError as exc:
			raise ProviderError(str(exc)) from None

	user_key = "" if (site_only or not user_provider) else _user_key(user, profile, row)
	site_key = (
		_password("AI Assistant Settings", "AI Assistant Settings", "default_api_key")
		if using_site_endpoint
		else ""
	)
	api_key = user_key or site_key
	source = "user" if user_key else ("site" if site_key else "")

	if provider == "ollama" and not api_key:
		api_key = "ollama"
		source = source or "ollama"

	if require_key and not api_key:
		raise ProviderError(NO_KEY_MESSAGE)

	max_tokens = max(256, min(32768, cint(site.get("max_tokens") or 4096)))
	return LLMConfig(
		provider=provider,
		model=model,
		api_key=api_key or "",
		base_url=base_url,
		max_tokens=max_tokens,
		source=source or "none",
	)


def public_llm_status(user: str | None = None) -> dict:
	"""Labels only. Never includes api_key."""
	try:
		cfg = resolve_llm_config(user=user, require_key=False)
	except ProviderError:
		return {"provider": "", "model": "", "has_api_key": False, "source": "none"}
	return {
		"provider": cfg.provider,
		"model": cfg.model,
		"has_api_key": bool(cfg.api_key),
		"source": cfg.source,
	}


def _site_defaults() -> dict:
	if not frappe.db.exists("DocType", "AI Assistant Settings"):
		return {}
	singles = frappe.db.get_singles_dict("AI Assistant Settings") or {}
	return {
		"provider": (singles.get("default_provider") or "").strip(),
		"model": (singles.get("default_model") or "").strip(),
		"base_url": (singles.get("default_base_url") or "").strip(),
		"max_tokens": singles.get("max_tokens") or 4096,
	}


def _user_row(user: str) -> dict | None:
	if not frappe.db.exists("User AI Settings", user):
		return None
	row = frappe.db.get_value(
		"User AI Settings",
		user,
		["provider", "model", "base_url"],
		as_dict=True,
	)
	return row or None


def _active_profile(user: str) -> dict | None:
	if not frappe.db.exists("DocType", "User AI Model Profile"):
		return None
	if not frappe.db.exists("User AI Settings", user):
		return None
	row = frappe.db.get_value(
		"User AI Model Profile",
		{"parent": user, "parenttype": "User AI Settings", "is_active": 1},
		["name", "provider", "model", "base_url"],
		as_dict=True,
		order_by="idx desc",
	)
	return row or None


def _profile_row(user: str, name: str | None) -> dict | None:
	name = (name or "").strip()
	if not name:
		return None
	return frappe.db.get_value(
		"User AI Model Profile",
		{"name": name, "parent": user, "parenttype": "User AI Settings"},
		["name", "provider", "model", "base_url"],
		as_dict=True,
	)


def _user_key(user: str, profile: dict | None, row: dict | None) -> str:
	if profile and profile.get("name"):
		key = _password("User AI Model Profile", profile["name"], "api_key")
		if key:
			return key
		# One leftover parent key is OK for a single saved row; never reuse it
		# for a different provider after the user adds more profiles.
		count = frappe.db.count("User AI Model Profile", {"parent": user})
		if count > 1:
			return ""
	if row:
		return _password("User AI Settings", user, "api_key")
	return ""


def _password(doctype: str, name: str, field: str) -> str:
	try:
		value = get_decrypted_password(doctype, name, field, raise_exception=False)
	except Exception:
		return ""
	return (value or "").strip()
