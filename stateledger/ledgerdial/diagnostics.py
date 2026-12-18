"""Post-hoc diagnostics from immutable versions. No model calls or label-driven predictions."""
from collections import Counter, defaultdict

from stateledger.ledger import FactLedger, TRACKED_SLOTS, _ops_match, audit_ledger_dialogue, norm_text, values_match

UPDATE_TYPES = {"temporal_update", "late_update", "correction", "evidence_withdrawal"}
STABLE_TYPES = {"filler", "third_party", "hypothetical", "historical", "reaffirmation"}


def active_at(records: dict, turn: int) -> dict:
    # Reconstruct the observed state from write/close turns, independently of valid time.
    return {s: v for s, vs in records.items() for v in vs
            if v["status"] != "needs_review" and v["source_turn"] <= turn
            and (v["closed_turn"] is None or turn < v["closed_turn"])}


def dense_checkpoints(dialogue: dict, records: dict) -> Counter:
    """Include empty gold slots and a conservative value rule to stress-test the FIR convention."""
    gold, c = {}, Counter()
    for e in dialogue["events"]:
        t = e["turn"]
        for op in dialogue["transitions"][str(t)]:
            if op["entity"] == "user":
                if op["op"] == "open":
                    gold[op["slot"]] = op["value"]
                elif op["op"] in ("supersede", "retract"):
                    gold.pop(op["slot"], None)
        if e["type"] not in STABLE_TYPES and t != dialogue["events"][-1]["turn"]:
            continue
        live = active_at(records, t)
        for s in TRACKED_SLOTS:
            if s in gold:
                c["expected_live"] += 1
                v = live[s]["value"] if s in live else None
                c["loose_miss"] += int(not values_match(v, gold[s], s))
                c["strict_miss"] += int(norm_text(v) != norm_text(gold[s]))
            else:
                c["expected_empty"] += 1
                c["spurious_live"] += int(s in live)
    return c


def observed_ops(records: dict) -> dict:
    by_turn = defaultdict(list)
    for slot, versions in records.items():
        for v in versions:
            start, end = v["source_turn"], v["closed_turn"]
            if v["status"] == "needs_review" or start == end:
                continue
            by_turn[start].append(("open", slot, v["value"]))
            if end is not None:
                op = "retract" if v["status"] == "retracted" else "supersede"
                by_turn[end].append((op, slot, v["value"]))
    return by_turn


def live_op_accuracy(dialogue: dict, records: dict) -> Counter:
    """Compare all current-state operations, including true no-ops on unrelated turns."""
    observed = observed_ops(records)
    c = Counter()
    for e in dialogue["events"]:
        t = e["turn"]
        expected = [(v["op"], v["slot"], v["value"]) for v in dialogue["transitions"][str(t)]
                    if v["entity"] == "user" and v["op"] in ("open", "supersede", "retract")]
        matched = _ops_match(expected, observed[t])
        c.update(op_n=1, op_ok=int(matched))
        if not expected:
            c.update(noop_n=1, noop_ok=int(matched))
    return c


def gate_outcomes(dialogue: dict, stores: dict, triggered: set) -> Counter:
    """Compare observed operations of whole policies, allowing different preceding states."""
    ops = {m: observed_ops(records) for m, records in stores.items()}
    c = Counter()
    for e in dialogue["events"]:
        turn = e["turn"]
        gold = [(o["op"], o["slot"], o["value"]) for o in dialogue["transitions"][str(turn)]
                if o["entity"] == "user"]
        match = {m: _ops_match(gold, events[turn]) for m, events in ops.items()}
        review = turn in triggered
        c["turns"] += 1
        c["reviewed"] += int(review)
        if e["type"] in UPDATE_TYPES:
            c["required"] += 1
            c["required_reviewed"] += int(review)
            for m in match:
                c[f"{m}_missed_updates"] += int(not match[m])
        for m in ("always", "selective"):
            if match[m] != match["never"]:
                action = "improved" if match[m] else "worsened"
                c[f"{m}_{action}"] += 1
                c[f"{m}_{action}_on_reviewed"] += int(review)
    return c


def assertion_only(turns: list, events: list) -> dict:
    """Mask utterance types *after* M1, preserving entity, polarity and candidate omissions."""
    ledger = FactLedger()
    for t, group in zip(turns, events, strict=True):
        for event in group:
            ledger.apply_event(dict(event, utterance_type="assertion"), t["turn"], t["time"], t["user"])
    return ledger.user_records_by_slot()


def value_ablation(dialogue: dict, stores: dict) -> dict:
    """Score only resolved values. The current-only control drops all past and temporal information."""
    out = {}
    for m in ("never", "assertion_only", "current_only"):
        records = stores["never" if m == "current_only" else m]
        ledger = FactLedger()
        ledger.records = {f"user|{s}": versions for s, versions in records.items()}
        c = Counter() if m == "current_only" else Counter(audit_ledger_dialogue(dialogue, records))
        for p in dialogue["probes"]:
            if m == "current_only":
                packet = ledger.read_evidence(p["question"])
                value = ledger.current_value(packet["slot"])
            else:
                value = ledger.read_evidence(p["question"])["resolved_value"]
            correct = int(values_match(value, p["gold"], p["slot"]))
            c["resolved"] += correct
            c["total"] += 1
            c[f"{p['type']}_correct"] += correct
            c[f"{p['type']}_total"] += 1
        out[m] = c
    return out
