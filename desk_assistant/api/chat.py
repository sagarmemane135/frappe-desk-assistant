# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import json

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cint
from werkzeug.wrappers import Response

from desk_assistant.api.skills import resolve_skill_from_message
from desk_assistant.utils.agent import iter_agent, run_agent
from desk_assistant.utils.citations import from_tool_rows
from desk_assistant.utils.images import image_note, parse_images, save_session_images
from desk_assistant.utils.language import language_lock, resolve_reply_language, with_user_lock
from desk_assistant.permissions import (
	assert_can_use_assistant,
	user_can_use_assistant,
	user_is_assistant_manager,
)
from desk_assistant.providers import complete_chat, public_llm_status, resolve_llm_config
from desk_assistant.providers.base import ProviderError
from desk_assistant.utils.sessions import (
	append_assistant_reply,
	append_turn,
	append_user_message,
	close_open_sessions,
	delete_user_session,
	ensure_session,
	history_for_model,
	latest_open_session,
	list_user_sessions,
	pop_last_turn,
	public_session,
	rename_user_session,
	truncate_from_idx,
)

SYSTEM_PROMPT = """You are a Desk assistant. Use tools; do not invent documents or totals.
Reply in the language the user is writing in. If they ask to speak any language (Marathi, Hindi, Tamil, English, …), switch for the rest of this chat until they ask to change. Keep document names, desk_path links, field names, numbers, and ```chart JSON exactly as the tools returned them — do not translate those.
If a tool returns empty or permission_denied, say so honestly. Never guess invoice numbers, years, or amounts.
Default answer is short prose (who, amount, document link). Do not add a markdown table unless the user asks for a table, list, ranking, or breakdown, or several rows must be compared side by side. A single winner (“which customer has the largest overdue”) is a sentence plus the invoice link — no table. Do not add a chart unless the user asks for a chart, graph, plot, or visualization, or a short comparison (share, mix, or trend) would clearly help. Never invent table or chart numbers. Match the shape of the ask: chart-only → one-line caption and the fence, no table; table-only → table, no chart; both only if they asked for both. Chart values must be the same numbers the tools returned:
```chart
{"type":"bar","title":"Top 5","labels":["INV-1","INV-2"],"values":[10,20]}
```
type is bar, line, or pie. For multi-series comparisons (e.g. YoY or Revenue vs Expense), use `datasets` with bar or line: `{"type":"bar","title":"2025 vs 2026","labels":["Jan","Feb"],"datasets":[{"name":"2025","values":[10,20]},{"name":"2026","values":[15,25]}]}` (optional `"stacked":true`). Keep labels short. Skip the fence if there are fewer than 2 numeric points.
Only when the user asks for a dashboard, KPIs, executive summary, or overview snapshot, you may lead with a ```kpi fence using exact tool numbers:
```kpi
{"title":"Q1 Snapshot","cards":[{"label":"Revenue","value":"12.4M","delta":"+14%","trend":"up","subtitle":"vs Q4"}]}
```
Keep KPI cards to 2–6 concise metrics; omit delta/subtitle if not computed from tools. Always format monetary amounts in the site/company currency (never assume ₹ or $ unless the data/company uses it).
Prefer discover when unsure of exact DocType or Report names; workflow_info for pending approvals, active workflows, workflow states, or who can approve a document; aggregate for exact counts, sums, averages, group-by breakdowns, top-N rankings, and year/quarter/month/day chart trends (never guess counts from a limited row sample); query for listing individual records; run_report for named financial, stock, or custom reports; get_doc for one record or Single settings DocType; get_me for the signed-in user's name, email, or roles; search when a record name is fuzzy; get_meta (with optional search) when unsure of field names or child tables.
Sales Analytics is a Sales Order report, not Sales Invoice. For sales invoices by year, query Sales Invoice with posting_date and docstatus=1. Do not run a report on a DocType the user cannot access.
User and Has Role are readable when this session can already open them in Desk. For 'who is Accounts Manager', query Has Role with role and parenttype User (parent is the User name), or query User and get_doc to read roles. Passwords and API keys are stripped. get_me is only the signed-in user.
Account documents store setup, not live balances. For EBITDA, P&L, or group-account totals, chain tools: query Company and Fiscal Year, then run_report. For a table of every account amount, run Trial Balance. For one account's movements, run General Ledger. Do not stop after the first report error — read filters_used/hint, fix keys, and retry. Use 2–3 tool calls to finish the ask when the user can access the data.
Profit and Loss Statement / Balance Sheet need company, filter_based_on ('Fiscal Year' or 'Date Range'), from_fiscal_year and to_fiscal_year as Fiscal Year names (e.g. 2026-2027) or period_start_date and period_end_date, plus periodicity Yearly. Passing only from_date/to_date will fail. Trial Balance needs company, fiscal_year, from_date, to_date. General Ledger needs company, from_date, to_date.
When you mention a document name from tools, write only a markdown link: [My Learning Comapny](/app/company/My%20Learning%20Comapny). Never print the URL again in parentheses, and never leave a bare ID.
Calendar year vs fiscal year: if the user says a year such as 2023 without FY, use calendar 1 Jan–31 Dec and say that you used the calendar year.
The current screen is optional context, not a limit on what you can look up.
Submitted invoices use docstatus = 1. Rankings should set order_by and a small limit.
Fiscal Year has year, year_start_date, year_end_date, disabled — there is no is_default. Current fiscal year means disabled = 0 and today's date between year_start_date and year_end_date."""


