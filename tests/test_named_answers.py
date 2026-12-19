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
