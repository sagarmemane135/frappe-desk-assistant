# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

"""Hard blocklist, URL/SSRF validation, and cached optional Settings allowlist for tools."""

import ipaddress
import socket
from urllib.parse import urlparse

import frappe
from frappe import _

ALLOWLIST_CACHE_KEY = "desk_assistant:allowlist"

BLOCKED_DOCTYPES = frozenset(
	{
		"DocPerm",
		"User Permission",
		"Password",
		"Password Reset",
		"System Settings",
		"Error Log",
		"Email Account",
		"Connected App",
		"OAuth Client",
		"User AI Settings",
		"User AI Model Profile",
		"AI Assistant Settings",
		"DFP External Storage",
	}
)

BLOCKED_HOSTNAMES = frozenset(
	{
		"localhost",
		"localhost.localdomain",
		"metadata",
		"metadata.google.internal",
		"metadata.goog",
		"instance-data",
	}
)

# Always stripped from get_doc / rejected on query, even when the field is not Password.
SECRET_FIELDNAMES = frozenset(
	{
		"api_key",
		"api_secret",
		"password",
		"new_password",
		"reset_password_key",
		"last_reset_password_key",
		"otp_secret",
		"otpsecret",
		"last_password",
	}
)


def is_blocked_doctype(doctype: str) -> bool:
	return bool(doctype) and doctype in BLOCKED_DOCTYPES


def is_secret_field(field: str) -> bool:
	return bool(field) and field in SECRET_FIELDNAMES


def clear_allowlist_cache() -> None:
	frappe.cache.delete_value(ALLOWLIST_CACHE_KEY)


def get_allowlist() -> frozenset[str] | None:
	"""None = no allowlist (all readable minus block). Non-empty frozenset = restrict."""
	use_cache = not getattr(frappe.flags, "in_test", False)
	if use_cache:
		cached = frappe.cache.get_value(ALLOWLIST_CACHE_KEY)
		if cached is not None:
			return frozenset(cached) if cached else None
	if not frappe.db.exists("DocType", "AI Assistant Allowed DocType"):
		return None
	rows = frappe.get_all(
		"AI Assistant Allowed DocType",
		filters={"parenttype": "AI Assistant Settings", "parent": "AI Assistant Settings"},
		pluck="doc_type",
	)
	cleaned = sorted({d for d in rows if d})
	if use_cache:
		frappe.cache.set_value(ALLOWLIST_CACHE_KEY, cleaned, expires_in_sec=300)
	return frozenset(cleaned) if cleaned else None


def is_doctype_tool_allowed(doctype: str) -> bool:
	"""Blocklist + optional allowlist. Caller must still check has_permission(read)."""
	if not doctype or is_blocked_doctype(doctype):
		return False
	allowlist = get_allowlist()
	if allowlist is not None and doctype not in allowlist:
		return False
	return True


def _is_forbidden_ip(ip_str: str) -> bool:
	try:
		ip = ipaddress.ip_address(ip_str)
	except ValueError:
		return False
	return bool(
		ip.is_private
		or ip.is_loopback
		or ip.is_link_local
		or ip.is_multicast
		or ip.is_reserved
		or ip.is_unspecified
	)


def validate_base_url(
	url: str | None,
	provider: str = "",
	*,
	allow_private: bool = False,
) -> str:
	"""Validate LLM provider Base URL to prevent SSRF and unsafe schemes."""
	raw = (url or "").strip().rstrip("/")
	if not raw:
		return ""
	parsed = urlparse(raw)
	scheme = (parsed.scheme or "").lower()
	allowed_schemes = ("https", "http") if (provider == "ollama" or allow_private) else ("https",)
	if scheme not in allowed_schemes:
		if scheme in ("http", "https"):
			frappe.throw(_("Base URL must use HTTPS for this provider."))
		frappe.throw(_("Base URL must start with https://."))
	if parsed.username or parsed.password:
		frappe.throw(_("Base URL must not contain embedded credentials."))
	host = (parsed.hostname or "").strip().lower().rstrip(".")
	if not host:
		frappe.throw(_("Base URL must include a valid host."))
	if allow_private:
		return raw
	if host in BLOCKED_HOSTNAMES or host.endswith((".localhost", ".local", ".internal")):
		frappe.throw(_("Base URL cannot target local or internal hosts."))
	if _is_forbidden_ip(host):
		frappe.throw(_("Base URL cannot target private or loopback IP addresses."))
	if not getattr(frappe.flags, "in_test", False):
		try:
			infos = socket.getaddrinfo(host, parsed.port or (443 if scheme == "https" else 80))
		except socket.gaierror:
			return raw
		for info in infos:
			addr = info[4][0]
			if _is_forbidden_ip(addr):
				frappe.throw(_("Base URL resolves to a private or internal IP address."))
	return raw
