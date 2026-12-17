# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import json
import time

from desk_assistant.utils.audit import log_tool
from desk_assistant.providers import complete_chat, complete_chat_iter
from desk_assistant.providers.base import Completion, LLMConfig
from desk_assistant.tools.guard import max_tool_rounds
from desk_assistant.tools.runner import SCHEMAS, run_tool

LIMIT_MESSAGE = "I reached the lookup limit. Ask a narrower question, or try again."
REPETITION_NOTE = "\n\n*(Stopped repetitive output from this model — try Retry or switch to another model.)*"


def run_agent(
	config: LLMConfig,
	user_text: str,
	system: str | None,
	use_tools: bool = True,
	history: list | None = None,
	session: str | None = None,
	on_event=None,
	images: list[dict] | None = None,
) -> dict:
	result = {
		"text": "",
		"provider": config.provider,
		"model": config.model,
		"token_in": 0,
		"token_out": 0,
		"tool_rows": [],
		"tools": [],
	}
	for event in iter_agent(
		config,
		user_text,
		system,
		use_tools=use_tools,
		history=history,
		session=session,
		stream=bool(on_event),
		images=images,
	):
		if on_event:
			on_event(event)
		if event.get("type") == "done":
			result = event["result"]
	return result


def iter_agent(
	config: LLMConfig,
	user_text: str,
	system: str | None,
	use_tools: bool = True,
	history: list | None = None,
	session: str | None = None,
	stream: bool = False,
	images: list[dict] | None = None,
):
	messages = _clean_history(history)
	user_msg: dict = {"role": "user", "content": user_text}
	if images:
		user_msg["images"] = images
	messages.append(user_msg)
	tools = SCHEMAS if use_tools else None
	rounds = max_tool_rounds() if use_tools else 0
	token_in = token_out = 0
	text = ""
	logged = []
	traces = []

	for step in range(rounds + 1):
		round_tools = tools if step < rounds else None
		result = None
		if stream:
			# Stream every round. The first call still offers tools, so a text
			# answer (no tool_calls) must not wait for the "last" round.
			round_buf: list[str] = []
			loop_aborted = False
			gen = complete_chat_iter(config, messages, system=system, tools=round_tools)
			try:
				for item in gen:
					if isinstance(item, Completion):
						result = item
					elif item:
						round_buf.append(item)
						joined = "".join(round_buf)
						if _has_repetition_loop(joined):
							loop_aborted = True
							cleaned = _trim_repetition_tail(joined) + REPETITION_NOTE
							result = Completion(text=cleaned)
							yield {"type": "delta", "text": REPETITION_NOTE}
							break
						yield {"type": "delta", "text": item}
			finally:
				if loop_aborted and hasattr(gen, "close"):
					try:
						gen.close()
					except Exception:
						pass
		else:
			result = complete_chat(config, messages, system=system, tools=round_tools)
			if result and result.text and _has_repetition_loop(result.text):
				result = Completion(
					text=_trim_repetition_tail(result.text) + REPETITION_NOTE,
					token_in=result.token_in,
					token_out=result.token_out,
					tool_calls=result.tool_calls,
					vendor_content=result.vendor_content,
				)
		if result is None:
			break
		token_in += result.token_in
		token_out += result.token_out
		text = (result.text or "").strip()
		calls = [c for c in (result.tool_calls or []) if c.get("name")]
		if not calls or round_tools is None:
			break
		messages.append(
			{
				"role": "assistant",
				"content": result.text or "",
				"tool_calls": calls,
				"vendor_content": result.vendor_content,
			}
		)
		for idx_in_round, call in enumerate(calls):
			tool_name = call.get("name") or "lookup"
			call_id = call.get("id") or f"call_{step}_{idx_in_round}_{tool_name}"
			safe_args = _safe_tool_args(call.get("arguments"))
			label = _tool_label(tool_name, safe_args)
			started = time.monotonic()
			if stream:
				yield {
					"type": "tool_start",
					"id": call_id,
					"tool": tool_name,
					"label": label,
					"args": safe_args,
				}
				yield {"type": "status", "text": f"Running {label}…"}
			payload = run_tool(tool_name, call.get("arguments"))
			duration_ms = int((time.monotonic() - started) * 1000)
			if session:
				log_tool(
					session,
					tool_name,
					call.get("arguments"),
					payload,
					duration_ms=duration_ms,
					token_in=result.token_in,
					token_out=result.token_out,
				)
			summary, err_str = _tool_outcome(tool_name, payload)
			trace = {
				"id": call_id,
				"tool": tool_name,
				"label": label,
				"args": safe_args,
				"summary": summary,
				"duration_ms": duration_ms,
				"error": err_str,
			}
			traces.append(trace)
			payload_json = json.dumps(payload, default=str)
			tool_row = {
				"tool_name": tool_name,
				"tool_payload": payload,
				"summary": f"{label}: {summary}" if summary else label,
				"trace": trace,
			}
			logged.append(tool_row)
			if stream:
				yield {"type": "tool_end", **trace}
				yield {"type": "tool_logged", "row": tool_row}
			messages.append(
				{
					"role": "tool",
					"tool_call_id": call.get("id") or "",
					"name": tool_name,
					"content": payload_json,
				}
			)

	if not text:
		text = LIMIT_MESSAGE if use_tools else ""
		if stream and text:
			yield {"type": "delta", "text": text}
	yield {
		"type": "done",
		"result": {
			"text": text,
			"provider": config.provider,
			"model": config.model,
			"token_in": token_in,
			"token_out": token_out,
			"tool_rows": logged,
			"tools": traces,
		},
	}


