"""Evaluate LedgerDial benchmark runs with a shared LLM judge + ledger-level FIR/MUR + clustered bootstrap CIs.

Example:
  .venv/bin/python scripts/eval_ledgerdial.py \
      --data data/ledgerdial/dev.jsonl \
      --run results/ledgerdial_dev \
      --judge gemini-3.1-flash-lite \
      --workers 20
"""
import argparse
import hashlib
import json
import random
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from tqdm import tqdm

from stateledger import llm

ROOT = Path(__file__).resolve().parents[1]
JUDGE_PROMPT = (ROOT / "prompts" / "ledgerdial_judge.txt").read_text(encoding="utf-8")
FROZEN_PROMPT_SHA = "730a4a0c402a2aedb1d652bedb55fedfcde727d491a702f46e8fc2f45f1f452b"

CURRENT_TYPES = {
    "current_after_update", "correction", "evidence_withdrawal", "temporal_negation",
    "historical_robust", "distractor_robust", "reaffirmed", "stable",
}
NON_UPDATING_TYPES = {"historical_robust", "distractor_robust", "reaffirmed"}
RETRACTION_TYPES = {"correction", "ever_after_correction", "evidence_withdrawal"}


def valid_grade(v: dict) -> bool:
    # A nonempty string such as "false" is truthy in Python.
    return (isinstance(v, dict) and v.get("reason") != "judge_missing"
            and all(type(v.get(field)) is bool for field in ("correct", "used_stale", "used_wrong")))


def item_cache_key(judge_model: str, p: dict, ans: str) -> str:
    fields = [judge_model, p["question"], p["type"], p["gold"], p["stale"], p["wrong"], ans]
    digest = hashlib.sha256(JUDGE_PROMPT.encode()).hexdigest()
    # Only the original rubric may reuse historical per-item verdicts.
    if digest != FROZEN_PROMPT_SHA:
        fields.append(digest)
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False).encode()).hexdigest()


def judge_batch(items: list[tuple[str, dict, str]], judge_ep: dict, retry: bool = False) -> tuple[dict, list]:
    """Grade a batch of independent (item_id, probe, answer) tuples in one LLM call."""
    payload = [
        {
            "id": "retry_" + iid if retry else iid,
            "question": p["question"],
            "probe_type": p["type"],
            "gold": p["gold"],
            "stale": p["stale"],
            "wrong": p["wrong"],
            "answer": ans,
        }
        for iid, p, ans in items
    ]
    data, recs = llm.chat_json(
        [{"role": "system", "content": JUDGE_PROMPT},
         {"role": "user", "content": json.dumps({"items": payload}, ensure_ascii=False)}],
        judge_ep, temperature=0.0, max_tokens=2048,
    )
    by_id = defaultdict(list)
    rows = data.get("verdicts") if isinstance(data, dict) else None
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict) and isinstance(row.get("id"), str):
            by_id[row["id"]].append(row)
    out = {}
    missing = []
    for iid, p, ans in items:
        matches = by_id["retry_" + iid if retry else iid]
        if len(matches) != 1 or not valid_grade(matches[0]):
            missing.append((iid, p, ans))
        else:
            v = matches[0]
            out[iid] = {
                "correct": v["correct"],
                "used_stale": v["used_stale"] if p["stale"] else False,
                "used_wrong": v["used_wrong"] if p["wrong"] else False,
                "reason": str(v.get("reason") or ""),
            }
    if missing and retry:
        raise ValueError(f"Invalid or missing verdict for {missing[0][0]} after retry")
    for single in missing:
        sub_out, sub_recs = judge_batch([single], judge_ep, retry=True)
        out.update(sub_out)
        recs.extend(sub_recs)
    return out, recs


def clustered_bootstrap_rate(by_dialogue: dict[str, tuple[int, int]], draws: int = 10000, seed: int = 0) -> list[float]:
    clusters = [by_dialogue[k] for k in sorted(by_dialogue)]
    if not clusters or sum(n for _, n in clusters) == 0:
        return [0.0, 0.0]
    rng = random.Random(seed)
    vals = []
    for _ in range(draws):
        sample = rng.choices(clusters, k=len(clusters))
        num = sum(a for a, _ in sample)
        den = sum(b for _, b in sample)
        vals.append(100.0 * num / den if den else 0.0)
    vals.sort()
    return [round(vals[int(0.025 * draws)], 2), round(vals[int(0.975 * draws)], 2)]


