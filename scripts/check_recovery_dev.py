"""Identify sources of second-read additions in the development sample only."""
import json
from collections import Counter
from pathlib import Path

from stateledger.ledger import values_match

ROOT = Path(__file__).resolve().parents[1]
# Use the two attributes from the masked proper-name review in step 37.
PROPER_NAMES = {"residence.city", "job.employer"}


def accepted_type(dialogue: dict, turn: int, event: dict) -> str:
    opens = dialogue["transitions"][str(turn)]
    slot = event["slot"]
    if any(o["op"] == "open" and o["slot"] == slot and o["entity"] == "user"
           and values_match(event["value"], o["value"], slot) for o in opens):
        return "matched"
    return "filler" if dialogue["events"][turn]["type"] == "filler" else "other"


def main():
    folder = ROOT / "results/ledgerdial_dev_recovery"
    data = (ROOT / "data/ledgerdial/dev.jsonl").read_text().splitlines()
    logs = (folder / "decisions_stateledger_recover.jsonl").read_text().splitlines()
    counts = Counter()
    for d, row in zip(map(json.loads, data), map(json.loads, logs), strict=True):
        if row["id"] != d["id"] or not row["id"].startswith("dev-"):
            raise ValueError("Expected development records only")
        for s in row["second"]:
            counts["reread"] += 1
            if s["decision"] == "accepted":
                ev = s["response"]
                key = "names" if ev["slot"] in PROPER_NAMES else "rest"
                counts[key+"_"+accepted_type(d, s["turn"], ev)] += 1
                counts[ev["slot"]] += 1
    (folder/"dev_summary.json").write_text(json.dumps(counts, indent=2)+"\n")
    print(dict(counts))


if __name__ == "__main__":
    main()
