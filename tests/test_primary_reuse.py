import pytest

from scripts.audit_policy import verify_matches
from scripts.eval_ledgerdial import reuse_primary

MODEL = "gemini-3.1-flash-lite"


def case():
    p = dict(id="p1", question="What is the hobby?", type="stable", judge="match",
             gold="chess", stale=[], wrong=["golf"], slot="hobby")
    yes = dict(correct=True, used_stale=False, used_wrong=False)
    no = dict(correct=False, used_stale=False, used_wrong=True)
    a = "The user plays chess, not golf."
    q1 = dict(p, answers={"one": dict(yes, answer=a), "two": dict(yes, answer=a)})
    q2 = dict(p, id="p2", answers={"one": dict(no, answer=a)})
    data = [dict(id="d1", questions=[q1]), dict(id="d2", questions=[q2])]
    key = (("d1", "p1"), a)
    return p, data, key, yes, no


def test_primary_pair_is_used_even_if_cross_probe_cache_differs():
    p, data, key, yes, no = case()
    other = (key[0], "A different response")
    cache = {key: no, other: no}
    log = reuse_primary(MODEL, {key: p, other: p}, cache, data)
    assert log["matched"] == 1 and len(log["conflicts"]) == 1
    assert cache[key]["correct"] and not cache[other]["correct"]
    assert not no["correct"]
    records = [{"answers": {"p1": dict(yes, answer=key[1])}}, {"answers": {"p2": dict(yes, answer=other[1])}}]
    result = verify_matches(data, records, log)
    assert result["global_cache_minus_same"] == {"correct": -1, "used_stale": 0, "used_wrong": 1}
    log["conflicts"][0]["cache"]["used_stale"] = True
    with pytest.raises(ValueError, match="alternate"):
        verify_matches(data, records, log)


def test_reuse_is_strict_on_model_question_and_within_probe_disagreement():
    p, data, key, yes, no = case()
    with pytest.raises(ValueError, match="model"):
        reuse_primary("changed", {key: p}, {}, data)
    with pytest.raises(ValueError, match="question"):
        reuse_primary(MODEL, {key: dict(p, gold="go")}, {}, data)
    data[0]["questions"][0]["answers"]["two"].update(no)
    with pytest.raises(ValueError, match="Conflicting"):
        reuse_primary(MODEL, {key: p}, {}, data)


def test_reuse_cannot_attach_a_grade_to_new_text():
    p, data, key, _, _ = case()
    missing = (key[0], key[1] + " ")
    cache = {}
    audit = reuse_primary(MODEL, {missing: p}, cache, data)
    assert not audit["matched"] and not audit["conflicts"] and not cache
