"""Recover the secondary controls from the same primary trace with the Python standard library."""
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from scripts.audit_preservation import distractors, provenance
from scripts.audit_lifetimes import collect, partition
from scripts.check_judge import compare, sample
from scripts.verify_report import FIELDS, paired, read_csv
from stateledger.guarded_read import guarded_messages
from stateledger.ledger import FactLedger
from stateledger.ledgerdial.diagnostics import assertion_only, diagnose, gate_outcomes, oracle_replay, value_ablation

CURRENT = {"current_after_update", "correction", "evidence_withdrawal", "temporal_negation",
           "historical_robust", "distractor_robust", "reaffirmed", "stable"}
RETRACTION = {"correction", "ever_after_correction", "evidence_withdrawal"}


def recount(q: dict, grade: dict) -> Counter:
    if any(type(grade[k]) is not bool for k in ("correct", "used_stale", "used_wrong")):
        raise ValueError(f"Invalid verdict on {q['id']}")
    stale, wrong = bool(q["stale"]), bool(q["wrong"])
    current, retract = q["type"] in CURRENT, stale and q["type"] in RETRACTION
    if (grade["used_stale"] and not stale) or (grade["used_wrong"] and not wrong):
        raise ValueError("Reported misuse outside the eligible set")
    return Counter(n=1, ok=grade["correct"], current_n=current, current_ok=current and grade["correct"],
                   stale_n=stale, stale_bad=grade["used_stale"], wrong_n=wrong, wrong_bad=grade["used_wrong"],
                   pro_n=retract, pro_bad=retract and grade["used_stale"])


def check_guard(dialogues: list, method: str, expected: dict) -> None:
    if set(expected["paired"]) != {"overall", "cfa", "smr", "pro", "wrong"}:
        raise ValueError("Missing fallback metrics")
    baseline, fallback, counts = [], [], Counter()
    reader = FactLedger()
    for d in sorted(dialogues, key=lambda row: row["id"]):
        records = d["records"] if method == "stateledger" else d["others"][method]
        reader.records = {f"user|{k}": v for k, v in records.items()}
        before, after = Counter(), Counter()
        for p in d["questions"]:
            route, _ = guarded_messages(reader, p["question"], d["steps"])
            original = p["answers"][method]
            choice = p["answers"]["full_context"] if route == "full_context" else original
            before.update(recount(p, original))
            after.update(recount(p, choice))
            if route == "full_context":
                counts.update(routed=1, gained=int(choice["correct"] and not original["correct"]),
                              lost=int(original["correct"] and not choice["correct"]),
                              target_unknown=int(p["gold"] == "UNKNOWN"), fallback_correct=int(choice["correct"]))
        counts.update(after)
        baseline.append(before)
        fallback.append(after)
    if any(expected["totals"].get(k, 0) != v for k, v in counts.items()):
        raise ValueError(f"Changed fallback totals for {method}")
    n = len(dialogues)
    rng = random.Random(0)
    draws = [rng.choices(range(n), k=n) for _ in range(10_000)]
    for name, stat in expected["paired"].items():
        num, den = FIELDS[name]
        x, y = ([row[num] for row in rows] for rows in (fallback, baseline))
        observed = paired(x, y, [row[den] for row in baseline], draws)
        if (observed["a"] - observed["b"] != stat["num"] or stat["den"] != observed["den"]
                or f"{stat['pct']:.3f}" != observed["pp"] or f"{stat['p_flip']:.10g}" != observed["p"]
                or [f"{v:.3f}" for v in stat["ci"]] != [observed["lo"], observed["hi"]]):
            raise ValueError(f"Fallback contrast mismatch for {method}/{name}")


def check_supplement(dialogues: list, source: dict, split: str, folder: Path) -> None:
    expected = json.loads((folder / f"{split}-diagnostics.json").read_text(encoding="utf-8"))
    if partition(collect(dialogues, source)) != expected["versions"]:
        raise ValueError(f"Changed version counts in {split}")
    originals = {(m, p["id"]): answer for d in dialogues for p in d["questions"]
                 for m, answer in p["answers"].items()}
    for changes in (False, True):
        suffix = "-changes" if changes else ""
        rows = sample(split, changes, originals)
        labels = folder / f"{split}{suffix}-audit.csv"
        masked = "".join(json.dumps(dict(id=code, **item), ensure_ascii=False) + "\n" for code, _, _, item in rows)
        results = compare(split, rows, labels, changes, originals)
        del results["audit"]
        results["masked_sha256"] = hashlib.sha256(masked.encode()).hexdigest()
        if results != expected["review"+suffix]:
            raise ValueError(f"Masked answer review changed in {split}{suffix}")
    for method in ("stateledger", "stateledger_never"):
        check_guard(dialogues, method, expected["guard"][method])

    totals = {key: Counter() for key in ("gate", "oracle")}
    totals.update({key: defaultdict(Counter) for key in ("stages", "ablations", "assertion_detection")})
    retention, origins = [], []
    for d in dialogues:
        src = source[d["id"]]
        events = [s["candidates"] for s in d["steps"]]
        triggered = {s["turn"] for s in d["steps"] if s["reviews"]}
        stores = dict(never=d["others"]["stateledger_never"], always=d["others"]["stateledger_always"],
                      selective=d["records"])
        totals["gate"].update(gate_outcomes(src, stores, triggered))
        totals["oracle"].update(oracle_replay(src))
        stores["assertion_only"] = assertion_only(src["turns"], events)
        for key, scores in value_ablation(src, stores).items():
            totals["ablations"][key].update(scores)
        for item, group in zip(src["events"], events, strict=True):
            if item["type"] == "assertion":
                hit = any(e.get("entity") == "user" and e["slot"] == item["slot"] for e in group)
                totals["assertion_detection"][d["style"]].update(assertions=1, target_slot=int(hit),
                                                                no_event=int(not group))
        for p in d["questions"]:
            if not p["answers"]["stateledger"]["correct"]:
                stage = diagnose(p, d["records"], events, src["ledger"]["user|" + p["slot"]],
                                 p["evidence"]["resolved_value"])
                totals["stages"][d["style"]][stage] += 1
        retention.extend(distractors(src, dict(stateledger=d["records"], llm_free=d["others"]["llm_free"])))
        origins.extend(provenance(src, d["records"]))
    for k, v in totals.items():
        if v != expected[k]:
            raise ValueError(f"Diagnostic mismatch for {split}/{k}")
    for name, rows in (("retention", retention), ("provenance", origins)):
        normalized = [{k: str(v) for k, v in row.items()} for row in rows]
        if normalized != read_csv(folder / f"{split}-{name}.csv"):
            raise ValueError(f"Trace mismatch for {split}/{name}")
    print(split, "masked samples, fallback comparisons, ablations, gates and sources verified")
