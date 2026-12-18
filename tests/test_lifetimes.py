import pytest

from scripts.audit_lifetimes import classify, partition, windows


def dialogue():
    d = {"id": "tiny", "transitions": {},
         "events": [{"turn": t, "type": kind, "slot": "diet"} for t, kind in enumerate(
             ("assertion", "filler", "filler", "correction", "temporal_update", "filler"))]}
    for i in range(6):
        d["transitions"][str(i)] = []
    for t, op, value in [(0, "open", "vegan"), (3, "retract", "vegan"), (3, "open", "keto"),
                         (4, "supersede", "keto"), (4, "open", "vegetarian")]:
        d["transitions"][str(t)].append(dict(entity="user", slot="diet", op=op, value=value))
    return d


def test_opening_current_clock_includes_retracted_and_unmeasured_versions():
    spans = windows(dialogue())
    assert [(v["source"], v["end"], v["checks"]) for v in spans] == [(0, 2, [1, 2]), (3, 3, []), (4, 5, [5])]
    d = dialogue()
    d["transitions"]["3"].pop(0)
    with pytest.raises(ValueError, match="Multiple"):
        windows(d)


def test_persistent_first_misses_and_subsequent_losses_have_distinct_weights():
    stored = {"diet": [dict(source_turn=0, closed_turn=1, value="vegan", status="retracted"),
                       dict(source_turn=5, closed_turn=None, value="vegetarian", status="active")]}
    rows = classify(dialogue(), {"stateledger": stored, "llm_free": {}})
    result = partition(rows, draws=10)
    assert result["exposed"] == 2
    assert result["wrong"]["a"] == result["from_hit"]["a"] == 2
    assert result["from_miss"]["b"] == result["wrong"]["b"] == 3
    assert result["start_miss"]["a"] == 2 and result["recovered"]["a"] == 1
    assert result["end_miss"]["a"] == 2 and result["lost"]["a"] == 1
    assert result["both_wrong"]["a"] == 1
