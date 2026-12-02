"""Predict canonical values from observed dialogue and supported question text."""
import hashlib
import json
from pathlib import Path

from stateledger.rule_memory import RuleMemory

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/ledgerdial/dev.jsonl"
OUT = ROOT / "results/ledgerdial_rules_dev"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    config = dict(split="dev", sha256=hashlib.sha256(DATA.read_bytes()).hexdigest(),
                  excluded_probe_types=["premise"], reader="canonical values", write_llm_calls=0,
                  read_llm_calls=0, write_tokens=0, read_tokens=0)
    (OUT / "config.json").write_text(json.dumps(config, indent=2) + "\n")
    rows = [json.loads(line) for line in DATA.read_text().splitlines()]
    with (OUT / "answers.jsonl").open("w") as answers, (OUT / "traces.jsonl").open("w") as traces:
        for row in rows:
            for method in ("latest", "rules"):
                memory = RuleMemory(lifecycle=method == "rules")
                for turn in row["turns"]:
                    memory.ingest(turn["turn"], turn["time"], turn["user"])
                print(json.dumps(dict(dialogue=row["id"], method=method, records=memory.records)), file=traces)
                for probe in row["probes"]:
                    if probe["type"] == "premise":
                        continue
                    value = memory.answer(probe["question"])
                    print(json.dumps(dict(dialogue=row["id"], probe=probe["id"], method=method,
                                          answer=value)), file=answers)


if __name__ == "__main__":
    main()
