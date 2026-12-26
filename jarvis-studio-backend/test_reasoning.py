"""Reasoning/thinking handling: streamed separately, shown collapsibly, never spoken.

No network. Tag literals are built with escapes so they survive every toolchain.
"""

import asyncio
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from llm import gemini_bridge as gem
from llm import groq_bridge as gb
from llm import quota
from llm import reasoning

O = "\x3c"
C = "\x3e"
THINK_OPEN = O + "think" + C
THINK_CLOSE = O + "/think" + C
THINKING_OPEN = O + "thinking" + C
THINKING_CLOSE = O + "/thinking" + C


class ThinkTagFilterTests(unittest.TestCase):
    def test_plain_content_passes_through(self):
        f = reasoning.ThinkTagFilter()
        self.assertEqual(f.feed("Hello"), ("", "Hello"))
        self.assertEqual(f.feed(" world"), ("", " world"))
        self.assertEqual(f.flush(), ("", ""))

    def test_inline_think_block_split_across_chunks(self):
        f = reasoning.ThinkTagFilter()
        chunks = ["Let me ", O + "thi", "nk" + C + "first ", "step" + O + "/th",
                  "ink" + C + "Final ", "answer."]
        th, co = "", ""
        for ch in chunks:
            a, b = f.feed(ch)
            th += a
            co += b
        a, b = f.flush()
        th += a
        co += b
        self.assertEqual(th, "first step")
        self.assertEqual(co, "Let me Final answer.")

    def test_thinking_tag_variant(self):
        thinking, answer = reasoning.split_inline_thinking(
            THINKING_OPEN + "plan A\nplan B" + THINKING_CLOSE + "\nThe answer is 42.")
        self.assertEqual(thinking, "plan A\nplan B")
        self.assertEqual(answer, "\nThe answer is 42.")

    def test_unclosed_think_stays_reasoning(self):
        f = reasoning.ThinkTagFilter()
        t1, c1 = f.feed(THINK_OPEN + " still going")
        t2, c2 = f.flush()
        self.assertEqual(t1 + t2, " still going")
        self.assertEqual(c1 + c2, "")

    def test_delta_reasoning_fields(self):
        self.assertEqual(reasoning.delta_reasoning({"reasoning_content": "abc"}), "abc")
        self.assertEqual(reasoning.delta_reasoning({"reasoning": "xyz"}), "xyz")
        self.assertEqual(reasoning.delta_reasoning(
            {"reasoning_details": [{"text": "one"}, {"summary": "two"}]}), "onetwo")
        self.assertEqual(reasoning.delta_reasoning({"content": "no"}), "")


class GeminiThoughtPartsTests(unittest.TestCase):
    def test_extract_text_skips_thought_parts(self):
        data = {"candidates": [{"content": {"parts": [
            {"text": "secret plan", "thought": True},
            {"text": "Visible answer"},
        ]}}]}
        self.assertEqual(gem._extract_text(data), "Visible answer")
        self.assertEqual(gem._extract_thinking(data), "secret plan")


