import pytest

from scripts.recovery_costs import METHODS, regions, sensitivity


def test_pairwise_crossings_above_the_minimum_are_ignored():
    assert regions({"retry": (84, 100), "limited": (117, 20), "review": (259, 8), "skip": (267, 2)}) == [
        {"from": "0", "methods": ["retry"]},
        {"from": "33/80", "methods": ["limited"]},
        {"from": "25/3", "methods": ["skip"]},
    ]


def test_parallel_duplicate_and_boundary_ties():
    assert regions({"a": (11, 1), "b": (20, 1), "c": (11, 1), "d": (11, 3)}) == [
        {"from": "0", "methods": ["a", "c"]}]
    with pytest.raises(ValueError):
        regions({"x": (-1, 0)})


def test_different_denominators_are_not_combined():
    counts = dict(fir_checks=90, expected_empty=50, false_invalidations=10, spurious_live=0)
    row = dict(totals=dict.fromkeys(METHODS, counts), named_only=dict(counts, expected_empty=1))
    with pytest.raises(ValueError, match="populations"):
        sensitivity({"test": row})
