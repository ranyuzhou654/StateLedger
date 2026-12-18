import json

import pytest

from stateledger.guarded_read import guarded_messages
from stateledger.ledger import FactLedger

QUESTION = "What diet does the user currently follow?"
TURNS = [dict(turn=0, time="2026-04-30", user="MY RAW TEXT", assistant="Okay.")]


def test_empty_known_slot_uses_original_transcript():
    route, messages = guarded_messages(FactLedger(), QUESTION, TURNS)
    assert route == "full_context"
    assert messages[1]["content"] == ("Full conversation transcript:\n[Turn 0 | 2026-04-30]\n"
                                      f"User: MY RAW TEXT\nAssistant: Okay.\n\nQuestion: {QUESTION}")


@pytest.mark.parametrize("status", ["retracted", "needs_review", "superseded", "active"])
def test_any_previous_record_blocks_transcript_fallback(status):
    ledger = FactLedger()
    ledger.apply_event(dict(slot="diet", value="vegan", entity="user", utterance_type="assertion"),
                       0, "2026-04-30")
    ledger.records["user|diet"][0]["status"] = status
    route, messages = guarded_messages(ledger, QUESTION, TURNS)
    assert route == "ledger"
    assert "MY RAW TEXT" not in messages[1]["content"]
    expected = "vegan" if status == "active" else "UNKNOWN"
    assert json.loads(messages[1]["content"])["ledger_evidence"]["resolved_value"] == expected


def test_unparsed_question_does_not_disclose_transcript():
    route, messages = guarded_messages(FactLedger(), "What did I mention?", TURNS)
    assert route == "ledger" and "MY RAW TEXT" not in messages[1]["content"]
