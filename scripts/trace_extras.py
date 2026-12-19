"""Attach the follow-up experiments only after validating the nine original systems."""
import csv
import json
import lzma
from pathlib import Path

REWORDED = ("stateledger", "assisted", "llm_free", "full_context")
VIEWS = ("fixed_active", "fixed_all", "open_active", "open_all")
FIELDS = ("answer", "correct", "used_stale", "used_wrong")


def slim(row: dict) -> dict:
    result = {k: row[k] for k in FIELDS}
    if not result["answer"].strip() or any(type(result[k]) is not bool for k in FIELDS[1:]):
        raise ValueError("Missing answer or grade in supplementary views")
    return result


def read_rows(path: Path) -> list:
    with (lzma.open if path.suffix == ".xz" else open)(path, "rt", encoding="utf-8") as stream:
        return list(map(json.loads, stream))


def collect_wording(run: Path) -> list:
    rows = {p["id"]: dict(probe=p["id"], group=d["id"], text=p["question"], answers={})
            for d in read_rows(run/"wording.jsonl") for p in d["probes"]}
    for m in REWORDED:
        for g in read_rows(run/f"judged_{m}.jsonl"):
            r = rows[g["probe"]]
            if r["group"] != g["dialogue"] or m in r["answers"] or g["method"] != m:
                raise ValueError("Unexpected reworded answer")
            r["answers"][m] = slim(g)
    if not rows or any(set(r["answers"]) != set(REWORDED) for r in rows.values()):
        raise ValueError("Missing wording predictions")
    return list(rows.values())


def extras(q: dict, policy: dict, views: dict, wording: dict, score: dict) -> dict:
    key = q["id"]
    if (set(views) != set(VIEWS) or any(r["probe"] != key for r in views.values())
            or score["probe"] != key or wording["probe"] != key or score["group"] != wording["group"]
            or score["type"] != q["type"] or set(wording["answers"]) != set(REWORDED)):
        raise ValueError("Wrong probe for supplementary experiment")
    changed = {m: slim(r) for m, r in wording["answers"].items()}
    for m, r in changed.items():
        if int(score[m]) != r["correct"] or int(score[m+"_smr"]) != r["used_stale"]:
            raise ValueError("Reworded grade differs from the published split")
    return dict(policy=slim(policy), views={m: slim(views[m]) for m in VIEWS}, wording=changed,
                question=wording["text"], concern=score["concern"])


def attach(data: list, folder: Path, run: Path | None = None) -> int:
    """Leave the source archive and original method map unchanged. Each supplement is for R only."""
    files = [folder / (name+".jsonl.xz") for name in ("views", "policy", "wording-answers")]
    studies = [d for d in data if d["split"] == "replication"]
    if not studies or not any(p.exists() for p in files):
        return 0
    (_, *views), policies, wording = map(read_rows, files)
    if run is not None and collect_wording(run) != wording:
        raise ValueError("Archived questions and answers differ from rewording runs")
    with (folder/"wording.csv").open(encoding="utf-8") as f:
        scores = list(csv.DictReader(f))
    maps = [{r["probe"]: r for r in rows} for rows in (wording, scores)]
    expected = {q["id"] for d in studies for q in d["questions"]}
    if any(set(idx) != expected or len(rows) != len(expected) for idx, rows in zip(maps, (wording, scores))):
        raise ValueError("Missing or repeated questions in supplementary data")
    for d, p, v in zip(studies, policies, views, strict=True):
        if not d["id"] == p["id"] == v["state"]["uid"]:
            raise ValueError("Different follow-up histories")
        d["guided"] = p["qwen"]["records"]
        d["openStore"] = v["state"]["ledger"]
        for i, q in enumerate(d["questions"]):
            key = q["id"]
            rows = {m: ans[i] for m, ans in v["answers"].items()}
            q["extra"] = extras(q, p["answers"][key], rows, *(x[key] for x in maps))
    return len(expected)


def attach_recovery(data: list, folder: Path) -> int:
    path = folder / "recovery.jsonl.xz"
    if not path.is_file():
        return 0
    meta, *rows = read_rows(path)
    tracked = {d["split"] for d in data}
    subset = [r for r in rows if r["tag"] in tracked]
    by_id = {(row["tag"], row["id"]): row for row in subset}
    if len(by_id) != len(data) or len(subset) != len(data):
        raise ValueError("Repeated or missing recovery dialogue")
    followup = folder / "named-answers.jsonl.xz"
    restricted = {}
    if followup.is_file():
        _, *named = read_rows(followup)
        selected = [r for r in named if r["tag"] in tracked]
        restricted = {(r["tag"], r["store"]["dialogue"]): r["answers"] for r in selected}
        if set(restricted) != set(by_id) or len(restricted) != len(selected):
            raise ValueError("Changed two-attribute histories")
    total = 0
    for d in data:
        row = by_id.pop((d["split"], d["id"]))
        turns = [t for t in d["steps"] if not t["candidates"]]
        if ("judge" not in meta[d["split"]] or row["candidates"] != [t["candidates"] for t in d["steps"]]
                or set(row["answers"]) != {q["id"] for q in d["questions"]}):
            raise ValueError("Incomplete recovery trace")
        named_answers = restricted.get((row["tag"], row["id"]))
        if named_answers is not None and set(named_answers) != set(row["answers"]):
            raise ValueError("Missing two-attribute answer")
        from_filler = set()
        for step, receipt in zip(turns, row["second"], strict=True):
            if step["turn"] != receipt["turn"]:
                raise ValueError("Incorrect second-read turn")
            step["retry"] = receipt
            if receipt["decision"] == "accepted" and step["reference"]["type"] == "filler":
                from_filler.add(receipt["response"]["slot"])
        for q in d["questions"]:
            q["retry"] = slim(row["answers"][q["id"]])
            if named_answers is not None:
                q["restricted"] = slim(named_answers[q["id"]])
            q["fillerAddition"] = q["slot"] in from_filler
            total += 1
    return total
