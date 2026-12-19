"""Recover paper cells from public observations without NumPy or an inference environment."""
import json
import lzma
import random
from collections import defaultdict
from pathlib import Path

if __package__:
    from .verify_report import FIELDS, exact_tail, limits, read_csv
else:
    from verify_report import FIELDS, exact_tail, limits, read_csv

SL, B3 = "stateledger", "llm_free"


def withdrawal_counts(dialogs: list) -> dict:
    """Separate evidence withdrawal from the larger PRO set, which also includes corrections."""
    selected = [q for d in dialogs for q in d["questions"] if q["type"] == "evidence_withdrawal"]
    if not selected or len({q["id"] for q in selected}) != len(selected):
        raise ValueError("Expected distinct withdrawal probes")
    methods = set(selected[0]["answers"])
    for q in selected:
        if (q["gold"] != "UNKNOWN" or not q["stale"] or set(q["answers"]) != methods
                or any(type(a["used_stale"]) is not bool for a in q["answers"].values())):
            raise ValueError("Invalid withdrawal observation")
    return {m: dict(num=sum(q["answers"][m]["used_stale"] for q in selected), den=len(selected))
            for m in sorted(methods)}


def grouped(rows: list, pairs: list) -> dict:
    index = defaultdict(dict)
    for row in rows:
        if row["dialogue"] in index[row["method"]]:
            raise ValueError("Repeated method and dialogue")
        index[row["method"]][row["dialogue"]] = row
    ids = sorted(index[SL])
    if not ids or any(sorted(items) != ids for items in index.values()):
        raise ValueError("Unaligned study groups")
    rng = random.Random(0)
    boot = [rng.choices(range(len(ids)), k=len(ids)) for _ in range(10_000)]
    fields = {**FIELDS, "source": ("source_matches", "source_checks")}
    out = dict(n_dialogues=len(ids), methods={}, paired={})

    def values(m, field):
        return [int(index[m][i][field]) for i in ids]

    for m in index:
        totals = {key: sum(values(m, key)) for key in rows[0] if key not in ("method", "style", "dialogue")}
        metrics = {}
        for name, (key, base) in fields.items():
            a, n = totals[key], totals[base]
            if not 0 <= a <= n:
                raise ValueError(f"Invalid totals in {m}/{name}")
            if n:
                metrics[name] = dict(num=a, den=n, pct=round(100 * a / n, 3))
        if pairs:
            metrics["overall"]["ci"] = limits(values(m, "ok"), values(m, "n"), boot)
        out["methods"][m] = dict(metrics=metrics, totals=totals)
    for row in pairs or [dict(left=SL, right=B3, metric="overall")]:
        left, right, name = row["left"], row["right"], row["metric"]
        key, base = fields[name]
        den = values(left, base)
        if den != values(right, base):
            raise ValueError("Denominators disagree")
        changes = [a-b for a, b in zip(values(left, key), values(right, key), strict=True)]
        entry = dict(den=sum(den), wins=sum(x > 0 for x in changes), losses=sum(x < 0 for x in changes),
                     p_flip=exact_tail(changes), pct=round(100 * sum(changes) / sum(den), 3), ci=limits(changes, den, boot))
        if pairs and (entry["ci"] != [float(row["lo"]), float(row["hi"])] or entry["pct"] != float(row["pp"])):
            raise ValueError(f"Published interval mismatch for {left}/{right}/{name}")
        out["paired"][f"{left}-{right}/{name}"] = entry
    return out


def study(folder: Path, split: str) -> dict:
    rows = read_csv(folder / f"{split}-counts.csv")
    pairs = read_csv(folder / f"{split}-contrasts.csv")
    full = grouped(rows, pairs)
    data = {"all": full, "by_type": defaultdict(dict)}
    for row in read_csv(folder / f"{split}-types.csv"):
        if (row["type"] in data["by_type"][row["method"]] or
                not 0 <= int(row["ok"]) <= int(row["n"])):
            raise ValueError("Invalid per-type observations")
        data["by_type"][row["method"]][row["type"]] = {k: int(row[k]) for k in ("ok", "n")}
    if set(data["by_type"]) != set(full["methods"]):
        raise ValueError("Different methods in per-type and pooled observations")
    for m, types in data["by_type"].items():
        for k in ("ok", "n"):
            if sum(v[k] for v in types.values()) != full["methods"][m]["totals"][k]:
                raise ValueError(f"Probe totals disagree for {m}/{k}")
    subsets = {style: [r for r in rows if r["style"] == style] for style in sorted({r["style"] for r in rows})}
    subsets["verified"] = [r for r in rows if not int(r["flagged"])]
    subsets["no_review_flags"] = [r for r in subsets["verified"] if not int(r["review_flag"])]
    if split == "test":
        subsets["unpiloted"] = [r for r in rows if not int(r["pilot"])]
    for key, subset in subsets.items():
        data[key] = grouped([r for r in subset if r["method"] in (SL, B3, "full_context")], [])
    with lzma.open(folder / "primary-trace.jsonl.xz", "rt", encoding="utf-8") as archive:
        dialogs = [d for d in map(json.loads, archive) if d["split"] == split]
    data["withdrawal"] = withdrawal_counts(dialogs)
    for m, r in data["withdrawal"].items():
        if r["den"] != data["by_type"][m]["evidence_withdrawal"]["n"] or r["num"] > full["methods"][m]["totals"]["pro_bad"]:
            raise ValueError("Withdrawal observations disagree with the pooled evidence")
    for method in (SL, "stateledger_always", "stateledger_never"):
        totals = full["methods"][method]["totals"]
        for field in ("prompt_tokens", "completion_tokens"):
            totals["adjudicator_"+field] = sum(d["usage"][method]["adjudicator"][field] for d in dialogs)
        if method != SL:
            changes = [int(q["answers"][SL]["correct"]) - int(q["answers"][method]["correct"])
                       for d in dialogs for q in d["questions"]]
            item = full["paired"][f"{SL}-{method}/overall"]
            if len(changes) != item["den"] or sum(changes) != full["methods"][SL]["totals"]["ok"] - totals["ok"]:
                raise ValueError("Unmatched adjudication scores")
            item.update(fixed=changes.count(1), broken=changes.count(-1))
    return data
