"""Sample a persona and an event timeline for one LedgerDial dialogue.

A timeline is built from short ordered "chains" (e.g. state that you have a pet, later
correct that you never had one), which are randomly interleaved and padded with filler
turns. Everything here is deterministic given the seed; only the renderer uses an LLM.

Event types follow PROJECT_PROPOSAL.md §4.3. A change to "no longer has X" is a
temporal_update whose value is NONE.
"""
import random
from datetime import date, timedelta

from stateledger.ledgerdial import ontology as O

NONE = "NONE"
VALUE_SLOTS = ["residence.city", "diet", "job.employer", "hobby", "commute.mode"]
EXISTENCE_SLOTS = ["pet", "allergy"]
# The three ways an existence claim can stop holding, cycled by seed so a split stays balanced.
EXISTENCE_ENDINGS = ["correction", "temporal_negation", "evidence_withdrawal"]


def _pick(rng, slot, exclude=()):
    return rng.choice([v for v in O.SLOTS[slot]["values"] if v not in exclude])


def _ev(type_, slot, value, **kw):
    return {"type": type_, "entity": "user", "slot": slot, "value": value, **kw}


def build_chains(rng, ending: str) -> list:
    free = set(O.SLOTS)
    chains = []

    def take(candidates):
        options = [s for s in candidates if s in free]
        if not options:
            return None
        slot = rng.choice(options)
        free.discard(slot)
        return slot

    free.discard("meeting.weekly_sync")
    times = rng.sample(O.SLOTS["meeting.weekly_sync"]["values"], rng.choice([2, 3]))
    chains.append([_ev("assertion", "meeting.weekly_sync", times[0])]
                  + [_ev("temporal_update", "meeting.weekly_sync", b, old_value=a) for a, b in zip(times, times[1:])])

    slot = take(EXISTENCE_SLOTS)
    item = _pick(rng, slot)
    end = {
        "correction": _ev("correction", slot, item, new_value=NONE),
        "temporal_negation": _ev("temporal_update", slot, NONE, old_value=item),
        "evidence_withdrawal": _ev("evidence_withdrawal", slot, item),
    }[ending]
    chains.append([_ev("assertion", slot, item), end])

    # Non-updating utterances: these are what should NOT change the user's state.
    slot = take(["residence.city", "job.employer", "diet"])
    if slot:
        cur = _pick(rng, slot)
        other = _pick(rng, slot, {cur})
        if slot != "diet" and rng.random() < 0.5:
            distractor = {"type": "third_party", "entity": rng.choice(O.THIRD_PARTIES), "slot": slot, "value": other}
        else:
            distractor = _ev("hypothetical", slot, other)
        chains.append([_ev("assertion", slot, cur), distractor])

    slot = take(["residence.city", "diet", "job.employer", "hobby"])
    if slot:
        cur = _pick(rng, slot)
        chains.append([_ev("assertion", slot, cur),
                       _ev("historical", slot, _pick(rng, slot, {cur}), years_ago=rng.randint(3, 12))])

    if "job.employer" in free and rng.random() < 0.5:
        slot = take(["job.employer"])
        a = _pick(rng, slot)
        chains.append([_ev("assertion", slot, a),
                       _ev("late_update", slot, _pick(rng, slot, {a}), old_value=a, weeks_ago=rng.randint(3, 8))])

    slot = take(VALUE_SLOTS)
    if slot:
        a = _pick(rng, slot)
        chains.append([_ev("assertion", slot, a), _ev("temporal_update", slot, _pick(rng, slot, {a}), old_value=a)])

    # A misstatement corrected with the true value: the wrong value never held.
    if rng.random() < 0.35:
        slot = take(VALUE_SLOTS)
        if slot:
            wrong = _pick(rng, slot)
            chains.append([_ev("assertion", slot, wrong), _ev("correction", slot, wrong, new_value=_pick(rng, slot, {wrong}))])

    # Facts that never change (early information that stays essential, HJ12); one may be reaffirmed.
    stable = rng.sample(sorted(free), min(2, len(free)))
    for i, slot in enumerate(stable):
        value = _pick(rng, slot)
        chain = [_ev("assertion", slot, value)]
        if i == 0 and rng.random() < 0.7:
            chain.append(_ev("reaffirmation", slot, value))
        chains.append(chain)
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
        elif e["type"] == "late_update":
            # Happened weeks ago, but never before the old value was mentioned.
            begin = max(day - timedelta(weeks=e.pop("weeks_ago")), last_assert[key] + timedelta(days=1))
            e["valid_from"] = begin.isoformat()
        elif e["type"] != "filler":
            e["valid_from"] = day.isoformat()
        if e["type"] in ("assertion", "temporal_update", "third_party"):
            last_assert[key] = day
    return seq


def sample_spec(dialogue_id: str, seed: int, styles: list) -> dict:
    rng = random.Random(seed)
    chains = build_chains(rng, ending=EXISTENCE_ENDINGS[seed % len(EXISTENCE_ENDINGS)])
    n_events = sum(len(c) for c in chains)
    # 10-20 user turns, i.e. 20-40 messages with replies (XJ10), with a few filler turns.
    events = interleave(rng, chains, n_turns=min(20, max(10, n_events + rng.randint(2, 5))))
    # Rotate each style block when the style cycle and ending cycle share a period.
    style_index = seed
    if len(styles) % len(EXISTENCE_ENDINGS) == 0:
        style_index += seed // len(styles)
    return {"id": dialogue_id, "seed": seed, "name": rng.choice(O.USER_NAMES), "style": styles[style_index % len(styles)],
            "events": assign_times(rng, events)}
