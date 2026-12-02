"""GPU-batched lockstep runner for all 9 LedgerDial memory systems on local Apple Silicon MLX.

Processes dialogues in lockstep turn-by-turn (t = 0, 1, ..., max_T-1) so every dialogue remains
strictly causal (zero peeking at future turns) while batching independent dialogues on the GPU.
Writes the exact same output files as run_ledgerdial_benchmark.py for eval_ledgerdial.py.
"""
import argparse
import hashlib
import json
import math
import time
from pathlib import Path

from stateledger import llm
from stateledger.ledger import FactLedger, TRACKED_SLOTS, audit_ledger_dialogue, normalize_value, values_match
from stateledger.mlx_batch import MLXBatchEngine

ROOT = Path(__file__).resolve().parents[1]
PROMPTS = ROOT / "prompts"

ALL_METHODS = [
    "stateledger_never",
    "stateledger",
    "stateledger_always",
    "ablation_no_det",
    "llm_free",
    "rag",
    "summary",
    "window",
    "full_context",
]


def _prompt(name: str) -> str:
    return (PROMPTS / name).read_text(encoding="utf-8")


def _fmt_turn(t: dict) -> str:
    return f"[Turn {t['turn']} | {t['time']}]\nUser: {t['user']}\nAssistant: {t['assistant']}"


def _cosine(a: list, b: list) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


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


def _empty_tracker(n: int) -> list[dict]:
    return [{"write": [], "read": [], "adj": [], "triggers": 0, "cands": 0} for _ in range(n)]


def _pack_usage(tr: dict) -> dict:
    return {
        "write": llm.sum_usage(tr["write"]),
        "read": llm.sum_usage(tr["read"]),
        "adjudicator": {
            **llm.sum_usage(tr["adj"]),
            "triggers": tr["triggers"],
            "candidate_turns": tr["cands"],
        },
    }


def _extract_all_turns(dialogues: list[dict], engine: MLXBatchEngine) -> tuple[list[list[list[dict]]], list[list[list[dict]]]]:
    """Extract typed semantic events independently for every turn across all dialogues (shared & cached)."""
    sys_p = _prompt("sl_extract.txt")
    msgs = []
    coords = []
    for di, d in enumerate(dialogues):
        for ti, t in enumerate(d["turns"]):
            payload = json.dumps({"turn": t["turn"], "date": t["time"], "user_message": t["user"]}, ensure_ascii=False)
            msgs.append([{"role": "system", "content": sys_p}, {"role": "user", "content": payload}])
            coords.append((di, ti))

    res = engine.chat_json_batch(msgs, max_tokens=512)
    events_grid = [[[] for _ in d["turns"]] for d in dialogues]
    recs_grid = [[[] for _ in d["turns"]] for d in dialogues]
    for (di, ti), (data, recs) in zip(coords, res):
        evs = [e for e in (data.get("events") or []) if isinstance(e, dict) and e.get("slot") in TRACKED_SLOTS]
        events_grid[di][ti] = evs
        recs_grid[di][ti] = recs
    return events_grid, recs_grid


