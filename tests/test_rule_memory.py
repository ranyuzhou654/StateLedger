import pytest

from scripts.score_ledgerdial_rules import score
from scripts.score_ledgerdial_writes import audit
from stateledger.ledgerdial.ontology import SLOTS
from stateledger.rule_memory import RuleMemory


@pytest.mark.parametrize("text,current,ever", [
    ("I no longer have my cat Miso.", "NONE", "a cat named Miso"),
    ("It was never true that I had a cat named Miso.", "NONE", "NONE"),
    ("I'm not sure I have a cat named Miso.", "UNKNOWN", "UNKNOWN"),
])
def test_existence_transitions(text, current, ever):
    memory = RuleMemory(True)
    memory.ingest(0, "2026-01-01", "I have a cat named Miso.")
    memory.ingest(1, "2026-01-02", text)
    assert memory.answer(SLOTS["pet"]["exists_q"]) == current
    assert memory.answer(SLOTS["pet"]["ever_q"]) == ever


def test_as_of_and_preservation():
    memory = RuleMemory(True)
    for i, text in enumerate(("I live in Boston.", "I moved to Denver.", "My sister lives in Austin.")):
        memory.ingest(i, f"2026-01-0{i+1}", text)
    q = SLOTS["residence.city"]
    assert memory.answer(q["as_of_q"].format(date="January 1, 2026")) == "Boston"
    assert memory.answer(q["current_q"]) == "Denver"


def test_missing_pair_rejected():
    with pytest.raises(ValueError, match="Missing predictions"):
        score([{"id": "d", "probes": [{"id": "p", "type": "stable"}]}], [])


def test_write_check_requires_original_source_version():
    row = {"events": [{"turn": 0, "type": "assertion"}, {"turn": 1, "type": "hypothetical"}],
           "transitions": {"0": [{"op": "open", "slot": "diet", "entity": "user", "value": "vegan"}], "1": []}}
    versions = [{"source_turn": 1, "closed_turn": None, "value": "vegan", "status": "active"}]
    assert audit(row, {"diet": versions}) == {"version_checks": 1, "missing_versions": 1}
