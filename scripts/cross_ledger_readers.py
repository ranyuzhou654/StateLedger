"""Complete a writer x reader cross using stored ledgers and the frozen answer prompts."""
import argparse
import hashlib
import json
from pathlib import Path

from stateledger import llm
from stateledger.ledger import FactLedger
from stateledger.mlx_batch import MLXBatchEngine

ROOT = Path(__file__).resolve().parents[1]
RECORD_FIELDS = ("value", "status", "valid_from", "valid_to", "source_turn", "closed_turn")
CROSSES = {
    "rewrite_m3": ("ablation_no_det", "m3"),
    "free_m3": ("llm_free", "m3"),
    "never_full": ("stateledger_never", "full"),
}


def message(records: dict, question: str, reader: str) -> list:
    if reader == "m3":
        ledger = FactLedger()
        ledger.records = {f"user|{slot}": versions for slot, versions in records.items()}
        payload = {"question": question, "ledger_evidence": ledger.read_evidence(question)}
        content = json.dumps(payload, ensure_ascii=False, indent=1)
        prompt = "sl_answer.txt"
    elif reader == "full":
        # Project onto the original rewrite baseline's six fields to equalize visible metadata.
        projected = {slot: [{k: v[k] for k in RECORD_FIELDS} for v in versions]
                     for slot, versions in records.items()}
        view = json.dumps(projected, ensure_ascii=False, indent=1)
        content = f"Stored user memory:\n{view}\n\nQuestion: {question}"
        prompt = "baseline_answer.txt"
    else:
        raise ValueError(reader)
    system = (ROOT / "prompts" / prompt).read_text(encoding="utf-8")
    return [{"role": "system", "content": system}, {"role": "user", "content": content}]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=12)
    args = parser.parse_args()
    if args.batch_size < 1 or args.run.resolve() == args.out.resolve():
        parser.error("Use a positive batch size and a separate output directory")
    config = json.loads((args.run / "config.json").read_text())
    source = ROOT / config["data"]
    if hashlib.sha256(source.read_bytes()).hexdigest() != config["data_sha256"]:
        raise ValueError("Data does not match the writer run")
    dialogues = list(map(json.loads, source.read_text().splitlines()))
    config["backbone"]["batch_size"] = args.batch_size
    engine = MLXBatchEngine(config["backbone"]["model"], batch_size=args.batch_size)
    args.out.mkdir(parents=True, exist_ok=True)
    config.update(methods=list(CROSSES), crosses=CROSSES, source_run=str(args.run),
                  write_usage="Copied from original writer. No writes rerun.")
    llm._atomic_write(args.out / "config.json", json.dumps(config, indent=2) + "\n")
    usage = {}
    for method, (writer, reader) in CROSSES.items():
        traces = list(map(json.loads, (args.run / f"traces_{writer}.jsonl").read_text().splitlines()))
        records = {t["dialogue"]: t["records"] for t in traces}
        if len(records) != len(traces) or set(records) != {d["id"] for d in dialogues}:
            raise ValueError("Incomplete writer traces")
        probes = [(d, p) for d in dialogues for p in d["probes"]]
        messages = [message(records[d["id"]], p["question"], reader) for d, p in probes]
        results = engine.chat_batch(messages, max_tokens=160, json_mode=False)
        rows = []
        for (d, p), result in zip(probes, results, strict=True):
            rows.append({"dialogue": d["id"], "style": d["style"], "method": method,
                         "probe": p["id"], "type": p["type"], "slot": p["slot"],
                         "answer": result["text"].strip()})
        usage[method] = {"write": json.loads((args.run / "usage_summary.json").read_text())[writer]["write"],
                         "read": llm.sum_usage(results)}
        llm._atomic_write(args.out / f"answers_{method}.jsonl",
                          "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        print(method, usage[method]["read"], flush=True)
    llm._atomic_write(args.out / "usage_summary.json", json.dumps(usage, indent=2) + "\n")


if __name__ == "__main__":
    main()
