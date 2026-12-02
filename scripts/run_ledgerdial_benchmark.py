"""Run LedgerDial memory systems (B0-B4, ablations, StateLedger M4 variants) with strict write/read accounting.

Example:
  .venv/bin/python scripts/run_ledgerdial_benchmark.py \
      --data data/ledgerdial/dev.jsonl \
      --out results/ledgerdial_dev \
      --methods window,summary,rag,llm_free,ablation_no_det,stateledger,stateledger_never,stateledger_always,full_context \
      --backbone gemini-3.5-flash-lite \
      --embed gemini-embedding-001 \
      --workers 16
"""
import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from tqdm import tqdm

from stateledger import llm
from stateledger.ledger import audit_ledger_dialogue
from stateledger.memory import build_memory

ROOT = Path(__file__).resolve().parents[1]

ALL_METHODS = [
    "window",
    "summary",
    "rag",
    "llm_free",
    "ablation_no_det",
    "stateledger",
    "stateledger_never",
    "stateledger_always",
    "full_context",
]


def _make_endpoint(role: str, model: str | None, base_url: str | None = None, api_key: str | None = None) -> dict:
    """Resolve endpoint for local MLX server, Gemini OpenAI-compat API, or .env role."""
    if base_url:
        return {"model": model, "base_url": base_url, "api_key": api_key or "local"}
    if model and ("gemini" in model or "embedding" in model):
        return llm.endpoint("JUDGE", model_override=model)
    return llm.endpoint(role, model_override=model)


def run_method_phase_separated(dialogues: list[dict], method: str, ep: dict, embed_ep: dict | None) -> list[dict]:
    """Run Phase 1 (ingest all dialogues) then Phase 2 (answer all dialogues) to keep KV prefix caches hot."""
    mems = {}
    for d in tqdm(dialogues, desc=f"ingest:{method}"):
        mem = build_memory(method, ep, embed_ep)
        for t in d["turns"]:
            mem.ingest(t["turn"], t["time"], t["user"], t["assistant"])
        mems[d["id"]] = mem

    ordered = []
    for d in tqdm(dialogues, desc=f"answer:{method}"):
        mem = mems[d["id"]]
        preds = mem.answer_all([p["question"] for p in d["probes"]])
        answers = [
            {
                "dialogue": d["id"],
                "style": d["style"],
                "method": method,
                "probe": p["id"],
                "type": p["type"],
                "slot": p["slot"],
                "answer": ans,
            }
            for p, ans in zip(d["probes"], preds)
        ]
        records = mem.export_records()
        ledger_audit = audit_ledger_dialogue(d, records) if records is not None else None
        ordered.append({
            "dialogue": d["id"],
            "style": d["style"],
            "method": method,
            "answers": answers,
            "usage": mem.usage(),
            "ledger_audit": ledger_audit,
            "records": records,
        })
    return ordered


def _aggregate_usage(items: list[dict]) -> dict:
    out = {}
    for bucket in ("write", "read", "adjudicator"):
        acc = {"calls": 0, "cached_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "latency": 0.0}
        if bucket == "adjudicator":
            acc["triggers"] = 0
            acc["candidate_turns"] = 0
        for it in items:
            u = it["usage"][bucket]
            for k in acc:
                acc[k] = round(acc[k] + u.get(k, 0), 3) if k == "latency" else acc[k] + u.get(k, 0)
        out[bucket] = acc
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--methods", default=",".join(ALL_METHODS))
    ap.add_argument("--backbone", default="mlx-community/Qwen3-4B-Instruct-2507-4bit")
    ap.add_argument("--backbone-url", default="http://127.0.0.1:8123/v1")
    ap.add_argument("--embed", default="gemini-embedding-001")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    methods = [m.strip() for m in args.methods.split(",") if m.strip()]
    dialogues = [json.loads(line) for line in args.data.read_text(encoding="utf-8").splitlines() if line.strip()]
    ep = _make_endpoint("BACKBONE", args.backbone, base_url=args.backbone_url or None)
    embed_ep = _make_endpoint("JUDGE", args.embed)

    args.out.mkdir(parents=True, exist_ok=True)
    meta = {
        "data": str(args.data),
        "data_sha256": hashlib.sha256(args.data.read_bytes()).hexdigest(),
        "n_dialogues": len(dialogues),
        "n_probes": sum(len(d["probes"]) for d in dialogues),
        "methods": methods,
        "backbone": llm.describe(ep),
        "embedding": llm.describe(embed_ep),
    }
    (args.out / "config.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    usage_summary = {}
    for method in methods:
        if args.workers <= 1:
            ordered = run_method_phase_separated(dialogues, method, ep, embed_ep)
        else:
            results_by_id = {}
            def _single(d):
                return run_method_phase_separated([d], method, ep, embed_ep)[0]
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                futs = {pool.submit(_single, d): d["id"] for d in dialogues}
                for fut in tqdm(as_completed(futs), total=len(futs), desc=f"run:{method}"):
                    res = fut.result()
                    results_by_id[res["dialogue"]] = res
            ordered = [results_by_id[d["id"]] for d in dialogues]
        ans_path = args.out / f"answers_{method}.jsonl"
        ans_lines = [json.dumps(a, ensure_ascii=False) for r in ordered for a in r["answers"]]
        ans_path.write_text("\n".join(ans_lines) + "\n", encoding="utf-8")

        trace_path = args.out / f"traces_{method}.jsonl"
        trace_lines = [
            json.dumps({
                "dialogue": r["dialogue"], "style": r["style"], "method": method,
                "usage": r["usage"], "ledger_audit": r["ledger_audit"], "records": r["records"],
            }, ensure_ascii=False)
            for r in ordered
        ]
        trace_path.write_text("\n".join(trace_lines) + "\n", encoding="utf-8")

        usage_summary[method] = _aggregate_usage(ordered)

    (args.out / "usage_summary.json").write_text(
        json.dumps(usage_summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Finished {len(methods)} methods on {len(dialogues)} dialogues -> {args.out}")


if __name__ == "__main__":
    main()
