"""Audit external runs against their source data and compute paired uncertainty without new model calls."""
import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from stateledger import stale_eval
from stateledger.paired_stats import comparisons

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
LME = ROOT / "data/raw/longmemeval/longmemeval_oracle.json"


def load(path: Path):
    return json.loads(path.read_text())


def mapped(rows: list, key: str) -> dict:
    mapping = {r[key]: r for r in rows}
    if len(mapping) != len(rows) or not rows:
        raise ValueError(f"Nonunique or absent {key}")
    return mapping


def check_lme_grades(judged: dict, new: dict, summary: dict, judge: str) -> int:
    """Assert that shared predictions and identical judge-visible inputs carry the same grade."""
    if (summary["judge"] != judge or set(new) != set(summary["ok"]) or
            set(new) != set(judged) - {"full_context"}):
        raise ValueError("Different LongMemEval grading protocol or method set")
    seen = {}
    for m, rows in judged.items():
        if len(rows) != summary["n"]:
            raise ValueError(f"Incomplete LongMemEval grades: {m}")
        if m != "full_context":
            if set(rows) != set(new[m]) or sum(r["correct"] for r in rows.values()) != summary["ok"][m]:
                raise ValueError(f"Inconsistent LongMemEval scores for {m}")
        for uid, r in rows.items():
            if m != "full_context" and any(new[m][uid][k] != r[k] for k in ("question", "gold", "answer", "correct")):
                raise ValueError(f"Changed grade for {m}/{uid}")
            key = (r["question"], r["gold"], r["answer"])
            if type(r["correct"]) is not bool or seen.setdefault(key, r["correct"]) != r["correct"]:
                raise ValueError(f"Inconsistent duplicate verdict for {m}/{uid}")
    return len(seen)


def history_groups(items: dict) -> dict:
    """Join questions sharing a session ID and related abstention variants transitively."""
    owner = {}
    groups = {uid: uid for uid in items}
    for uid, item in items.items():
        for key in [("qa", uid.removesuffix("_abs"))] + [
                ("session", s.replace("_abs_", "_")) for s in item["haystack_session_ids"]]:
            prev = owner.setdefault(key, uid)
            a, b = groups[uid], groups[prev]
            if a != b:
                groups = {k: min(a, b) if v in (a, b) else v for k, v in groups.items()}
    return groups


def audit_store(folder: Path, path: Path) -> dict:
    config = load(folder / "config.json")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != config["data_sha256"]:
            raise ValueError("Raw dataset drift")
    ledgers = load(folder / "ledgers.json")
    totals = Counter()
    if [r["uid"] for r in ledgers] != config["uids"]:
        raise ValueError("Incomplete open ledger")
    for row in ledgers:
        totals.update(row["audit"])
        totals["ranked_histories"] += int(row["audit"]["active"] > config["active_limit"])
    detail = {m: load(folder / m / "answers.json")["summary"] for m in config["methods"]}
    if not all(x["model"] == config["model"] for x in detail.values()):
        raise ValueError("Model mismatch")
    if config["phase"] == "main":
        for name, meta in detail.items():
            if (meta["method"] != name or meta["answer_max_tokens"] != config["answer_max_tokens"]
                    or meta["extract_max_tokens"] != config["extract_max_tokens"]
                    or meta["max_length_outputs"] != len(meta["capped"])):
                raise ValueError(f"Budget mismatch for {name}")
    return dict(config=config, extraction=totals, methods=detail)


