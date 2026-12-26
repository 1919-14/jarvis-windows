"""Custom OpenAI-compatible provider (Settings ▸ API Keys ▸ Custom provider).

Covers config persistence, model routing and the OpenAI request shape. No network.
"""

import asyncio
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from llm import groq_bridge as gb
from llm import model_discovery
from llm import quota


class CustomProviderTests(unittest.TestCase):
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

    def _with_custom(self, base="https://api.tokenrouter.com/v1", model="vendor/model", key="sk-test"):
        gb._config["custom_base_url"] = base
        gb._config["custom_model"] = model
        gb._extra_keys[gb.CUSTOM_PROVIDER] = [key] if key else []

    def test_base_url_is_normalised(self):
        gb._config["custom_base_url"] = "api.tokenrouter.com/v1/"
        self.assertEqual(gb._custom_base_url(), "https://api.tokenrouter.com/v1")
        gb._config["custom_base_url"] = "http://localhost:1234/v1/"
        self.assertEqual(gb._custom_base_url(), "http://localhost:1234/v1")
        gb._config["custom_base_url"] = "  "
        self.assertEqual(gb._custom_base_url(), "")

    def test_routing_and_prerequisites(self):
        self._with_custom()
        ref = "custom:vendor/model"
        self.assertEqual(gb.split_model(ref), ("custom", "vendor/model"))
        self.assertEqual(gb._provider_for(ref), "custom")
        self.assertEqual(gb._keys_for("custom"), ["sk-test"])
        self.assertEqual(gb._key_for(ref), "sk-test")
        self.assertTrue(gb._custom_ready())
        self.assertTrue(gb.has_llm_credentials())
        # A base URL is required before the custom key counts as a route.
        gb._config["custom_base_url"] = ""
        self.assertEqual(gb._keys_for("custom"), [])
        self.assertFalse(gb._custom_ready())

    def test_openai_request_uses_custom_base_and_model(self):
        self._with_custom(base="https://api.tokenrouter.com/v1/",
                          model="deepseek/deepseek-v4.1-flash-1214-free")
        route = quota.Route("custom", "custom:deepseek/deepseek-v4.1-flash-1214-free", 0)
        url, headers, payload = gb._openai_request(
            route, [{"role": "user", "content": "hi"}], 256, 0.2, False)
        self.assertEqual(url, "https://api.tokenrouter.com/v1/chat/completions")
        self.assertEqual(headers["Authorization"], "Bearer sk-test")
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertEqual(payload["model"], "deepseek/deepseek-v4.1-flash-1214-free")
        self.assertEqual(payload["max_tokens"], 256)
        self.assertEqual(payload["messages"], [{"role": "user", "content": "hi"}])
        self.assertFalse(payload["stream"])

    def test_missing_base_url_raises_route_error(self):
        self._with_custom(base="")
        route = quota.Route("custom", "custom:vendor/model", 0)
        with self.assertRaises(gb.RouteError):
            gb._openai_request(route, [], 32, 0.0, False)

    def test_set_api_keys_persists_custom_config_and_selects_model(self):
        gb._config["custom_base_url"] = ""
        gb._config["custom_model"] = ""
        gb._config["model_override"] = "auto"
        gb._selected_model = "auto"
        gb._api_key = ""
        gb._gemini_key = ""
        gb._groq_keys = []
        gb._gemini_keys = []
        gb._extra_keys = {p: [] for p in gb.PREFIXED_PROVIDERS}
        stored = {}

        def fake_set_many(updates):
            stored.update({k: v for k, v in updates.items() if v})
            return stored

        def fake_get_list(name):
            v = stored.get(name) or ""
            return [v] if v else []

        with mock.patch.object(gb.app_secrets, "set_many", side_effect=fake_set_many), \
                mock.patch.object(gb.app_secrets, "get_list", side_effect=fake_get_list), \
                mock.patch.object(gb.quota, "clear", lambda: None):
            gb.set_api_keys({
                "custom_base_url": "api.tokenrouter.com/v1/",
                "custom_model": "custom:deepseek/deepseek-v4.1-flash-1214-free",
                "custom_api_key": "sk-custom",
            })

        self.assertEqual(gb._custom_base_url(), "https://api.tokenrouter.com/v1")
        self.assertEqual(gb._custom_model(), "deepseek/deepseek-v4.1-flash-1214-free")
        self.assertEqual(gb._extra_keys["custom"], ["sk-custom"])
        self.assertEqual(gb._selected_model, "custom:deepseek/deepseek-v4.1-flash-1214-free")
        self.assertEqual(gb._config["model_override"], "custom:deepseek/deepseek-v4.1-flash-1214-free")
        saved = json.loads((Path(self.tmp.name) / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["custom_base_url"], "https://api.tokenrouter.com/v1")
        self.assertEqual(saved["custom_model"], "deepseek/deepseek-v4.1-flash-1214-free")
        # The key itself is never written to config.json.
        self.assertNotIn("custom_api_key", saved)

    def test_discovery_lists_custom_model_group(self):
        self._with_custom()
        gb._api_key = ""
        gb._gemini_key = ""
        gb._groq_keys = []
        gb._gemini_keys = []
        for p in gb.PREFIXED_PROVIDERS:
            if p != gb.CUSTOM_PROVIDER:
                gb._extra_keys[p] = []
        old_cache = dict(model_discovery._cache)
        self.addCleanup(lambda: model_discovery._cache.update(old_cache))
        with mock.patch.object(gb, "_ollama_url", lambda: ""), \
                mock.patch("llm.vertex_auth.enabled", lambda: False):
            groups = asyncio.run(model_discovery.refresh(force=True))
        custom = [g for g in groups if g["label"].startswith("Custom (")]
        self.assertEqual(len(custom), 1)
        self.assertIn("api.tokenrouter.com", custom[0]["label"])
        self.assertEqual(custom[0]["opts"],
                         [{"value": "custom:vendor/model", "label": "vendor/model"}])


if __name__ == "__main__":
    unittest.main()
