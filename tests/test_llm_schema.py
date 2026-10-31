"""LLM stage without network: schema validation, cache, retry and error isolation."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from json import loads as json_loads
from pathlib import Path

import pandas as pd

from src import llm
from src.paths import PROJECT_ROOT
from src.utils.text import PREDICTION_COLUMNS
from tests.test_baseline import make_project


class FakeResponse:
    def __init__(self, status_code=200, payload=None, headers=None):
        self.status_code = status_code
        self._payload = payload or {}
        self.headers = headers or {}
        self.text = json.dumps(self._payload)

    def json(self):
        return self._payload


def gemini_payload(results):
    return {
        "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps({"results": results})}]}}],
        "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 20},
        "modelVersion": "gemini-test-001",
    }


def answer(review_id, sentiment="positive", positive=("host",), negative=()):
    return {"review_id": review_id, "sentiment": sentiment, "language": "en",
            "positive_aspects": list(positive), "negative_aspects": list(negative)}


class FakeSession:
    """Answers each request from a handler that receives the review IDs in the prompt."""

    def __init__(self, handler):
        self.handler = handler
        self.requests = []

    def post(self, url, headers, json, timeout):
        prompt = json["contents"][0]["parts"][0]["text"]
        reviews = json_loads(prompt[prompt.rindex("\n["):])
        ids = [item["review_id"] for item in reviews]
        self.requests.append({"url": url, "headers": headers, "ids": ids, "body": json})
        return self.handler(ids, len(self.requests))


class LlmTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.texts = {str(index): f"Review number {index}, great host." for index in range(1, 6)}
        self.paths, self.config = make_project(self.root, self.texts, set(self.texts), {"1"})
        self.paths.prompts_dir.mkdir()
        shutil.copy(PROJECT_ROOT / "prompts/review_extraction_v1.md", self.paths.prompts_dir)
        self.config["llm"].update({"batch_size": 3, "requests_per_minute": 6000, "max_retries": 2})
        self.settings = llm.llm_settings(self.config)

    def client(self, handler):
        session = FakeSession(handler)
        client = llm.GeminiClient("secret-key", self.settings, session=session, sleep=lambda seconds: None)
        return client, session

    def predictions(self):
        return pd.read_csv(self.paths.llm_predictions_file, dtype=str, keep_default_na=False)

    def test_validate_result_normalizes_and_rejects_bad_values(self) -> None:
        result = llm.validate_result(answer("1", "Mixed", positive=["noise", "host"], negative=["noise"]))
        self.assertEqual(result, {"sentiment": "mixed", "language": "en",
                                  "positive_aspects": "host", "negative_aspects": "noise"})
        for bad in (answer("1", "neutral"), answer("1", positive=["wifi"]), {"review_id": "1"}):
            with self.assertRaises(ValueError):
                llm.validate_result(bad)

    def test_request_uses_json_schema_and_header_key(self) -> None:
        client, session = self.client(lambda ids, n: FakeResponse(payload=gemini_payload([answer(i) for i in ids])))
        llm.run(self.config, self.paths, client=client)
        request = session.requests[0]
        self.assertEqual(request["headers"]["x-goog-api-key"], "secret-key")
        self.assertNotIn("secret-key", request["url"])
        generation = request["body"]["generationConfig"]
        self.assertEqual(generation["responseMimeType"], "application/json")
        self.assertEqual(generation["temperature"], 0.0)
        self.assertIn("results", generation["responseSchema"]["properties"])

    def test_run_writes_predictions_cache_and_cost_without_key(self) -> None:
        client, session = self.client(lambda ids, n: FakeResponse(payload=gemini_payload([answer(i) for i in ids])))
        llm.run(self.config, self.paths, client=client)

        output = self.predictions()
        self.assertEqual(output.columns.tolist()[:len(PREDICTION_COLUMNS)], PREDICTION_COLUMNS)
        self.assertEqual(len(output), 5)
        self.assertTrue(output["status"].eq("ok").all())
        self.assertTrue(output["model"].eq("gemini-test-001").all())
        self.assertEqual(len(session.requests), 2)  # 5 reviews in batches of 3

        cache_text = (self.root / "data/processed/llm_cache.jsonl").read_text(encoding="utf-8")
        self.assertEqual(len(cache_text.splitlines()), 5)
        self.assertNotIn("secret-key", cache_text)
        cost = pd.read_csv(llm.cost_estimate_file(self.paths))
        self.assertEqual(int(cost.loc[0, "input_tokens"]), 200)
        self.assertGreater(cost.loc[0, "estimated_cost_usd"], 0)

    def test_second_run_and_cache_only_do_not_call_api(self) -> None:
        client, _ = self.client(lambda ids, n: FakeResponse(payload=gemini_payload([answer(i) for i in ids])))
        llm.run(self.config, self.paths, client=client)

        unused, session = self.client(lambda ids, n: self.fail("API không được gọi lại"))
        llm.run(self.config, self.paths, client=unused)
        llm.run(self.config, self.paths, cache_only=True)
        self.assertEqual(session.requests, [])
        self.assertTrue(self.predictions()["status"].eq("ok").all())

    def test_cache_only_without_cache_fails(self) -> None:
        with self.assertRaises(RuntimeError):
            llm.run(self.config, self.paths, cache_only=True)

    def test_one_bad_review_does_not_break_the_batch(self) -> None:
        def handler(ids, n):
            return FakeResponse(payload=gemini_payload(
                [answer(i, "neutral") if i == "2" else answer(i) for i in ids]))

        client, session = self.client(handler)
        llm.run(self.config, self.paths, client=client)
        output = self.predictions().set_index("review_id")
        self.assertEqual(output.loc["2", "status"], "error")
        self.assertIn("sentiment", output.loc["2", "error"])
        self.assertEqual(int(output["status"].eq("ok").sum()), 4)
        self.assertIn(["2"], [request["ids"] for request in session.requests])  # retried alone

    def test_retry_after_rate_limit_then_success(self) -> None:
        def handler(ids, n):
            if n == 1:
                return FakeResponse(429, headers={"Retry-After": "1"})
            return FakeResponse(payload=gemini_payload([answer(i) for i in ids]))

        client, session = self.client(handler)
        llm.run(self.config, self.paths, client=client)
        self.assertEqual(session.requests[0]["ids"], session.requests[1]["ids"])
        self.assertTrue(self.predictions()["status"].eq("ok").all())

    def test_exhausted_quota_saves_progress_and_stops(self) -> None:
        def handler(ids, n):
            if n == 1:
                return FakeResponse(payload=gemini_payload([answer(i) for i in ids]))
            return FakeResponse(429, payload={"error": {"message": "Quota exceeded", "details": [
                {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "3s"}]}})

        client, session = self.client(handler)
        with self.assertRaisesRegex(RuntimeError, "Quota exceeded"):
            llm.run(self.config, self.paths, client=client)
        output = self.predictions()
        self.assertEqual(int(output["status"].eq("ok").sum()), 3)  # first batch kept
        self.assertEqual(len(session.requests), 1 + 3)  # no per-review retries after quota

    def test_overloaded_server_stops_without_per_review_retries(self) -> None:
        def handler(ids, n):
            if n == 1:
                return FakeResponse(payload=gemini_payload([answer(i) for i in ids]))
            return FakeResponse(503, payload={"error": {"message": "high demand"}})

        client, session = self.client(handler)
        with self.assertRaisesRegex(RuntimeError, "quá tải"):
            llm.run(self.config, self.paths, client=client)
        self.assertEqual(int(self.predictions()["status"].eq("ok").sum()), 3)
        self.assertEqual(len(session.requests), 1 + 3)  # one batch of 2 left, 3 attempts, no splitting

    def test_invalid_key_stops_the_run(self) -> None:
        client, _ = self.client(lambda ids, n: FakeResponse(403))
        with self.assertRaises(llm.LLMFatalError):
            llm.run(self.config, self.paths, client=client)

    def test_changed_prompt_invalidates_cache(self) -> None:
        client, _ = self.client(lambda ids, n: FakeResponse(payload=gemini_payload([answer(i) for i in ids])))
        llm.run(self.config, self.paths, client=client)
        prompt = self.paths.prompts_dir / "review_extraction_v1.md"
        prompt.write_text(prompt.read_text(encoding="utf-8") + "\nExtra rule.", encoding="utf-8")
        # No cached answer matches the new prompt hash, so cache-only must fail loudly.
        with self.assertRaises(RuntimeError):
            llm.run(self.config, self.paths, cache_only=True)


if __name__ == "__main__":
    unittest.main()
