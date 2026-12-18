import json
from copy import deepcopy
from unittest.mock import Mock

import pytest

from scripts.audit_writers import compare, measure, validate
from scripts.run_ledgerdial_batch import _aggregate_usage
from scripts.run_writer_trial import METHODS, ROOT, WriteOnly, predict


def test_no_query_or_reference_reaches_second_backbone():
    first = json.loads((ROOT / "data/ledgerdial/dev.jsonl").read_text().splitlines()[0])
    n = len(first["turns"])

    def empty(requests, max_tokens):
        for system, user in requests:
            fields = set(json.loads(user["content"]))
            assert fields == {"turn", "date", "user_message"} or fields == {
                "turn", "date", "user_message", "current_memory"}
        return [(dict(events=[], ops=[]), [dict(usage=dict(prompt_tokens=9, completion_tokens=3))])
                for _ in requests]

    engine = WriteOnly(Mock(chat_json_batch=empty))
    runs = predict([first], engine)
    stores = {m: runs[m][0]["records"] for m in METHODS}
    usage = {m: runs[m][0]["usage"] for m in METHODS}
    record = dict(id=first["id"], stores=stores, usage=usage)
    cfg = dict(dialogues=[first["id"]], turns=n)
    stats = dict(usage={m: _aggregate_usage(runs[m]) for m in METHODS}, schema=engine.calls)
    validate([first], [record], cfg, stats)
    for row in measure(first, record).values():
        assert row["fir_checks"] == row["false_invalidations"] > 0
        assert row["calls"] == n
    corrupt = deepcopy(record)
    corrupt["usage"]["stateledger"]["read"]["calls"] = 1
    with pytest.raises(ValueError, match="Answer requests"):
        validate([first], [corrupt], cfg, stats)
    with pytest.raises(ValueError, match="questions"):
        engine.chat_batch([{}])
    with pytest.raises(ValueError, match="unique"):
        compare([first, first], [record, record])


def test_format_failures_are_counted_without_replacing_outputs():
    records = [dict(usage=dict(completion_tokens=30))] * 3
    engine = WriteOnly(Mock(chat_json_batch=Mock(return_value=[({}, records)])))
    batch = [[dict(content=(ROOT / "prompts/sl_extract.txt").read_text())]]
    assert engine.chat_json_batch(batch, 30) == [({}, records)]
    assert engine.calls["sl_extract.txt"] == dict(items=1, retries=2, empty=1, format_error=1, at_cap=3)


def test_loss_context_uses_only_shared_correct_starts_and_the_last_lapse(monkeypatch):
    from scripts import audit_writers as audit

    d = {"events": [{"turn": i, "type": t} for i, t in enumerate(
        ["assertion", "historical", "reaffirmation", "filler", "third_party"])]}
    monkeypatch.setattr(audit, "windows", lambda d: [
        dict(slot="hobby", value="chess", source=0, end=4),
        dict(slot="diet", value="vegan", source=0, end=4)])
    monkeypatch.setattr(audit, "active_at", lambda history, t: history[t])
    good = {"hobby": {"value": "chess"}, "diet": {"value": "vegan"}}
    initial = {"hobby": {"value": "chess"}}
    stores = {"a": [good, {}, good, {}, {}], "b": [initial, initial, initial, initial, initial]}
    assert audit.loss_context(d, stores) == {"a": {"loss_at_filler": 1}, "b": {}}
    histories = list(map(json.loads, (ROOT / "data/ledgerdial/replication.jsonl").read_text().splitlines()))
    monkeypatch.undo()
    row = measure(histories[0], audit.reference(audit.EVIDENCE)[0])
    assert row[audit.SL]["shared_start"] == row[audit.B3]["shared_start"] == 8
    assert row[audit.SL]["shared_lost"] == 0
    assert row[audit.B3]["shared_lost"] == 1
