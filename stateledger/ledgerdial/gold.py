"""Deterministic gold state: replay events into a bitemporal ledger.

Each (entity, slot) maps to records {value, status, valid_from, valid_to, source_turn}.
Status is one of active / superseded / retracted / unknown_current, the same lifecycle
StateLedger itself is meant to track.
"""
from stateledger.ledgerdial import ontology as O

UNKNOWN = "UNKNOWN"


def key(entity: str, slot: str) -> str:
    return f"{entity}|{slot}"


def dependents(slot: str) -> list:
    return [s for s, spec in O.SLOTS.items() if spec.get("depends_on") == slot]


def track(events: list) -> dict:
    ledger = {}

    def active(k):
        return [r for r in ledger.get(k, []) if r["status"] == "active"]

    def add(e, status, valid_to=None):
        ledger.setdefault(key(e["entity"], e["slot"]), []).append({
            "value": e["value"], "status": status, "valid_from": e["valid_from"],
            "valid_to": valid_to if valid_to else e.get("valid_to"), "source_turn": e["turn"]})

    for e in events:
        t = e["type"]
        if t in ("filler", "hypothetical"):
            continue  # hypotheticals change nothing; they only tempt a naive memory to overwrite
        k = key(e["entity"], e["slot"])
        if t in ("assert", "third_party", "update", "delayed_report"):
            for r in active(k):
                r.update(status="superseded", valid_to=e["valid_from"])
            add(e, "active")
            if t in ("update", "delayed_report"):
                for dep in dependents(e["slot"]):
                    for r in active(key(e["entity"], dep)):
                        r.update(status="unknown_current")
        elif t == "retract":
            for r in active(k):
                if r["value"] == e["value"]:
                    r["status"] = "retracted"
        elif t == "historical":
            add(e, "superseded")
    return ledger


def current_value(ledger: dict, k: str):
    """Current value, None if nothing holds (e.g. retracted), or UNKNOWN if it may have lapsed."""
    records = ledger.get(k, [])
    if any(r["status"] == "active" for r in records):
        return [r for r in records if r["status"] == "active"][-1]["value"]
    if any(r["status"] == "unknown_current" for r in records):
        return UNKNOWN
    return None


def value_at(ledger: dict, k: str, day: str):
    for r in ledger.get(k, []):
        if r["status"] in ("active", "superseded") and r["valid_from"] <= day and (r["valid_to"] is None or day < r["valid_to"]):
            return r["value"]
    return None