def clustered_bootstrap_delta(
    a_by_d: dict[str, tuple[int, int]], b_by_d: dict[str, tuple[int, int]],
    draws: int = 10000, seed: int = 0,
) -> dict:
    keys = sorted(set(a_by_d) & set(b_by_d))
    clusters = [(a_by_d[k][0] - b_by_d[k][0], a_by_d[k][1]) for k in keys]
    point = 100.0 * sum(x for x, _ in clusters) / sum(n for _, n in clusters)
    rng = random.Random(seed)
    vals = []
    for _ in range(draws):
        sample = rng.choices(clusters, k=len(clusters))
        diff = sum(x for x, _ in sample)
        den = sum(n for _, n in sample)
        vals.append(100.0 * diff / den if den else 0.0)
    vals.sort()
    return {
        "delta_pp": round(point, 2),
        "ci95_pp": [round(vals[int(0.025 * draws)], 2), round(vals[int(0.975 * draws)], 2)],
    }


def pct(num: int, den: int) -> float:
    return round(100.0 * num / den, 2) if den else 0.0


def score_batches(batches: list, endpoint: dict, workers: int, min_interval: float):
    if workers == 1:
        last = None
        for keys, items in batches:
            if last is not None and min_interval:
                time.sleep(max(0, last + min_interval - time.monotonic()))
            last = time.monotonic()
            yield keys, judge_batch(items, endpoint)
        return
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = {pool.submit(judge_batch, items, endpoint): keys for keys, items in batches}
        try:
            for job in as_completed(jobs):
                yield jobs[job], job.result()
        finally:
            for job in jobs:
                job.cancel()


