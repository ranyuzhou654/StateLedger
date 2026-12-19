import json

import pytest

from scripts.run_recovery import fill
from stateledger import llm, recovery
from stateledger.ledger import FactLedger
from stateledger.memory import build_memory


def test_accept_only_user_text_with_whole_value_and_tracked_key():
    book = FactLedger()
    s = "Time for the bus to the office."
    proposed = {"slot": "commute.mode", "value": "BUS"}
    assert json.loads(recovery.messages(s)[1]["content"]) == {"user_message": s}
    event, reason = recovery.proposal(book, s, proposed)
    assert reason == "accepted" and event["value"] == "bus" and event["evidence_span"] == s
    for text in ["I was busy", "A minibus", "The train", ""]:
        assert recovery.proposal(book, text, proposed) == (None, "absent")
    for bad in [{}, {"value": "bus"}, dict(proposed, value=None), dict(proposed, slot=[]),
                dict(proposed, entity="Alice"), dict(proposed, slot="trip"), dict(proposed, value="unknown"),
                dict(proposed, value="None"), dict(proposed, value="!!!")]:
        assert recovery.proposal(book, s+" None, unknown!!!", bad)[0] is None


@pytest.mark.parametrize("retracted", [False, True])
def test_no_revival_of_a_closed_or_current_record(retracted):
    book = FactLedger()
    book.apply_event(dict(slot="diet", value="vegan", utterance_type="assertion"), 0, "2026-01-01")
    if retracted:
        book.apply_event(dict(slot="diet", value="vegan", utterance_type="evidence_withdrawal"), 1, "2026-01-02")
    attempt = {"slot": "diet", "value": "keto"}
    assert recovery.proposal(book, "My keto diet", attempt) == (None, "seen")
    book.records["user|diet"] = []
    assert recovery.proposal(book, "My keto diet", attempt) == (None, "seen")


def test_api_only_recovers_when_first_pass_empty_and_counts_both(monkeypatch):
    calls = []
    def fake(messages, ep, **kwargs):
        calls.append(kwargs["max_tokens"])
        if len(calls) == 1:
            data = {"events": [dict(slot="hobby", value="golf", utterance_type="assertion", confidence="low")]}
        elif len(calls) == 2:
            data = {"events": []}
        else:
            data = {"slot": "residence.city", "value": "Austin"}
        return data, [{"usage": {"prompt_tokens": 8, "completion_tokens": 4}}]
    monkeypatch.setattr(llm, "chat_json", fake)
    mem = build_memory("stateledger_recover", {})
    mem.ingest(0, "2026-01-01", "I play golf.", "Austin")
    mem.ingest(1, "2026-01-02", "My home in Austin.", "")
    assert calls == [512, 512, 96]
    assert mem.usage()["write"]["calls"] == 3 and mem.usage()["adjudicator"]["calls"] == 0
    assert mem.ledger.current_value("residence.city") == "Austin"
    assert mem.ledger.current_value("hobby") == "golf"


def test_batch_excludes_gold_assistant_and_future_turns_and_checks_original():
    class Fixed:
        def chat_json_batch(self, requests, max_tokens):
            assert max_tokens == 96
            assert requests == [recovery.messages("I am in Juneau"), recovery.messages("My move to Lincoln")]
            return [({"slot": "residence.city", "value": v}, [{"usage": {"completion_tokens": 8}}])
                    for v in ("Juneau", "Lincoln")]

    d = {"id": "t", "turns": [dict(turn=i, user=s, assistant="excluded", time=f"2026-01-0{i+1}")
                               for i, s in enumerate(("I am in Juneau", "My move to Lincoln"))],
         "events": ["excluded"], "probes": ["excluded"]}
    grid, records = [[[], []]], [[[], []]]
    checks, decisions = fill([d], grid, records, [("t", {})], Fixed())
    assert checks[0]["candidates"] == [[], []]
    assert decisions == {"accepted": 1, "seen": 1}
    assert grid[0][0][0]["value"] == "Juneau" and not grid[0][1]
    assert [len(costs) for costs in records[0]] == [1, 1]
    with pytest.raises(ValueError, match="Never"):
        fill([d], [[[], []]], [[[], []]], [("wrong", {})], Fixed())


def test_invalid_json_after_three_attempts_is_charged_and_recovered_only_on_opt_in(monkeypatch):
    requests = []
    def fake(messages, **kwargs):
        requests.append((messages, kwargs))
        text = '{"slot":"residence.city","value":"Austin"}' if kwargs["max_tokens"] == 96 else '{"unfinished":'
        return {"text": text, "usage": {"prompt_tokens": 12, "completion_tokens": 3}}
    monkeypatch.setattr(llm, "chat", fake)
    main = build_memory("stateledger_never", {"model": "unused"})
    with pytest.raises(ValueError, match="invalid JSON"):
        main.ingest(0, "2026-03-01", "My new home is in Austin.", "")
    assert len(requests) == 3
    mem = build_memory("stateledger_recover", {"model": "unused"})
    mem.ingest(0, "2026-03-01", "My new home is in Austin.", "")
    assert requests[:3] == requests[3:6]
    assert not any("empty_on_invalid" in kw for _, kw in requests)
    assert mem.usage()["write"]["calls"] == 4 and len(requests) == 7
    assert mem.ledger.current_value("residence.city") == "Austin"


def test_recovery_does_not_swallow_endpoint_errors(monkeypatch):
    def failed(*args, **kwargs):
        raise ConnectionError("offline")
    monkeypatch.setattr(llm, "chat", failed)
    with pytest.raises(ConnectionError, match="offline"):
        build_memory("stateledger_recover", {}).ingest(0, "2026-03-01", "Hello", "")


def test_named_mode_only_restricts_the_extra_pass(monkeypatch):
    returned = iter([{"events": []}, {"slot": "hobby", "value": "chess"},
                     {"events": []}, {"slot": "residence.city", "value": "Juneau"},
                     {"events": [dict(slot="hobby", value="judo", utterance_type="assertion")]}])
    monkeypatch.setattr(llm, "chat_json", lambda *a, **kw: (next(returned), []))
    mem = build_memory("stateledger_recover_names", {})
    mem.ingest(0, "2026-03-01", "Explain the rules of chess.", "")
    assert mem.export_records() == {}
    mem.ingest(1, "2026-03-02", "I live in Juneau.", "")
    assert mem.ledger.current_value("residence.city") == "Juneau"
    mem.ingest(2, "2026-03-03", "I practice judo as a hobby.", "")
    assert mem.ledger.current_value("hobby") == "judo"