@frappe.whitelist()
def get_status() -> dict:
	"""Safe probe for Desk JS. Never includes API keys."""
	if not user_can_use_assistant():
		return {"enabled": False, "provider": "", "model": "", "has_api_key": False}
	status = public_llm_status()
	status["enabled"] = True
	return status


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=30, seconds=60, methods=["POST"])
def send(
	message: str | None = None,
	session: str | None = None,
	context: str | None = None,
	retry: int | str | None = None,
	truncate_from_idx_val: int | str | None = None,
	from_idx: int | str | None = None,
	images: str | list | None = None,
) -> dict:
	assert_can_use_assistant()
	text = (message or "").strip()
	session_name = ensure_session(session)
	imgs = parse_images(images, session=session_name)
	if not text and not imgs:
		frappe.throw(_("Type a message or attach an image."))
	prompt_text = text or _("Analyze the attached image(s).")
	image_refs = save_session_images(session_name, imgs) if imgs else []
	stored_text = text or image_note(imgs)
	cut = cint(from_idx or truncate_from_idx_val)
	if cut > 0:
		truncate_from_idx(session_name, cut)
	elif cint(retry):
		pop_last_turn(session_name, expected_user_text=stored_text)
	history = history_for_model(session_name)
	effective_text, active_skill = resolve_skill_from_message(prompt_text)
	language = resolve_reply_language(effective_text, history)
	reply = _complete(
		with_user_lock(effective_text, language),
		context,
		history=history,
		session=session_name,
		language=language,
		images=imgs,
		skill=active_skill,
	)
	user_idx = append_turn(
		session_name,
		stored_text,
		reply["text"],
		provider=reply["provider"],
		model=reply["model"],
		tool_rows=reply.get("tool_rows"),
		image_refs=image_refs,
	)
	return {
		"ok": True,
		"error": None,
		"session": session_name,
		"user_idx": user_idx,
		"user_images": image_refs,
		"provider": reply["provider"],
		"model": reply["model"],
		"message": reply["text"],
		"citations": from_tool_rows(reply.get("tool_rows")),
		"tools": reply.get("tools") or [],
	}


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=30, seconds=60, methods=["POST"])
def stream(
	message: str | None = None,
	session: str | None = None,
	context: str | None = None,
	retry: int | str | None = None,
	from_idx: int | str | None = None,
	images: str | list | None = None,
):
	"""NDJSON token stream. Tool rounds emit tool_start/tool_end; final answer emits delta lines."""
	assert_can_use_assistant()
	text = (message or "").strip()
	if not _acquire_stream_lock():
		frappe.throw(
			_("Another assistant reply is already in progress. Wait for it to finish or click Stop."),
			frappe.TooManyRequestsError,
		)
	_clear_stream_cancel()
	try:
		session_name = ensure_session(session)
		imgs = parse_images(images, session=session_name)
		if not text and not imgs:
			frappe.throw(_("Type a message or attach an image."))
		prompt_text = text or _("Analyze the attached image(s).")
		image_refs = save_session_images(session_name, imgs) if imgs else []
		stored_text = text or image_note(imgs)
		cut = cint(from_idx)
		if cut > 0:
			truncate_from_idx(session_name, cut)
		elif cint(retry):
			pop_last_turn(session_name, expected_user_text=stored_text)
		history = history_for_model(session_name)
		effective_text, active_skill = resolve_skill_from_message(prompt_text)
		language = resolve_reply_language(effective_text, history)
		model_text = with_user_lock(effective_text, language)
		user_idx = append_user_message(session_name, stored_text, image_refs=image_refs)
	except Exception:
		_release_stream_lock()
		raise

	def generate():
		yield _ndjson(
			{
				"type": "session",
				"session": session_name,
				"user_idx": user_idx,
				"user_images": image_refs,
			}
		)
		turn_finished = False
		accumulated_text = []
		logged_tools = []
		config = None
		try:
			config = resolve_llm_config(require_key=True)
			for event in iter_agent(
				config,
				model_text,
				_system_prompt(context, language=language, skill=active_skill),
				use_tools=True,
				history=history,
				session=session_name,
				stream=True,
				images=imgs,
			):
				if _is_stream_cancelled():
					break
				etype = event.get("type")
				if etype == "tool_logged":
					logged_tools.append(event["row"])
					continue
				elif etype == "delta":
					accumulated_text.append(event.get("text") or "")
					yield _ndjson(event)
				elif etype == "done":
					reply = event["result"]
					append_assistant_reply(
						session_name,
						reply["text"],
						provider=reply.get("provider") or getattr(config, "provider", ""),
						model=reply.get("model") or getattr(config, "model", ""),
						tool_rows=reply.get("tool_rows") or logged_tools,
					)
					turn_finished = True
					yield _ndjson(
						{
							"type": "done",
							"session": session_name,
							"provider": reply["provider"],
							"model": reply["model"],
							"message": reply["text"],
							"citations": from_tool_rows(reply.get("tool_rows") or logged_tools),
							"tools": reply.get("tools") or [],
						}
					)
				else:
					yield _ndjson(event)
		except GeneratorExit:
			if not turn_finished:
				partial = "".join(accumulated_text).strip() or _("(Stopped)")
				try:
					append_assistant_reply(
						session_name,
						partial,
						provider=getattr(config, "provider", ""),
						model=getattr(config, "model", ""),
						tool_rows=logged_tools,
						is_interrupted=True,
					)
				except Exception:
					frappe.log_error(title="Desk Assistant stream save")
			raise
		except ProviderError as exc:
			err_msg = _format_provider_error(exc, config)[:240]
			if not turn_finished:
				partial = "".join(accumulated_text).strip() or err_msg
				try:
					append_assistant_reply(
						session_name,
						partial,
						provider=getattr(config, "provider", ""),
						model=getattr(config, "model", ""),
						tool_rows=logged_tools,
						is_interrupted=True,
					)
				except Exception:
					frappe.log_error(title="Desk Assistant stream save")
			yield _ndjson({"type": "error", "message": err_msg})
		except Exception as exc:
			frappe.log_error(title="Desk Assistant stream")
			hint = str(exc).strip().split("\n")[0][:160]
			err_msg = _("Could not complete this reply.") + (f" {hint}" if hint else "")
			if not turn_finished:
				partial = "".join(accumulated_text).strip() or err_msg
				try:
					append_assistant_reply(
						session_name,
						partial,
						provider=getattr(config, "provider", ""),
						model=getattr(config, "model", ""),
						tool_rows=logged_tools,
						is_interrupted=True,
					)
				except Exception:
					frappe.log_error(title="Desk Assistant stream save")
			yield _ndjson({"type": "error", "message": err_msg})
		finally:
			_release_stream_lock()

	response = Response(
		generate(),
		mimetype="application/x-ndjson",
		headers={
			"Cache-Control": "no-cache, no-store, no-transform",
			"X-Accel-Buffering": "no",
			"Content-Encoding": "identity",
		},
	)
	response.implicit_sequence_conversion = False
	response.automatically_set_content_length = False
	return response


