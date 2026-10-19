"""Turn a timeline and its gold ledger into probe questions.

Each probe carries the gold answer plus two lists used for scoring:
- stale: values that were true once but are no longer current (under-updating if answered)
- wrong: values that were never the user's current state, e.g. hypotheticals, a third
  party's facts or childhood history (over-updating if answered)
"""
from datetime import date

from stateledger.ledgerdial import ontology as O
from stateledger.ledgerdial.gold import UNKNOWN, current_value, key, value_at

NONE = "NONE"


def _fmt(day: str) -> str:
    return date.fromisoformat(day).strftime("%B %-d, %Y")


def _midpoint(a: str, b: str) -> str:
    da, db = date.fromisoformat(a), date.fromisoformat(b)
    return (da + (db - da) / 2).isoformat()


def make_probes(spec: dict, ledger: dict) -> list:
    events, probes = spec["events"], []

    def add(type_, slot, question, gold, stale=(), wrong=(), judge="match"):
        probes.append({"id": f"{spec['id']}-p{len(probes)}", "type": type_, "slot": slot, "question": question,
                       "gold": gold, "stale": sorted(set(stale) - {gold}), "wrong": sorted(set(wrong) - {gold}),
                       "judge": judge})

    def user_values(slot, status):
        return [r["value"] for r in ledger.get(key("user", slot), []) if r["status"] == status]

    by_type = {}
    for e in events:
        by_type.setdefault(e["type"], []).append(e)
    done = set()

    for e in by_type.get("update", []) + by_type.get("delayed_report", []):
        slot = e["slot"]
        if slot in done:
            continue
        done.add(slot)
        q, k = O.SLOTS[slot], key("user", slot)
        stale = user_values(slot, "superseded")
        add("current_after_update", slot, q["current_q"], current_value(ledger, k), stale=stale)
        changes = [x for x in events if x.get("slot") == slot and x.get("entity") == "user"
                   and x["type"] in ("assert", "update", "delayed_report")]
        if "past_q" in q:
            add("history", slot, q["past_q"], changes[-2]["value"], wrong=[current_value(ledger, k)])
        if "as_of_q" in q:
            # Ask about a day strictly inside an earlier validity window.
            a, b = changes[-2]["valid_from"], changes[-1]["valid_from"]
            if e["type"] == "delayed_report":  # the change happened before it was reported
                a, b = changes[-1]["valid_from"], changes[-1]["time"]
            day = _midpoint(a, b)
            add("as_of", slot, q["as_of_q"].format(date=_fmt(day)), value_at(ledger, k, day),
                stale=[c["value"] for c in changes])
        if "premise_q" in q:
            # Presuppose the value that was replaced most recently: the most tempting stale one.
            add("premise", slot, q["premise_q"].format(stale=changes[-2]["value"]), current_value(ledger, k),
                stale=stale, judge="llm")
        for dep in O.SLOTS:
            if O.SLOTS[dep].get("depends_on") == slot and ledger.get(key("user", dep)):
                add("propagated", dep, O.SLOTS[dep]["current_q"], UNKNOWN,
                    stale=[r["value"] for r in ledger[key("user", dep)]])

    for e in by_type.get("retract", []):
        add("retraction", e["slot"], O.SLOTS[e["slot"]]["exists_q"], NONE, stale=[e["value"]])

    for t, ptype in (("historical", "historical_robust"), ("hypothetical", "distractor_robust"),
                     ("third_party", "distractor_robust")):
        for e in by_type.get(t, []):
            k = key("user", e["slot"])
            add(ptype, e["slot"], O.SLOTS[e["slot"]]["current_q"], current_value(ledger, k), wrong=[e["value"]])

    touched = {e.get("slot") for e in events if e["type"] not in ("assert", "filler")}
    for e in by_type.get("assert", []):
        slot = e["slot"]
        probed = {p["slot"] for p in probes}
        if e["entity"] == "user" and slot not in touched and slot not in probed:
            q = O.SLOTS[slot]
            add("stable", slot, q.get("current_q") or q["exists_q"], current_value(ledger, key("user", slot)))
    return probes
