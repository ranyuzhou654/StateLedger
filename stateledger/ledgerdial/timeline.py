"""Sample a persona and an event timeline for one LedgerDial dialogue.

A timeline is built from short ordered "chains" (e.g. assert a pet, later retract it),
which are randomly interleaved and padded with filler turns. Everything here is
deterministic given the seed; only the renderer uses an LLM.
"""
import random
from datetime import date, timedelta

from stateledger.ledgerdial import ontology as O


def _pick(rng, slot, exclude=()):
    return rng.choice([v for v in O.SLOTS[slot]["values"] if v not in exclude])


def _ev(type_, slot, value, **kw):
    return {"type": type_, "entity": "user", "slot": slot, "value": value, **kw}


def build_chains(rng) -> list:
    free = set(O.SLOTS)
    chains = []

    def take(candidates):
        options = [s for s in candidates if s in free]
        if not options:
            return None
        slot = rng.choice(options)
        free.discard(slot)
        return slot

    # Moving city should invalidate how the user commutes, although nobody says so.
    free.discard("commute.mode")
    if rng.random() < 0.5:
        free.discard("residence.city")
        c0, m0 = _pick(rng, "residence.city"), _pick(rng, "commute.mode")
        c1 = _pick(rng, "residence.city", {c0})
        chains.append([_ev("assert", "residence.city", c0), _ev("assert", "commute.mode", m0),
                       _ev("update", "residence.city", c1, old_value=c0)])

    free.discard("meeting.weekly_sync")
    times = rng.sample(O.SLOTS["meeting.weekly_sync"]["values"], rng.choice([2, 3]))
    chains.append([_ev("assert", "meeting.weekly_sync", times[0])]
                  + [_ev("update", "meeting.weekly_sync", b, old_value=a) for a, b in zip(times, times[1:])])

    # Slots are scarce, so the rarer chain types (distractor, delayed report) pick first.
    slot = take(["pet", "allergy"])
    value = _pick(rng, slot)
    chains.append([_ev("assert", slot, value), _ev("retract", slot, value)])

    slot = take(["residence.city", "job.employer", "diet"])
    if slot:
        cur = _pick(rng, slot)
        other = _pick(rng, slot, {cur})
        if slot != "diet" and rng.random() < 0.5:
            distractor = {"type": "third_party", "entity": rng.choice(O.THIRD_PARTIES), "slot": slot, "value": other}
        else:
            distractor = _ev("hypothetical", slot, other)
        chains.append([_ev("assert", slot, cur), distractor])

    if "job.employer" in free and rng.random() < 0.5:
        slot = take(["job.employer"])
        a = _pick(rng, slot)
        chains.append([_ev("assert", slot, a),
                       _ev("delayed_report", slot, _pick(rng, slot, {a}), old_value=a, weeks_ago=rng.randint(3, 8))])

    slot = take(["residence.city", "diet", "job.employer", "hobby"])
    if slot:
        cur = _pick(rng, slot)
        chains.append([_ev("assert", slot, cur),
                       _ev("historical", slot, _pick(rng, slot, {cur}), years_ago=rng.randint(3, 12))])

    slot = take(["diet", "hobby", "job.employer", "residence.city"])
    if slot:
        a = _pick(rng, slot)
        chains.append([_ev("assert", slot, a), _ev("update", slot, _pick(rng, slot, {a}), old_value=a)])


    # Facts that never change: early information that stays essential (HJ12).
    for slot in rng.sample(sorted(free), min(2, len(free))):
        chains.append([_ev("assert", slot, _pick(rng, slot))])
    return chains


def interleave(rng, chains: list, n_turns: int) -> list:
    chains = [list(c) for c in chains]
    seq = []
    while any(chains):
        chain = rng.choice([c for c in chains if c])
        seq.append(chain.pop(0))
    for _ in range(max(0, n_turns - len(seq))):
        seq.insert(rng.randint(0, len(seq)), {"type": "filler", "topic": rng.choice(O.FILLER_TOPICS)})
    return seq


def assign_times(rng, seq: list) -> list:
    """Give each turn a date and resolve the validity interval of every event."""
    start = date(2026, 1, 5) + timedelta(days=rng.randint(0, 60))
    day, last_assert = start, {}
    for i, e in enumerate(seq):
        day += timedelta(days=rng.randint(1, 5))
        e["turn"], e["time"] = i, day.isoformat()
        key = (e.get("entity"), e.get("slot"))
        if e["type"] == "historical":
            begin = start - timedelta(days=365 * e.pop("years_ago"))
            e["valid_from"], e["valid_to"] = begin.isoformat(), (begin + timedelta(days=365 * 2)).isoformat()
        elif e["type"] == "delayed_report":
            # Started weeks ago, but never before the old job was mentioned.
            begin = max(day - timedelta(weeks=e.pop("weeks_ago")), last_assert[key] + timedelta(days=1))
            e["valid_from"] = begin.isoformat()
        elif e["type"] != "filler":
            e["valid_from"] = day.isoformat()
        if e["type"] in ("assert", "update", "third_party"):
            last_assert[key] = day
    return seq


def sample_spec(dialogue_id: str, seed: int) -> dict:
    rng = random.Random(seed)
    chains = build_chains(rng)
    n_events = sum(len(c) for c in chains)
    # 10-20 user turns, i.e. 20-40 messages with replies (XJ10), with a few filler turns.
    events = interleave(rng, chains, n_turns=min(20, max(10, n_events + rng.randint(2, 5))))
    return {"id": dialogue_id, "seed": seed, "name": rng.choice(O.USER_NAMES), "events": assign_times(rng, events)}
