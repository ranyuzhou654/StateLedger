import pytest

from scripts.check_judge import agreement, rank


def test_binary_agreement_and_degenerate_cases():
    assert agreement([(True, True), (False, False)])["kappa"] == 1
    assert agreement([(True, True)] * 4)["kappa"] is None
    assert agreement([(True, False), (False, True)])["kappa"] == -1
    with pytest.raises(ValueError):
        agreement([])


def test_counts_distinguish_directions_of_disagreement():
    result = agreement([(True, False)] * 2 + [(False, True), (False, False), (True, True)])
    assert result["original_only"] == 2 and result["review_only"] == 1
    assert result["pct"] == 40 and result["kappa"] == -0.1538
    assert rank("draw", "test", "m", "q") != rank("order", "test", "q", "m")