def run_stateledger_variant(
    dialogues: list[dict], mode: str, engine: MLXBatchEngine,
    events_grid: list, recs_grid: list,
) -> list[dict]:
    adj_prompt = _prompt("sl_adjudicate.txt")
    ans_prompt = _prompt("sl_answer.txt")
    n = len(dialogues)
    ledgers = [FactLedger() for _ in range(n)]
    trackers = _empty_tracker(n)

    max_t = max(len(d["turns"]) for d in dialogues)
    for ti in range(max_t):
        adj_msgs = []
        adj_meta = []  # (di, ev_idx, event, turn_dict)
        pending_apply = []  # (di, turn_dict, list of events/slots)

        for di, d in enumerate(dialogues):
            if ti >= len(d["turns"]):
                continue
            t = d["turns"][ti]
            trackers[di]["write"].extend(recs_grid[di][ti])
            evs = events_grid[di][ti]
            if not evs:
                continue
            trackers[di]["cands"] += 1
            for ev in evs:
                should_adj = (mode == "always") or (mode == "selective" and ledgers[di].needs_adjudication(ev)[0])
                if should_adj:
                    existing = [
                        {k: r[k] for k in ("value", "status", "valid_from", "valid_to", "source_turn", "recorded_date")}
                        for r in ledgers[di].slot_history("user", ev["slot"])
                    ]
                    payload = json.dumps({
                        "turn": t["turn"], "date": t["time"], "user_message": t["user"],
                        "candidate_event": ev, "existing_user_versions": existing,
                    }, ensure_ascii=False)
                    adj_msgs.append([{"role": "system", "content": adj_prompt}, {"role": "user", "content": payload}])
                    adj_meta.append((di, t, ev))
                else:
                    pending_apply.append((di, t, ev))

        # Apply non-adjudicated events immediately; batch-run adjudicated events on GPU.
        for di, t, ev in pending_apply:
            ledgers[di].apply_event(ev, t["turn"], t["time"], source_text=t["user"])

        if adj_msgs:
            adj_out = engine.chat_json_batch(adj_msgs, max_tokens=512)
            for (di, t, orig_ev), (data, recs) in zip(adj_meta, adj_out):
                trackers[di]["write"].extend(recs)
                trackers[di]["adj"].extend(recs)
                trackers[di]["triggers"] += 1
                if not data.get("should_apply", True):
                    continue
                resolved = data.get("event") if isinstance(data.get("event"), dict) else orig_ev
                ledgers[di].apply_event(resolved, t["turn"], t["time"], source_text=t["user"])

    # Phase 2: Batch-answer all probes via deterministic M3 evidence packet + grounded generator.
    ans_msgs = []
    ans_meta = []
    for di, d in enumerate(dialogues):
        for p in d["probes"]:
            ev = ledgers[di].read_evidence(p["question"])
            payload = json.dumps({"question": p["question"], "ledger_evidence": ev}, ensure_ascii=False, indent=1)
            ans_msgs.append([{"role": "system", "content": ans_prompt}, {"role": "user", "content": payload}])
            ans_meta.append((di, d, p))

    ans_recs = engine.chat_batch(ans_msgs, max_tokens=160, json_mode=False)
    ans_by_d = [[] for _ in range(n)]
    method_name = "stateledger" if mode == "selective" else f"stateledger_{mode}"
    for (di, d, p), rec in zip(ans_meta, ans_recs):
        trackers[di]["read"].append(rec)
        ans_by_d[di].append({
            "dialogue": d["id"], "style": d["style"], "method": method_name,
            "probe": p["id"], "type": p["type"], "slot": p["slot"], "answer": rec["text"].strip(),
        })

    ordered = []
    for di, d in enumerate(dialogues):
        recs = ledgers[di].user_records_by_slot()
        ordered.append({
            "dialogue": d["id"], "style": d["style"], "method": method_name,
            "answers": ans_by_d[di], "usage": _pack_usage(trackers[di]),
            "ledger_audit": audit_ledger_dialogue(d, recs), "records": recs,
        })
    return ordered