def lme_analysis(phase: str) -> tuple:
    folder = RESULTS / ("transfer_lme" if phase == "main" else "transfer_lme_replay")
    old = RESULTS / "longmemeval_ku"
    previous = load(old / "summary.json")
    run = audit_store(folder, LME)
    methods = ["full_context", *run["config"]["methods"]]
    if previous["backbone"] != run["config"]["model"] or previous["embed"] != run["config"]["embed"]:
        raise ValueError("Inconsistent LongMemEval models")
    items = mapped([x for x in load(LME) if x["question_type"] == "knowledge-update"], "question_id")
    groups = history_groups(items)
    retrieval = mapped(load(folder / "retrieval.json"), "uid")
    judged = {}
    for m in methods:
        path = (old if m in previous["methods"] else folder) / f"judged_{m}.jsonl"
        judged[m] = mapped(list(map(json.loads, path.read_text().splitlines())), "id")
        if set(judged[m]) != set(items):
            raise ValueError(f"LongMemEval coverage mismatch: {m}")
        if m != "full_context":
            generated = mapped(load(folder / m / "answers.json")["data"], "id")
            if any(judged[m][uid]["answer"] != generated[uid]["answer"] for uid in items):
                raise ValueError(f"LongMemEval output changed: {m}")
        if m in previous["methods"] and sum(int(x["correct"]) for x in judged[m].values()) != previous["methods"][m]["ok"]:
            raise ValueError(f"LongMemEval count mismatch: {m}")
    rows = []
    for uid, item in items.items():
        sessions = item["haystack_sessions"]
        transcript = "\n\n".join(
            f"[Session {si+1} | {dt}]\n" + "\n".join(
                ("User" if t["role"] == "user" else "Assistant") + ": " + t["content"] for t in turns)
            for si, (dt, turns) in enumerate(zip(item["haystack_dates"], sessions, strict=True)))
        marked = {(si, ti) for si, turns in enumerate(sessions) for ti, t in enumerate(turns)
                  if t["role"] == "user" and t.get("has_answer")}
        raw = {tuple(pair) for pair in retrieval[uid]["raw"]}
        row = dict(id=uid, group=groups[uid], abstention=int(uid.endswith("_abs")),
                   truncated=int(len(transcript) > 14000), annotated=len(marked),
                   retrieved=len(raw & marked), latest_hit=int(max(marked) in raw) if marked else None,
                   all_hit=int(marked <= raw) if marked else None)
        for m in methods:
            r = judged[m][uid]
            if (r["question"] != item["question"] or r["gold"] != str(item["answer"]) or
                    type(r["correct"]) is not bool or r["reason"] == "missing"):
                raise ValueError(f"Invalid verdict at {m}/{uid}")
            row[m] = int(r["correct"])
        rows.append(row)
    metrics = dict(run=run, judge=previous["judge"], full_context_usage=previous["methods"]["full_context"]["usage"],
                   all=comparisons(rows, methods, "rag"),
                   answerable=comparisons([r for r in rows if not r["abstention"]], methods, "rag"))
    independent = [dict(r, group=r["id"]) for r in rows]
    metrics["per_question"] = comparisons(independent, methods, "rag")
    if phase == "main":
        copies = {m: mapped(list(map(json.loads, (folder / f"judged_{m}.jsonl").read_text().splitlines())), "id")
                  for m in run["config"]["methods"]}
        metrics["distinct_grades"] = check_lme_grades(judged, copies, load(folder / "judging.json"), previous["judge"])
        metrics["active_control"] = comparisons(rows, ["stateledger_open", "all_active", "all_versions", "hybrid"],
                                                "stateledger_open")
        metrics["version_control"] = comparisons(rows, ["all_active", "all_versions"], "all_active")
        metrics["truncation_control"] = comparisons(rows, ["full_context", "untruncated"], "full_context")
    for k in ("abstention", "truncated", "all_hit", "latest_hit"):
        metrics[k] = {str(v): dict(n=len(sub), **{m: sum(r[m] for r in sub) for m in methods})
                      for v in (0, 1) if (sub := [r for r in rows if r[k] == v])}
    metrics["turns"] = {k: sum(r[k] for r in rows) for k in ("annotated", "retrieved")}
    return metrics, rows


