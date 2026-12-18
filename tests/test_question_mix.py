from copy import deepcopy

import pytest

from scripts.audit_question_mix import analyze, collect, GROUPS, METHODS


def sample():
    rows = []
    for group, kinds in GROUPS.items():
        for kind in kinds:
            answers = {m: dict(correct=(i == 0) == (group != "ordinary")) for i, m in enumerate(METHODS)}
            rows.append(dict(id=kind, type=kind, answers=answers))
    return dict(id="d", questions=rows)


def test_standardized_contrast_counts_types_once():
    first = sample()
    extra = deepcopy(first["questions"][0])
    extra["id"] = "repeat"
    first["questions"].append(extra)
    out = analyze([first], repeats=20)
    assert out["ordinary"]["n"] == 4
    assert out["ordinary"]["llm_free"]["ci"] == [-100.0, -100.0]
    assert out["time"]["full_context"]["vs_ordinary"]["pct"] == 200.0
    assert out["equal_types"]["llm_free"]["pct"] == round(100 * 7 / 13, 3)


def test_question_partition_rejects_unassigned_rows_and_nonboolean_grades():
    d = sample()
    with pytest.raises(ValueError):
        collect([d, d])
    d["questions"][0]["answers"]["stateledger"]["correct"] = 1
    with pytest.raises(ValueError, match="label"):
        collect([d])
    d["questions"][0]["type"] = "other"
    with pytest.raises(ValueError, match="unassigned"):
        collect([d])
