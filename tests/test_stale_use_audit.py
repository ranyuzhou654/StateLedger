import pytest

from scripts.audit_stale_use import decisions, masked, outcomes


def test_review_keys_use_visible_data_only():
    probe = dict(id="one", type="as_of", question="Where?", gold="A", stale=["B"], wrong=[])
    h, item = masked(probe, "A")
    assert masked(dict(probe, id="two", method="other"), "A") == (h, item)
    assert masked(dict(probe, stale=["C"]), "A")[0] != h
    assert set(item) == {"type", "question", "gold", "stale", "wrong", "answer"}


def test_only_withdrawal_accepts_uncertainty():
    assert outcomes("U", 1) == (0, 0, 1)
    assert outcomes("U", 0) == (0, 1, 0)
    assert outcomes("S", 0) == (1, 0, 0)
    assert outcomes("C", 1) == (0, 1, 0)
    assert outcomes("O", 1) == (0, 0, 0)


def test_malformed_or_reordered_review_refused():
    task = dict(blind=1, sha256="a", gold="UNKNOWN")
    row = dict(blind=1, sha256="a", label="U")
    assert decisions([task], [row])["a"] == (task, "U")
    for changed in [[], [dict(row, sha256="b")], [dict(row, label="C")], [dict(row, label="")]]:
        with pytest.raises(ValueError):
            decisions([task], changed)

def test_zero_denominator_histories_can_remain_in_the_sampling_frame():
    from stateledger.paired_stats import comparisons

    rows = [dict(group="a", x=0, y=1)]
    result = comparisons(rows, ["x", "y"], "y", {"a", "b"})
    assert result["n"] == 1 and result["groups"] == 2
    assert result["deltas"]["x"]["ci"] == [-100, -100]
    with pytest.raises(ValueError, match="sampling frame"):
        comparisons(rows, ["x", "y"], "y", {"b"})
