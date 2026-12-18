"""Build a self-contained, read-only explorer from verified LedgerDial outputs."""
import argparse
import csv
import json
from pathlib import Path

from stateledger.guarded_read import guarded_messages
from stateledger.history import evidence_at
from stateledger.ledger import FactLedger
from stateledger.replay import CacheReplay

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "docs/report/trace-template.html"
DEFAULT = ROOT / "results/delivery/StateLedger-Trace.html"


class Capture(CacheReplay):
    def __init__(self, model_id: str):
        super().__init__(model_id)
        self.reviews = []

    def chat_json_batch(self, batch_messages: list, max_tokens: int = 512) -> list:
        results = super().chat_json_batch(batch_messages, max_tokens)
        for messages, (data, _) in zip(batch_messages, results, strict=True):
            item = json.loads(messages[1]["content"])
            if "candidate_event" in item:
                self.reviews.append((item["turn"], item["candidate_event"], data))
        return results


def export(split: str) -> list:
    from analyze_ledgerdial import BASE, digest, index_rows, read_method
    from audit_stale_use import LABELS, METHODS, masked
    from check_names import attach_review, blinded, collect
    from run_ledgerdial_batch import _extract_all_turns, run_stateledger_variant

    run = ROOT / f"results/ledgerdial_{split}"
    data = ROOT / f"data/ledgerdial/{split}.jsonl"
    cfg = json.loads((run / "config.json").read_text())
    if cfg["data_sha256"] != digest(data):
        raise ValueError("Source data changed")
    ds = index_rows(data, "id")
    with (ROOT / "results/final_analysis/text_review_scored.csv").open() as stream:
        uncertain = {(r["dialogue"], int(r["turn"])) for r in csv.DictReader(stream) if r["observed"] != r["gold"]}
    engine = Capture(cfg["backbone"]["model"])
    events, recs = _extract_all_turns(list(ds.values()), engine)
    judgments, stores = {}, {}
    for m in BASE:
        judgments[m], stores[m] = read_method(run, m, ds)
    marked = ROOT / f"docs/report/evidence/{split}-names-audit.csv"
    named = {}
    if marked.exists():
        rows = collect(ds, judgments)
        tasks, keys = blinded(ds, judgments, rows)
        attach_review(rows, tasks, keys, judgments, marked)
        blind = {item["sha256"]: item["blind"] for item in tasks}
        named = {r["probe"]: {m: dict(review=bool(r[m+"_review"]), code=blind[keys[r["probe"], m]])
                             for m in BASE} for r in rows}
    guard = index_rows(run.with_name(run.name + "_guard") / "judged_stateledger_guard.jsonl", "probe")
    with LABELS.open() as stream:
        risk = {r["sha256"]: (int(r["blind"]), r["label"]) for r in csv.DictReader(stream)}
    rendered = []
    for i, (uid, d) in enumerate(ds.items()):
        engine.reviews.clear()
        replay, = run_stateledger_variant([d], "selective", engine, [events[i]], [recs[i]])
        records = stores["stateledger"][uid]["records"]
        if replay["dialogue"] != uid or replay["records"] != records:
            raise ValueError(f"Ledger replay failed for {uid}")
        ledger = FactLedger()
        ledger.records = {f"user|{s}": vs for s, vs in records.items()}
        steps = []
        for t, e, group in zip(d["turns"], d["events"], events[i], strict=True):
            reviewed = [dict(candidate=c, decision=v) for at, c, v in engine.reviews if at == t["turn"]]
            steps.append(dict(**t, candidates=group, reviews=reviewed, reference=e,
                              uncertain=(uid, t["turn"]) in uncertain))
        questions = []
        for p, a in zip(d["probes"], replay["answers"], strict=True):
            qid = p["id"]
            if a["answer"] != judgments["stateledger"][qid]["answer"]:
                raise ValueError(f"Answer replay failed for {qid}")
            route, _ = guarded_messages(ledger, p["question"], steps)
            source = "stateledger" if route == "ledger" else "full_context"
            fields = ("answer", "correct", "used_stale", "used_wrong", "reason")
            if guard[qid]["route"] != route or any(guard[qid][k] != judgments[source][qid][k] for k in fields):
                raise ValueError(f"Guarded output drifted at {qid}")
            answers = {m: {k: votes[qid][k] for k in fields} for m, votes in judgments.items()}
            for m, review in named.get(qid, {}).items():
                answers[m].update(review)
            if p["stale"]:
                for m in METHODS:
                    key, _ = masked(p, answers[m]["answer"])
                    answers[m]["risk_id"], answers[m]["risk"] = risk[key]
            snapshots = [evidence_at(records, p["question"], t)["resolved_value"] for t in range(len(steps))]
            evidence = ledger.read_evidence(p["question"])
            if snapshots[-1] != evidence["resolved_value"]:
                raise ValueError(f"Snapshot replay mismatch for {qid}")
            questions.append(dict(**p, answers=answers, guard=source, evidence=evidence, snapshots=snapshots))
        others = {m: traces[uid]["records"] for m, traces in stores.items()
                  if m != "stateledger" and traces[uid]["records"] is not None}
        usage = {m: traces[uid]["usage"] for m, traces in stores.items()}
        rendered.append(dict(id=uid, split=split, style=d["style"], steps=steps, records=records, others=others, usage=usage,
                             questions=questions, flagged=bool(d["verification"]["unresolved"])))
    return rendered


def as_html(data: list, template: str) -> str:
    if template.count("__TRACE_DATA__") != 1:
        raise ValueError("Expected a single JSON payload")
    # Escaping '<' keeps even an adversarial answer inside its JSON script element.
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return template.replace("__TRACE_DATA__", payload)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--splits", choices=("test", "replication"), nargs="+", default=["replication", "test"])
    parser.add_argument("--out", type=Path, default=DEFAULT)
    args = parser.parse_args()
    data = [d for split in args.splits for d in export(split)]
    if len(data) != len({d["id"] for d in data}):
        raise ValueError("Duplicate dialogues")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(as_html(data, TEMPLATE.read_text()))
    print(args.out, len(data), "dialogues,", sum(len(d["questions"]) for d in data), "questions")


if __name__ == "__main__":
    main()