def stale_analysis(historical: bool) -> tuple:
    from stateledger import stale

    subset = load(ROOT / "data/stale_subset50_seed0.json")
    items = mapped(stale.load(uids=subset), "uid")
    out = RESULTS / "transfer_stale"
    paths = ({"full_context": RESULTS / "stale50_full_context", "cupmem": RESULTS / "stale50_cupmem"}
             if historical else {m: out / m for m in ("rag", "stateledger_open", "hybrid", "all_user")})
    summary, passed, coverage, details = {}, {}, {}, {}
    for m, folder in paths.items():
        summary[m] = load(folder / "summary.json")
        if not historical:
            for name, key in (("answers", "answers_sha256"), ("judge_details", "verdicts_sha256")):
                if hashlib.sha256((folder / f"{name}.json").read_bytes()).hexdigest() != summary[m].get(key):
                    raise ValueError(f"STALE {name} no longer matches the reported run: {m}")
            if summary[m]["method"] != m:
                raise ValueError(f"STALE method mismatch: {m}")
        answers = mapped(load(folder / "answers.json")["data"], "uid")
        judgments = mapped(load(folder / "judge_details.json"), "uid")
        details[m] = list(judgments.values())
        if set(answers) != set(judgments) or set(answers) - set(items) or summary[m]["judge_errors"]:
            raise ValueError(f"Incomplete STALE judgments: {m}")
        for uid, row in judgments.items():
            if (answers[uid]["type"] != items[uid]["type"] or "error" in row["judge_meta"] or
                    any(type(row["evaluation"][f"{k}_eval"]["pass"]) is not bool for k in stale_eval.DIM_NAMES)):
                raise ValueError(f"Invalid STALE judgment: {m}/{uid}")
        passed[m] = stale_eval.item_passes(details[m])
        table = stale_eval.accuracy_table(details[m], {uid: items[uid]["type"] for uid in answers})
        if table != summary[m]["accuracy"]:
            raise ValueError(f"Incorrect STALE summary: {m}")
        coverage[m] = len(passed[m])
    ids = sorted(set.intersection(*(set(rows) for rows in passed.values())))
    if len(ids) != (49 if historical else 50):
        raise ValueError("Unexpected STALE coverage")
    if len({(s["backbone"], s["judge"]) for s in summary.values()}) != 1:
        raise ValueError("Inconsistent STALE models")
    retrieval = {}
    if not historical:
        retrieval = {(r["uid"], r["dim"]): r for r in load(out / "retrieval.json")}
    rows = []
    for uid in ids:
        for j, (dim, name) in enumerate(stale_eval.DIM_NAMES.items()):
            row = dict(id=uid, group=uid, type=items[uid]["type"], dimension=name)
            if not historical:
                old, new = items[uid]["relevant_session_index"]
                trace = retrieval[uid, dim]
                for source, sessions in (("raw", [t[0] for t in trace["raw"]]), ("facts", trace["facts"])):
                    row[f"{source}_old"] = int(old in sessions)
                    row[f"{source}_new"] = int(new in sessions)
            for m in passed:
                row[m] = int(passed[m][uid][j])
            rows.append(row)
    methods = list(paths)
    metrics = dict(all=comparisons(rows, methods, methods[0]), coverage=coverage, summary=summary,
                   missing=sorted(set(items) - set(ids)))
    for k in ("type", "dimension"):
        metrics[k] = {v: comparisons([r for r in rows if r[k] == v], methods, methods[0])
                      for v in sorted({r[k] for r in rows})}
    uid_type = {uid: items[uid]["type"] for uid in ids}
    metrics["official"] = {m: stale_eval.accuracy_table([d for d in details[m] if d["uid"] in uid_type], uid_type)
                           for m in methods}
    if not historical:
        metrics["run"] = audit_store(out, stale.RAW_PATH)
        metrics["against_user_text"] = comparisons(rows, methods, "all_user")
        metrics["evidence_sessions"] = {k: sum(r[k] for r in rows)
                                        for k in ("raw_old", "raw_new", "facts_old", "facts_new")}
    return metrics, rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", choices=("lme_replay", "lme", "stale_historical", "stale"))
    tag = parser.parse_args().run
    if tag.startswith("lme"):
        metrics, rows = lme_analysis("replay" if tag.endswith("replay") else "main")
    else:
        metrics, rows = stale_analysis(tag.endswith("historical"))
    out = RESULTS / "final_analysis"
    out.mkdir(exist_ok=True)
    (out / f"{tag}.json").write_text(json.dumps(metrics, indent=2) + "\n")
    with (out / f"{tag}.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(tag, metrics["all"])


if __name__ == "__main__":
    main()
