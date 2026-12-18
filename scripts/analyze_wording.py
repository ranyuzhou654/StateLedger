"""Compare regenerated answers against the exact original probe IDs and frozen judgments."""
import csv
import json
from pathlib import Path

from analyze_ledgerdial import CURRENT, RETRACT, index_rows, read_method
from run_wording import ANALYSIS, METHODS, OUT, ROOT, RUN, routing_check, write
from stateledger.paired_stats import comparisons


def check(folder: Path, method: str, ds: dict) -> dict:
    ans = index_rows(folder / f"answers_{method}.jsonl", "probe")
    judged = index_rows(folder / f"judged_{method}.jsonl", "probe")
    pairs = [(d, p) for d in ds.values() for p in d["probes"]]
    if set(judged) != set(ans) or set(ans) != {p["id"] for _, p in pairs}:
        raise ValueError("Question coverage mismatch")
    for d, p in pairs:
        row = judged[p["id"]]
        if (row["method"] != method or row["dialogue"] != d["id"] or row["reason"] == "judge_missing"
                or any(type(row[k]) is not bool for k in ("correct", "used_stale", "used_wrong"))
                or any(row[k] != p[k] for k in ("gold", "wrong", "stale", "type", "slot"))
                or any(row[k] != v for k, v in ans[p["id"]].items())):
            raise ValueError(f"Invalid prediction at {p['id']}")
    return judged


def main():
    cfg, base, ds, forms, routing, _ = routing_check()
    orig = {d["id"]: d for d in base}
    new = {d["id"]: d for d in ds}
    config = json.loads((OUT / "config.json").read_text())
    reports = [json.loads((f / "eval_summary.json").read_text()) for f in (RUN, OUT)]
    if (config["data_sha256"] != routing["data_sha256"] or cfg["backbone"]["model"] != config["backbone"]["model"]
            or reports[0]["judge"]["model"] != reports[1]["judge"]["model"]):
        raise ValueError("Nonmatching experiment configurations")
    paired = {m: check(OUT, m, new) for m in METHODS}
    paired.update({m + "_original": read_method(RUN, m, orig)[0] for m in METHODS if m != "assisted"})
    methods = list(paired)
    points = []
    for d in ds:
        for p in d["probes"]:
            qid = p["id"]
            row = dict(group=d["id"], probe=qid, type=p["type"], stale=int(bool(p["stale"])))
            row.update({m: int(records[qid]["correct"]) for m, records in paired.items()})
            row.update({m+"_smr": int(records[qid]["used_stale"]) for m, records in paired.items()})
            points.append(row)
    with (ROOT / "docs/report/evidence/wording-review.csv").open() as stream:
        concerns = {(r["template"], int(r["style"])): r["concern"] for r in csv.DictReader(stream)}
    for r, info in zip(points, forms, strict=True):
        if r["probe"] != info["probe"]:
            raise ValueError("Form mapping changed")
        r.update(info)
        r["concern"] = concerns.get((r["template"], r["style"]), "")
    scores = dict(all=comparisons(points, methods, "stateledger"),
                  fresh=comparisons([r for r in points if r["fresh"]], methods, "stateledger"),
                  clear=comparisons([r for r in points if not r["concern"]], methods, "stateledger"),
                  current=comparisons([r for r in points if r["type"] in CURRENT], methods, "stateledger"),
                  smr=comparisons([r for r in points if r["stale"]], [m+"_smr" for m in methods], "stateledger_smr"),
                  pro=comparisons([r for r in points if r["stale"] and r["type"] in RETRACT],
                                  [m+"_smr" for m in methods], "stateledger_smr"))
    for m in METHODS:
        if reports[1]["methods"][m]["overall_ok"] != scores["all"]["methods"][m]["num"]:
            raise ValueError("Wording score drifted")
        if m != "assisted":
            scores[f"vs_original_{m}"] = comparisons(points, [m, m+"_original"], m+"_original")
    scores["premises"] = json.loads((OUT / "premise_check.json").read_text())
    write(ANALYSIS / "wording.json", scores)
    with (ANALYSIS / "wording.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, list(points[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(points)
    print(scores["all"])


if __name__ == "__main__":
    main()
