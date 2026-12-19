from copy import deepcopy

import pytest

from scripts.audit_recovery import NEVER, fingerprint, replay
from stateledger.ledger import FactLedger


def tiny():
    day, message = "2026-02-17", "My commute to work means taking the train."
    d = dict(id="x", turns=[dict(turn=0, time=day, user=message)], events=[dict(type="assertion")],
             transitions={"0": [dict(op="open", entity="user", slot="commute.mode", value="train")]}, probes=[])
    base = dict(id="x", stores={NEVER: {}}, usage={NEVER: {"write": dict(calls=1, prompt_tokens=7, completion_tokens=3)}})
    result = FactLedger()
    result.apply_event(dict(slot="commute.mode", value="train", evidence_span=message, utterance_type="assertion"),
                       0, day, message)
    action = dict(turn=0, response={"slot": "commute.mode", "value": "train"}, decision="accepted", at_limit=0,
                  usage=[dict(prompt_tokens=4, completion_tokens=4)])
    cost = dict(write=dict(calls=2, prompt_tokens=11, completion_tokens=7), read=dict(calls=0),
                adjudicator=dict(calls=0))
    row = dict(id="x", candidates=[[]], second=[action], versions=fingerprint(result.user_records_by_slot()),
               usage=cost, tag="phi")
    return d, row, base


def test_replay_effect_cost_and_source():
    d, row, base = tiny()
    versions, named, effect, decisions = replay(d, row, base)
    assert not named
    assert decisions == {"accepted": 1}
    assert versions["commute.mode"][0]["evidence"] == d["turns"][0]["user"]
    assert effect["matches_open"] == effect["calls"] == effect["second"] == 1
    assert effect["prompt_tokens"] == effect["completion_tokens"] == 4
    d.update(events=[dict(type="filler")], transitions={"0": []})
    _, _, effect, _ = replay(d, row, base)
    assert effect["filler"] == 1 and effect["matches_open"] == 0


def test_unselected_unverifiable_or_mispriced_supplement_is_rejected():
    d, row, base = tiny()
    for key, value in (("decision", "seen"), ("turn", 1), ("usage", []),
                       ("response", {"slot": "commute.mode", "value": "helicopter"})):
        changed = deepcopy(row)
        changed["second"][0][key] = value
        with pytest.raises(ValueError):
            replay(d, changed, base)
    with pytest.raises(ValueError, match="write history"):
        replay(d, dict(row, versions="wrong"), base)
    row["usage"]["write"]["calls"] -= 1
    with pytest.raises(ValueError, match="write usage"):
        replay(d, row, base)


def test_names_limit_keeps_only_existing_first_pass_and_new_proper_names():
    d, row, base = tiny()
    t = d["turns"][0]
    t["user"] = "My new home is in Austin."
    p = dict(slot="residence.city", value="Austin")
    row["second"][0]["response"] = p
    d["transitions"]["0"] = [dict(p, op="open", entity="user")]
    book = FactLedger()
    book.apply_event(dict(p, utterance_type="assertion", evidence_span=t["user"]), 0, t["time"])
    row["versions"] = fingerprint(book.user_records_by_slot())
    trial, named, counts, _ = replay(d, row, base)
    assert trial == named and counts["names"] == counts["names_matched"] == 1
