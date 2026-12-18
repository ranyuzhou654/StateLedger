"""External transfer check on LongMemEval knowledge-update (all 78 items, oracle sessions).

Compares 3 controlled systems on the exact same Qwen3-4B-Instruct-2507 backbone & BAAI/bge-m3 embedding:
  - full_context: last 14,000 characters of the multi-session transcript
  - rag: user-turn BAAI/bge-m3 top-5 retrieval
  - stateledger_open: session-level open-schema typed event extraction + deterministic versioned ledger
"""
import argparse
import hashlib
import json
import time
from pathlib import Path

from tqdm import tqdm

from stateledger import llm, open_ledger as ol
from stateledger.mlx_batch import MLXBatchEngine

ROOT = Path(__file__).resolve().parents[1]
PROMPTS = ROOT / "prompts"
FROZEN_PROMPT_SHA = "021031c752ddbda5eebddd71202c24b6ac20a0bb7d9b8e72a664890120e86d5a"


def _fmt_session(idx: int, date_str: str, session: list) -> str:
    lines = [f"[Session {idx + 1} | {date_str}]"]
    for m in session:
        role = "User" if m["role"] == "user" else "Assistant"
        lines.append(f"{role}: {m['content']}")
    return "\n".join(lines)


def judge_lme(items: list[dict], preds: dict[str, list[str]], judge_ep: dict,
              batch_size: int = 24, require_cached: bool = False) -> dict:
    judge_prompt = (PROMPTS / "longmemeval_judge.txt").read_text(encoding="utf-8")
    digest = hashlib.sha256(judge_prompt.encode()).hexdigest()
    cdir = ROOT / ".cache" / "judge_lme"
    cdir.mkdir(parents=True, exist_ok=True)

    unique_jobs = {}
    for m, ans_list in preds.items():
        for it, ans in zip(items, ans_list, strict=True):
            jk = (it["question_id"], ans)
            if jk not in unique_jobs:
                unique_jobs[jk] = it

    verdicts = {}
    uncached = []
    for jk, it in unique_jobs.items():
        fields = [judge_ep["model"], it["question"], str(it["answer"]), jk[1]]
        if digest != FROZEN_PROMPT_SHA:
            fields.append(digest)
        blob = json.dumps(fields, ensure_ascii=False)
        cp = cdir / f"{hashlib.sha256(blob.encode()).hexdigest()}.json"
        if cp.exists():
            try:
                grade = json.loads(cp.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                grade = None
            if isinstance(grade, dict) and type(grade.get("correct")) is bool and grade.get("reason") != "missing":
                verdicts[jk] = grade
                continue
        uncached.append((jk, it, cp))

    if require_cached and uncached:
        raise FileNotFoundError(f"{len(uncached)} judge decisions missing during replay")
    def evaluate(chunk, prefix):
        payload = [
            {"id": f"{prefix}{j}", "question": it["question"], "gold": str(it["answer"]), "answer": jk[1]}
            for j, (jk, it, _) in enumerate(chunk)
        ]
        data, _ = llm.chat_json(
            [{"role": "system", "content": judge_prompt},
             {"role": "user", "content": json.dumps({"items": payload}, ensure_ascii=False)}],
            judge_ep, temperature=0.0, max_tokens=2048,
        )
        rows = data.get("verdicts") if isinstance(data, dict) else None
        for j, (jk, _, cp) in enumerate(chunk):
            matches = [r for r in rows if isinstance(r, dict) and r.get("id") == f"{prefix}{j}"] if isinstance(rows, list) else []
            if (len(matches) != 1 or type(matches[0].get("correct")) is not bool
                    or matches[0].get("reason") == "missing"):
                if prefix == "retry_":
                    raise ValueError(f"Invalid or missing LongMemEval verdict for {jk[0]}")
                evaluate([chunk[j]], "retry_")
                continue
            v = matches[0]
            clean = {"correct": v["correct"], "reason": str(v.get("reason") or "")}
            llm._atomic_write(cp, json.dumps(clean, ensure_ascii=False))
            verdicts[jk] = clean

    for start in tqdm(range(0, len(uncached), batch_size), desc="judge_lme"):
        evaluate(uncached[start:start + batch_size], "i")
    return verdicts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=ROOT / "data/raw/longmemeval/longmemeval_oracle.json")
    ap.add_argument("--out", type=Path, default=ROOT / "results/longmemeval_ku")
    ap.add_argument("--backbone", default="mlx-community/Qwen3-4B-Instruct-2507-4bit")
    ap.add_argument("--embed", default="BAAI/bge-m3")
    ap.add_argument("--judge", default="gemini-3.1-flash-lite")
    ap.add_argument("--batch-size", type=int, default=6)
    ap.add_argument("--replay", action="store_true", help="Require cached generation and judge outputs")
    args = ap.parse_args()

    raw = json.loads(args.data.read_text(encoding="utf-8"))
    items = [x for x in raw if x["question_type"] == "knowledge-update"]
    args.out.mkdir(parents=True, exist_ok=True)
    print(f"Loaded {len(items)} LongMemEval knowledge-update items.")

    if args.replay:
        from stateledger.replay import CacheReplay
        if args.out.resolve() == (ROOT / "results/longmemeval_ku").resolve():
            ap.error("Recount into a separate --out directory to retain the original usage record")
        engine = CacheReplay(args.backbone)
    else:
        engine = MLXBatchEngine(args.backbone, batch_size=args.batch_size)
    ans_prompt = (PROMPTS / "baseline_answer.txt").read_text(encoding="utf-8")

    # Keep the original tail control for historical comparability.
    t0 = time.perf_counter()
    fc_msgs = []
    for it in items:
        ctx = "\n\n".join(
            _fmt_session(si, dt, s)
            for si, (s, dt) in enumerate(zip(it["haystack_sessions"], it["haystack_dates"]))
        )
        if len(ctx) > 14000:
            ctx = ctx[-14000:]
        fc_msgs.append([
            {"role": "system", "content": ans_prompt},
            {"role": "user", "content": f"Conversation history (question date: {it['question_date']}):\n{ctx}\n\nQuestion: {it['question']}"},
        ])
    fc_recs = engine.chat_batch(fc_msgs, max_tokens=160, json_mode=False)
    fc_ans = [r["text"].strip() for r in fc_recs]
    print(f"[full_context    ] {time.perf_counter()-t0:.1f}s")

    # 2. Vector RAG (BAAI/bge-m3 top-5 user turns)
    t0 = time.perf_counter()
    rag_msgs = []
    rag_w_recs, rag_r_recs = [], []
    for it in items:
        turns = ol.user_turns(it["haystack_sessions"], it["haystack_dates"])
        t_rec = llm.embed([t["text"] for t in turns], model=args.embed)
        q_rec = llm.embed([it["question"]], model=args.embed)
        rag_w_recs.append(t_rec)
        rag_r_recs.append(q_rec)
        qv = q_rec["vectors"][0]
        top = ol.retrieve(turns, t_rec["vectors"], qv, 5, chronological=True)
        ctx = "\n\n".join(t["text"] for t in top)
        rag_msgs.append([
            {"role": "system", "content": ans_prompt},
            {"role": "user", "content": f"Retrieved user turns (question date: {it['question_date']}):\n{ctx}\n\nQuestion: {it['question']}"},
        ])
    rag_ans_recs = engine.chat_batch(rag_msgs, max_tokens=160, json_mode=False)
    rag_ans = [r["text"].strip() for r in rag_ans_recs]
    print(f"[rag             ] {time.perf_counter()-t0:.1f}s")

    # 3. Open-Schema StateLedger (session-level typed extraction -> deterministic versioned ledger -> active-filtered read)
    t0 = time.perf_counter()
    ext_msgs, ext_coords = [], []
    for ii, it in enumerate(items):
        for si, (s, dt) in enumerate(zip(it["haystack_sessions"], it["haystack_dates"])):
            ext_msgs.append(ol.extract_message(s, si, dt))
            ext_coords.append((ii, si, dt))
    ext_out = engine.chat_json_batch(ext_msgs, max_tokens=512)

    ledgers: list[dict[str, list[dict]]] = [{} for _ in items]
    sl_w_recs = []
    for (ii, si, dt), (data, recs) in zip(ext_coords, ext_out):
        sl_w_recs.extend(recs)
        ol.apply_session(ledgers[ii], data, si, dt)

    sl_msgs, sl_r_recs = [], []
    for ii, it in enumerate(items):
        active_facts = [r["text"] for r in ol.active_facts(ledgers[ii])]
        if len(active_facts) > 10:
            facts = llm.embed(active_facts, model=args.embed)
            query = llm.embed([it["question"]], model=args.embed)
            sl_w_recs.append(facts)
            sl_r_recs.append(query)
            active_facts = ol.retrieve(active_facts, facts["vectors"], query["vectors"][0], 10, chronological=False)
        fact_block = "\n".join(f"- {f}" for f in active_facts) or "(No active facts extracted)"
        sl_msgs.append([
            {"role": "system", "content": ans_prompt},
            {"role": "user", "content": f"Active user facts from StateLedger (question date: {it['question_date']}):\n{fact_block}\n\nQuestion: {it['question']}"},
        ])
    sl_ans_recs = engine.chat_batch(sl_msgs, max_tokens=160, json_mode=False)
    sl_ans = [r["text"].strip() for r in sl_ans_recs]
    print(f"[stateledger_open] {time.perf_counter()-t0:.1f}s")

    preds = {"full_context": fc_ans, "rag": rag_ans, "stateledger_open": sl_ans}
    judge_ep = llm.endpoint("JUDGE", model_override=args.judge)
    verdicts = judge_lme(items, preds, judge_ep, require_cached=args.replay)

    summary = {"n_items": len(items), "backbone": args.backbone, "embed": args.embed, "judge": args.judge, "methods": {}}
    usage_map = {
        "full_context": {"write": llm.sum_usage([]), "read": llm.sum_usage(fc_recs)},
        "rag": {"write": llm.sum_usage(rag_w_recs), "read": llm.sum_usage(rag_r_recs + rag_ans_recs)},
        "stateledger_open": {"write": llm.sum_usage(sl_w_recs), "read": llm.sum_usage(sl_r_recs + sl_ans_recs)},
    }
    for m, ans_list in preds.items():
        rows = []
        ok = 0
        for it, ans in zip(items, ans_list):
            v = verdicts[(it["question_id"], ans)]
            ok += int(v["correct"])
            rows.append({"id": it["question_id"], "question": it["question"], "gold": str(it["answer"]), "answer": ans, **v})
        (args.out / f"judged_{m}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        summary["methods"][m] = {
            "acc": round(100.0 * ok / len(items), 2), "ok": ok, "n": len(items), "usage": usage_map[m]
        }
        print(f"  {m:<18}: {ok}/{len(items)} ({100.0*ok/len(items):.1f}%) | W_calls={usage_map[m]['write']['calls']} R_calls={usage_map[m]['read']['calls']}")

    (args.out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