STREAM_LOCK_TTL = 180


def _stream_lock_key() -> str:
	return frappe.cache.make_key(f"desk_assistant:stream_lock:{frappe.session.user}")


def _stream_cancel_key() -> str:
	return frappe.cache.make_key(f"desk_assistant:stream_cancel:{frappe.session.user}")


def _acquire_stream_lock() -> bool:
	if getattr(frappe.flags, "in_test", False):
		return True
	try:
		return bool(frappe.cache.set(_stream_lock_key(), "1", nx=True, ex=STREAM_LOCK_TTL))
	except Exception:
		return True


def _release_stream_lock() -> None:
	if getattr(frappe.flags, "in_test", False):
		return
	try:
		frappe.cache.delete(_stream_lock_key())
	except Exception:
		pass


def _clear_stream_cancel() -> None:
	if getattr(frappe.flags, "in_test", False):
		return
	try:
		frappe.cache.delete(_stream_cancel_key())
	except Exception:
		pass


def _is_stream_cancelled() -> bool:
	if getattr(frappe.flags, "in_test", False):
		return False
	try:
		return bool(frappe.cache.get(_stream_cancel_key()))
	except Exception:
		return False


@frappe.whitelist(methods=["POST"])
def cancel_stream() -> dict:
	"""Signal any in-flight stream for the current user to stop and immediately release the stream lock."""
	assert_can_use_assistant()
	if not getattr(frappe.flags, "in_test", False):
		try:
			frappe.cache.set(_stream_cancel_key(), "1", ex=60)
		except Exception:
			pass
		_release_stream_lock()
	return {"ok": True}


