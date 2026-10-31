"""Extract sentiment, language and aspects from the 1.000 'Mẫu LLM' reviews with Gemini.

Every successful answer is cached in ``llm_cache.jsonl`` under a key built from the
review text, model, prompt version and prompt hash, so reruns and ``--skip-llm``
never pay twice. One failing review is recorded with ``status=error`` and never
stops the rest of the batch. The API key is read from the environment only.
"""

import hashlib
import json
import logging
import os
import time
from datetime import datetime, timezone

import pandas as pd
import requests
from dotenv import load_dotenv

from src.baseline import OUTPUT_COLUMNS, load_assigned_reviews, write_csv
from src.utils.text import (
    ASPECTS,
    SENTIMENTS,
    format_aspects,
    normalize_language,
    normalize_sentiment,
    parse_aspects,
)


LOGGER = logging.getLogger(__name__)

METHOD = "llm"
API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}
FATAL_STATUS = {401, 403, 404}  # bad key or unknown model: every review would fail the same way

# Values not present in configs/rome.yaml fall back to these defaults.
DEFAULT_SETTINGS = {
    "model": "gemini-3.8-flash",
    "prompt_file": "prompts/review_extraction_v1.md",
    "temperature": 0.0,
    "thinking_budget": 0,  # Gemini 2.5 models
    "thinking_level": "low",  # Gemini 3 models; null in config to use the model default
    "batch_size": 20,
    "requests_per_minute": 10,
    "max_retries": 3,
    "timeout_seconds": 180,
    # USD per 1M tokens, only used for the cost estimate; check ai.google.dev/pricing for the model above.
    "input_price_per_million_usd": 0.30,
    "output_price_per_million_usd": 2.50,
}

COST_COLUMNS = [
    "model", "prompt_version", "reviews_total", "reviews_ok", "reviews_error",
    "api_calls", "input_tokens", "output_tokens",
    "input_price_per_million_usd", "output_price_per_million_usd",
    "estimated_cost_usd", "projected_cost_usd_all_reviews", "all_reviews",
]

_ITEM_FIELDS = ["review_id", "sentiment", "language", "positive_aspects", "negative_aspects"]
RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "results": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "review_id": {"type": "STRING"},
                    "sentiment": {"type": "STRING", "enum": list(SENTIMENTS)},
                    "language": {"type": "STRING"},
                    "positive_aspects": {"type": "ARRAY", "items": {"type": "STRING", "enum": list(ASPECTS)}},
                    "negative_aspects": {"type": "ARRAY", "items": {"type": "STRING", "enum": list(ASPECTS)}},
                },
                "required": _ITEM_FIELDS,
                "propertyOrdering": _ITEM_FIELDS,
            },
        },
    },
    "required": ["results"],
}


class LLMRequestError(RuntimeError):
    """A request failed after all retries; only the affected reviews are marked as errors."""


class LLMFatalError(RuntimeError):
    """A failure that would repeat for every review (e.g. invalid API key)."""


class LLMServerBusyError(LLMRequestError):
    """5xx or timeouts persisted through every retry: Gemini is overloaded, not the review."""


class LLMUnavailableError(RuntimeError):
    """Stop calling the API for now; cached results are kept and a rerun resumes."""


class LLMQuotaError(LLMUnavailableError):
    """HTTP 429 persisted through every retry: the quota is used up, stop and resume later."""


# Stop after this many consecutive batches fail because Gemini is overloaded.
MAX_BUSY_BATCHES = 2


def llm_settings(config):
    """Merge optional llm.* keys from the config over DEFAULT_SETTINGS."""
    llm = config.get("llm", {})
    return {key: llm.get(key, default) for key, default in DEFAULT_SETTINGS.items()}


def prompt_info(paths, settings):
    """Return (template, prompt_version, prompt_hash) for the configured prompt file."""
    prompt_path = paths.root / settings["prompt_file"]
    template = prompt_path.read_text(encoding="utf-8")
    if "{reviews_json}" not in template:
        raise ValueError(f"{prompt_path.name}: thiếu chỗ chèn {{reviews_json}}")
    digest = hashlib.sha256(template.encode("utf-8")).hexdigest()[:12]
    return template, prompt_path.stem, digest


