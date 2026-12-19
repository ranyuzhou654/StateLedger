"""Minimal OpenAI-compatible chat & embedding client with disk cache and token accounting."""
import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from stateledger.paths import ROOT

CACHE_DIR = ROOT / ".cache" / "llm"
EMBED_CACHE_DIR = ROOT / ".cache" / "embed"

load_dotenv(ROOT / ".env")
_clients = {}
_local_embedders = {}
_lock = threading.Lock()


def endpoint(role: str, model_override: str = None) -> dict:
    """Keyword args for chat() from <ROLE>_MODEL / _BASE_URL / _API_KEY / _EXTRA_PARAMS.

    _EXTRA_PARAMS is a JSON object of request fields, e.g. {"reasoning_effort": "none"};
    they become part of the cache key, so changing them never reuses old answers.
    """
    model = model_override or os.getenv(f"{role}_MODEL")
    if not model:
        raise RuntimeError(f"{role}_MODEL is not set; copy .env.example to .env and fill it in.")
    extra = os.getenv(f"{role}_EXTRA_PARAMS")
    return {
        "model": model,
        "base_url": os.getenv(f"{role}_BASE_URL") or None,
        "api_key": os.getenv(f"{role}_API_KEY") or None,
        **(json.loads(extra) if extra and not model_override else {}),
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
    with _lock:
        if key not in _clients:
            # Only forward custom session headers to endpoints that expect them (not Google or localhost).
            is_other = not base_url or ("googleapis.com" not in base_url and "127.0.0.1" not in base_url and "localhost" not in base_url)
            headers = extra_headers() if is_other else {}
            _clients[key] = OpenAI(base_url=base_url, api_key=api_key, default_headers=headers, timeout=60.0)
        return _clients[key]


def _atomic_write(path: Path, data: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
    tmp.write_text(data, encoding="utf-8")
    os.replace(tmp, path)


def _backoff(exc: Exception, attempt: int, retries: int, operation: str) -> None:
    status = getattr(exc, "status_code", None)
    if attempt + 1 >= retries or (status and status < 500 and status != 429):
        raise exc
    delay = min(4 * 2 ** attempt, 90)
    if status == 429:
        # A daily limit cannot be resolved by repeating the queued batches every few seconds.
        info = str(exc)
        retry = re.search(r"""retryDelay['"]?\s*:\s*['"](\d+(?:\.\d+)?)s""", info)
        seconds = float(retry.group(1)) if retry else 0.0
        if "PerDayPerProject" in info or seconds > 90:
            hint = f" Retry after {seconds:g} seconds." if seconds else ""
            raise RuntimeError(f"Provider quota exhausted. Keep the cache and resume later.{hint}") from exc
        delay = max(delay, seconds)
    print(f"[{operation} retry {attempt+1}/{retries}] {type(exc).__name__}, waiting {delay:g}s")
    time.sleep(delay)


def chat(messages: list, model: str, base_url=None, api_key=None,
         temperature: float = 0.0, max_retries: int = 6, **params) -> dict:
    """Return {"text", "usage": {prompt_tokens, completion_tokens}, "latency", "cached"}."""
    path = CACHE_DIR / f"{cache_key(model, messages, temperature, params)}.json"
    if path.exists():
        try:
            return {**json.loads(path.read_text(encoding="utf-8")), "cached": True}
        except json.JSONDecodeError:
            pass

    for attempt in range(max_retries):
        try:
            start = time.perf_counter()
            resp = _client(base_url, api_key).chat.completions.create(
                model=model, messages=messages, temperature=temperature, **params)
            latency = time.perf_counter() - start
            break
        except Exception as exc:
            _backoff(exc, attempt, max_retries, "llm")

    usage = resp.usage
    record = {
        "text": resp.choices[0].message.content or "",
        "usage": {
            "prompt_tokens": getattr(usage, "prompt_tokens", 0) or 0,
            "completion_tokens": getattr(usage, "completion_tokens", 0) or 0,
        },
        "latency": round(latency, 3),
    }
    if record["text"].strip():
        _atomic_write(path, json.dumps(record, ensure_ascii=False))
    return {**record, "cached": False}


def chat_json(messages: list, ep: dict, temperature: float = 0.0, max_tokens: int = 1024,
              *, empty_on_invalid: bool = False) -> tuple:
    """Retry malformed JSON. Recovery can opt into the batch runner's empty-result convention."""
    records = []
    last_exc = None
    params = {"temperature": temperature, "max_tokens": max_tokens, **ep, "response_format": {"type": "json_object"}}
    for retry in range(3):
        msgs = list(messages)
        if retry > 0:
            msgs = msgs + [{"role": "user", "content": f"Return ONLY valid JSON matching the schema. (retry {retry})"}]
        rec = chat(msgs, **params)
        records.append(rec)
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", rec["text"].strip()).strip()
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                return obj, records
            last_exc = ValueError("Expected a JSON object")
        except json.JSONDecodeError as exc:
            start, end = raw.find("{"), raw.rfind("}")
            if start != -1 and end > start:
                try:
                    return json.loads(raw[start:end + 1]), records
                except json.JSONDecodeError:
                    pass
            last_exc = exc
    if empty_on_invalid:
        return {}, records
    raise ValueError(f"LLM returned invalid JSON after retries: {last_exc}")


def _embed_local(texts: list, model: str) -> dict:
    """Compute L2-normalized embeddings locally via PyTorch MPS/CPU (e.g., BAAI/bge-m3)."""
    import torch
    import torch.nn.functional as F
    from transformers import AutoModel, AutoTokenizer

    with _lock:
        if model not in _local_embedders:
            device = "mps" if torch.backends.mps.is_available() else "cpu"
            tok = AutoTokenizer.from_pretrained(model)
            mdl = AutoModel.from_pretrained(model).to(device).eval()
            _local_embedders[model] = (tok, mdl, device)
        tok, mdl, device = _local_embedders[model]

    start = time.perf_counter()
    vecs = []
    prompt_tokens = 0
    for i in range(0, len(texts), 32):
        chunk = texts[i:i + 32]
        enc = tok(chunk, padding=True, truncation=True, max_length=512, return_tensors="pt")
        prompt_tokens += int(enc["attention_mask"].sum().item())
        enc = {k: v.to(device) for k, v in enc.items()}
        with torch.no_grad():
            out = mdl(**enc).last_hidden_state[:, 0]
            out = F.normalize(out, p=2, dim=-1)
        vecs.extend(out.cpu().tolist())
    return {
        "vectors": vecs,
        "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": 0},
        "latency": round(time.perf_counter() - start, 3),
    }


def embed(texts: list, model: str, base_url=None, api_key=None, max_retries: int = 6) -> dict:
    """Return {"vectors": [[float, ...], ...], "usage": {prompt_tokens, completion_tokens}, "latency", "cached"}."""
    blob = json.dumps([model, texts], ensure_ascii=False)
    key = hashlib.sha256(blob.encode("utf-8")).hexdigest()
    path = EMBED_CACHE_DIR / f"{key}.json"
    if path.exists():
        try:
            return {**json.loads(path.read_text(encoding="utf-8")), "cached": True}
        except json.JSONDecodeError:
            pass

    if model.startswith(("BAAI/", "intfloat/")):
        record = _embed_local(texts, model)
        _atomic_write(path, json.dumps(record))
        return {**record, "cached": False}

    for attempt in range(max_retries):
        try:
            start = time.perf_counter()
            resp = _client(base_url, api_key).embeddings.create(model=model, input=texts)
            latency = time.perf_counter() - start
            break
        except Exception as exc:
            _backoff(exc, attempt, max_retries, "embed")

    usage = getattr(resp, "usage", None)
    items = sorted(enumerate(resp.data), key=lambda p: p[1].index if p[1].index is not None else p[0])
    record = {
        "vectors": [d.embedding for _, d in items],
        "usage": {
            "prompt_tokens": getattr(usage, "prompt_tokens", 0) or 0,
            "completion_tokens": 0,
        },
        "latency": round(latency, 3),
    }
    _atomic_write(path, json.dumps(record))
    return {**record, "cached": False}


def sum_usage(records: list) -> dict:
    total = {"calls": 0, "cached_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "latency": 0.0}
    for r in records:
        total["calls"] += 1
        total["cached_calls"] += int(bool(r.get("cached")))
        total["prompt_tokens"] += r["usage"]["prompt_tokens"]
        total["completion_tokens"] += r["usage"].get("completion_tokens", 0)
        total["latency"] = round(total["latency"] + float(r.get("latency", 0.0)), 3)
    return total
