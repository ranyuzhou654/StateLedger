from stateledger import stale, stale_eval


def make_item(n_sessions=10, old=3, new=6):
    session = [{"role": "user", "content": "word " * 50}, {"role": "assistant", "content": "ok"}]
    return {
        "haystack_session": [session] * n_sessions,
        "timestamps": [f"2025-01-{i + 1:02d} 10:00" for i in range(n_sessions)],
        "relevant_session_index": [old, new],
    }


def test_trim_keeps_evidence_and_respects_budget():
    item = make_item()
    full, _ = stale.trim_haystack(item, max_tokens=10**9)
    assert full == list(range(10))
    kept, tokens = stale.trim_haystack(item, max_tokens=400)
    assert 3 in kept and 6 in kept
    assert tokens <= 400 or [i for i in kept if 3 < i < 6] == []


def test_trim_order_head_then_tail_then_middle():
    item = make_item()
    per_session = stale.trim_haystack(item, 10**9)[1] // 10
    kept, _ = stale.trim_haystack(item, max_tokens=per_session * 9)
    assert 0 not in kept and len(kept) == 9


def test_format_matches_official_layout():
    text = stale.format_haystack([[{"role": "user", "content": "hi"}]], ["2025-01-01 10:00"])
    assert text == "\n=== Session 1 [Time: 2025-01-01 10:00] ===\nUser: hi\n"


def test_bootstrap_diff_identical_runs_is_zero():
    passes = {"a": [True, False, True], "b": [False, False, True]}
    diff, lo, hi = stale_eval.bootstrap_diff(passes, passes, n=200)
    assert diff == lo == hi == 0.0


def test_bootstrap_diff_sign():
    a = {u: [False] * 3 for u in "abcd"}
    b = {u: [True] * 3 for u in "abcd"}
    diff, lo, hi = stale_eval.bootstrap_diff(a, b, n=200)
    assert diff == lo == hi == 100.0


def test_accuracy_table_overall_is_mean_of_cells():
    details = [
        {"uid": "a", "evaluation": {"dim1_eval": {"pass": True}, "dim2_eval": {"pass": False}, "dim3_eval": {"pass": True}}},
        {"uid": "b", "evaluation": {"dim1_eval": {"pass": False}, "dim2_eval": {"pass": False}, "dim3_eval": {"pass": False}}},
    ]
    table = stale_eval.accuracy_table(details, {"a": "T1", "b": "T2"})
    assert table["T1 SR"] == 100.0 and table["T2 SR"] == 0.0
    assert table["Overall"] == round((100 + 0 + 100 + 0 + 0 + 0) / 6, 1)