def build_prompt(template, reviews):
    """Insert the batch as a JSON array of {review_id, text}."""
    items = [{"review_id": row.review_id, "text": row.text} for row in reviews.itertuples()]
    return template.replace("{reviews_json}", json.dumps(items, ensure_ascii=False, indent=1))


def cache_key(review_id, text, model, prompt_version, prompt_hash):
    """Key that changes whenever the text, model or prompt changes."""
    payload = json.dumps([review_id, text, model, prompt_version, prompt_hash], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def validate_result(item):
    """Normalize one model answer to the shared prediction schema or raise ValueError."""
    if not isinstance(item, dict):
        raise ValueError("kết quả không phải object JSON")
    missing = [field for field in _ITEM_FIELDS if field not in item]
    if missing:
        raise ValueError(f"thiếu trường {missing}")
    negative = parse_aspects(item["negative_aspects"])
    positive = [aspect for aspect in parse_aspects(item["positive_aspects"]) if aspect not in negative]
    return {
        "sentiment": normalize_sentiment(item["sentiment"]),
        "language": normalize_language(item["language"]),
        "positive_aspects": format_aspects(positive),
        "negative_aspects": format_aspects(negative),
    }


def load_cache(cache_path):
    """Read cache records by key; unreadable lines are skipped and counted."""
    records, broken = {}, 0
    if cache_path.is_file():
        with cache_path.open(encoding="utf-8") as stream:
            for line in stream:
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                    record["result"] = validate_result({"review_id": record["review_id"], **record["result"]})
                    records[record["cache_key"]] = record
                except (ValueError, KeyError, TypeError):
                    broken += 1
    if broken:
        LOGGER.warning("[LLM] Bỏ qua %s dòng cache hỏng trong %s", broken, cache_path.name)
    return records


class GeminiClient:
    """Minimal Gemini REST client with rate limiting and retry with backoff."""

    def __init__(self, api_key, settings, *, session=None, sleep=time.sleep, clock=time.monotonic):
        self._api_key = api_key
        self.model = settings["model"]
        self.settings = settings
        self.session = session or requests.Session()
        self.sleep = sleep
        self.clock = clock
        self.min_interval = 60.0 / float(settings["requests_per_minute"])
        self._last_request = None
        self.calls = 0

    def _wait_for_rate_limit(self):
        if self._last_request is not None:
            remaining = self.min_interval - (self.clock() - self._last_request)
            if remaining > 0:
                self.sleep(remaining)
        self._last_request = self.clock()

    def _body(self, prompt):
        generation = {
            "temperature": self.settings["temperature"],
            "responseMimeType": "application/json",
            "responseSchema": RESPONSE_SCHEMA,
        }
        if self.settings["thinking_budget"] is not None and self.model.startswith("gemini-2.5"):
            generation["thinkingConfig"] = {"thinkingBudget": self.settings["thinking_budget"]}
        elif self.settings["thinking_level"] and self.model.startswith("gemini-3"):
            generation["thinkingConfig"] = {"thinkingLevel": self.settings["thinking_level"]}
        return {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": generation}

    def generate(self, prompt):
        """Return (parsed JSON, usage dict, model_version) for one prompt."""
        url = API_URL.format(model=self.model)
        headers = {"x-goog-api-key": self._api_key, "Content-Type": "application/json"}
        last_error, last_status = "không rõ", None
        for attempt in range(int(self.settings["max_retries"]) + 1):
            if attempt:
                delay = self._backoff(attempt, last_retry_after)
                LOGGER.warning("[LLM] %s, thử lại lần %s sau %.0fs", last_error, attempt, delay)
                self.sleep(delay)
            last_retry_after = None
            self._wait_for_rate_limit()
            try:
                response = self.session.post(url, headers=headers, json=self._body(prompt),
                                             timeout=self.settings["timeout_seconds"])
            except requests.RequestException as error:
                last_error, last_status = f"{type(error).__name__}", None
                continue
            self.calls += 1
            # Google returns HTTP 400 API_KEY_INVALID for a wrong key, not only 401/403.
            if response.status_code in FATAL_STATUS or "API_KEY_INVALID" in response.text:
                raise LLMFatalError(f"Gemini từ chối request (HTTP {response.status_code}): "
                                    f"{response.text[:300]}; kiểm tra GEMINI_API_KEY và llm.model")
            if response.status_code in RETRYABLE_STATUS:
                last_status = response.status_code
                message, retry_delay = self._error_details(response)
                last_error = f"HTTP {response.status_code}" + (f": {message}" if message else "")
                last_retry_after = response.headers.get("Retry-After") or retry_delay
                continue
            if response.status_code != 200:
                raise LLMRequestError(f"HTTP {response.status_code}: {response.text[:300]}")
            return self._parse(response.json())
        if last_status == 429:
            raise LLMQuotaError(last_error)
        raise LLMServerBusyError(f"hết {self.settings['max_retries']} lần thử lại: {last_error}")

    @staticmethod
    def _error_details(response):
        """Return (short error message, retry delay in seconds or None) from a Google error body."""
        try:
            error = response.json().get("error", {})
        except (ValueError, AttributeError):
            return "", None
        retry_delay = None
        for detail in error.get("details", []) or []:
            if str(detail.get("@type", "")).endswith("RetryInfo"):
                retry_delay = str(detail.get("retryDelay", "")).rstrip("s") or None
        return str(error.get("message", ""))[:200], retry_delay

    @staticmethod
    def _backoff(attempt, retry_after):
        try:
            return min(max(float(retry_after), 1.0), 120.0)
        except (TypeError, ValueError):
            return min(2.0 ** attempt, 60.0)

    @staticmethod
    def _parse(data):
        candidates = data.get("candidates") or []
        if not candidates:
            reason = data.get("promptFeedback", {}).get("blockReason", "không có candidate")
            raise LLMRequestError(f"Gemini không trả kết quả: {reason}")
        candidate = candidates[0]
        if candidate.get("finishReason") not in (None, "STOP"):
            raise LLMRequestError(f"finishReason={candidate.get('finishReason')}")
        try:
            text = "".join(part.get("text", "") for part in candidate["content"]["parts"])
            parsed = json.loads(text)
        except (KeyError, TypeError, json.JSONDecodeError) as error:
            raise LLMRequestError(f"JSON trả về không hợp lệ: {error}") from error
        usage = data.get("usageMetadata", {})
        tokens = {
            "input_tokens": int(usage.get("promptTokenCount", 0)),
            "output_tokens": int(usage.get("candidatesTokenCount", 0)) + int(usage.get("thoughtsTokenCount", 0)),
        }
        return parsed, tokens, data.get("modelVersion", "")


def _call_batch(client, template, batch):
    """Return ({review_id: normalized result}, {review_id: error}, usage) for one request."""
    parsed, usage, model_version = client.generate(build_prompt(template, batch))
    items = parsed.get("results") if isinstance(parsed, dict) else None
    if not isinstance(items, list):
        raise LLMRequestError("JSON thiếu mảng results")
    expected = set(batch["review_id"])
    results, errors = {}, {}
    for item in items:
        review_id = str(item.get("review_id", "")) if isinstance(item, dict) else ""
        if review_id not in expected or review_id in results:
            continue
        try:
            results[review_id] = validate_result(item)
        except ValueError as error:
            errors[review_id] = str(error)
    for review_id in expected - set(results) - set(errors):
        errors[review_id] = "model không trả kết quả cho review này"
    return results, errors, usage, model_version


def annotate(reviews, client, template, prompt_version, prompt_hash, cache_path, *, batch_size):
    """Call Gemini for reviews not yet cached; append successes to the cache.

    A failed batch is retried review by review so one bad review cannot break the others.
    Returns {review_id: error message} for reviews that still failed.
    """
    failures = {}
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    batches = [reviews.iloc[start:start + batch_size] for start in range(0, len(reviews), batch_size)]

    with cache_path.open("a", encoding="utf-8") as cache:
        def save(batch, results, usage, model_version):
            share = max(len(results), 1)
            for row in batch.itertuples():
                if row.review_id not in results:
                    continue
                record = {
                    "cache_key": cache_key(row.review_id, row.text, client.model, prompt_version, prompt_hash),
                    "review_id": row.review_id,
                    "model": client.model,
                    "model_version": model_version,
                    "prompt_version": prompt_version,
                    "prompt_hash": prompt_hash,
                    "result": results[row.review_id],
                    "usage": {key: value / share for key, value in usage.items()},
                    "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                }
                cache.write(json.dumps(record, ensure_ascii=False) + "\n")
            cache.flush()

        busy_batches = 0
        for number, batch in enumerate(batches, start=1):
            server_busy = False
            try:
                results, errors, usage, version = _call_batch(client, template, batch)
                save(batch, results, usage, version)
            except LLMServerBusyError as error:
                # Splitting the batch would only multiply requests to an overloaded server.
                errors, server_busy = dict.fromkeys(batch["review_id"], str(error)), True
            except LLMRequestError as error:
                errors = dict.fromkeys(batch["review_id"], str(error))

            busy_batches = busy_batches + 1 if server_busy else 0
            if busy_batches >= MAX_BUSY_BATCHES or (server_busy and number == len(batches)):
                failures.update(errors)
                reason = next(iter(errors.values()))
                raise LLMUnavailableError(f"Gemini quá tải {busy_batches} batch liên tiếp: {reason}")

            retry = batch[batch["review_id"].isin(errors)] if len(batch) > 1 and not server_busy else batch.iloc[0:0]
            for single in (retry.iloc[[index]] for index in range(len(retry))):
                review_id = single["review_id"].iloc[0]
                try:
                    results, single_errors, usage, version = _call_batch(client, template, single)
                    save(single, results, usage, version)
                    if review_id in results:
                        errors.pop(review_id, None)
                    else:
                        errors[review_id] = single_errors[review_id]
                except LLMServerBusyError as error:
                    errors[review_id] = str(error)
                    break
                except LLMRequestError as error:
                    errors[review_id] = str(error)
            failures.update(errors)
            LOGGER.info("[LLM] batch %s/%s xong, lỗi tích lũy: %s", number, len(batches), len(failures))
    return failures


def build_predictions(reviews, cache, settings, prompt_version, prompt_hash, failures):
    """Return one prediction row per review; missing results become status=error."""
    rows = []
    for row in reviews.itertuples():
        key = cache_key(row.review_id, row.text, settings["model"], prompt_version, prompt_hash)
        record = cache.get(key)
        base = {"review_id": row.review_id, "listing_id": row.listing_id, "method": METHOD,
                "prompt_version": prompt_version}
        if record:
            rows.append({**base, **record["result"], "model": record.get("model_version") or record["model"],
                         "status": "ok", "error": ""})
        else:
            rows.append({**base, "sentiment": "", "language": "", "positive_aspects": "",
                         "negative_aspects": "", "model": settings["model"], "status": "error",
                         "error": failures.get(row.review_id, "chưa có trong cache")})
    return pd.DataFrame(rows, columns=OUTPUT_COLUMNS)


def cost_estimate(reviews, cache, settings, prompt_version, prompt_hash, all_reviews):
    """Summarise token usage of the cached answers and project it to all reviews."""
    records = [cache[key] for key in (
        cache_key(row.review_id, row.text, settings["model"], prompt_version, prompt_hash)
        for row in reviews.itertuples()) if key in cache]
    input_tokens = sum(record["usage"].get("input_tokens", 0) for record in records)
    output_tokens = sum(record["usage"].get("output_tokens", 0) for record in records)
    cost = (input_tokens * settings["input_price_per_million_usd"]
            + output_tokens * settings["output_price_per_million_usd"]) / 1_000_000
    per_review = cost / len(records) if records else 0.0
    return pd.DataFrame([{
        "model": settings["model"],
        "prompt_version": prompt_version,
        "reviews_total": len(reviews),
        "reviews_ok": len(records),
        "reviews_error": len(reviews) - len(records),
        "api_calls": -(-len(records) // int(settings["batch_size"])),
        "input_tokens": round(input_tokens),
        "output_tokens": round(output_tokens),
        "input_price_per_million_usd": settings["input_price_per_million_usd"],
        "output_price_per_million_usd": settings["output_price_per_million_usd"],
        "estimated_cost_usd": round(cost, 6),
        "projected_cost_usd_all_reviews": round(per_review * all_reviews, 6),
        "all_reviews": all_reviews,
    }], columns=COST_COLUMNS)


def cost_estimate_file(paths):
    return paths.reports_dir / "llm_cost_estimate.csv"


def run(config, paths, *, cache_only=False, allow_subset=False, max_new=None, client=None):
    """Annotate the 1.000 flagged reviews and write llm_predictions.csv.

    ``cache_only=True`` (pipeline ``--skip-llm``) never calls the API.
    ``max_new`` limits how many uncached reviews are sent (useful for a cheap first test).
    """
    settings = llm_settings(config)
    template, prompt_version, prompt_hash = prompt_info(paths, settings)
    reviews = load_assigned_reviews(config, paths, "llm", allow_subset=allow_subset)
    cache_path = paths.root / config["llm"]["cache_file"]
    cache = load_cache(cache_path)

    keys = [cache_key(row.review_id, row.text, settings["model"], prompt_version, prompt_hash)
            for row in reviews.itertuples()]
    pending = reviews[[key not in cache for key in keys]]
    LOGGER.info("[LLM] %s/%s review đã có trong cache (%s, %s)",
                len(reviews) - len(pending), len(reviews), settings["model"], prompt_version)

    failures, quota_error = {}, None
    if len(pending) and cache_only:
        LOGGER.warning("[LLM] --skip-llm: %s review chưa có trong cache sẽ ghi status=error", len(pending))
    elif len(pending):
        if max_new is not None:
            pending = pending.head(max_new)
        if client is None:
            load_dotenv(paths.root / ".env", override=False)
            api_key = os.getenv(config["llm"]["api_key_env"], "").strip()
            if not api_key:
                raise RuntimeError(f"Chưa đặt biến môi trường {config['llm']['api_key_env']}")
            client = GeminiClient(api_key, settings)
        try:
            failures = annotate(pending, client, template, prompt_version, prompt_hash, cache_path,
                                batch_size=int(settings["batch_size"]))
        except LLMUnavailableError as error:
            quota_error = error
            LOGGER.error("[LLM] Dừng gọi API: %s", error)
        cache = load_cache(cache_path)

    predictions = build_predictions(reviews, cache, settings, prompt_version, prompt_hash, failures)
    ok = int(predictions["status"].eq("ok").sum())
    if ok == 0:
        reasons = sorted(set(failures.values()))[:3]
        raise RuntimeError(f"LLM không có kết quả hợp lệ nào; không ghi llm_predictions.csv. Lỗi: {reasons}")
    for reason in sorted(set(failures.values()))[:3]:
        LOGGER.warning("[LLM] Ví dụ lỗi: %s", reason)

    paths.ensure_output_directories()
    write_csv(predictions, paths.llm_predictions_file)
    write_csv(cost_estimate(reviews, cache, settings, prompt_version, prompt_hash,
                            config["sampling"]["reviews_max_per_snapshot"]), cost_estimate_file(paths))
    LOGGER.info("[LLM] %s ok, %s lỗi -> %s", ok, len(predictions) - ok,
                paths.relative_to_root(paths.llm_predictions_file))
    if ok < len(predictions):
        LOGGER.warning("[LLM] Còn %s review lỗi; chạy lại lệnh để thử tiếp (kết quả cũ lấy từ cache)",
                       len(predictions) - ok)
    if quota_error is not None:
        # Partial results are saved, but the stage must not report success.
        raise RuntimeError(f"Dừng sau {ok}/{len(predictions)} review (hết quota hoặc Gemini quá tải); "
                           f"chạy lại lệnh sau ít phút/giờ để làm tiếp: {quota_error}")


def main():
    import argparse

    from src.config import load_config
    from src.paths import PATHS

    parser = argparse.ArgumentParser(description="Gán sentiment/aspect cho 1.000 review bằng Gemini.")
    parser.add_argument("--cache-only", action="store_true", help="Không gọi API, chỉ dùng cache.")
    parser.add_argument("--from-subset", action="store_true",
                        help="Dùng subset của N2 khi chưa có reviews sau QA (chỉ để phát triển).")
    parser.add_argument("--limit", type=int, default=None, help="Chỉ gửi tối đa N review chưa có cache.")
    parser.add_argument("--batch-size", type=int, default=None,
                        help="Số review mỗi request; tăng lên để tốn ít request (quota) hơn.")
    parser.add_argument("--model", default=None,
                        help="Đổi model Gemini cho lần chạy này (cache tách riêng theo model).")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(message)s", datefmt="%H:%M:%S")
    config = load_config(PATHS.rome_config)
    if args.batch_size:
        config["llm"]["batch_size"] = args.batch_size
    if args.model:
        config["llm"]["model"] = args.model
    run(config, PATHS, cache_only=args.cache_only, allow_subset=args.from_subset, max_new=args.limit)


if __name__ == "__main__":
    main()
