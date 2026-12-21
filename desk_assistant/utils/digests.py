# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.utils import cint, get_datetime, get_url, markdown, now_datetime

from desk_assistant.permissions import user_is_assistant_manager

FREQUENCY_DAYS = {
	"Daily": 1,
	"Weekly": 7,
	"Monthly": 28,
}


def is_digest_due(doc, now=None) -> bool:
	if not cint(getattr(doc, "enabled", 0)):
		return False
	last_run = getattr(doc, "last_run_on", None)
	if not last_run:
		return True
	now_dt = get_datetime(now or now_datetime())
	last_dt = get_datetime(last_run)
	days_required = FREQUENCY_DAYS.get(doc.frequency or "Weekly", 7)
	# Allow a 1-hour grace window so daily scheduler jitter doesn't skip a day
	elapsed_hours = (now_dt - last_dt).total_seconds() / 3600.0
	return elapsed_hours >= (days_required * 24 - 1)


def enqueue_due_digests() -> int:
	"""Daily scheduler entry point: enqueue every enabled due AI Scheduled Digest."""
	if not frappe.db.exists("DocType", "AI Scheduled Digest"):
		return 0
	names = frappe.get_all("AI Scheduled Digest", filters={"enabled": 1}, pluck="name")
	queued = 0
	now = now_datetime()
	for name in names:
		doc = frappe.get_doc("AI Scheduled Digest", name)
		if is_digest_due(doc, now=now):
			frappe.enqueue(
				"desk_assistant.utils.digests.run_digest",
				queue="long",
				timeout=300,
				name=name,
			)
			queued += 1
	return queued


def _strip_fences_for_email(md: str) -> str:
	"""Convert ```kpi / ```chart JSON blocks into readable text notes for email clients."""
	return re.sub(
		r"```(?:chart|kpi)[^\n]*\n[\s\S]*?```",
		"\n*(Open the Desk snapshot link below to view interactive KPI cards and charts.)*\n",
		str(md or ""),
		flags=re.IGNORECASE,
	)


def run_digest(name: str) -> dict:
	"""Execute one AI Scheduled Digest strictly as its configured run_as_user."""
	doc = frappe.get_doc("AI Scheduled Digest", name)
	if not doc.skill or not frappe.db.exists("AI Analytics Skill", doc.skill):
		frappe.db.set_value(
			"AI Scheduled Digest",
			doc.name,
			{"last_run_on": now_datetime(), "last_status": "Skill not found"},
			update_modified=False,
		)
		return {"ok": False, "error": "Skill not found"}

	skill = frappe.db.get_value(
		"AI Analytics Skill",
		doc.skill,
		["slug", "title", "description", "prompt_template", "enabled"],
		as_dict=True,
	)
	if not skill or not cint(skill.get("enabled")):
		frappe.db.set_value(
			"AI Scheduled Digest",
			doc.name,
			{"last_run_on": now_datetime(), "last_status": "Skill disabled"},
			update_modified=False,
		)
		return {"ok": False, "error": "Skill disabled"}

	prev_user = frappe.session.user
	try:
		frappe.set_user(doc.run_as_user)
		from desk_assistant.api.chat import _complete

		prompt_text = (doc.extra_prompt or "").strip() or f"Run the {skill['title']} analytics skill."
		reply = _complete(
			prompt_text,
			context=None,
			user=doc.run_as_user,
			include_system=True,
			skill=skill,
		)
		summary_md = (reply.get("text") or "").strip()
		if not summary_md:
			raise RuntimeError("Assistant returned an empty digest.")

		snap = frappe.get_doc(
			{
				"doctype": "AI Analytics Snapshot",
				"title": f"{doc.title} — {now_datetime().strftime('%Y-%m-%d')}",
				"summary_markdown": summary_md,
				"created_by_user": doc.run_as_user,
				"created_on": now_datetime(),
			}
		)
		snap.insert(ignore_permissions=True)

		snap_url = get_url(f"/app/ai-analytics-snapshot/{snap.name}")
		email_body = (
			f"<h3>{frappe.utils.escape_html(doc.title)}</h3>"
			+ markdown(_strip_fences_for_email(summary_md))
			+ f'<p style="margin-top:16px;"><a href="{snap_url}">Open interactive dashboard snapshot in Desk</a></p>'
		)
		status_msg = "Sent"
		try:
			frappe.sendmail(
				recipients=doc.get_recipient_list(),
				subject=f"[Analytics Digest] {doc.title}",
				message=email_body,
			)
		except Exception as mail_exc:
			frappe.log_error(title=f"AI Scheduled Digest mail failed: {doc.name}")
			status_msg = f"Snapshot saved (email skipped: {str(mail_exc)[:80]})"

		frappe.db.set_value(
			"AI Scheduled Digest",
			doc.name,
			{
				"last_run_on": now_datetime(),
				"last_status": status_msg[:140],
				"last_snapshot": snap.name,
			},
			update_modified=False,
		)
		return {"ok": True, "snapshot": snap.name, "status": status_msg}
	except Exception as exc:
		frappe.db.set_value(
			"AI Scheduled Digest",
			doc.name,
			{"last_run_on": now_datetime(), "last_status": f"Failed: {str(exc)[:120]}"},
			update_modified=False,
		)
		raise
	finally:
		frappe.set_user(prev_user)


@frappe.whitelist(methods=["POST"])
def run_digest_now(name: str | None = None) -> dict:
	"""Allow AI Assistant Manager / System Manager to trigger a digest immediately."""
	if not user_is_assistant_manager():
		frappe.throw(_("Only AI Assistant Manager or System Manager can run digests."), frappe.PermissionError)
	dname = str(name or "").strip()
	if not dname or not frappe.db.exists("AI Scheduled Digest", dname):
		frappe.throw(_("Scheduled Digest not found."))
	return run_digest(dname)
