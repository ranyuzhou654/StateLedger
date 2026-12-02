"""External transfer check on LongMemEval knowledge-update (all 78 items, oracle sessions).

Compares 3 controlled systems on the exact same Qwen3-4B-Instruct-2507 backbone & BAAI/bge-m3 embedding:
  - full_context: full multi-session transcript
  - rag: turn-level BAAI/bge-m3 top-4 retrieval
  - stateledger_open: session-level open-schema typed event extraction + deterministic versioned ledger
"""
import argparse
import hashlib
import json
import math
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from tqdm import tqdm

from stateledger import llm
from stateledger.mlx_batch import MLXBatchEngine

ROOT = Path(__file__).resolve().parents[1]
PROMPTS = ROOT / "prompts"


def _cosine(a: list, b: list) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _norm_topic(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(s or "").lower()).strip("_")


def _topic_match(t1: str, t2: str) -> bool:
    if t1 == t2:
        return True
    s1 = {w for w in t1.split("_") if len(w) > 2}
    s2 = {w for w in t2.split("_") if len(w) > 2}
    if not s1 or not s2:
        return False
    inter = len(s1 & s2)
    return inter / min(len(s1), len(s2)) >= 0.67


def _fmt_session(idx: int, date_str: str, session: list) -> str:
    lines = [f"[Session {idx + 1} | {date_str}]"]
    for m in session:
        role = "User" if m["role"] == "user" else "Assistant"
        lines.append(f"{role}: {m['content']}")
    return "\n".join(lines)


def _user_turns(sessions: list, dates: list) -> list[dict]:
    out = []
    for si, (sess, dt) in enumerate(zip(sessions, dates)):
        for ti, m in enumerate(sess):
            if m["role"] == "user":
                out.append({"session": si, "date": dt, "text": f"[Session {si+1} | {dt}] User: {m['content']}"})
    return out


