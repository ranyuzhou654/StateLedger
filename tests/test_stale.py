import pytest

from stateledger import stale, stale_eval


@pytest.fixture
def words(monkeypatch):
    # Test trimming independently of the o200k_base vocabulary download.
    class Tokenizer:
        encode = staticmethod(str.split)

    def load(name):
        assert name == "o200k_base"
        return Tokenizer()

    monkeypatch.setattr(stale.tiktoken, "get_encoding", load)


def make_item(n_sessions=10, old=3, new=6):
    session = [{"role": "user", "content": "word " * 50}, {"role": "assistant", "content": "ok"}]
    return {
        "haystack_session": [session] * n_sessions,
        "timestamps": [f"2025-01-{i + 1:02d} 10:00" for i in range(n_sessions)],
        "relevant_session_index": [old, new],
    }


def test_trim_keeps_evidence_and_respects_budget(words):
    item = make_item()
    full, _ = stale.trim_haystack(item, max_tokens=10**9)
    assert full == list(range(10))
    kept, tokens = stale.trim_haystack(item, max_tokens=400)
    assert kept == [2, 3, 4, 5, 6, 7]
    assert tokens <= 400
    assert tokens == sum(len(stale.format_session(i, item["haystack_session"][i],
                                                  item["timestamps"][i]).split()) for i in kept)


def test_trim_order_head_then_tail_then_middle(words):
    item = make_item()
    per_session = stale.trim_haystack(item, 10**9)[1] // 10
    for size in range(9, 3, -1):
        kept, tokens = stale.trim_haystack(item, max_tokens=per_session * size)
        assert tokens == per_session * size
        assert {3, 6} <= set(kept)
        assert kept == sorted(kept)
        if size >= 6:
            assert set(range(10)) - set(kept) == set([0, 1, 9, 8][:10-size])
        else:
            assert set(kept) <= set(range(2, 8))
    assert stale.trim_haystack(item, max_tokens=0) == ([2, 3, 6, 7], per_session * 4)


def test_trim_uses_the_seed_only_for_removable_middle_noise(words):
    item = make_item(n_sessions=20, old=1, new=18)
    budget = stale.trim_haystack(item, 10**9)[1] // 2
    first = stale.trim_haystack(item, budget, seed=1234)
    assert first == stale.trim_haystack(item, budget, seed=1234)
    second = stale.trim_haystack(item, budget, seed=2345)
    assert first != second
    for kept, tokens in (first, second):
        assert tokens == budget and kept[0] == 1 and kept[-1] == 18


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

def test_official_failures_are_incomplete_until_all_dimensions_are_booleans():
    from scripts.judge_stale import valid_result

    scores = {f"{key}_eval": {"pass": False} for key in stale_eval.DIM_NAMES}
    assert valid_result(dict(judge_meta={}, evaluation=scores))
    assert not valid_result(dict(judge_meta={"error": "429"}, evaluation=scores))
    assert not valid_result(dict(judge_meta={}, evaluation={"dim1_eval": {"pass": False}}))
    assert not valid_result(dict(judge_meta={}, evaluation=dict(scores, dim2_eval={"pass": "false"})))


def test_judge_resume_keeps_only_complete_ids_and_checks_inputs(monkeypatch, tmp_path):
    import json
    from scripts import judge_stale as judge

    data = [dict(uid=str(i)) for i in range(13)]
    answers = dict(summary=dict(method="a", model="m"), data=data)
    calls = []
    scores = {f"{key}_eval": {"pass": True} for key in stale_eval.DIM_NAMES}

    def official(path, output, method, model, concurrency):
        ids = [r["uid"] for r in json.loads(path.read_text())["data"]]
        calls.append(ids)
        return [dict(uid=uid, judge_meta={"error": "429"} if uid == "4" and len(calls) == 1 else {},
                     evaluation=scores) for uid in reversed(ids) if len(calls) > 1 or uid != "3"]

    monkeypatch.setattr(judge, "run_official", official)
    monkeypatch.setattr(judge.time, "sleep", lambda _: None)
    with pytest.raises(ValueError, match="2 incomplete"):
        judge.collect(tmp_path, answers, "judge", "sha", 1, 0)
    done = judge.collect(tmp_path, answers, "judge", "sha", 1, 1)
    assert [d["uid"] for d in done] == [r["uid"] for r in data]
    assert calls[-1] == ["3", "4"]
    assert done == judge.collect(tmp_path, answers, "judge", "sha", 1, 1)
    assert len(calls) == 3
    judge.collect(tmp_path, answers, "judge", "different", 1, 1)
    assert len(calls) == 5
    monkeypatch.setattr(judge, "run_official", lambda *a: [{"uid": "1"}, {"uid": "1"}])
    with pytest.raises(ValueError, match="repeated"):
        judge.collect(tmp_path, answers, "judge", "again", 1, 1)


def test_stale_checkpoint_depends_on_answers_model_and_grading_code(monkeypatch, tmp_path):
    from scripts import judge_stale as judge

    official = tmp_path / "official.py"
    official.write_text("official")
    prompt = tmp_path / "judge_prompts.py"
    prompt.write_text("prompt")
    raw = tmp_path / "dataset"
    raw.write_text("data")
    monkeypatch.setattr(judge, "OFFICIAL", official)
    monkeypatch.setattr(judge.stale, "RAW_PATH", raw)
    answers = dict(summary=dict(method="rag", model="m"), data=[{"uid": "x"}])
    key = judge.input_digest(answers, "judge")
    answers["summary"]["elapsed_s"] = 100
    assert judge.input_digest(answers, "judge") == key
    assert judge.input_digest(answers, "other") != key
    prompt.write_text("new")
    assert judge.input_digest(answers, "judge") != key
    prompt.write_text("prompt")
    answers["data"][0]["response"] = "changed"
    assert judge.input_digest(answers, "judge") != key

def test_serial_batch_pacing_excludes_time_spent_judging_and_reuses_checkpoint(monkeypatch, tmp_path):
    import json
    from scripts import judge_stale as judge

    data = [dict(uid=str(i)) for i in range(21)]
    answers = dict(summary=dict(method="a", model="m"), data=data)
    clock, waits, calls = [1], [], []
    scores = {f"{key}_eval": {"pass": True} for key in stale_eval.DIM_NAMES}

    def official(path, output, method, model, concurrency):
        calls.append(clock[0])
        clock[0] += 7 if len(calls) == 1 else 70
        return [dict(uid=r["uid"], judge_meta={}, evaluation=scores)
                for r in json.loads(path.read_text())["data"]]

    def advance(duration):
        waits.append(duration)
        clock[0] += duration

    monkeypatch.setattr(judge, "run_official", official)
    monkeypatch.setattr(judge.time, "sleep", advance)
    monkeypatch.setattr(judge.time, "monotonic", lambda: clock[0])
    done = judge.collect(tmp_path, answers, "judge", "id", 1, 0, 61)
    assert len(done) == 21 and calls == [1, 62, 132] and waits == [54]
    assert done == judge.collect(tmp_path, answers, "judge", "id", 1, 0, 61)
    assert len(calls) == 3 and waits == [54]
    for bad in (-1, float("inf"), float("nan")):
        with pytest.raises(ValueError, match="interval"):
            judge.collect(tmp_path, answers, "judge", "id", 1, 0, bad)
