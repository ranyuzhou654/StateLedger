"""Apply the original project LongMemEval judge to the added context controls."""
import argparse
import hashlib
import json
from pathlib import Path

from run_longmemeval_ku import judge_lme
from stateledger import llm

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    folder = ROOT / "results" / ("transfer_lme_pilot" if args.pilot else "transfer_lme")
    config = json.loads((folder / "config.json").read_text())
    src = ROOT / "data/raw/longmemeval/longmemeval_oracle.json"
    if hashlib.sha256(src.read_bytes()).hexdigest() != config["data_sha256"]:
        raise ValueError("Source hash differs from prediction run")
    original = json.loads((ROOT / "results/longmemeval_ku/summary.json").read_text())
    endpoint = llm.endpoint("JUDGE", model_override=original["judge"])
    items = [x for x in json.loads(src.read_text()) if x["question_id"] in config["uids"]]
    if [x["question_id"] for x in items] != config["uids"]:
        raise ValueError("Mismatched sample membership")
    preds = {}
    for m in config["methods"]:
        data = json.loads((folder / m / "answers.json").read_text())
        if [r["id"] for r in data["data"]] != config["uids"] or data["summary"]["model"] != original["backbone"]:
            raise ValueError(f"Incorrect metadata: {m}")
        preds[m] = [r["answer"] for r in data["data"]]
    votes = judge_lme(items, preds, endpoint, batch_size=24)
    summary = dict(judge=endpoint["model"], n=len(items), ok={})
    for m, answers in preds.items():
        rows = []
        for item, answer in zip(items, answers, strict=True):
            result = votes[item["question_id"], answer]
            if result["reason"] == "missing" or type(result["correct"]) is not bool:
                raise ValueError(f"Missing verdict: {item['question_id']}")
            rows.append(dict(id=item["question_id"], question=item["question"], gold=str(item["answer"]),
                             answer=answer, **result))
        summary["ok"][m] = sum(r["correct"] for r in rows)
        llm._atomic_write(folder / f"judged_{m}.jsonl", "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    llm._atomic_write(folder / "judging.json", json.dumps(summary, indent=2) + "\n")
    print(summary)


if __name__ == "__main__":
    main()