def judge_lme(items: list[dict], preds: dict[str, list[str]], judge_ep: dict, batch_size: int = 24) -> dict:
    judge_prompt = (PROMPTS / "longmemeval_judge.txt").read_text(encoding="utf-8")
    cdir = ROOT / ".cache" / "judge_lme"
    cdir.mkdir(parents=True, exist_ok=True)

    unique_jobs = {}
    for m, ans_list in preds.items():
        for it, ans in zip(items, ans_list):
            jk = (it["question_id"], ans)
            if jk not in unique_jobs:
                unique_jobs[jk] = it

    verdicts = {}
    uncached = []
    for jk, it in unique_jobs.items():
        blob = json.dumps([judge_ep["model"], it["question"], str(it["answer"]), jk[1]], ensure_ascii=False)
        cp = cdir / f"{hashlib.sha256(blob.encode()).hexdigest()}.json"
        if cp.exists():
            verdicts[jk] = json.loads(cp.read_text(encoding="utf-8"))
        else:
            uncached.append((jk, it, cp))

    for start in tqdm(range(0, len(uncached), batch_size), desc="judge_lme"):
        chunk = uncached[start:start + batch_size]
        payload = [
            {"id": f"i{j}", "question": it["question"], "gold": str(it["answer"]), "answer": jk[1]}
            for j, (jk, it, _) in enumerate(chunk)
        ]
        data, _ = llm.chat_json(
            [{"role": "system", "content": judge_prompt},
             {"role": "user", "content": json.dumps({"items": payload}, ensure_ascii=False)}],
            judge_ep, temperature=0.0, max_tokens=2048,
        )
        by_id = {str(v.get("id")): v for v in (data.get("verdicts") or []) if isinstance(v, dict)}
        for j, (jk, _, cp) in enumerate(chunk):
            v = by_id.get(f"i{j}") or {"correct": False, "reason": "missing"}
            clean = {"correct": bool(v.get("correct", False)), "reason": str(v.get("reason") or "")}
            llm._atomic_write(cp, json.dumps(clean, ensure_ascii=False))
            verdicts[jk] = clean

    return verdicts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=ROOT / "data/raw/longmemeval/longmemeval_oracle.json")
    ap.add_argument("--out", type=Path, default=ROOT / "results/longmemeval_ku")
    ap.add_argument("--backbone", default="mlx-community/Qwen3-4B-Instruct-2507-4bit")
    ap.add_argument("--embed", default="BAAI/bge-m3")
    ap.add_argument("--judge", default="gemini-3.1-flash-lite")
    ap.add_argument("--batch-size", type=int, default=26)
    args = ap.parse_args()

    raw = json.loads(args.data.read_text(encoding="utf-8"))
    items = [x for x in raw if x["question_type"] == "knowledge-update"]
    args.out.mkdir(parents=True, exist_ok=True)
    print(f"Loaded {len(items)} LongMemEval knowledge-update items.")

    engine = MLXBatchEngine(args.backbone, batch_size=args.batch_size)
    ans_prompt = (PROMPTS / "baseline_answer.txt").read_text(encoding="utf-8")
    ext_prompt = (PROMPTS / "open_ledger_extract.txt").read_text(encoding="utf-8")

    # 1. Full Context
    t0 = time.perf_counter()
    fc_msgs = []
    for it in items:
        ctx = "\n\n".join(
            _fmt_session(si, dt, s)
            for si, (s, dt) in enumerate(zip(it["haystack_sessions"], it["haystack_dates"]))
        )
        # Truncate extreme single sessions safely to ~12k chars (~3k tokens) preserving chronological order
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
        turns = _user_turns(it["haystack_sessions"], it["haystack_dates"])
        t_rec = llm.embed([t["text"] for t in turns], model=args.embed)
        q_rec = llm.embed([it["question"]], model=args.embed)
        rag_w_recs.append(t_rec)
        rag_r_recs.append(q_rec)
        qv = q_rec["vectors"][0]
        top = sorted(
            ((_cosine(qv, v), i, t) for i, (v, t) in enumerate(zip(t_rec["vectors"], turns))),
            key=lambda x: x[0], reverse=True,
        )[:5]
        ctx = "\n\n".join(t["text"] for _, _, t in sorted(top, key=lambda x: x[1]))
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
            user_only = "\n".join(f"- {m['content']}" for m in s if m["role"] == "user")
            if len(user_only) > 6000:
                user_only = user_only[:6000]
            ext_msgs.append([
                {"role": "system", "content": ext_prompt},
                {"role": "user", "content": f"Session {si+1} (Date: {dt}):\n{user_only}"},
            ])
            ext_coords.append((ii, si, dt))
    ext_out = engine.chat_json_batch(ext_msgs, max_tokens=512)

    ledgers: list[dict[str, list[dict]]] = [{} for _ in items]
    sl_w_recs = []
    for (ii, si, dt), (data, recs) in zip(ext_coords, ext_out):
        sl_w_recs.extend(recs)
        for ev in data.get("events") or []:
            if not isinstance(ev, dict):
                continue
            utype = str(ev.get("utterance_type") or "assertion").lower()
            topic = _norm_topic(ev.get("topic") or "")
            val = str(ev.get("value") or "").strip()
            if not topic or not val or utype in ("hypothetical", "third_party"):
                continue
            # Match existing similar topic key to preserve deterministic superseding in open schema
            matched_key = next((k for k in ledgers[ii] if _topic_match(k, topic)), topic)
            vers = ledgers[ii].setdefault(matched_key, [])
            if utype == "historical":
                vers.append({"value": val, "status": "superseded", "date": dt, "session": si + 1})
            elif utype == "reaffirmation":
                if not any(r["status"] == "active" for r in vers):
                    vers.append({"value": val, "status": "active", "date": dt, "session": si + 1})
            elif utype == "correction":
                for r in vers:
                    if r["status"] == "active":
                        r["status"] = "retracted"
                vers.append({"value": val, "status": "active", "date": dt, "session": si + 1})
            else:  # assertion / temporal_update
                for r in vers:
                    if r["status"] == "active":
                        r["status"] = "superseded"
                vers.append({"value": val, "status": "active", "date": dt, "session": si + 1})

    # M3 Active-filtered retrieval: embed active facts + query to pass ONLY relevant active facts (+ top-2 turns fallback)
    sl_msgs = []
    for ii, it in enumerate(items):
        active_facts = [
            f"{k}: {r['value']} (updated {r['date']})"
            for k, vs in ledgers[ii].items()
            for r in vs if r["status"] == "active"
        ]
        # Retrieve top-8 relevant active facts via BGE-M3 if many
        if len(active_facts) > 10:
            f_vec = llm.embed(active_facts, model=args.embed)["vectors"]
            q_vec = llm.embed([it["question"]], model=args.embed)["vectors"][0]
            scored = sorted(zip(f_vec, active_facts), key=lambda x: _cosine(q_vec, x[0]), reverse=True)[:10]
            active_facts = [f for _, f in scored]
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
    verdicts = judge_lme(items, preds, judge_ep)

    summary = {"n_items": len(items), "backbone": args.backbone, "embed": args.embed, "judge": args.judge, "methods": {}}
    usage_map = {
        "full_context": {"write": llm.sum_usage([]), "read": llm.sum_usage(fc_recs)},
        "rag": {"write": llm.sum_usage(rag_w_recs), "read": llm.sum_usage(rag_r_recs + rag_ans_recs)},
        "stateledger_open": {"write": llm.sum_usage(sl_w_recs), "read": llm.sum_usage(sl_ans_recs)},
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
