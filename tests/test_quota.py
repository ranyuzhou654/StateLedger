import json
from unittest.mock import Mock

import pytest

from scripts import eval_ledgerdial as grading
from stateledger import llm


class Limited(Exception):
    status_code = 429


def test_quota_wait_honors_short_delay_and_stops_on_daily_limits(monkeypatch):
    pause = Mock()
    monkeypatch.setattr(llm.time, "sleep", pause)
    llm._backoff(Limited("{'retryDelay': '26s'}"), 0, 6, "judge")
    pause.assert_called_once_with(26)
    for msg in ('{"retryDelay":"51947s"}', "requestsPerDayPerProjectPerModel"):
        with pytest.raises(RuntimeError, match="Provider quota"):
            llm._backoff(Limited(msg), 0, 6, "judge")
    with pytest.raises(Limited):
        llm._backoff(Limited(), 5, 6, "judge")
    assert pause.call_count == 1


def test_serial_failure_does_not_start_more_batches(monkeypatch):
    judge = Mock(side_effect=[({}, []), RuntimeError("Quota failure")])
    pause = Mock()
    tick = Mock(side_effect=[0, 2, 4])
    monkeypatch.setattr(grading, "judge_batch", judge)
    monkeypatch.setattr(grading.time, "monotonic", tick)
    monkeypatch.setattr(grading.time, "sleep", pause)
    batches = [(key, []) for key in ("a", "b", "c")]
    results = grading.score_batches(batches, {}, 1, 4)
    assert next(results) == ("a", ({}, []))
    with pytest.raises(RuntimeError):
        next(results)
    assert judge.call_count == 2
    pause.assert_called_once_with(2)


def test_offline_grading_plan_never_calls_judge_or_changes_artifacts(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(grading, "ROOT", tmp_path)
    judge = Mock(side_effect=AssertionError("Unexpected external request"))
    monkeypatch.setattr(grading, "judge_batch", judge)
    data = tmp_path / "questions.jsonl"
    answers = tmp_path / "answers_a.jsonl"
    question = dict(id="p", question="Where?", type="stable", gold="A", stale=[], wrong=[])
    data.write_text(json.dumps(dict(id="d", style="plain", probes=[question])))
    answers.write_text(json.dumps(dict(method="a", dialogue="d", probe="p", answer="A")) + "\n")
    monkeypatch.setattr("sys.argv", ["grade", "--run", str(tmp_path), "--data", str(data), "--check-cache"])
    grading.main()
    assert json.loads(capsys.readouterr().out)["batches"] == 1
    assert set(tmp_path.iterdir()) == {data, answers}
    answers.write_text(answers.read_text() * 2)
    with pytest.raises(ValueError, match="repeated"):
        grading.main()
    judge.assert_not_called()