def run_ablation_no_det(
    dialogues: list[dict], engine: MLXBatchEngine, events_grid: list, recs_grid: list,
) -> list[dict]:
    upd_prompt = _prompt("ablation_no_det.txt")
    ans_prompt = _prompt("baseline_answer.txt")
    n = len(dialogues)
    stores: list[dict[str, list[dict]]] = [{} for _ in range(n)]
    trackers = _empty_tracker(n)

    max_t = max(len(d["turns"]) for d in dialogues)
    for ti in range(max_t):
        upd_msgs = []
        upd_meta = []
        for di, d in enumerate(dialogues):
            if ti >= len(d["turns"]):
                continue
            t = d["turns"][ti]
            trackers[di]["write"].extend(recs_grid[di][ti])
            for ev in events_grid[di][ti]:
                slot = ev["slot"]
                payload = json.dumps({
                    "turn": t["turn"], "date": t["time"], "slot": slot,
                    "existing_records": stores[di].get(slot, []), "extracted_event": ev,
                }, ensure_ascii=False)
                upd_msgs.append([{"role": "system", "content": upd_prompt}, {"role": "user", "content": payload}])
                upd_meta.append((di, t, slot))

        if upd_msgs:
            out = engine.chat_json_batch(upd_msgs, max_tokens=512)
            for (di, t, slot), (data, recs) in zip(upd_meta, out):
                trackers[di]["write"].extend(recs)
                new_recs = data.get("records")
                if isinstance(new_recs, list):
                    cleaned = []
                    for r in new_recs:
                        if isinstance(r, dict) and "value" in r:
                            cleaned.append({
                                "value": normalize_value(r.get("value"), True) or str(r.get("value")),
                                "status": str(r.get("status") or "active").lower(),
                                "valid_from": str(r.get("valid_from") or t["time"]),
                                "valid_to": r.get("valid_to"),
                                "source_turn": int(r["source_turn"]) if r.get("source_turn") is not None else t["turn"],
                                "closed_turn": int(r["closed_turn"]) if r.get("closed_turn") is not None else None,
                            })
                    stores[di][slot] = cleaned

    ans_msgs, ans_meta = [], []
    for di, d in enumerate(dialogues):
        mem_txt = json.dumps(stores[di], ensure_ascii=False, indent=1)
        for p in d["probes"]:
            ans_msgs.append([
                {"role": "system", "content": ans_prompt},
                {"role": "user", "content": f"Stored user memory:\n{mem_txt}\n\nQuestion: {p['question']}"},
            ])
            ans_meta.append((di, d, p))

    ans_recs = engine.chat_batch(ans_msgs, max_tokens=160, json_mode=False)
    ans_by_d = [[] for _ in range(n)]
    for (di, d, p), rec in zip(ans_meta, ans_recs):
        trackers[di]["read"].append(rec)
        ans_by_d[di].append({
            "dialogue": d["id"], "style": d["style"], "method": "ablation_no_det",
            "probe": p["id"], "type": p["type"], "slot": p["slot"], "answer": rec["text"].strip(),
        })

    return [
        {
            "dialogue": d["id"], "style": d["style"], "method": "ablation_no_det",
            "answers": ans_by_d[di], "usage": _pack_usage(trackers[di]),
            "ledger_audit": audit_ledger_dialogue(d, stores[di]), "records": stores[di],
        }
        for di, d in enumerate(dialogues)
    ]