def _ndjson(payload: dict) -> bytes:
	return (json.dumps(payload, default=str) + "\n").encode("utf-8")


@frappe.whitelist()
def get_open_session() -> dict:
	assert_can_use_assistant()
	return public_session(latest_open_session())


@frappe.whitelist()
def get_session_messages(
	session: str | None = None,
	before_idx: int | str | None = None,
	limit: int | str | None = None,
) -> dict:
	assert_can_use_assistant()
	name = (session or "").strip()
	if not name:
		frappe.throw(_("Pick a chat session."))
	return public_session(name, limit=int(limit or 80), before_idx=int(before_idx) if before_idx else None)


@frappe.whitelist(methods=["POST"])
def resume_session(session: str | None = None) -> dict:
	assert_can_use_assistant()
	name = (session or "").strip()
	if not name:
		frappe.throw(_("Pick a chat session."))
	return public_session(ensure_session(name))


@frappe.whitelist()
def list_sessions(limit: int | str | None = 25) -> list[dict]:
	assert_can_use_assistant()
	return list_user_sessions(limit=cint(limit) or 25)


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=30, seconds=60, methods=["POST"])
def rename_session(session: str | None = None, title: str | None = None) -> dict:
	assert_can_use_assistant()
	return rename_user_session(session or "", title or "")


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=30, seconds=60, methods=["POST"])
def delete_session(session: str | None = None) -> dict:
	assert_can_use_assistant()
	return delete_user_session(session or "")


