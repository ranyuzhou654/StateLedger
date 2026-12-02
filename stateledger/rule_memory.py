"""Closed-schema, text-only memory for the LedgerDial development diagnostic."""
import re
from datetime import datetime

from stateledger.ledgerdial.ontology import SLOTS, keyword


def mentions(text: str) -> dict:
    hits = {}
    for slot, spec in SLOTS.items():
        matches = []
        for value in spec["values"]:
            word = re.escape(keyword(slot, value))
            if value == "walking":
                word = r"walk(?:ing)?"
            for match in re.finditer(rf"\b{word}\b", text, re.I):
                matches.append((match.start(), value))
        if matches:
            hits[slot] = [value for _, value in sorted(matches)]
    return hits


class RuleMemory:
    """Both policies use the same mention detector, version store and query reader."""

    def __init__(self, lifecycle: bool):
        self.lifecycle = lifecycle
        self.records = {}

    def ingest(self, turn: int, day: str, user: str) -> None:
        text = user.lower().replace("’", "'")
        # A mention inside a non-updating utterance need not replace the current fact.
        if self.lifecycle and re.search(
            r"\b(what if|what would|if i|imagine|hypothetical|my roommate|my sister|my coworker|"
            r"used to|thinking back|back (?:around|in) \d{4}|years ago)\b", text
        ):
            return
        for slot, values in mentions(text).items():
            records = self.records.setdefault(slot, [])
            active = next((r for r in reversed(records) if r["status"] == "active"), None)
            value, since = values[-1], day
            if self.lifecycle:
                uncertain = re.search(r"not sure|no longer sure|unsure|might be wrong|double.check|uncertain", text)
                correction = re.search(r"mistake|never true|misspoke|was wrong|incorrect|meant to say", text)
                if uncertain or correction:
                    if active and active["value"] in values:
                        active.update(status="retracted", closed_turn=turn)
                        since = active["valid_from"]
                    if uncertain:
                        continue
                    if slot in ("pet", "allergy") and len(set(values)) == 1:
                        value = "NONE"
                elif slot in ("pet", "allergy") and re.search(r"no longer|anymore|used to have", text):
                    value = "NONE"
            if active and active["status"] == "active":
                if active["value"] == value:
                    continue
                active.update(status="superseded", valid_to=day, closed_turn=turn)
            records.append(dict(value=value, status="active", valid_from=since, valid_to=None,
                                source_turn=turn, recorded_date=day, closed_turn=None))

    def answer(self, question: str) -> str:
        for slot, spec in SLOTS.items():
            held = [r for r in self.records.get(slot, []) if r["status"] != "retracted"]
            current = next((r["value"] for r in reversed(held) if r["status"] == "active"), "UNKNOWN")
            if question in (spec.get("current_q"), spec.get("exists_q")):
                return current
            if question == spec.get("ever_q"):
                return next((r["value"] for r in held if r["value"] != "NONE"), current)
            if question == spec.get("past_q"):
                return next((r["value"] for r in reversed(held) if r["status"] == "superseded"), "UNKNOWN")
            if "as_of_q" in spec:
                prefix, suffix = spec["as_of_q"].split("{date}")
                if question.startswith(prefix) and question.endswith(suffix):
                    raw = question[len(prefix):].removesuffix(suffix)
                    day = datetime.strptime(raw, "%B %d, %Y").date().isoformat()
                    return next((r["value"] for r in reversed(held) if r["valid_from"] <= day and
                                 (r["valid_to"] is None or day < r["valid_to"])), "UNKNOWN")
        raise ValueError(f"Unsupported question: {question}")
