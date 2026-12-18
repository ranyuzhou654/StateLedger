import pytest

from stateledger.history import evidence_at, records_at
from stateledger.ledger import FactLedger


def test_late_fact_can_revise_a_past_date_without_leaking_back_in_record_time():
    ledger = FactLedger()
    ledger.apply_event(dict(slot="residence.city", utterance_type="assertion", value="Austin"), 0, "2026-02-02")
    ledger.apply_event(dict(slot="residence.city", utterance_type="reaffirmation", value="Austin"), 1, "2026-02-05")
    ledger.apply_event(dict(slot="residence.city", utterance_type="late_update", value="Seattle",
                            effective_date="2026-02-10"), 2, "2026-02-28")
    records = ledger.user_records_by_slot()
    question = "Which city did the user live in on February 12, 2026?"
    assert evidence_at(records, question, -1)["resolved_value"] == "UNKNOWN"
    before = evidence_at(records, question, 1)
    assert before["resolved_value"] == "Austin" and before["supporting_record"]["valid_to"] is None
    assert evidence_at(records, question, 2)["resolved_value"] == "Seattle"
    assert records_at(records, 0)["residence.city"][0]["confirmed_turns"] == []
    assert records_at(records, 1)["residence.city"][0]["confirmed_turns"] == [1]
    records_at(records, 1)["residence.city"][0]["confirmed_turns"].clear()
    assert records["residence.city"][0]["confirmed_turns"] == [1]


def test_retraction_does_not_erase_the_original_observation():
    ledger = FactLedger()
    ledger.apply_event(dict(slot="pet", utterance_type="assertion", value="a cat"), 0, "2026-01-01")
    ledger.apply_event(dict(slot="pet", utterance_type="evidence_withdrawal", value="a cat"), 2, "2026-01-11")
    ledger.apply_event(dict(slot="diet", utterance_type="historical", value="vegan", year=2010), 3, "2026-01-14")
    data = ledger.user_records_by_slot()
    question = "Has the user ever had a pet at any point? If so, which one?"
    assert evidence_at(data, question, 1)["resolved_value"] == "a cat"
    assert evidence_at(data, question, 2)["resolved_value"] == "UNKNOWN"
    assert "diet" not in records_at(data, 2)
    assert records_at(data, 3)["diet"][0]["status"] == "superseded"
    with pytest.raises(ValueError):
        records_at(data, -2)
    with pytest.raises(ValueError):
        records_at({"diet": [{"source_turn": 0}]}, 1)
    assert records_at({"diet": []}, 0) == {}


def test_date_cites_the_earlier_occurrence_after_a_return_move():
    ledger = FactLedger()
    for i, city in enumerate(["Austin", "Boston", "Austin"]):
        ledger.apply_event(dict(slot="residence.city", utterance_type="assertion", value=city), i,
                           f"2026-0{i+1}-01")

    def ask(date):
        return ledger.read_evidence(f"Which city did the user live in on {date}?")

    first, second = ask("January 5, 2026"), ask("March 1, 2026")
    assert first["resolved_value"] == second["resolved_value"] == "Austin"
    assert first["supporting_record"]["source_turn"] == 0
    assert first["supporting_record"]["valid_to"] == "2026-02-01"
    assert second["supporting_record"]["source_turn"] == 2
    assert ask("February 1, 2026")["supporting_record"]["source_turn"] == 1
    assert ask("December 1, 2025")["supporting_record"] is None
    first["supporting_record"]["value"] = "Changed outside"
    assert ledger.value_as_of("residence.city", "2026-01-05") == "Austin"


def test_past_does_not_cite_a_later_anecdote_with_the_same_name():
    ledger = FactLedger()
    for i, city in enumerate(["Austin", "Boston"]):
        ledger.apply_event(dict(slot="residence.city", utterance_type="assertion", value=city), i,
                           f"2026-0{i+1}-01")
    ledger.apply_event(dict(slot="residence.city", utterance_type="historical", value="Austin", year=2014),
                       2, "2026-03-01")
    result = ledger.read_evidence("Which city did the user live in before their most recent move?")
    assert result["resolved_value"] == "Austin"
    assert result["supporting_record"]["source_turn"] == 0
    assert result["supporting_record"]["valid_from"] == "2026-01-01"
