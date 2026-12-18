"""Supplement the frozen question parser with retrieval over a fixed list of canonical forms."""
import re
from datetime import date

from stateledger.ledger import FactLedger, NONE, UNKNOWN, parse_query


def combine(question: str, retrieved: tuple) -> tuple:
    """Keep explicit rule cues. Fill a missing slot and refine the default present intent."""
    slot, kind, day, claim = parse_query(question)
    slot = slot or retrieved[0]
    if kind == "current" and slot == retrieved[0] and retrieved[1] != "as_of":
        kind = retrieved[1]
    return slot, kind, day, claim


def read_assisted(ledger: FactLedger, question: str, nearest: tuple, forms: dict) -> dict:
    """Use only the incoming question, a retrieved prototype and the writer's stored versions."""
    slot, kind, day, claim = combine(question, nearest)
    canonical = forms.get((slot, kind))
    if not canonical:
        return ledger.read_evidence(question)
    if kind == "premise":
        # Retrieval alone may infer a premise without extracting the claim. Missing is not false.
        values = {v["value"] for v in ledger.slot_history("user", slot) if v["value"] not in (UNKNOWN, NONE)}
        mentioned = [v for v in values if re.search(r"(?<!\w)" + re.escape(v) + r"(?!\w)", question, re.I)]
        if len(mentioned) == 1:
            claim = mentioned[0]
        if not claim or len(mentioned) > 1:
            current = ledger.current_value(slot)
            return dict(slot=slot, intent=kind, premise_claim=None, premise_verdict="UNRESOLVED",
                        resolved_value=current, current_value=current, supporting_record=None)
        canonical = canonical.format(stale=claim)
    elif kind == "as_of":
        if not day:
            return ledger.read_evidence(question)
        canonical = canonical.format(date=date.fromisoformat(day).strftime("%B %d, %Y"))
    return ledger.read_evidence(canonical)
