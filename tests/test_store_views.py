from copy import deepcopy

from scripts.run_store_views import cost, fixed, inputs, visible


def sample():
    d = dict(id="d", turns=[dict(user="I used to live in Paris.", assistant="Assistant-only", time="2026-01-30")],
             probes=[dict(question="Where do I live?", gold="Private-gold", slot="residence.city")],
             events=[dict(kind="Private-event")])
    ledger = {"residence.city": [
        dict(value="Paris", status="superseded", source_turn=0, recorded_date="2026-01-30", valid_from="2025-08-12"),
        dict(value="Vienna", status="active", source_turn=1, recorded_date="2026-02-14", valid_from="2026-02-04"),
    ]}
    return d, ledger


def test_only_user_message_and_date_go_to_extractor():
    d, _ = sample()
    assert visible(d) == dict(uid="d", sessions=[[dict(role="user", content="I used to live in Paris.")]],
                              dates=["2026-01-30"])


def test_same_serialization_with_and_without_history():
    d, ledger = sample()
    before = deepcopy(ledger)
    typed = fixed(ledger)
    assert ledger == before
    assert typed["residence_city"][1] == dict(value="Vienna", status="active", session=2, date="2026-02-14")
    free = {"residence_city": [dict(row, topic="residence_city") for row in typed["residence_city"]]}
    for state in (typed, free):
        now = inputs(d, state, False)[0]
        old = inputs(d, state, True)[0]
        assert now[0] == old[0]
        assert "Vienna (updated 2026-02-14)" in now[1]["content"]
        assert "Paris" not in now[1]["content"] and "Paris (superseded, recorded 2026-01-30)" in old[1]["content"]
        assert "Private" not in str(old) and "2025-08-12" not in str(old) and "2026-02-04" not in str(old)
        assert now[1]["content"].split("\n\nQuestion:")[0] == old[1]["content"].split("\n\nInactive")[0]
        assert inputs(d, state, True) == inputs(d, typed, True)
    assert inputs(d, {}, False) == inputs(d, {}, True)


def test_cost_counts_logical_work_once():
    item = dict(calls=2, cached_calls=1, prompt_tokens=57, completion_tokens=14)
    assert cost([item, item]) == dict(calls=4, prompt_tokens=114, completion_tokens=28)


def test_same_draws_for_both_history_increments():
    from scripts.audit_store_views import METHODS, measure

    # Each condition has the same denominator within a history, but history sizes differ.
    def row(values, n):
        return {m: dict(n=n, ok=k) for m, k in zip(METHODS, values, strict=True)}

    rows = [row([1, 2, 1, 0], 2), row([2, 2, 1, 2], 3)]
    draws = [[0, 0], [1, 0], [1, 1]]
    summary = measure(rows, draws, "overall")
    assert summary["fixed_history"]["pp"] == "20.000"
    assert summary["open_history"]["pp"] == "0.000"
    assert summary["interaction"] == dict(den=5, pp="20.000", lo="-33.333", hi="100.000")
    rows[0]["fixed_active"]["n"] += 1
    import pytest
    with pytest.raises(ValueError, match="Unpaired"):
        measure(rows, draws, "overall")


def test_view_grades_are_partitioned_and_consistent_with_other_answers():
    import pytest
    from scripts.audit_store_views import record_grade

    seen = {}
    p = dict(type="as_of", id="q", wrong=[], stale=["Lima"])
    v = dict(answer="Paris", correct=True, used_stale=False, used_wrong=False)
    c = record_grade(p, v, seen)
    assert c["time_ok"] == c["time_n"] == c["stale_n"] == 1
    assert c["rest_n"] == c["stale_bad"] == 0
    f = record_grade(dict(p, type="current_after_update"), v, {})
    assert f["ordinary_ok"] == f["rest_ok"] == 1
    with pytest.raises(ValueError, match="inconsistent verdict"):
        record_grade(p, dict(v, correct=False), seen)
