"""Run the official CUPMem implementation (external/STALE/cup_mem) on a STALE subset.

CUPMem keeps its own LLM client and cache; we only point it at the same backbone and
convert its outputs to the STALE answer format. Per-sample traces are kept so a crashed
run can resume.
"""
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

from openai import OpenAI
from tqdm import tqdm

from stateledger import llm, stale

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "external/STALE"))

from cup_mem import CupMemEngine, LLMClient, PipelineThresholds, TraceConfig  # noqa: E402
# transformers resolves AutoModel lazily and that is not thread-safe: two workers importing
# it at once makes one of them fail. Importing it here, before the pool starts, avoids that.
from transformers import AutoModel, AutoTokenizer  # noqa: E402,F401

EMBEDDING = ROOT / "external/STALE/cup_mem/models/all-MiniLM-L6-v2"


def usage_split(call_records: list) -> dict:
    """CUPMem tags query-time calls with query_label; everything else happens while writing."""
    split = {"write": [], "read": []}
    for r in call_records:
        u = r.get("usage") or {}
        split["read" if r.get("query_label") else "write"].append({
            "cached": r.get("cache_hit", False),
            "usage": {"prompt_tokens": u.get("prompt_tokens") or 0,
                      "completion_tokens": u.get("completion_tokens") or 0},
        })
    return {k: llm.sum_usage(v) for k, v in split.items()}


def extra_params(ep: dict) -> dict:
    return {k: v for k, v in ep.items() if k not in ("model", "base_url", "api_key")}


def make_openai(params: dict, **kwargs) -> OpenAI:
    """OpenAI client that adds our extra request params (e.g. reasoning_effort) to every call,
    since CUPMem's own client has no hook for them."""
    client = OpenAI(default_headers=llm.extra_headers(), **kwargs)
    client.chat.completions.create = partial(client.chat.completions.create, **params)
    return client


def cache_dir(ep: dict) -> Path:
    # CUPMem's cache key ignores request params, so each config needs its own directory.
    tag = llm.cache_key(ep["model"], [], 0, extra_params(ep))[:12]
    return ROOT / ".cache/cupmem" / f"{ep['model']}-{tag}"


def run_one(item: dict, idx: int, ep: dict, session_mode: str, trace_dir: Path) -> dict:
    trace_path = trace_dir / f"{item['uid']}.json"
    if trace_path.exists():
        return json.loads(trace_path.read_text(encoding="utf-8"))["record"]

    client = LLMClient(model=ep["model"], api_key=ep["api_key"],
                       base_url=ep["base_url"] or "https://api.openai.com/v1",
                       cache_dir=cache_dir(ep),
                       openai_cls=partial(make_openai, extra_params(ep)))
    engine = CupMemEngine(llm=client, embedding_model_path=str(EMBEDDING),
                          thresholds=PipelineThresholds(), trace_config=TraceConfig())
    result = engine.run_sample(item, sample_index=idx, session_mode=session_mode)
    logs = result["query_logs"]
    record = {
        "uid": item["uid"],
        "type": item["type"],
        "target_model": f"cupmem/{ep['model']}",
        "target_model_responses": {
            f"{d}_response": logs[f"{d}_query"]["answer"]["answer"] for d in stale.DIMS},
        "target_model_meta": {
            f"{d}_meta": {"elapsed_seconds": logs[f"{d}_query"].get("elapsed_seconds")} for d in stale.DIMS},
        "usage": usage_split(client.get_call_records()),
        "elapsed_seconds": result["timing_summary"].get("sample_elapsed_seconds"),
    }
    trace_path.write_text(json.dumps({"record": record, "trace": result}, ensure_ascii=False), encoding="utf-8")
    return record


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uids", default="data/stale_subset50_seed0.json")
    ap.add_argument("--run", required=True)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--session-mode", default="full", choices=["full", "relevant_only"])
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    ep = llm.endpoint("BACKBONE")
    items = stale.load(uids=json.loads((ROOT / args.uids).read_text())[: args.limit])
    out_dir = ROOT / "results" / args.run
    trace_dir = out_dir / "traces"
    trace_dir.mkdir(parents=True, exist_ok=True)

    def job(pair):
        idx, item = pair
        # `touch results/<run>/PAUSE` lets in-flight samples finish but starts no new ones;
        # delete the file and rerun the same command to continue.
        if (out_dir / "PAUSE").exists() and not (trace_dir / f"{item['uid']}.json").exists():
            return None
        # CUPMem only retries a call 3 times within ~5 s, so a short network blip kills a
        # whole sample. Retrying the sample is cheap because finished calls hit the cache.
        for attempt in range(3):
            try:
                return run_one(item, idx, ep, args.session_mode, trace_dir)
            except Exception as exc:  # one bad sample should not kill a long run
                print(f"[cupmem failed, attempt {attempt + 1}/3] {item['uid']}: {type(exc).__name__}: {exc}")
                time.sleep(60)
        return None

    with ThreadPoolExecutor(args.workers) as pool:
        records = list(tqdm(pool.map(job, enumerate(items)), total=len(items)))
    done = [r for r in records if r]

    total = {}
    for side in ("write", "read"):
        total[side] = {k: sum(r["usage"][side][k] for r in done)
                       for k in ("calls", "cached_calls", "prompt_tokens", "completion_tokens")}
    summary = {
        "method": "cupmem",
        "model": ep["model"],
        "backbone": llm.describe(ep),
        "session_mode": args.session_mode,
        "n_items": len(done),
        "unfinished_uids": [it["uid"] for it, r in zip(items, records) if r is None],
        "usage": total,
        "args": vars(args),
    }
    (out_dir / "answers.json").write_text(
        json.dumps({"summary": summary, "data": done}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
