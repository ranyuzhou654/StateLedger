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

@pytest.mark.parametrize("fault", ["missing", "duplicate", "malformed", "string", "sentinel"])
def test_broken_verdict_requires_one_fresh_answer(monkeypatch, fault):
    import json
    from scripts import eval_ledgerdial as evaluation

    calls = []
    probe = dict(question="Where?", gold="Paris", type="stable", stale=[], wrong=["Oslo"])
    items = [("a", probe, "Paris"), ("b", probe, "Oslo")]

    def judge(messages, endpoint, **kwargs):
        ids = [x["id"] for x in json.loads(messages[1]["content"])["items"]]
        calls.append(ids)
        results = [dict(id=key, correct=key == "a", used_stale=True,
                        used_wrong=key != "a", reason="test") for key in ids]
        if len(calls) == 1:
            if fault == "missing":
                results.pop()
            elif fault == "duplicate":
                results.append(dict(results[-1]))
            elif fault == "string":
                results[-1]["correct"] = "false"
            elif fault == "sentinel":
                results[-1]["reason"] = "judge_missing"
            else:
                del results[-1]["used_wrong"]
        return {"verdicts": results}, [{}]

    monkeypatch.setattr(evaluation.llm, "chat_json", judge)
    grades, records = evaluation.judge_batch(items, {})
    assert calls == [["a", "b"], ["retry_b"]]
    assert len(records) == 2 and grades["a"]["correct"] and not grades["b"]["correct"]
    assert not grades["b"]["used_stale"] and grades["b"]["used_wrong"]


def test_failed_recheck_raises_and_prompt_drift_changes_key(monkeypatch):
    import hashlib
    import json
    from scripts import eval_ledgerdial as evaluation

    p = dict(question="Where?", gold="Paris", type="stable", stale=[], wrong=[])
    monkeypatch.setattr(evaluation.llm, "chat_json", lambda *a, **k: ([], []))
    with pytest.raises(ValueError, match="missing"):
        evaluation.judge_batch([("a", p, "Oslo")], {})
    key = evaluation.item_cache_key("judge", p, "Oslo")
    legacy = json.dumps(["judge", "Where?", "stable", "Paris", [], [], "Oslo"])
    assert hashlib.sha256(legacy.encode()).hexdigest() == key
    monkeypatch.setattr(evaluation, "JUDGE_PROMPT", evaluation.JUDGE_PROMPT + "different")
    assert evaluation.item_cache_key("judge", p, "Oslo") != key


def test_lme_retry_is_strict_and_never_caches_a_missing_grade(monkeypatch, tmp_path):
    from scripts import run_longmemeval_ku as evaluation

    monkeypatch.setattr(evaluation, "ROOT", tmp_path)
    items = [dict(question_id="q", question="Where?", answer="Paris")]
    preds = {"test": ["Oslo"]}
    endpoint = {"model": "model"}
    answers = iter([[dict(id="i0", correct="false")], [], [], [dict(id="retry_0", correct=False, reason="old")]])
    monkeypatch.setattr(evaluation.llm, "chat_json", lambda *a, **k: ({"verdicts": next(answers)}, []))
    with pytest.raises(ValueError, match="Invalid"):
        evaluation.judge_lme(items, preds, endpoint)
    with pytest.raises(FileNotFoundError):
        evaluation.judge_lme(items, preds, endpoint, require_cached=True)
    result = evaluation.judge_lme(items, preds, endpoint)
    assert result == {("q", "Oslo"): dict(correct=False, reason="old")}
    assert evaluation.judge_lme(items, preds, endpoint, require_cached=True) == result
    monkeypatch.setattr(evaluation, "PROMPTS", tmp_path)
    (tmp_path / "longmemeval_judge.txt").write_text("Replacement judge")
    with pytest.raises(FileNotFoundError):
        evaluation.judge_lme(items, preds, endpoint, require_cached=True)
