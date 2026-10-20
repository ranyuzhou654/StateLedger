"""Turn a timeline and its gold ledger into probe questions.

Each probe carries the gold answer plus two lists used for scoring:
- stale: values that were claimed or true once but are no longer current (answering one
  is under-updating, or ignoring a correction/withdrawal)
- wrong: values that were never the user's current state, e.g. hypotheticals, a third
  party's facts or old history (answering one is over-updating)
Gold may be NONE (explicitly no such thing) or UNKNOWN (nothing reliable is known).
Probes whose gold is NONE/UNKNOWN or that test a false premise need an LLM judge.
"""
from datetime import date

from stateledger.ledgerdial import ontology as O
from stateledger.ledgerdial.gold import NONE, UNKNOWN, current_value, ever_value, key, value_at


def _fmt(day: str) -> str:
    return date.fromisoformat(day).strftime("%B %-d, %Y")


def _midpoint(a: str, b: str) -> str:
    da, db = date.fromisoformat(a), date.fromisoformat(b)
    return (da + (db - da) / 2).isoformat()


def _q(slot: str) -> str:
    return O.SLOTS[slot].get("current_q") or O.SLOTS[slot]["exists_q"]


def make_probes(spec: dict, ledger: dict) -> list:
    events, probes = spec["events"], []

    def add(type_, slot, question, gold, stale=(), wrong=(), judge=None):
        if judge is None:
            judge = "llm" if gold in (NONE, UNKNOWN) else "match"
        probes.append({"id": f"{spec['id']}-p{len(probes)}", "type": type_, "slot": slot, "question": question,
                       "gold": gold, "stale": sorted(set(stale) - {gold, NONE}),
                       "wrong": sorted(set(wrong) - {gold, NONE}), "judge": judge})

    def versions(slot, *statuses):
        return [r["value"] for r in ledger.get(key("user", slot), []) if r["status"] in statuses]

    user_events = [e for e in events if e.get("entity") == "user"]
    probed = set()

    for e in user_events:
        if e["type"] not in ("temporal_update", "late_update") or e["slot"] in probed:
            continue
        slot = e["slot"]
        probed.add(slot)
        q, k = O.SLOTS[slot], key("user", slot)
        cur = current_value(ledger, k)
        stale = versions(slot, "superseded")
        if e["value"] == NONE:  # stopped having it: now no, but it did exist
            add("temporal_negation", slot, q["exists_q"], cur, stale=stale)
            add("ever_after_negation", slot, q["ever_q"], ever_value(ledger, k))
            continue
        changes = [x for x in user_events if x["slot"] == slot and x["type"] in ("assertion", "temporal_update", "late_update")]
        add("current_after_update", slot, _q(slot), cur, stale=stale)
        if "past_q" in q:
            add("history", slot, q["past_q"], changes[-2]["value"], wrong=[cur])
        if "as_of_q" in q:
            # Ask about a day strictly inside an earlier validity window.
            a, b = changes[-2]["valid_from"], changes[-1]["valid_from"]
            if changes[-1]["type"] == "late_update":  # it changed before it was reported
                a, b = changes[-1]["valid_from"], changes[-1]["time"]
            day = _midpoint(a, b)
            add("as_of", slot, q["as_of_q"].format(date=_fmt(day)), value_at(ledger, k, day),
                stale=[c["value"] for c in changes])
        if "premise_q" in q:
            # Presuppose the value that was replaced most recently: the most tempting stale one.
            add("premise", slot, q["premise_q"].format(stale=changes[-2]["value"]), cur, stale=stale, judge="llm")

    for e in user_events:
        slot, k = e["slot"], key("user", e["slot"])
        if e["type"] == "correction":
            probed.add(slot)
            add("correction", slot, _q(slot), current_value(ledger, k), stale=[e["value"]])
            if "ever_q" in O.SLOTS[slot]:
                add("ever_after_correction", slot, O.SLOTS[slot]["ever_q"], ever_value(ledger, k), stale=[e["value"]])
        elif e["type"] == "evidence_withdrawal":
            probed.add(slot)
            add("evidence_withdrawal", slot, _q(slot), current_value(ledger, k), stale=[e["value"]])

    for e in events:
        ptype = {"historical": "historical_robust", "hypothetical": "distractor_robust",
                 "third_party": "distractor_robust"}.get(e["type"])
        if ptype:
            probed.add(e["slot"])
            add(ptype, e["slot"], _q(e["slot"]), current_value(ledger, key("user", e["slot"])), wrong=[e["value"]])

    for e in user_events:
        if e["type"] == "reaffirmation":
            probed.add(e["slot"])
            add("reaffirmed", e["slot"], _q(e["slot"]), current_value(ledger, key("user", e["slot"])))

    for e in user_events:
        if e["type"] == "assertion" and e["slot"] not in probed:
            probed.add(e["slot"])
            add("stable", e["slot"], _q(e["slot"]), current_value(ledger, key("user", e["slot"])))
    return probes