def run_llm_free(dialogues: list[dict], engine: MLXBatchEngine) -> list[dict]:
    w_prompt = _prompt("b3_free_update.txt")
    ans_prompt = _prompt("baseline_answer.txt")
    n = len(dialogues)
    stores: list[dict[str, list[dict]]] = [{} for _ in range(n)]
    trackers = _empty_tracker(n)

    def _snap(st: dict) -> dict:
        out = {}
        for slot, vs in st.items():
            act = [v["value"] for v in vs if v["status"] == "active"]
            if act:
                out[slot] = act[-1]
        return out

    max_t = max(len(d["turns"]) for d in dialogues)
    for ti in range(max_t):
        msgs, meta = [], []
        for di, d in enumerate(dialogues):
            if ti >= len(d["turns"]):
                continue
            t = d["turns"][ti]
            payload = json.dumps({
                "turn": t["turn"], "date": t["time"], "user_message": t["user"],
                "current_memory": _snap(stores[di]),
            }, ensure_ascii=False)
            msgs.append([{"role": "system", "content": w_prompt}, {"role": "user", "content": payload}])
            meta.append((di, t))

        out = engine.chat_json_batch(msgs, max_tokens=384)
        for (di, t), (data, recs) in zip(meta, out):
            trackers[di]["write"].extend(recs)
            for op in data.get("ops") or []:
                if not isinstance(op, dict):
                    continue
                action = str(op.get("action") or "NOOP").upper()
                slot = op.get("slot")
                if slot not in TRACKED_SLOTS or action == "NOOP":
                    continue
                versions = stores[di].setdefault(slot, [])
                active = [r for r in versions if r["status"] == "active"]
                val = normalize_value(op.get("value"), True)
                if action == "DELETE":
                    for r in active:
                        r.update(status="retracted", closed_turn=t["turn"])
                elif action in ("ADD", "UPDATE") and val:
                    if active and values_match(active[-1]["value"], val, slot):
                        continue
                    for r in active:
                        r.update(status="superseded", valid_to=t["time"], closed_turn=t["turn"])
                    versions.append({
                        "value": val, "status": "active", "valid_from": t["time"], "valid_to": None,
                        "source_turn": t["turn"], "recorded_date": t["time"], "closed_turn": None,
                    })

    ans_msgs, ans_meta = [], []
    for di, d in enumerate(dialogues):
        mem_view = {}
        for slot, vs in stores[di].items():
            kept = [{k: v[k] for k in ("value", "status", "valid_from", "valid_to")} for v in vs if v["status"] != "retracted"]
            if kept:
                mem_view[slot] = kept
        mem_txt = json.dumps(mem_view, ensure_ascii=False, indent=1)
        for p in d["probes"]:
            ans_msgs.append([
                {"role": "system", "content": ans_prompt},
                {"role": "user", "content": f"Stored user memory:\n{mem_txt}\n\nQuestion: {p['question']}"},
            ])
            ans_meta.append((di, d, p))

    ans_recs = engine.chat_batch(ans_msgs, max_tokens=160, json_mode=False)
    ans_by_d = [[] for _ in range(n)]
    for (di, d, p), rec in zip(ans_meta, ans_recs):
        trackers[di]["read"].append(rec)
        ans_by_d[di].append({
            "dialogue": d["id"], "style": d["style"], "method": "llm_free",
            "probe": p["id"], "type": p["type"], "slot": p["slot"], "answer": rec["text"].strip(),
        })

    return [
        {
            "dialogue": d["id"], "style": d["style"], "method": "llm_free",
            "answers": ans_by_d[di], "usage": _pack_usage(trackers[di]),
            "ledger_audit": audit_ledger_dialogue(d, stores[di]), "records": stores[di],
        }
        for di, d in enumerate(dialogues)
    ]


def run_summary(dialogues: list[dict], engine: MLXBatchEngine) -> list[dict]:
    sum_prompt = _prompt("baseline_summary.txt")
    ans_prompt = _prompt("baseline_answer.txt")
    n = len(dialogues)
    summaries = ["(No facts yet.)"] * n
    trackers = _empty_tracker(n)

    max_t = max(len(d["turns"]) for d in dialogues)
    for ti in range(max_t):
        msgs, active_di = [], []
        for di, d in enumerate(dialogues):
            if ti >= len(d["turns"]):
                continue
            t = d["turns"][ti]
            msg = f"Previous summary:\n{summaries[di]}\n\nNew message [Turn {t['turn']} | {t['time']}]:\nUser: {t['user']}"
            msgs.append([{"role": "system", "content": sum_prompt}, {"role": "user", "content": msg}])
            active_di.append(di)

        recs = engine.chat_batch(msgs, max_tokens=320, json_mode=False)
        for di, rec in zip(active_di, recs):
            trackers[di]["write"].append(rec)
            summaries[di] = rec["text"].strip()

    ans_msgs, ans_meta = [], []
    for di, d in enumerate(dialogues):
        for p in d["probes"]:
            ans_msgs.append([
                {"role": "system", "content": ans_prompt},
                {"role": "user", "content": f"User memory summary:\n{summaries[di]}\n\nQuestion: {p['question']}"},
            ])
            ans_meta.append((di, d, p))

    ans_recs = engine.chat_batch(ans_msgs, max_tokens=160, json_mode=False)
    ans_by_d = [[] for _ in range(n)]
    for (di, d, p), rec in zip(ans_meta, ans_recs):
        trackers[di]["read"].append(rec)
        ans_by_d[di].append({
            "dialogue": d["id"], "style": d["style"], "method": "summary",
            "probe": p["id"], "type": p["type"], "slot": p["slot"], "answer": rec["text"].strip(),
        })

    return [
        {
            "dialogue": d["id"], "style": d["style"], "method": "summary",
            "answers": ans_by_d[di], "usage": _pack_usage(trackers[di]),
            "ledger_audit": None, "records": None,
        }
        for di, d in enumerate(dialogues)
    ]


