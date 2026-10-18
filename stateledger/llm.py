"""Minimal OpenAI-compatible chat client with a disk cache and token accounting."""
import hashlib
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT / ".cache" / "llm"

load_dotenv(ROOT / ".env")
_clients = {}


def endpoint(role: str) -> dict:
    """Keyword args for chat() from <ROLE>_MODEL / _BASE_URL / _API_KEY / _EXTRA_PARAMS.

    _EXTRA_PARAMS is a JSON object of request fields, e.g. {"reasoning_effort": "none"};
    they become part of the cache key, so changing them never reuses old answers.
    """
    model = os.getenv(f"{role}_MODEL")
    if not model:
        raise RuntimeError(f"{role}_MODEL is not set; copy .env.example to .env and fill it in.")
    extra = os.getenv(f"{role}_EXTRA_PARAMS")
    return {
        "model": model,
        "base_url": os.getenv(f"{role}_BASE_URL") or None,
        "api_key": os.getenv(f"{role}_API_KEY") or None,
        **(json.loads(extra) if extra else {}),
    }


def describe(ep: dict) -> dict:
    """Endpoint config without the secret, for writing into result files."""
    return {k: v for k, v in ep.items() if k != "api_key"}


def cache_key(model: str, messages: list, temperature: float, params: dict) -> str:
    blob = json.dumps([model, messages, temperature, params], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def extra_headers() -> dict:
    """Optional LLM_EXTRA_HEADERS as JSON; some providers ask clients to identify themselves."""
    raw = os.getenv("LLM_EXTRA_HEADERS")
    return json.loads(raw) if raw else {}


def _client(base_url, api_key) -> OpenAI:
    key = (base_url, api_key)
    if key not in _clients:
        _clients[key] = OpenAI(base_url=base_url, api_key=api_key, default_headers=extra_headers())
    return _clients[key]


def chat(messages: list, model: str, base_url=None, api_key=None,
         temperature: float = 0.0, max_retries: int = 6, **params) -> dict:
    """Return {"text", "usage": {prompt_tokens, completion_tokens}, "latency", "cached"}."""
    path = CACHE_DIR / f"{cache_key(model, messages, temperature, params)}.json"
    if path.exists():
        return {**json.loads(path.read_text(encoding="utf-8")), "cached": True}

    for attempt in range(max_retries):
        try:
            start = time.perf_counter()
            resp = _client(base_url, api_key).chat.completions.create(
                model=model, messages=messages, temperature=temperature, **params)
            latency = time.perf_counter() - start
            break
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            # Client errors (bad request, auth, billing) will not fix themselves; rate limits and 5xx may.
            if attempt == max_retries - 1 or (status and status < 500 and status != 429):
                raise
            print(f"[llm retry {attempt + 1}/{max_retries}] {type(exc).__name__}: {exc}")
            # Connection resets came in bursts lasting about a minute, so back off up to ~2.5 min.
            time.sleep(min(5 * 2 ** attempt, 160))

    usage = resp.usage
    record = {
        "text": resp.choices[0].message.content or "",
        "usage": {
            "prompt_tokens": getattr(usage, "prompt_tokens", 0) or 0,
            "completion_tokens": getattr(usage, "completion_tokens", 0) or 0,
        },
        "latency": round(latency, 3),
    }
    # Empty replies are usually transient failures; caching them would freeze the failure.
    if record["text"].strip():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    return {**record, "cached": False}


def sum_usage(records: list) -> dict:
    total = {"calls": 0, "cached_calls": 0, "prompt_tokens": 0, "completion_tokens": 0}
    for r in records:
        total["calls"] += 1
        total["cached_calls"] += int(bool(r.get("cached")))
        total["prompt_tokens"] += r["usage"]["prompt_tokens"]
        total["completion_tokens"] += r["usage"]["completion_tokens"]
    return total
