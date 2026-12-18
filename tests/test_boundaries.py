import pytest

from scripts.audit_boundaries import compare, evaluate
from stateledger.ledger import FactLedger
from stateledger.ledgerdial.gold import track


def sample(change: str = "2026-03-16") -> tuple:
    attr = dict(entity="user", slot="job.employer")
    a = dict(attr, type="assertion", turn=0, time="2026-02-18", valid_from="2026-02-18", value="A")
    b = dict(attr, type="late_update", turn=1, time="2026-04-01", valid_from=change, value="B", old_value="A")
    events = [a, b]
    d = dict(id="trial", turns=events, events=events, ledger=track(events)[0])
    store = FactLedger()
    for e in events:
        store.apply_event(dict(e, utterance_type=e["type"], effective_date=e["valid_from"]), e["turn"], e["time"])
    return d, store


def test_backdated_change_requires_both_days_and_excludes_future_reports():
    d, store = sample()
    store.apply_event(dict(entity="user", slot="job.employer", utterance_type="correction",
                           value="C", old_value="B"), 2, "2026-04-12")
    row, = evaluate(d, store.user_records_by_slot())
    assert row["valid_pair"] == row["valid_strict"] == 1
    assert row["recorded_before"] == 1 and row["recorded_on"] == row["recorded_pair"] == 0
    assert row["lag_days"] == 16 and row["partial_week"] == 1
    assert row["recorded_new"] == "A" and row["valid_new"] == "B"
    dup = compare([row, row, dict(row, group="second")], draws=100)
    assert dup["pair"]["clusters"] == 2 and dup["pair"]["den"] == 3


def test_same_day_change_does_not_require_backdating():
    d, store = sample(change="2026-04-01")
    row, = evaluate(d, store.user_records_by_slot())
    assert not row["delayed"] and row["valid_pair"] == row["recorded_pair"] == 1
    assert evaluate(d, {})[0]["valid_pair"] == 0


def test_cannot_silently_score_overlapping_or_mislabeled_transitions():
    d, store = sample()
    d["events"][1]["old_value"] = "C"
    with pytest.raises(ValueError, match="bracket"):
        evaluate(d, store.user_records_by_slot())
    d["events"][1]["time"] = d["events"][0]["time"]
    with pytest.raises(ValueError, match="increasing"):
        evaluate(d, {})
