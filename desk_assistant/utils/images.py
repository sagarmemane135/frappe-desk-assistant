# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import base64
import binascii
import json
import os
import secrets

import frappe
from frappe import _

ALLOWED_MIME_TYPES = frozenset({"image/png", "image/jpeg", "image/webp", "image/gif"})
MIME_EXT = {
	"image/png": "png",
	"image/jpeg": "jpg",
	"image/webp": "webp",
	"image/gif": "gif",
}
MAX_IMAGES = 4
MAX_IMAGE_BYTES = 2 * 1024 * 1024  # 2 MB decoded per image


def parse_images(raw, *, session: str | None = None) -> list[dict]:
	"""Validate and normalize image attachments (base64 uploads or existing session file_url refs)."""
	if not raw:
		return []
	items = raw
	if isinstance(raw, str):
		text = raw.strip()
		if not text:
			return []
		try:
			items = json.loads(text)
		except json.JSONDecodeError:
			frappe.throw(_("Invalid image attachment payload."))
	if not isinstance(items, list):
		frappe.throw(_("Image attachments must be a list."))
	if len(items) > MAX_IMAGES:
		frappe.throw(_("Attach at most {0} images per message.").format(MAX_IMAGES))

	out: list[dict] = []
	for idx, item in enumerate(items):
		if not isinstance(item, dict):
			continue
		file_url = str(item.get("file_url") or "").strip()
		mime = str(item.get("mime_type") or item.get("type") or "").strip().lower()
		data = str(item.get("data") or item.get("data_url") or "").strip()
		name = str(item.get("name") or f"image-{idx + 1}").strip()[:80]

		if not data and file_url and session:
			loaded = load_session_image(session, file_url, fallback_name=name, fallback_mime=mime)
			if loaded:
				out.append(loaded)
			continue

		if data.startswith("data:") and "," in data:
			header, payload = data.split(",", 1)
			if not mime and ";" in header:
				mime = header[5:].split(";", 1)[0].strip().lower()
			data = payload.strip()
		if mime == "image/jpg":
			mime = "image/jpeg"
		if mime not in ALLOWED_MIME_TYPES:
			frappe.throw(
				_("Unsupported image format ({0}). Use PNG, JPEG, WEBP, or GIF.").format(mime or "unknown")
			)
		if not data:
			continue
		if len(data) > int(MAX_IMAGE_BYTES * 1.45):
			frappe.throw(_("Image #{0} is too large (max 2 MB per image).").format(idx + 1))
		try:
			decoded = base64.b64decode(data, validate=True)
		except (binascii.Error, ValueError):
			frappe.throw(_("Image #{0} could not be decoded.").format(idx + 1))
		if not decoded:
			continue
		if len(decoded) > MAX_IMAGE_BYTES:
			frappe.throw(_("Image #{0} is too large (max 2 MB per image).").format(idx + 1))
		out.append(
			{
				"mime_type": mime,
				"data": base64.b64encode(decoded).decode("ascii"),
				"name": name,
				"file_url": file_url if file_url.startswith("/private/files/") else "",
			}
		)
	return out


def save_session_images(session: str, images: list[dict]) -> list[dict]:
	"""Persist uploaded images as private Frappe Files attached to `AI Chat Session`.

	Returns lightweight metadata dicts [{file_url, mime_type, name}] safe to store in JSON.
	"""
	if not session or not images:
		return []
	saved: list[dict] = []
	for idx, img in enumerate(images[:MAX_IMAGES]):
		mime = img.get("mime_type") or "image/png"
		name = str(img.get("name") or f"image-{idx + 1}").strip()[:80]
		existing_url = str(img.get("file_url") or "").strip()
		if existing_url and _session_file_exists(session, existing_url):
			saved.append({"file_url": existing_url, "mime_type": mime, "name": name})
			continue
		b64 = img.get("data") or ""
		if not b64:
			continue
		try:
			raw_bytes = base64.b64decode(b64)
		except (binascii.Error, ValueError):
			continue
		ext = MIME_EXT.get(mime, "png")
		filename = f"da_{secrets.token_hex(6)}.{ext}"
		file_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": filename,
				"attached_to_doctype": "AI Chat Session",
				"attached_to_name": session,
				"is_private": 1,
				"content": raw_bytes,
			}
		)
		file_doc.insert(ignore_permissions=True)
		img["file_url"] = file_doc.file_url
		saved.append({"file_url": file_doc.file_url, "mime_type": mime, "name": name})
	if saved and not frappe.flags.in_test:
		frappe.db.commit()
	return saved


def load_session_image(
	session: str,
	file_url: str,
	*,
	fallback_name: str = "image",
	fallback_mime: str = "image/png",
) -> dict | None:
	"""Safely load a private File attached to `session` as a base64 image dict."""
	if not session or not file_url:
		return None
	row = frappe.db.get_value(
		"File",
		{
			"file_url": file_url,
			"attached_to_doctype": "AI Chat Session",
			"attached_to_name": session,
		},
		["name", "file_name", "file_url"],
		as_dict=True,
	)
	if not row:
		return None
	try:
		doc = frappe.get_doc("File", row["name"])
		content = doc.get_content()
	except Exception:
		return None
	if isinstance(content, str):
		content = content.encode("utf-8")
	if not content or len(content) > MAX_IMAGE_BYTES:
		return None
	mime = (fallback_mime or "").strip().lower()
	if mime not in ALLOWED_MIME_TYPES:
		ext = os.path.splitext(row.get("file_name") or "")[1].lower().lstrip(".")
		ext_to_mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "gif": "image/gif"}
		mime = ext_to_mime.get(ext, "image/png")
	return {
		"file_url": row["file_url"],
		"mime_type": mime,
		"name": fallback_name or row.get("file_name") or "image",
		"data": base64.b64encode(content).decode("ascii"),
	}


def _session_file_exists(session: str, file_url: str) -> bool:
	return bool(
		frappe.db.exists(
			"File",
			{
				"file_url": file_url,
				"attached_to_doctype": "AI Chat Session",
				"attached_to_name": session,
			},
		)
	)


def image_note(images: list[dict]) -> str:
	"""Short fallback text when a user sends images without typing a caption."""
	if not images:
		return ""
	names = [img.get("name") or "image" for img in images[:MAX_IMAGES]]
	if len(names) == 1:
		return f"[Image: {names[0]}]"
	return f"[{len(names)} images: {', '.join(names)}]"
