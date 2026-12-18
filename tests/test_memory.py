import json

import pytest

from stateledger import llm
from stateledger.memory import build_memory


def test_review_uses_pre_turn_history_and_direct_events_apply_first(monkeypatch):
    mem = build_memory("stateledger", {})
    a = {"slot": "diet", "utterance_type": "assertion", "value": "vegan"}
    b = {**a, "value": "pescatarian"}
    events = [{**a, "value": "vegetarian", "confidence": "low"}, a, b, {**a, "confidence": "low"}]
    seen = []

    def complete(messages, ep, **kwargs):
        assert kwargs["max_tokens"] == 512
        data = json.loads(messages[1]["content"])
        if "candidate_event" in data:
            seen.append(data["existing_user_versions"])
            return {"should_apply": len(seen) == 1}, []
        return {"events": events}, []

    monkeypatch.setattr(llm, "chat_json", complete)
    mem.ingest(0, "2026-01-01", "message", "")
    assert seen == [[], []]
    assert mem.adjudicator_triggers == 2
    assert [v["value"] for v in mem.export_records()["diet"]] == ["vegan", "pescatarian", "vegetarian"]


def test_rewriter_uses_same_snapshot_for_multiple_events(monkeypatch):
    mem = build_memory("ablation_no_det", {})
    seen = []

    def complete(messages, ep, **kwargs):
        data = json.loads(messages[1]["content"])
        if "existing_records" in data:
            seen.append(data["existing_records"])
            return {"records": [{"value": data["extracted_event"]["value"]}]}, []
        return {"events": [{"slot": "diet", "value": value} for value in ("vegan", "pescatarian")]}, []

    monkeypatch.setattr(llm, "chat_json", complete)
    mem.ingest(1, "2026-03-01", "x", "")
    assert seen == [[], []]
    assert mem.export_records()["diet"][0]["value"] == "pescatarian"


def test_incomplete_free_operations_and_empty_rag(monkeypatch):
    free = build_memory("llm_free", {})
    events = iter((None, [None, "malformed", {"action": "ADD", "value": "cat", "slot": "pet"}]))
    monkeypatch.setattr(llm, "chat_json", lambda *a, **kw: ({"ops": next(events)}, []))
    free.ingest(1, "2026-03-01", "x", "")
    free.ingest(2, "2026-03-02", "y", "")
    assert free.export_records()["pet"][0]["value"] == "cat"

    mem = build_memory("rag", {}, {"model": "example"})
    monkeypatch.setattr(llm, "embed", lambda *a, **kw: {"vectors": [[0.5]]})
    monkeypatch.setattr(llm, "chat", lambda msgs, **kw: {"text": str(kw["max_tokens"])})
    assert mem.answer_all(["Which pet?"]) == ["160"]
    mem.ingest(0, "2026-03-01", "x", "")
    assert mem.answer_all([]) == []
    assert not mem.write_records


def test_json_object_retries_non_object_and_respects_endpoint_limits(monkeypatch):
    responses = iter(("[]", "true", '{"events": []}', "null", '"text"', "1"))

    def complete(messages, **kwargs):
        assert kwargs == {"temperature": 0.0, "max_tokens": 80, "response_format": {"type": "json_object"}}
        return {"text": next(responses)}

    monkeypatch.setattr(llm, "chat", complete)
    data, records = llm.chat_json([], {"max_tokens": 80}, max_tokens=512)
    assert len(records) == 3 and data == {"events": []}
    with pytest.raises(ValueError, match="object"):
        llm.chat_json([], {"max_tokens": 80})
