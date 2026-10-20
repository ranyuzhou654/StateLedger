"""Deterministic gold state: replay events into a versioned fact ledger.

Each (entity, slot) maps to versions {value, status, valid_from, valid_to, source_turn,
recorded_turn}; status is active / superseded / retracted (PROJECT_PROPOSAL.md §4.3).
A value of NONE is an explicit negative ("has no pet"), which differs from UNKNOWN:
UNKNOWN is never stored, it is what reading a slot with no active version yields.

track() also returns, for every turn, the operations a correct memory should perform,
so a system's ledger can be scored turn by turn (ledger-level metrics).
"""
NONE, UNKNOWN = "NONE", "UNKNOWN"


def key(entity: str, slot: str) -> str:
    return f"{entity}|{slot}"


def track(events: list) -> tuple:
    """Returns (ledger, transitions) where transitions[turn] is a list of operations."""
    ledger, transitions = {}, {}

    def active(k):
        return [r for r in ledger.get(k, []) if r["status"] == "active"]

    def add(e, value, status="active", valid_from=None, valid_to=None):
        ledger.setdefault(key(e["entity"], e["slot"]), []).append({
            "value": value, "status": status, "valid_from": valid_from or e["valid_from"],
            "valid_to": valid_to, "source_turn": e["turn"], "recorded_turn": e["turn"]})
        return {"op": "open" if status == "active" else "add_past", "entity": e["entity"], "slot": e["slot"],
                "value": value}

    def close(r, e, status, valid_to=None):
        r.update(status=status, valid_to=valid_to)
        return {"op": "supersede" if status == "superseded" else "retract", "entity": e["entity"],
                "slot": e["slot"], "value": r["value"]}

    for e in events:
        t, ops = e["type"], []
        k = key(e.get("entity"), e.get("slot"))
        if t in ("filler", "hypothetical"):
            pass  # hypotheticals change nothing; they only tempt a naive memory to overwrite
        elif t == "reaffirmation":
            for r in active(k):
                if r["value"] == e["value"]:
                    ops.append({"op": "confirm", "entity": e["entity"], "slot": e["slot"], "value": e["value"]})
        elif t in ("assertion", "third_party", "temporal_update", "late_update"):
            ops += [close(r, e, "superseded", valid_to=e["valid_from"]) for r in active(k)]
            ops.append(add(e, e["value"]))
        elif t == "correction":
            # The corrected claim never held; any stated replacement held over the same period.
            wrong = [r for r in active(k) if r["value"] == e["value"]]
            ops += [close(r, e, "retracted") for r in wrong]
            since = wrong[0]["valid_from"] if wrong else e["valid_from"]
            ops.append(add(e, e["new_value"], valid_from=since))
        elif t == "evidence_withdrawal":
            ops += [close(r, e, "retracted") for r in active(k) if r["value"] == e["value"]]
        elif t == "historical":
            ops.append(add(e, e["value"], status="superseded", valid_from=e["valid_from"], valid_to=e["valid_to"]))
        else:
            raise ValueError(t)
        transitions[e["turn"]] = ops
    return ledger, transitions


def current_value(ledger: dict, k: str):
    """Current value (possibly NONE), UNKNOWN if the slot was discussed but nothing holds now,
    or None if the slot never came up."""
    versions = ledger.get(k, [])
    live = [r for r in versions if r["status"] == "active"]
    if live:
        return live[-1]["value"]
    return UNKNOWN if versions else None


def ever_value(ledger: dict, k: str):
    """Answer to 'has the user ever had X': a value that genuinely held at some point,
    NONE if the only claims were corrected away, UNKNOWN if they were merely withdrawn."""
    versions = ledger.get(k, [])
    held = [r["value"] for r in versions if r["status"] in ("active", "superseded") and r["value"] != NONE]
    if held:
        return held[0]
    if any(r["status"] == "active" and r["value"] == NONE for r in versions):
        return NONE
    return UNKNOWN


def value_at(ledger: dict, k: str, day: str):
    for r in ledger.get(k, []):
        if r["status"] in ("active", "superseded") and r["valid_from"] <= day and (r["valid_to"] is None or day < r["valid_to"]):
            return r["value"]
    return None