@frappe.whitelist(methods=["POST"])
def new_session() -> dict:
	assert_can_use_assistant()
	close_open_sessions()
	return public_session(ensure_session(None))


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=15, seconds=60, methods=["POST"])
def test_connection(
	settings_user: str | None = None,
	profile: str | None = None,
	use_site_default: int | str | None = 0,
) -> dict:
	assert_can_use_assistant()
	site_only = bool(cint(use_site_default))
	if site_only:
		if not user_is_assistant_manager():
			frappe.throw(
				_("Only Desk Assistant managers can test site default settings."),
				frappe.PermissionError,
			)
		target = frappe.session.user
		profile = None
	else:
		target = _settings_user(settings_user)
	reply = _complete(
		"Reply with the single word pong.",
		context=None,
		user=target,
		profile_name=profile,
		include_system=False,
		site_only=site_only,
	)
	return {
		"ok": True,
		"provider": reply["provider"],
		"model": reply["model"],
		"source": reply.get("source") or "",
		"reply": (reply["text"] or "")[:200],
	}


def _stored_user_text(text: str, images: list[dict]) -> str:
	note = image_note(images)
	if text and note:
		return f"{text}\n{note}"
	return text or note


def _format_provider_error(exc: ProviderError, config) -> str:
	msg = str(exc)
	if "api key was rejected" in msg.lower() and config is not None:
		provider = getattr(config, "provider", "") or "LLM"
		source = getattr(config, "source", "")
		if source == "site":
			return _(
				"The site default {0} API key was rejected. Ask an AI Assistant Manager to check AI Assistant Settings."
			).format(provider)
		if source == "user":
			return _(
				"Your personal {0} API key was rejected. Update it in AI Settings or switch to Site default."
			).format(provider)
	return msg


def _complete(
	user_text: str,
	context: str | None,
	user: str | None = None,
	profile_name: str | None = None,
	include_system: bool = True,
	history: list | None = None,
	session: str | None = None,
	language: str | None = None,
	images: list[dict] | None = None,
	site_only: bool = False,
	skill: dict | None = None,
) -> dict:
	config = None
	try:
		config = resolve_llm_config(
			user=user,
			require_key=True,
			profile_name=profile_name,
			site_only=site_only,
		)
		if include_system:
			result = run_agent(
				config,
				user_text,
				system=_system_prompt(context, language=language, skill=skill),
				use_tools=True,
				history=history,
				session=session,
				images=images,
			)
			text = result["text"]
			tool_rows = result.get("tool_rows") or []
			tools = result.get("tools") or []
		else:
			user_msg: dict = {"role": "user", "content": user_text}
			if images:
				user_msg["images"] = images
			text = complete_chat(
				config,
				[user_msg],
				system=None,
			).text
			tool_rows = []
			tools = []
			result = {}
	except ProviderError as exc:
		frappe.throw(_format_provider_error(exc, config))
	return {
		"provider": config.provider,
		"model": config.model,
		"source": config.source,
		"text": text,
		"tool_rows": tool_rows,
		"tools": tools,
	}


def _settings_user(settings_user: str | None) -> str:
	target = (settings_user or "").strip() or frappe.session.user
	if target != frappe.session.user and not user_is_assistant_manager():
		frappe.throw(_("You can only test your own AI settings."), frappe.PermissionError)
	return target


ERP_ONLY_GUARDRAIL = (
	"\nScope policy: You are strictly an ERP & Frappe workspace assistant. "
	"Answer only questions about this site's ERP data, documents, reports, attached business images/files, "
	"or directly related workplace tasks (such as explaining accounting/HR/school terms or drafting business "
	"messages about records). Politely decline unrelated off-topic requests (general programming tutorials, "
	"trivia, personal chat, or creative writing) in one brief sentence and invite the user to ask about their ERP data."
)


def _is_erp_only() -> bool:
	if not frappe.db.exists("DocType", "AI Assistant Settings"):
		return True
	singles = frappe.db.get_singles_dict("AI Assistant Settings") or {}
	if "erp_only" not in singles or singles.get("erp_only") in (None, ""):
		return True
	return bool(cint(singles.get("erp_only")))