class CustomReasoningEffortTests(unittest.TestCase):
    def setUp(self):
        self._config = copy.deepcopy(gb._config)
        self._extra = copy.deepcopy(gb._extra_keys)
        self._selected = gb._selected_model
        self._api_key = gb._api_key
        self._gemini_key = gb._gemini_key
        self._groq_keys = list(gb._groq_keys)
        self._gemini_keys = list(gb._gemini_keys)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(gb, "CONFIG_PATH", Path(self.tmp.name) / "config.json")
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        gb._config = self._config
        gb._extra_keys = self._extra
        gb._selected_model = self._selected
        gb._api_key = self._api_key
        gb._gemini_key = self._gemini_key
        gb._groq_keys = self._groq_keys
        gb._gemini_keys = self._gemini_keys

    def _route(self, model="deepseek/deepseek-v4.1-flash-1214-free"):
        gb._config["custom_base_url"] = "https://api.tokenrouter.com/v1"
        gb._config["custom_model"] = model
        gb._extra_keys[gb.CUSTOM_PROVIDER] = ["sk-test"]
        return quota.Route("custom", f"custom:{model}", 0)

    def test_deepseek_defaults_to_high(self):
        gb._config["custom_reasoning_effort"] = ""
        route = self._route()
        self.assertEqual(gb._custom_reasoning_effort(), "high")
        _, _, payload = gb._openai_request(route, [], 64, 0.2, False)
        self.assertEqual(payload["reasoning_effort"], "high")

    def test_plain_custom_model_auto_off_omits_field(self):
        gb._config["custom_reasoning_effort"] = ""
        route = self._route("meta-llama/llama-3.1-8b-instruct")
        self.assertEqual(gb._custom_reasoning_effort(), "off")
        _, _, payload = gb._openai_request(route, [], 64, 0.2, False)
        self.assertNotIn("reasoning_effort", payload)

    def test_explicit_effort_levels(self):
        route = self._route()
        for level in ("low", "medium", "high"):
            gb._config["custom_reasoning_effort"] = level
            _, _, payload = gb._openai_request(route, [], 64, 0.2, False)
            self.assertEqual(payload["reasoning_effort"], level)
        gb._config["custom_reasoning_effort"] = "off"
        _, _, payload = gb._openai_request(route, [], 64, 0.2, False)
        self.assertEqual(payload["reasoning_effort"], "none")

    def test_set_api_keys_persists_reasoning_effort(self):
        stored = {}

        def fake_set_many(updates):
            stored.update(updates)
            return stored

        def fake_get_list(name):
            v = stored.get(name) or ""
            return [v] if v else []

        with mock.patch.object(gb.app_secrets, "set_many", side_effect=fake_set_many), \
                mock.patch.object(gb.app_secrets, "get_list", side_effect=fake_get_list), \
                mock.patch.object(gb.quota, "clear", lambda: None):
            gb.set_api_keys({
                "custom_base_url": "https://api.tokenrouter.com/v1",
                "custom_model": "deepseek/deepseek-v4.1-flash-1214-free",
                "custom_api_key": "sk-test",
                "custom_reasoning_effort": "medium",
            })
        self.assertEqual(gb._config["custom_reasoning_effort"], "medium")
        saved = json.loads((Path(self.tmp.name) / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["custom_reasoning_effort"], "medium")

    def test_stream_route_separates_reasoning_from_answer(self):
        """DeepSeek-style reasoning_content and inline think tags never enter content."""
        gb._config["custom_base_url"] = "https://api.tokenrouter.com/v1"
        gb._config["custom_model"] = "deepseek/deepseek-v4.1-flash-1214-free"
        gb._config["custom_reasoning_effort"] = "high"
        gb._extra_keys[gb.CUSTOM_PROVIDER] = ["sk-test"]
        route = quota.Route("custom", "custom:deepseek/deepseek-v4.1-flash-1214-free", 0)

        chunks = [
            {"choices": [{"delta": {"reasoning_content": "Let me think. "}}]},
            {"choices": [{"delta": {"reasoning_content": "Done."}}]},
            {"choices": [{"delta": {"content": THINK_OPEN + "inline thought" + THINK_CLOSE}}]},
            {"choices": [{"delta": {"content": "Final "}}]},
            {"choices": [{"delta": {"content": "answer."}}]},
        ]

        class FakeResp:
            status_code = 200
            headers = {}

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def aiter_lines(self):
                for c in chunks:
                    yield "data: " + json.dumps(c)
                yield "data: [DONE]"

            async def aread(self):
                return b""

        class FakeClient:
            def stream(self, *a, **kw):
                return FakeResp()

        thought_chunks = []

        async def on_thinking(chunk):
            thought_chunks.append(chunk)

        async def run():
            out = []
            async for delta, full in gb._stream_route(
                    route, [{"role": "user", "content": "hi"}], 64, 0.2,
                    "hi", False, None, on_thinking=on_thinking):
                out.append((delta, full))
            return out

        with mock.patch.object(gb, "_client", lambda: FakeClient()), \
                mock.patch.object(gb.quota, "on_success", lambda r: None), \
                mock.patch.object(gb.quota, "note_response", lambda *a, **kw: None):
            out = asyncio.run(run())

        self.assertEqual("".join(thought_chunks), "Let me think. Done.inline thought")
        self.assertEqual([d for d, _ in out], ["Final ", "answer."])
        self.assertEqual(out[-1][1], "Final answer.")


if __name__ == "__main__":
    unittest.main()
