from scripts.run_named_answers import METHOD, expected_hash, settings


def test_answer_inputs_depend_on_visible_words_and_records_only():
    first = {"question": "What is the user's current employer?", "gold": "A", "stale": ["B"]}
    key = expected_hash({}, first, 0)
    assert len(key) == 64
    assert key == expected_hash({}, {**first, "gold": "B", "stale": [], "type": "as_of"}, 0)
    assert key != expected_hash({}, {"question": "What does the user do?"}, 0)
    test, replication = settings("test"), settings("replication")
    assert test["methods"] == [METHOD] and test["cache_only"] and test["read_limit"] == 160
    assert test["hashes"] != replication["hashes"]
    assert test["hashes"]["sl_answer.txt"] == replication["hashes"]["sl_answer.txt"]


def test_reject_wrong_prompt_key_or_discrepant_reused_grade():
    from collections import Counter
    import pytest
    from scripts.audit_named_answers import contrast, NAMES, NEW
    p = dict(id="q", type="stable", question="Where do they live?", stale=[], wrong=[])
    g = dict(answer="Unknown", correct=True, used_stale=False, used_wrong=False)
    x = dict(g, request_sha256=expected_hash({}, p, 1))
    counts = {NAMES: Counter(), NEW: Counter()}
    contrast(p, x, 1, {}, {}, {NEW: g}, counts)
    assert counts[NAMES]["ok"] == 1 and not counts[NAMES]["input_changes"]
    with pytest.raises(ValueError, match="reader did not receive"):
        contrast(p, dict(x, request_sha256="x"), 1, {}, {}, {NEW: g}, counts)
    with pytest.raises(ValueError, match="Different judgments"):
        contrast(p, dict(x, correct=False), 1, {}, {}, {NEW: g}, counts)
    with pytest.raises(ValueError, match="identical cached request"):
        contrast(p, dict(x, answer="Lima"), 1, {}, {}, {NEW: g}, counts)