def run_context_baseline(dialogues: list[dict], method: str, engine: MLXBatchEngine, embed_ep: dict | None) -> list[dict]:
    ans_prompt = _prompt("baseline_answer.txt")
    n = len(dialogues)
    trackers = _empty_tracker(n)
    ans_msgs, ans_meta = [], []

    for di, d in enumerate(dialogues):
        turns = d["turns"]
        if method == "window":
            ctx = "\n\n".join(_fmt_turn(t) for t in turns[-4:])
            for p in d["probes"]:
                ans_msgs.append([
                    {"role": "system", "content": ans_prompt},
                    {"role": "user", "content": f"Recent conversation turns:\n{ctx}\n\nQuestion: {p['question']}"},
                ])
                ans_meta.append((di, d, p))
        elif method == "full_context":
            ctx = "\n\n".join(_fmt_turn(t) for t in turns)
            for p in d["probes"]:
                ans_msgs.append([
                    {"role": "system", "content": ans_prompt},
                    {"role": "user", "content": f"Full conversation transcript:\n{ctx}\n\nQuestion: {p['question']}"},
                ])
                ans_meta.append((di, d, p))
        elif method == "rag":
            t_rec = llm.embed([_fmt_turn(t) for t in turns], **embed_ep)
            trackers[di]["write"].append(t_rec)
            q_rec = llm.embed([p["question"] for p in d["probes"]], **embed_ep)
            trackers[di]["read"].append(q_rec)
            for p, qv in zip(d["probes"], q_rec["vectors"]):
                scored = sorted(
                    ((_cosine(qv, v), i, t) for i, (v, t) in enumerate(zip(t_rec["vectors"], turns))),
                    key=lambda x: x[0], reverse=True,
                )[:4]
                chosen = [t for _, _, t in sorted(scored, key=lambda x: x[1])]
                ctx = "\n\n".join(_fmt_turn(t) for t in chosen)
                ans_msgs.append([
                    {"role": "system", "content": ans_prompt},
                    {"role": "user", "content": f"Retrieved conversation turns:\n{ctx}\n\nQuestion: {p['question']}"},
                ])
                ans_meta.append((di, d, p))

    ans_recs = engine.chat_batch(ans_msgs, max_tokens=160, json_mode=False)
    ans_by_d = [[] for _ in range(n)]
    for (di, d, p), rec in zip(ans_meta, ans_recs):
        trackers[di]["read"].append(rec)
        ans_by_d[di].append({
            "dialogue": d["id"], "style": d["style"], "method": method,
            "probe": p["id"], "type": p["type"], "slot": p["slot"], "answer": rec["text"].strip(),
        })

    return [
        {
            "dialogue": d["id"], "style": d["style"], "method": method,
            "answers": ans_by_d[di], "usage": _pack_usage(trackers[di]),
            "ledger_audit": None, "records": None,
        }
        for di, d in enumerate(dialogues)
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--methods", default=",".join(ALL_METHODS))
    ap.add_argument("--backbone", default="mlx-community/Qwen3-4B-Instruct-2507-4bit")
    ap.add_argument("--embed", default="gemini-embedding-001")
    ap.add_argument("--batch-size", type=int, default=24)
    args = ap.parse_args()

    methods = [m.strip() for m in args.methods.split(",") if m.strip()]
    dialogues = [json.loads(l) for l in args.data.read_text(encoding="utf-8").splitlines() if l.strip()]
    embed_ep = (
        {"model": args.embed, "base_url": None, "api_key": None}
        if args.embed.startswith(("BAAI/", "intfloat/"))
        else llm.endpoint("JUDGE", model_override=args.embed)
    )

    t_load = time.perf_counter()
    engine = MLXBatchEngine(args.backbone, batch_size=args.batch_size)
    print(f"Loaded {args.backbone} in {time.perf_counter() - t_load:.1f}s (batch_size={args.batch_size})")

    args.out.mkdir(parents=True, exist_ok=True)
    meta = {
        "data": str(args.data),
        "data_sha256": hashlib.sha256(args.data.read_bytes()).hexdigest(),
        "n_dialogues": len(dialogues),
        "n_probes": sum(len(d["probes"]) for d in dialogues),
        "methods": methods,
        "backbone": {"model": args.backbone, "backend": "mlx_lm.batch_generate", "batch_size": args.batch_size},
        "embedding": llm.describe(embed_ep),
    }
    (args.out / "config.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Pre-extract once if any StateLedger / ablation_no_det method is requested.
    events_grid = recs_grid = None
    if any(m in ("stateledger", "stateledger_never", "stateledger_always", "ablation_no_det") for m in methods):
        t0 = time.perf_counter()
        events_grid, recs_grid = _extract_all_turns(dialogues, engine)
        print(f"[extract_all_turns] {sum(len(d['turns']) for d in dialogues)} turns in {time.perf_counter() - t0:.1f}s")

    usage_summary = {}
    for method in methods:
        t0 = time.perf_counter()
        if method == "stateledger":
            ordered = run_stateledger_variant(dialogues, "selective", engine, events_grid, recs_grid)
        elif method == "stateledger_never":
            ordered = run_stateledger_variant(dialogues, "never", engine, events_grid, recs_grid)
        elif method == "stateledger_always":
            ordered = run_stateledger_variant(dialogues, "always", engine, events_grid, recs_grid)
        elif method == "ablation_no_det":
            ordered = run_ablation_no_det(dialogues, engine, events_grid, recs_grid)
        elif method == "llm_free":
            ordered = run_llm_free(dialogues, engine)
        elif method == "summary":
            ordered = run_summary(dialogues, engine)
        elif method in ("window", "rag", "full_context"):
            ordered = run_context_baseline(dialogues, method, engine, embed_ep)
        else:
            raise ValueError(f"Unknown method: {method}")

        ans_path = args.out / f"answers_{method}.jsonl"
        ans_path.write_text(
            "\n".join(json.dumps(a, ensure_ascii=False) for r in ordered for a in r["answers"]) + "\n",
            encoding="utf-8",
        )
        trace_path = args.out / f"traces_{method}.jsonl"
        trace_path.write_text(
            "\n".join(
                json.dumps({
                    "dialogue": r["dialogue"], "style": r["style"], "method": method,
                    "usage": r["usage"], "ledger_audit": r["ledger_audit"], "records": r["records"],
                }, ensure_ascii=False)
                for r in ordered
            ) + "\n",
            encoding="utf-8",
        )
        usage_summary[method] = _aggregate_usage(ordered)
        w = usage_summary[method]["write"]
        rd = usage_summary[method]["read"]
        print(f"[{method:<18}] {time.perf_counter() - t0:5.1f}s | W_calls={w['calls']} R_calls={rd['calls']}")

    (args.out / "usage_summary.json").write_text(
        json.dumps(usage_summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"ALL DONE -> {args.out}")


if __name__ == "__main__":
    main()