def reuse_primary(model: str, jobs: dict, cached: dict, primary: list) -> dict:
    """Enforce the frozen same-probe rule before consulting cross-probe cache entries."""
    if model != "gemini-3.1-flash-lite" or hashlib.sha256(JUDGE_PROMPT.encode()).hexdigest() != FROZEN_PROMPT_SHA:
        raise ValueError("Primary judgments require the original grading model and rubric")
    original = {(d["id"], q["id"]): q for d in primary for q in d["questions"]}
    if len(original) != sum(len(d["questions"]) for d in primary):
        raise ValueError("Repeated primary question")
    fields = ("correct", "used_stale", "used_wrong")
    summary = {"matched": 0, "conflicts": []}
    for job, question in jobs.items():
        key, answer = job
        q = original.get(key)
        if (not q or q["judge"] != question.get("judge") or
                any(q[k] != question[k] for k in ("question", "type", "gold", "stale", "wrong", "slot"))):
            raise ValueError("Changed or missing primary question")
        matches = [a for a in q["answers"].values() if a["answer"] == answer]
        if not matches:
            continue
        if not all(map(valid_grade, matches)) or len({tuple(v[k] for k in fields) for v in matches}) != 1:
            raise ValueError("Conflicting grades within the original probe")
        same = {k: matches[0][k] for k in fields}
        summary["matched"] += 1
        if job in cached and any(cached[job][k] != same[k] for k in fields):
            summary["conflicts"].append(dict(probe=key[1], answer=answer, same=same,
                                              cache={k: cached[job][k] for k in fields}))
        cached[job] = dict(same, reason=matches[0].get("reason", ""))
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--judge", default="gemini-3.1-flash-lite")
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--min-interval", type=float, default=0.0,
                    help="Minimum seconds between batch starts when using one worker")
    ap.add_argument("--match-primary", action="store_true",
                    help="Give same-question LedgerDial judgments precedence over cross-question cache hits")
    ap.add_argument("--check-cache", action="store_true", help="Estimate outstanding judge work without contacting the API")
    args = ap.parse_args()
    if args.batch_size <= 0 or args.workers <= 0 or args.min_interval < 0 or (args.min_interval and args.workers != 1):
        ap.error("Use positive batch and worker counts. Spacing requests requires one worker and a nonnegative interval.")

    dialogues = [json.loads(l) for l in args.data.read_text(encoding="utf-8").splitlines() if l.strip()]
    probes_by_key = {(d["id"], p["id"]): p for d in dialogues for p in d["probes"]}
    style_by_d = {d["id"]: d["style"] for d in dialogues}
    if (not probes_by_key or len(style_by_d) != len(dialogues)
            or len(probes_by_key) != sum(len(d["probes"]) for d in dialogues)):
        raise ValueError("Missing probes or duplicate identifiers")
    judge_ep = llm.endpoint("JUDGE", model_override=args.judge)

    ans_files = sorted(args.run.glob("answers_*.jsonl"))
    methods = [f.stem.removeprefix("answers_") for f in ans_files]
    if not methods:
        raise RuntimeError(f"No answers_*.jsonl found in {args.run}")

    # Deduplicate (probe_key, answer_text) and sort deterministically by hash so batches mix unrelated dialogues.
    all_rows_by_method: dict[str, list[dict]] = {}
    unique_jobs = {}
    for m in methods:
        rows = [json.loads(l) for l in (args.run / f"answers_{m}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        if (len(rows) != len(probes_by_key) or {(r["dialogue"], r["probe"]) for r in rows} != probes_by_key.keys()
                or any(r["method"] != m for r in rows)):
            raise ValueError(f"Missing, repeated or mislabeled predictions in {m}")
        all_rows_by_method[m] = rows
        for r in rows:
            pk = (r["dialogue"], r["probe"])
            jk = (pk, r["answer"])
            if jk not in unique_jobs:
                unique_jobs[jk] = probes_by_key[pk]

    judge_cache_dir = ROOT / ".cache" / "judge"

    def _item_cache_path(judge_model: str, p: dict, ans: str) -> Path:
        return judge_cache_dir / f"{item_cache_key(judge_model, p, ans)}.json"

    verdicts = {}
    for jk, p in unique_jobs.items():
        cp = _item_cache_path(judge_ep["model"], p, jk[1])
        if cp.exists():
            try:
                grade = json.loads(cp.read_text(encoding="utf-8"))
                if valid_grade(grade):
                    verdicts[jk] = grade
                    continue
            except json.JSONDecodeError:
                pass
    comparison = {}
    if args.match_primary:
        from stateledger.ledgerdial.explorer import load_trace
        path = ROOT / "docs/report/evidence/primary-trace.jsonl.xz"
        comparison = reuse_primary(judge_ep["model"], unique_jobs, verdicts, load_trace(path))
        comparison["primary_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    uncached_keys = [jk for jk in unique_jobs if jk not in verdicts]

    ordered_keys = sorted(uncached_keys, key=lambda jk: hashlib.sha256(f"{jk[0]}|{jk[1]}".encode()).hexdigest())
    batches = []
    for i in range(0, len(ordered_keys), args.batch_size):
        chunk = ordered_keys[i:i + args.batch_size]
        batches.append((chunk, [(f"item_{j}", unique_jobs[jk], jk[1]) for j, jk in enumerate(chunk)]))

    print(json.dumps(dict(methods=methods, predictions=sum(map(len, all_rows_by_method.values())),
                          jobs=len(unique_jobs), cached=len(verdicts), remaining=len(uncached_keys),
                          batches=len(batches), batch_size=args.batch_size)))
    if comparison:
        print("Matched primary judgments:", json.dumps(comparison))
    if args.check_cache:
        return
    judge_usage_recs = []
    pending = score_batches(batches, judge_ep, args.workers, args.min_interval)
    for chunk, (res_map, recs) in tqdm(pending, total=len(batches), desc="judge_batches"):
        judge_usage_recs.extend(recs)
        for j, jk in enumerate(chunk):
            v = res_map[f"item_{j}"]
            verdicts[jk] = v
            cp = _item_cache_path(judge_ep["model"], unique_jobs[jk], jk[1])
            llm._atomic_write(cp, json.dumps(v, ensure_ascii=False))

    usage_summary = json.loads((args.run / "usage_summary.json").read_text(encoding="utf-8")) if (args.run / "usage_summary.json").exists() else {}

    summary_methods = {}
    per_dialogue_overall = {}
    per_dialogue_cfa = {}
    per_dialogue_nonupd = {}
    per_dialogue_smr = {}
    per_dialogue_wrong = {}

    for m in methods:
        rows = all_rows_by_method[m]
        judged_rows = []
        tot_ok = tot_n = 0
        cfa_ok = cfa_n = 0
        smr_bad = smr_n = 0
        wrong_bad = wrong_n = 0
        pro_bad = pro_n = 0
        nonupd_ok = nonupd_n = 0

        by_type = defaultdict(lambda: Counter())
        by_style = defaultdict(lambda: Counter())
        d_overall = defaultdict(lambda: [0, 0])
        d_cfa = defaultdict(lambda: [0, 0])
        d_nonupd = defaultdict(lambda: [0, 0])
        d_smr = defaultdict(lambda: [0, 0])
        d_wrong = defaultdict(lambda: [0, 0])

        for r in rows:
            pk = (r["dialogue"], r["probe"])
            p = probes_by_key[pk]
            v = verdicts[(pk, r["answer"])]
            d_id = r["dialogue"]
            st = style_by_d[d_id]
            pt = p["type"]

            ok = int(v["correct"])
            us = int(v["used_stale"])
            uw = int(v["used_wrong"])

            tot_ok += ok
            tot_n += 1
            d_overall[d_id][0] += ok
            d_overall[d_id][1] += 1

            by_type[pt]["ok"] += ok
            by_type[pt]["n"] += 1
            by_type[pt]["stale"] += us
            by_type[pt]["wrong"] += uw

            by_style[st]["ok"] += ok
            by_style[st]["n"] += 1
            by_style[st]["stale"] += us
            by_style[st]["wrong"] += uw

            if pt in CURRENT_TYPES:
                cfa_ok += ok
                cfa_n += 1
                d_cfa[d_id][0] += ok
                d_cfa[d_id][1] += 1

            if pt in NON_UPDATING_TYPES:
                nonupd_ok += ok
                nonupd_n += 1
                d_nonupd[d_id][0] += ok
                d_nonupd[d_id][1] += 1

            if p["stale"]:
                smr_bad += us
                smr_n += 1
                d_smr[d_id][0] += us
                d_smr[d_id][1] += 1

            if p["wrong"]:
                wrong_bad += uw
                wrong_n += 1
                d_wrong[d_id][0] += uw
                d_wrong[d_id][1] += 1

            if pt in RETRACTION_TYPES and p["stale"]:
                pro_bad += us
                pro_n += 1

            judged_rows.append({**r, "gold": p["gold"], "stale": p["stale"], "wrong": p["wrong"], **v})

        (args.run / f"judged_{m}.jsonl").write_text(
            "\n".join(json.dumps(x, ensure_ascii=False) for x in judged_rows) + "\n", encoding="utf-8"
        )

        # Aggregate ledger-level metrics if traces have ledger_audit
        ledger_metrics = None
        trace_path = args.run / f"traces_{m}.jsonl"
        if trace_path.exists():
            lc = Counter()
            has_audit = False
            d_fir = {}
            d_mur = {}
            for line in trace_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                tr = json.loads(line)
                aud = tr.get("ledger_audit")
                if aud is not None:
                    has_audit = True
                    lc.update(aud)
                    d_fir[tr["dialogue"]] = (aud.get("false_invalidations", 0), aud.get("fir_checks", 0))
                    d_mur[tr["dialogue"]] = (aud.get("missed_updates", 0), aud.get("required_updates", 0))
            if has_audit:
                ledger_metrics = {
                    "fir": pct(lc["false_invalidations"], lc["fir_checks"]),
                    "fir_ci95": clustered_bootstrap_rate(d_fir),
                    "false_invalidations": lc["false_invalidations"],
                    "fir_checks": lc["fir_checks"],
                    "distractor_fir": pct(lc["distractor_false_invalidations"], lc["distractor_slot_checks"]),
                    "distractor_false_invalidations": lc["distractor_false_invalidations"],
                    "distractor_slot_checks": lc["distractor_slot_checks"],
                    "mur": pct(lc["missed_updates"], lc["required_updates"]),
                    "mur_ci95": clustered_bootstrap_rate(d_mur),
                    "missed_updates": lc["missed_updates"],
                    "required_updates": lc["required_updates"],
                    "transition_acc": pct(lc["transitions_correct"], lc["required_updates"]),
                    "source_match_rate": pct(lc["source_matches"], lc["source_checks"]),
                }

        per_dialogue_overall[m] = {k: tuple(v) for k, v in d_overall.items()}
        per_dialogue_cfa[m] = {k: tuple(v) for k, v in d_cfa.items()}
        per_dialogue_nonupd[m] = {k: tuple(v) for k, v in d_nonupd.items()}
        per_dialogue_smr[m] = {k: tuple(v) for k, v in d_smr.items()}
        per_dialogue_wrong[m] = {k: tuple(v) for k, v in d_wrong.items()}

        summary_methods[m] = {
            "overall_acc": pct(tot_ok, tot_n),
            "overall_ci95": clustered_bootstrap_rate(per_dialogue_overall[m]),
            "overall_ok": tot_ok, "overall_n": tot_n,
            "cfa": pct(cfa_ok, cfa_n),
            "cfa_ci95": clustered_bootstrap_rate(per_dialogue_cfa[m]),
            "non_updating_acc": pct(nonupd_ok, nonupd_n),
            "non_updating_ci95": clustered_bootstrap_rate(per_dialogue_nonupd[m]),
            "smr": pct(smr_bad, smr_n),
            "smr_ci95": clustered_bootstrap_rate(per_dialogue_smr[m]),
            "smr_bad": smr_bad, "smr_n": smr_n,
            "wrong_value_rate": pct(wrong_bad, wrong_n),
            "wrong_ci95": clustered_bootstrap_rate(per_dialogue_wrong[m]),
            "wrong_bad": wrong_bad, "wrong_n": wrong_n,
            "pro": pct(pro_bad, pro_n),
            "pro_bad": pro_bad, "pro_n": pro_n,
            "by_type": {
                t: {"acc": pct(c["ok"], c["n"]), "ok": c["ok"], "n": c["n"], "stale": c["stale"], "wrong": c["wrong"]}
                for t, c in sorted(by_type.items())
            },
            "by_style": {
                s: {"acc": pct(c["ok"], c["n"]), "ok": c["ok"], "n": c["n"], "stale": c["stale"], "wrong": c["wrong"]}
                for s, c in sorted(by_style.items())
            },
            "ledger": ledger_metrics,
            "usage": usage_summary.get(m),
        }

    # Paired clustered-bootstrap deltas against key baselines
    paired = {}
    if "stateledger" in methods:
        for base in ("llm_free", "ablation_no_det", "rag", "summary", "window", "stateledger_never", "stateledger_always", "full_context"):
            if base in methods:
                paired[f"stateledger_vs_{base}"] = {
                    "overall": clustered_bootstrap_delta(per_dialogue_overall["stateledger"], per_dialogue_overall[base]),
                    "cfa": clustered_bootstrap_delta(per_dialogue_cfa["stateledger"], per_dialogue_cfa[base]),
                    "non_updating": clustered_bootstrap_delta(per_dialogue_nonupd["stateledger"], per_dialogue_nonupd[base]),
                    "smr": clustered_bootstrap_delta(per_dialogue_smr["stateledger"], per_dialogue_smr[base]),
                    "wrong_value": clustered_bootstrap_delta(per_dialogue_wrong["stateledger"], per_dialogue_wrong[base]),
                }

    report = {
        "data": str(args.data),
        "judge": llm.describe(judge_ep),
        "judge_usage": llm.sum_usage(judge_usage_recs),
        "n_dialogues": len(dialogues),
        "n_probes": len(probes_by_key),
        "methods": summary_methods,
        "paired_deltas": paired,
    }
    if comparison:
        report["primary_matches"] = comparison
    (args.run / "eval_summary.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Compact console summary table
    print("\n=== LEDGERDIAL EVALUATION SUMMARY ===")
    hdr = f"{'Method':<20} {'Overall':>8} {'CFA':>7} {'NonUpd':>7} {'SMR↓':>7} {'Wrong↓':>7} {'PRO↓':>7} {'FIR↓':>7} {'MUR↓':>7} {'WCalls':>7}"
    print(hdr)
    print("-" * len(hdr))
    for m in methods:
        s = summary_methods[m]
        led = s["ledger"] or {}
        fir = f"{led['fir']:.1f}%" if "fir" in led else "—"
        mur = f"{led['mur']:.1f}%" if "mur" in led else "—"
        wc = str(s["usage"]["write"]["calls"]) if s.get("usage") else "—"
        print(f"{m:<20} {s['overall_acc']:>7.1f}% {s['cfa']:>6.1f}% {s['non_updating_acc']:>6.1f}% "
              f"{s['smr']:>6.1f}% {s['wrong_value_rate']:>6.1f}% {s['pro']:>6.1f}% {fir:>7} {mur:>7} {wc:>7}")


if __name__ == "__main__":
    main()
