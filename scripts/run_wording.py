"""Fresh question wording on the fixed replication histories, without rerunning any writer."""
import argparse
import hashlib
import json
from pathlib import Path

from stateledger import llm
from stateledger.assisted_read import read_assisted
from stateledger.ledger import FactLedger, parse_query
from stateledger.ledgerdial.ontology import SLOTS
from stateledger.ledgerdial.wording import rephrase
from stateledger.mlx_batch import MLXBatchEngine
from stateledger.replay import CacheReplay

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "results/ledgerdial_replication"
OUT = ROOT / "results/ledgerdial_wording"
ANALYSIS = ROOT / "results/final_analysis"
DATA = ROOT / "data/ledgerdial"
CHALLENGE = DATA / "query_variants_challenge.json"
EMBED = "BAAI/bge-m3"
METHODS = {"stateledger": "stateledger", "llm_free": "llm_free", "full_context": "full_context",
           "assisted": "stateledger"}


def write(path: Path, obj) -> None:
    content = ("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in obj)
               if path.suffix == ".jsonl" else json.dumps(obj, indent=2, ensure_ascii=False) + "\n")
    llm._atomic_write(path, content)


def fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def materials() -> tuple:
    from check_query_templates import originals, validate

    cfg = json.loads((RUN / "config.json").read_text())
    data = ROOT / cfg["data"]
    if fingerprint(data) != cfg["data_sha256"]:
        raise ValueError("Replication input drifted")
    ds = list(map(json.loads, data.read_text().splitlines()))
    prior = [json.loads((DATA / f"query_variants{tag}.json").read_text()) for tag in ("", "_repeat")]
    seen = {x for forms in prior for v in forms.values() for x in [v["source"], *v["variants"]]}
    templates = json.loads(CHALLENGE.read_text())
    if templates != validate(originals(), [dict(id=k, variants=v["variants"]) for k, v in templates.items()]):
        raise ValueError("Template metadata mismatch")
    new, info, positive = rephrase(ds, templates, seen)
    return cfg, ds, new, info, positive


def nearest(questions: list) -> tuple:
    from check_query_templates import originals

    forms = list(originals().values())
    anchors = [q["source"].format(date="January 1, 2020", stale=SLOTS[q["slot"]]["values"][-1])
               for q in forms]
    bank = llm.embed(anchors, model=EMBED)
    batches = [llm.embed(questions[i:i+64], model=EMBED) for i in range(0, len(questions), 64)]
    matches = []
    for record in batches:
        for vector in record["vectors"]:
            scores = [sum(x*y for x, y in zip(vector, v, strict=True)) for v in bank["vectors"]]
            item = forms[scores.index(max(scores))]
            matches.append((item["slot"], item["intent"]))
    return matches, llm.sum_usage([bank]), llm.sum_usage(batches)


def index(ds: list) -> dict:
    return {p["id"]: p["question"] for d in ds for p in d["probes"]}


def prepare() -> None:
    cfg, _, ds, info, positive = materials()
    write(OUT / "wording.jsonl", ds)
    write(OUT / "supported.jsonl", positive)
    write(OUT / "forms.jsonl", info)
    negative = index(ds)
    values, write_usage, read_usage = nearest(list(negative.values()))
    alternative = {r["probe"]: r["alternative"] for r in positive}
    true_predictions, _, extra_cost = nearest(list(alternative.values()))
    write(OUT / "nearest.json", dict(normal=dict(zip(negative, values, strict=True)),
                                     supported=dict(zip(alternative, true_predictions, strict=True))))
    config = dict(source_sha256=cfg["data_sha256"], wording_sha256=fingerprint(CHALLENGE),
                  data_sha256=fingerprint(OUT / "wording.jsonl"), routing_sha256=fingerprint(OUT / "nearest.json"),
                  model=EMBED, write=write_usage, read=read_usage, supported_extra=extra_cost)
    write(OUT / "routing.json", config)
    print(len(info), "probes,", sum(r["fresh"] for r in info), "on previously unseen forms,",
          len(positive), "paired premise checks")


def messages(method: str, turns: list, records: dict, question: str, match: tuple, forms: dict) -> tuple:
    from run_ledgerdial_batch import _fmt_turn, _prompt

    evidence = None
    prompt = "baseline_answer.txt"
    if method == "llm_free":
        view = {}
        for slot, versions in records.items():
            kept = [{k: v[k] for k in ("value", "status", "valid_from", "valid_to")}
                    for v in versions if v["status"] != "retracted"]
            if kept:
                view[slot] = kept
        content = f"Stored user memory:\n{json.dumps(view, ensure_ascii=False, indent=1)}\n\nQuestion: {question}"
    elif method == "full_context":
        text = "\n\n".join(_fmt_turn(t) for t in turns)
        content = f"Full conversation transcript:\n{text}\n\nQuestion: {question}"
    else:
        ledger = FactLedger()
        ledger.records = {f"user|{s}": v for s, v in records.items()}
        evidence = (read_assisted(ledger, question, match, forms)
                    if method == "assisted" else ledger.read_evidence(question))
        content = json.dumps(dict(question=question, ledger_evidence=evidence), ensure_ascii=False, indent=1)
        prompt = "sl_answer.txt"
    return [dict(role="system", content=_prompt(prompt)), dict(role="user", content=content)], evidence