def _default_currency() -> str:
	try:
		if frappe.db.exists("DocType", "Global Defaults"):
			return str(frappe.db.get_single_value("Global Defaults", "default_currency") or "").strip()
	except Exception:
		pass
	return ""


def _system_prompt(
	context: str | None,
	language: str | None = None,
	skill: dict | None = None,
) -> str:
	prompt = SYSTEM_PROMPT
	currency = _default_currency()
	if currency:
		prompt += f"\nSite default currency: {currency}. Format monetary values in {currency} unless a document/company uses a different currency."
	if _is_erp_only():
		prompt += ERP_ONLY_GUARDRAIL
	lock = language_lock(language)
	if lock:
		prompt = lock + prompt + lock
	ctx = _parse_context(context)
	if ctx.get("doctype") and ctx.get("name"):
		prompt += (
			"\nThe user currently has {doctype} {name} open. "
			"That is optional context, not a restriction on the question."
		).format(doctype=ctx["doctype"], name=ctx["name"])
	elif ctx.get("view") == "list" and ctx.get("doctype"):
		filt_note = f" with active filters: {json.dumps(ctx['filters'])}" if ctx.get("filters") else ""
		prompt += (
			f"\nThe user currently has the {ctx['doctype']} List View open{filt_note}. "
			"That is optional context (use these filters if they say 'this list' or 'chart this')."
		)
	elif ctx.get("view") == "report" and ctx.get("report"):
		filt_note = f" with active filters: {json.dumps(ctx['filters'])}" if ctx.get("filters") else ""
		prompt += (
			f"\nThe user currently has the Report '{ctx['report']}' open{filt_note}. "
			"That is optional context (use this report/filters if they say 'this report' or 'chart this')."
		)
	elif ctx.get("view") == "dashboard" and ctx.get("dashboard"):
		prompt += (
			f"\nThe user currently has Dashboard '{ctx['dashboard']}' open. "
			"That is optional context, not a restriction on the question."
		)
	if skill and skill.get("prompt_template"):
		prompt += (
			f"\n\nActive Analytics Skill (/{skill.get('slug', '')} — {skill.get('title', '')}):\n"
			f"{skill['prompt_template']}"
		)
	return prompt


def _parse_context(context: str | None) -> dict:
	if not context:
		return {}
	if isinstance(context, dict):
		data = context
	else:
		try:
			data = json.loads(context)
		except (TypeError, json.JSONDecodeError):
			return {}
	if not isinstance(data, dict):
		return {}
	out = {
		"doctype": str(data.get("doctype") or "").strip()[:140],
		"name": str(data.get("name") or "").strip()[:140],
		"route": str(data.get("route") or "").strip()[:240],
		"view": str(data.get("view") or "").strip().lower()[:32],
		"report": str(data.get("report") or "").strip()[:140],
		"dashboard": str(data.get("dashboard") or "").strip()[:140],
	}
	raw_filters = data.get("filters")
	if isinstance(raw_filters, list) and raw_filters:
		clean_list = []
		for item in raw_filters[:10]:
			if isinstance(item, (list, tuple)) and 3 <= len(item) <= 4:
				clean_list.append([str(x)[:120] if not isinstance(x, (int, float, bool)) else x for x in item])
		if clean_list:
			out["filters"] = clean_list
	elif isinstance(raw_filters, dict) and raw_filters:
		clean_dict = {}
		for k, v in list(raw_filters.items())[:15]:
			key = str(k or "").strip()[:80]
			if not key or v in (None, "", []):
				continue
			if isinstance(v, (str, int, float, bool)):
				clean_dict[key] = str(v)[:140] if isinstance(v, str) else v
			elif isinstance(v, list):
				clean_dict[key] = [str(x)[:80] for x in v[:6]]
		if clean_dict:
			out["filters"] = clean_dict
	return out
