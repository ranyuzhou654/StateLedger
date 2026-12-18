"""Replay the public sequential memory API against frozen batch traces using only cached model calls."""
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

from stateledger import llm
from stateledger.ledger import audit_ledger_dialogue
from stateledger.memory import build_memory

ROOT = Path(__file__).resolve().parents[1]


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def compare(actual, expected, where: str) -> None:
    if actual != expected:
        raise ValueError(f"Public memory differs from batch run at {where}")


def verify(split: str) -> dict:
    folder = ROOT / "results" / f"ledgerdial_{split}"
    cfg = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    source = ROOT / cfg["data"]
    compare(hashlib.sha256(source.read_bytes()).hexdigest(), cfg["data_sha256"], split)
    examples = rows(source)
    out = {}
    for method in cfg["methods"]:
        traces = rows(folder / f"traces_{method}.jsonl")
        answers = rows(folder / f"answers_{method}.jsonl")
        count = calls = 0
        for d, trace in zip(examples, traces, strict=True):
            label = f"{method}/{d['id']}"
            compare((trace["dialogue"], trace["method"]), (d["id"], method), label)
            mem = build_memory(method, {"model": cfg["backbone"]["model"]}, {"model": cfg["embedding"]["model"]})
            for t in d["turns"]:
                mem.ingest(t["turn"], t["time"], t["user"], t["assistant"])
            records = mem.export_records()
            compare(records, trace["records"], label + "/history")
            audit = audit_ledger_dialogue(d, records) if records is not None else None
            compare(audit, trace["ledger_audit"], label + "/audit")
            predictions = mem.answer_all([p["question"] for p in d["probes"]])
            for p, prediction in zip(d["probes"], predictions, strict=True):
                row = answers[count]
                compare((row["dialogue"], row["method"], row["probe"], row["answer"]),
                        (d["id"], method, p["id"], prediction), label + "/" + p["id"])
                count += 1
            for group, usage in mem.usage().items():
                compare(usage["cached_calls"], usage["calls"], label + "/uncached")
                for key in ("calls", "prompt_tokens", "completion_tokens", "triggers", "candidate_turns"):
                    compare(usage.get(key), trace["usage"][group].get(key), f"{label}/{group}/{key}")
                if group != "adjudicator":
                    calls += usage["calls"]
        compare(count, len(answers), method)
        compare(count, cfg["n_probes"], method)
        out[method] = {"histories": len(traces), "answers": count, "logical_calls": calls}
        print(split, method, out[method])
    return out


def main() -> None:
    # A hard stop bypasses any provider retry. No remote endpoint or model should be loaded.
    with patch.object(llm, "_client", side_effect=SystemExit("Missing chat or embedding cache")), \
            patch.object(llm, "_embed_local", side_effect=SystemExit("Missing local embedding cache")):
        report = {s: verify(s) for s in ("test", "replication")}
    out = ROOT / "results/final_analysis/memory_parity.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
