"""Read user records as they were known after a particular ingestion turn."""
from copy import deepcopy

from stateledger.ledger import FactLedger


def version_at(original: dict, through_turn: int) -> dict:
    """Project a version already written by the cutoff, for any entity."""
    if original["source_turn"] > through_turn:
        raise ValueError("Version does not yet exist at the cutoff")
    v = deepcopy(original)
    if v["closed_turn"] is not None and v["closed_turn"] > through_turn:
        v.update(status="active", closed_turn=None, valid_to=None)
    v["confirmed_turns"] = [t for t in v["confirmed_turns"] if t <= through_turn]
    return v


def records_at(records: dict, through_turn: int) -> dict:
    """Reconstruct a FactLedger user export without exposing later closures or confirmations.

    through_turn is inclusive. -1 denotes the instant before ingestion. Rewritten
    model-generated lists may discard versions and do not support this operation.
    Empty slot keys carry no creation timestamp, so omit them at every cutoff.
    """
    if type(through_turn) is not int or through_turn < -1:
        raise ValueError("Expected a zero-based turn or -1")
    result = {}
    for slot, versions in records.items():
        for original in versions:
            if original["source_turn"] > through_turn:
                continue
            if original.get("entity") != "user" or original.get("slot") != slot:
                raise ValueError("Expected a FactLedger user export")
            result.setdefault(slot, []).append(version_at(original, through_turn))
    return result


def evidence_at(records: dict, question: str, through_turn: int) -> dict:
    """Apply M3's valid-time semantics to the selected recording-time snapshot."""
    view = FactLedger()
    view.records = {f"user|{s}": vs for s, vs in records_at(records, through_turn).items()}
    return view.read_evidence(question)
