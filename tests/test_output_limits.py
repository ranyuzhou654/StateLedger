import pytest

from scripts.audit_limits import bounds


def caps(*keys):
    return dict(capped=[dict(uid=u, dim=d) for u, d in keys], max_length_outputs=len(keys))


def test_opposed_changes_bound_difference_without_discarding_any_probe():
    rows = [dict(id="a", rag=1, open=0), dict(id="b", rag=1, open=1), dict(id="c", rag=0, open=0)]
    methods = {"rag": caps(("a", "qa")), "open": caps(("b", "qa"), ("c", "qa"))}
    table = bounds(rows, methods)
    assert table["n"] == 3
    assert table["methods"]["open"] == dict(correct=1, at_limit=2, uncertain=2, lower=0, upper=2, gap=[-2, 1])
    with pytest.raises(ValueError, match="Invalid cap"):
        bounds(rows, dict(rag=caps(("x", "qa"))))
    with pytest.raises(ValueError, match="Invalid cap"):
        bounds(rows, dict(rag=caps(("b", "qa"), ("b", "qa"))))


def test_single_joint_prompt_counts_one_full_triple_even_with_two_limits():
    rows = [dict(id=t, type=t, dimension=d, rag=1, hybrid=0)
            for t in ("T1", "T2") for d in ("SR", "PR", "IPA")]
    methods = dict(rag=caps(("T2", "dim1"), ("T2", "dim2")), hybrid=caps(("T1", "dim3")))
    assert bounds(rows, methods)["methods"]["hybrid"]["gap"] == [-6, -3]
    history = bounds(rows, methods, whole_history=True)
    assert history["methods"]["rag"]["uncertain"] == 3
    assert history["methods"]["hybrid"]["gap"] == [-6, 0]
    with pytest.raises(ValueError, match="balanced"):
        bounds(rows[:-1], methods)
    with pytest.raises(ValueError, match="coverage"):
        bounds(rows+rows, methods)