def _safe_tool_args(arguments) -> dict:
	if isinstance(arguments, str):
		try:
			arguments = json.loads(arguments)
		except json.JSONDecodeError:
			return {}
	if not isinstance(arguments, dict):
		return {}
	clean = {k: v for k, v in arguments.items() if k not in ("api_key", "password")}
	if len(json.dumps(clean, default=str)) <= 1200:
		return clean
	return {k: str(v)[:160] for k, v in list(clean.items())[:10]}


def _tool_label(tool_name: str, args: dict) -> str:
	target = (
		args.get("doctype")
		or args.get("report")
		or args.get("report_name")
		or args.get("query")
		or args.get("keyword")
		or ""
	)
	target = str(target).strip()
	if tool_name == "get_doc" and target and args.get("name"):
		return f"{tool_name} · {target} ({args.get('name')})"
	if tool_name == "aggregate" and target and args.get("group_by"):
		return f"{tool_name} · {target} by {args.get('group_by')}"
	if target:
		return f"{tool_name} · {target}"
	return tool_name


def _tool_outcome(tool_name: str, payload) -> tuple[str, str]:
	if not isinstance(payload, dict):
		return ("done", "")
	if payload.get("error"):
		err = str(payload.get("error"))[:120]
		msg = str(payload.get("message") or "").strip()[:140]
		return (f"{err}: {msg}" if msg else err, err)
	if isinstance(payload.get("rows"), list):
		n = len(payload["rows"])
		suffix = "+" if payload.get("truncated") else ""
		return (f"{n}{suffix} row{'s' if n != 1 else ''}", "")
	if tool_name == "discover":
		parts = []
		if isinstance(payload.get("doctypes"), list):
			parts.append(f"{len(payload['doctypes'])} DocTypes")
		if isinstance(payload.get("reports"), list):
			parts.append(f"{len(payload['reports'])} reports")
		return (", ".join(parts) or "0 matches", "")
	if tool_name == "get_meta" and isinstance(payload.get("fields"), list):
		return (f"{len(payload['fields'])} fields", "")
	if tool_name == "get_doc" and payload.get("name"):
		return (f"loaded {payload['name']}", "")
	if tool_name == "get_me" and payload.get("user"):
		return (str(payload["user"]), "")
	return ("done", "")


def _has_repetition_loop(text: str) -> bool:
	"""Detect runaway LLM repetition loops (same 45+ char block repeated 3+ times consecutively)."""
	if not text or len(text) < 220:
		return False
	tail = text[-1200:]
	# Check paragraph-level consecutive repeats first
	paras = [p.strip() for p in tail.split("\n\n") if len(p.strip()) >= 45]
	if len(paras) >= 3 and paras[-1] == paras[-2] == paras[-3]:
		return True
	# Check exact repeating suffix window (e.g. single-line sentence loops without blank lines)
	trimmed = tail.strip()
	n = len(trimmed)
	for span in range(45, min(260, n // 3) + 1):
		chunk = trimmed[-span:]
		if trimmed.endswith(chunk * 3):
			return True
	return False


def _trim_repetition_tail(text: str) -> str:
	"""Collapse trailing repeated blocks down to a single clean occurrence."""
	paras = text.split("\n\n")
	while len(paras) >= 2 and len(paras[-1].strip()) >= 45 and paras[-1].strip() == paras[-2].strip():
		paras.pop()
	out = "\n\n".join(paras).strip()
	for span in range(45, min(260, len(out) // 2) + 1):
		chunk = out[-span:]
		while len(out) >= span * 2 and out.endswith(chunk * 2):
			out = out[:-span].rstrip()
	return out


def _clean_history(history) -> list[dict]:
	out = []
	for item in history or []:
		if not isinstance(item, dict):
			continue
		role = item.get("role")
		if role not in ("user", "assistant"):
			continue
		content = str(item.get("content") or "").strip()[:8000]
		images = item.get("images") if role == "user" and isinstance(item.get("images"), list) else None
		if not content and not images:
			continue
		if out and out[-1]["role"] == role == "user" and not images and not out[-1].get("images"):
			out[-1]["content"] = f"{out[-1]['content']}\n\n{content}"[:8000]
		else:
			entry: dict = {"role": role, "content": content}
			if images:
				entry["images"] = images
			out.append(entry)
	return out[-20:]
