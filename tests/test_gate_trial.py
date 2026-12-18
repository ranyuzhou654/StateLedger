from collections import Counter
from itertools import combinations

import pytest

from scripts.gate_trial import local_choices, prompt, random_budget, summarize


def test_equal_budget_counts_subsets_including_two_candidates_in_one_turn():
    turns = [dict(k=2, outcomes=[0, 1, 1, 0], reviewed=1), dict(k=1, outcomes=[1, 0], reviewed=1),
             dict(k=0, outcomes=[1], reviewed=0), dict(k=1, outcomes=[0, 1], reviewed=0)]
    expected = Counter()
    for a, b in combinations(range(4), 2):
        mask = (1 << a) | (1 << b)
        score = turns[0]["outcomes"][mask & 3] + turns[1]["outcomes"][(mask >> 2) & 1]
        expected[score + 1 + (mask >> 3)] += 1
    assert random_budget(turns) == expected
    with pytest.raises(ValueError, match="Missing"):
        random_budget([dict(turns[0], outcomes=[0, 1])])


def test_reference_distribution_respects_each_dialogue_budget():
    turns = [dict(dialogue="a", required=0, k=1, outcomes=[0, 1], chosen=1, reviewed=1),
             dict(dialogue="a", required=0, k=1, outcomes=[1, 0], chosen=0, reviewed=0),
             dict(dialogue="b", required=1, k=1, outcomes=[1, 0], chosen=1, reviewed=1)]
    stats = summarize(turns)
    assert stats["totals"]["fixed"] == stats["totals"]["broken"] == 1
    assert stats["random"] == dict(allocations="2", expected=1.0, interval=[0, 2], at_least_gated=0.5)


def test_intervention_matches_chosen_gate_at_observed_state():
    turn = dict(turn=2, time="2026-01-20", user="I may go vegan.")
    candidate = dict(entity="user", slot="diet", value="vegan", confidence="low", utterance_type="assertion")
    reviews = [dict(should_apply=False)]
    out = local_choices({}, turn, [candidate], reviews, [], [])
    assert out == dict(k=1, reviewed=1, chosen=1, outcomes=[0, 1])
    messages = prompt(turn, candidate, {})
    assert "existing_user_versions" in messages[1]["content"] and "gold" not in messages[1]["content"]
    with pytest.raises(ValueError, match="reproduce"):
        local_choices({}, turn, [candidate], reviews, [], [("open", "diet", "vegan")])
