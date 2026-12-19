import json

import pytest

from scripts.audit_calendar_trial import FORMS, examples, key, requests, score, totals
from scripts.run_calendar_trial import manifest
from stateledger.time_anchor import anchor_single_change


def event():
    return dict(utterance_type="late_update", entity="user", slot="job.employer",
                effective_date="2025-03-15", value="Orbital Freight")


def test_literal_day_arithmetic_is_nonmutating_and_handles_leap_years():
    item = event()
    for text in ["2 days ago", "on 2024-02-29"]:
        assert anchor_single_change([item], text, "2024-03-02")[0]["effective_date"] == "2024-02-29"
    assert item == event()
    assert anchor_single_change([item], "2 weeks ago", "2024-03-02")[0]["effective_date"] == "2024-02-17"


def test_inexact_multiple_missing_and_future_cues_do_not_override_a_candidate():
    batch = [event()]
    for text in ["about 2 weeks ago", "roughly 3 days ago", "yesterday", "on 2026-04-31",
                 "on 2026-12-20", "on 2026-01-01 and 3 days ago", "3 days ago, after the last meeting",
                 "within 4 days ago", "around 2026-02-01", "over 2 weeks ago", "one month ago"]:
        assert anchor_single_change(batch, text, "2026-07-01") == batch
    for other in ([], batch*2, [dict(event(), utterance_type="correction")]):
        assert anchor_single_change(other, "3 days ago", "2026-07-01") == other


def test_matched_inputs_and_date_bound_on_shared_observations():
    assert manifest() == json.loads((FORMS.parent / "calendar_manifest.json").read_text())
    rows = examples()
    inputs = requests()
    assert len(rows) == 480 and len(inputs) == 360
    assert all(set(item) == {"turn", "time", "user"} for item in inputs.values())
    assert all(key(item) == uid for uid, item in inputs.items())
    indexed = {key(r["request"]): r for r in rows}
    # Stub outputs are only for verifying the estimator, never written to evidence.
    mock = [dict(key=k, events=[dict(event(), slot=r["slot"], value=r["new"],
                                    effective_date=r["request"]["time"])]) for k, r in indexed.items()]
    report = totals(score(rows, mock))
    for tag in ("days", "iso"):
        assert report[tag]["a"] == report[tag]["den"] == report[tag]["base_current"] == 120
    # The original ledger already falls back to relative arithmetic for a same-day guess.
    assert report["days"]["b"] == 120 and report["iso"]["b"] == 0
    assert report["approx"]["modified"] == report["absent"]["modified"] == 0
    assert report["approx"]["a"] == report["approx"]["b"] == 60
    assert report["absent"]["a"] == report["absent"]["b"] == 0
    for row in mock:
        row["events"][0]["effective_date"] = "2025-02-01"
    errors = totals(score(rows, mock))
    assert errors["days"]["b"] == 0 and errors["days"]["a"] == 120
    with pytest.raises(ValueError, match="duplicate"):
        score(rows, mock + [mock[0]])
    with pytest.raises(ValueError, match="Missing"):
        score(rows, mock[1:])


def test_primary_scope_counts_actual_changes_instead_of_temporal_words():
    from scripts.audit_calendar_trial import primary_scope

    def step(text):
        return dict(user=text, time="2026-04-05", candidates=[event()])

    records = [dict(split="test", steps=[step("2 days ago"), step("recently")]),
               dict(split="replication", steps=[step("about 2 weeks ago")])]
    assert primary_scope(records) == {"test": {"turns": 2, "modified": 1},
                                      "replication": {"turns": 1, "modified": 0}}