def inputs(ds: list, method: str, matches: dict) -> tuple:
    from check_query_templates import originals

    writer = METHODS[method]
    forms = {(v["slot"], v["intent"]): v["source"] for v in originals().values()}
    traces = list(map(json.loads, (RUN / f"traces_{writer}.jsonl").read_text().splitlines()))
    prompts, evidence = [], {}
    for d, tr in zip(ds, traces, strict=True):
        if d["id"] != tr["dialogue"]:
            raise ValueError("History mismatch")
        for p in d["probes"]:
            qid = p["id"]
            msg, ev = messages(method, d["turns"], tr["records"], p["question"], matches.get(qid), forms)
            prompts.append(msg)
            if ev:
                evidence[qid] = ev
    return prompts, evidence


def verify(cfg: dict, ds: list) -> None:
    engine = CacheReplay(cfg["backbone"]["model"])
    for method in list(METHODS)[:3]:
        prompts, _ = inputs(ds, method, {})
        data = engine.chat_batch(prompts, max_tokens=160, json_mode=False)
        saved = list(map(json.loads, (RUN / f"answers_{method}.jsonl").read_text().splitlines()))
        keys = [(k, r["text"].strip()) for k, r in zip(index(ds), data, strict=True)]
        if keys != [(row["probe"], row["answer"]) for row in saved]:
            raise ValueError(f"Replaying {method} on original wording failed")
        print("Replayed", method, len(data))


def routing_check() -> tuple:
    cfg, original, ds, info, positive = materials()
    routing = json.loads((OUT / "routing.json").read_text())
    if (cfg["data_sha256"] != routing["source_sha256"] or fingerprint(CHALLENGE) != routing["wording_sha256"]
            or fingerprint(OUT / "nearest.json") != routing["routing_sha256"]
            or fingerprint(OUT / "wording.jsonl") != routing["data_sha256"]
            or list(map(json.loads, (OUT / "wording.jsonl").read_text().splitlines())) != ds):
        raise ValueError("Wording metadata changed")
    nearest_forms = json.loads((OUT / "nearest.json").read_text())
    # Only the input builder sees the references used to make the two premise conditions.
    replacements = {r["probe"]: r for r in positive}
    paired = [dict(d, probes=[dict(id=p["id"], question=replacements[p["id"]]["alternative"])
                               for p in d["probes"] if p["id"] in replacements]) for d in ds]
    original_pair = [dict(d, probes=[dict(id=p["id"], question=replacements[p["id"]]["original"])
                                     for p in d["probes"] if p["id"] in replacements]) for d in ds]
    results = {}
    checks = []
    for label, src, method in (("original", original, "stateledger"), ("rephrased", ds, "stateledger"),
                               ("assisted", ds, "assisted")):
        _, negative = inputs(src, method, nearest_forms["normal"])
        _, affirmative = inputs(original_pair if label == "original" else paired, method, nearest_forms["supported"])
        stats = dict(total=len(positive), outdated=0, supported=0, both=0)
        for qid in replacements:
            a = negative[qid].get("premise_verdict") == "OUTDATED"
            b = affirmative[qid].get("premise_verdict") == "SUPPORTED"
            stats["outdated"] += int(a)
            stats["supported"] += int(b)
            stats["both"] += int(a and b)
        stats["routes"] = 0
        for qid, question in index(original).items():
            value = negative[qid]
            routed = (value["slot"], value["intent"], value.get("query_date")) == parse_query(question)[:3]
            stats["routes"] += int(routed)
            has_pair = qid in replacements
            checks.append(dict(probe=qid, reader=label, routed=int(routed), paired=int(has_pair),
                               outdated=int(has_pair and value.get("premise_verdict") == "OUTDATED"),
                               supported=int(has_pair and affirmative[qid].get("premise_verdict") == "SUPPORTED")))
        results[label] = stats
    write(OUT / "route_checks.jsonl", checks)
    write(OUT / "premise_check.json", results)
    print(results)
    return cfg, original, ds, info, routing, nearest_forms


def predict(batch: int) -> None:
    cfg, original, ds, _, routing, closest = routing_check()
    verify(cfg, original)
    engine = MLXBatchEngine(cfg["backbone"]["model"], batch_size=batch)
    source_usage = json.loads((RUN / "usage_summary.json").read_text())
    cfg.update(data=str((OUT / "wording.jsonl").relative_to(ROOT)), data_sha256=routing["data_sha256"],
               methods=list(METHODS), source="ledgerdial_replication", anchors=22)
    cfg["backbone"]["batch_size"] = batch
    write(OUT / "config.json", cfg)
    usage = {}
    for method, writer in METHODS.items():
        prompts, _ = inputs(ds, method, closest["normal"])
        answers = engine.chat_batch(prompts, max_tokens=160, json_mode=False)
        rows = [dict(dialogue=d["id"], style=d["style"], method=method, probe=p["id"],
                     type=p["type"], slot=p["slot"]) for d in ds for p in d["probes"]]
        for r, rec in zip(rows, answers, strict=True):
            r["answer"] = rec["text"].strip()
        write(OUT / f"answers_{method}.jsonl", rows)
        used = dict(write=source_usage[writer]["write"].copy(), read=llm.sum_usage(answers))
        if method == "assisted":
            for side in ("write", "read"):
                for k in used[side]:
                    used[side][k] += routing[side][k]
        usage[method] = used
        print(method, used["read"])
    write(OUT / "usage_summary.json", usage)


def main():
    from check_query_templates import render

    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=("generate", "prepare", "route", "predict"))
    ap.add_argument("--batch-size", type=int, default=12)
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    if args.phase == "generate":
        ANALYSIS.mkdir(exist_ok=True, parents=True)
        render(ANALYSIS, CHALLENGE, False, challenge=True)
    if args.phase == "prepare":
        prepare()
    if args.phase == "route":
        routing_check()
    if args.phase == "predict":
        predict(args.batch_size)


if __name__ == "__main__":
    main()
