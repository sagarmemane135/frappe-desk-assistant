# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import json
from unittest.mock import patch

from frappe.tests.utils import FrappeTestCase

from desk_assistant.providers.base import Completion, LLMConfig, ProviderError


class TestAgentPerformance(FrappeTestCase):
	def test_compact_tool_messages_shrinks_older_preserves_recent(self):
		from desk_assistant.utils.agent import _compact_tool_messages

		big_rows = [{"name": f"DOC-{i}", "description": "x" * 200} for i in range(40)]
		old_payload = json.dumps({"doctype": "ToDo", "rows": big_rows})
		recent_payload = json.dumps({"doctype": "Sales Invoice", "rows": big_rows})

		messages = [
			{"role": "user", "content": "hi"},
			{"role": "tool", "name": "query", "content": old_payload},
			{"role": "tool", "name": "query", "content": old_payload},
			{"role": "tool", "name": "query", "content": recent_payload},
		]
		_compact_tool_messages(messages, budget=12000, keep_recent=1)

		# Most recent tool message is untouched
		self.assertEqual(messages[3]["content"], recent_payload)
		# Older tool messages were compacted with metadata + sample rows preserved
		old_parsed = json.loads(messages[1]["content"])
		self.assertTrue(old_parsed.get("compacted"))
		self.assertEqual(old_parsed.get("doctype"), "ToDo")
		self.assertEqual(old_parsed.get("row_count"), 40)
		self.assertEqual(len(old_parsed.get("sample_rows") or []), 3)

	def test_cap_strips_empty_row_keys_before_dropping_rows(self):
		from desk_assistant.tools.runner import _cap

		rows = [
			{"name": f"R-{i}", "a": None, "b": "", "c": None, "d": "", "e": None, "f": "", "val": i}
			for i in range(250)
		]
		capped = _cap({"doctype": "ToDo", "rows": rows})
		# Stripping empty keys keeps all 250 rows under 16KB without truncating!
		self.assertEqual(len(capped["rows"]), 250)
		self.assertNotIn("a", capped["rows"][0])
		self.assertEqual(capped["rows"][0]["val"], 0)

	def test_in_turn_duplicate_tool_call_deduped_and_token_limit_recovered(self):
		from desk_assistant.utils.agent import run_agent

		cfg = LLMConfig(
			provider="openai",
			model="mock-model",
			api_key="k",
			base_url="",
			max_tokens=512,
			source="user",
		)
		call_count = {"llm": 0, "tool": 0}

		def fake_llm(c, msgs, system=None, tools=None):
			call_count["llm"] += 1
			if call_count["llm"] == 1:
				return Completion(
					text="",
					tool_calls=[{"id": "1", "name": "get_me", "arguments": {}}],
				)
			if call_count["llm"] == 2:
				# Model repeats exact same tool call
				return Completion(
					text="",
					tool_calls=[{"id": "2", "name": "get_me", "arguments": {}}],
				)
			if call_count["llm"] == 3:
				# Simulate reasoning model hitting max_tokens after multi-round tools
				raise ProviderError("The model ran out of tokens before answering.")
			# Recovery call: tools must be None and max_tokens bumped
			self.assertIsNone(tools)
			self.assertGreater(c.max_tokens, 512)
			return Completion(text="Recovered final answer.")

		def fake_tool(name, args):
			call_count["tool"] += 1
			return {"user": "Administrator"}

		with (
			patch("desk_assistant.utils.agent.complete_chat", side_effect=fake_llm),
			patch("desk_assistant.utils.agent.run_tool", side_effect=fake_tool),
		):
			out = run_agent(cfg, "Who am I?", system="sys", use_tools=True)

		self.assertEqual(out["text"], "Recovered final answer.")
		# Identical second get_me call was deduplicated in-turn!
		self.assertEqual(call_count["tool"], 1)
