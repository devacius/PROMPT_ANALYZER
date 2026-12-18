import json
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from main import app
from token_utils import count_tokens_with_overflow

FIXTURE = json.loads((Path(__file__).resolve().parents[2] /
    "frontend/src/fixtures/prompt-budget.json").read_text(encoding="utf-8"))


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def analyze(self, payload):
        reply = self.client.post("/api/tokenize", json={"model": "gpt-4o", **payload})
        self.assertEqual(reply.status_code, 200, reply.text)
        return reply.json()

    def test_sample_tracks_only_changed_retrieval_section(self):
        before, after = [self.analyze(FIXTURE[key] | {"framing_tokens": 12})
                         for key in ("before", "after")]
        self.assertGreater(after["counts"]["retrieval"], before["counts"]["retrieval"])
        for key in ("prompt", "tools", "framing"):
            self.assertEqual(before["counts"][key], after["counts"][key])
        self.assertEqual(after["token_count"], sum(after["counts"].values()))
        self.assertGreater(after["input_cost_usd"], before["input_cost_usd"])

    def test_reserving_output_can_cross_the_boundary(self):
        kwargs = dict(prompt="one two three", model="gpt-3.5-turbo", framing_tokens=4090)
        self.assertGreater(count_tokens_with_overflow(**kwargs)["headroom"], 0)
        result = count_tokens_with_overflow(**kwargs, reserve_output=5)
        self.assertEqual(result["headroom"], -2)
        self.assertEqual(result["overflow_token_count"], 2)
        self.assertEqual(result["overflow_text"], " two three")

    def test_unicode_overflow_is_decoded_as_a_batch(self):
        result = count_tokens_with_overflow(
            "前 😀 नमस्ते", "gpt-3.5-turbo", framing_tokens=4096,
        )
        self.assertEqual(result["overflow_text"], "前 😀 नमस्ते")

    def test_partial_unicode_at_cut_is_labeled(self):
        result = count_tokens_with_overflow("🙂", "gpt-3.5-turbo", framing_tokens=4095)
        self.assertNotIn("\ufffd", result["overflow_text"] or "")
        self.assertTrue(result["overflow_sections"]["prompt"]["partial_character_omitted"])

    def test_proxy_role_is_explicit_and_cost_missing(self):
        result = self.analyze({"model": "claude-3-sonnet", "prompt": "test"})
        self.assertEqual(result["count_method"], "proxy")
        self.assertIsNone(result["input_cost_usd"])

    def test_models_endpoint_matches_analyzer(self):
        catalog = self.client.get("/api/models").json()
        result = self.analyze({"prompt": "<|endoftext|>"})
        self.assertEqual(result["catalog_version"], catalog["version"])
        self.assertEqual(result["context_window"], catalog["models"]["gpt-4o"]["context_window"])

    def test_invalid_inputs_return_422(self):
        for payload in ({"model": "does-not-exist"}, {"tools": "["},
                        {"reserve_output": 16385}, {"framing_tokens": -1}):
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post("/api/tokenize", json={
                    "prompt": "test", "model": "gpt-4o", **payload
                }).status_code, 422)


if __name__ == "__main__":
    unittest.main()
