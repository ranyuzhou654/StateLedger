"""Rebuild the split design and gold outputs without changing any rendered text."""
from collections import Counter

from stateledger.ledgerdial import gold, probes, timeline


def check_data(dialogues: dict, split: str) -> dict:
    styles = ["direct", "conversational", "indirect"]
    if split == "dev":
        styles.pop()
    cells, events, types = Counter(), Counter(), Counter()
    flags = []
    lengths = []
    for d in dialogues.values():
        spec = timeline.sample_spec(d["id"], d["seed"], styles)
        ledger, transitions = gold.track(d["events"])
        if not all(d[key] == value for key, value in spec.items()):
            raise ValueError(f"Timeline mismatch in {d['id']}")
        if d["ledger"] != ledger or d["transitions"] != {str(k): v for k, v in transitions.items()}:
            raise ValueError(f"Ledger mismatch in {d['id']}")
        if d["probes"] != probes.make_probes(d, ledger):
            raise ValueError(f"Probe mismatch in {d['id']}")
        for t, e in zip(d["turns"], d["events"], strict=True):
            if (t["turn"], t["time"]) != (e["turn"], e["time"]) or not t["user"] or not t["assistant"]:
                raise ValueError(f"Missing or misaligned turn in {d['id']}")
        lengths.append(len(d["turns"]))
        events.update(e["type"] for e in d["events"])
        types.update(p["type"] for p in d["probes"])
        ending, = [e["type"] for e in d["events"] if e.get("slot") in ("pet", "allergy")
                   and e["type"] in ("temporal_update", "correction", "evidence_withdrawal")]
        cells[f"{d['style']}/{ending}"] += 1
        for k, reason in d["verification"]["unresolved"].items():
            flags.append({"dialogue": d["id"], "turn": int(k), "reason": reason})
    return dict(dialogues=len(dialogues), turns=sum(lengths), shortest=min(lengths), longest=max(lengths),
                probes=sum(types.values()), events=events, types=types, cells=cells, flags=flags)
