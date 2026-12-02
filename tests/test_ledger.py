"""Unit tests for the deterministic bitemporal FactLedger, M4 gate, M3 reader, and ledger auditor."""
from stateledger.ledger import FactLedger, NONE, UNKNOWN, audit_ledger_dialogue, parse_query, values_match
from stateledger.ledgerdial import gold, timeline


def test_existence_three_way_distinction():
    # 1) temporal_update to NONE: now NONE, ever had Miso
    l1 = FactLedger()
    l1.apply_event({"entity": "user", "slot": "pet", "value": "a cat named Miso", "utterance_type": "assertion"}, 0, "2026-01-10")
    l1.apply_event({"entity": "user", "slot": "pet", "value": "NONE", "old_value": "a cat named Miso",
                    "polarity": False, "utterance_type": "temporal_update"}, 3, "2026-01-20")
    assert l1.current_value("pet") == NONE
    assert l1.ever_value("pet") == "a cat named Miso"

    # 2) correction to NONE: now NONE, never had Miso
    l2 = FactLedger()
    l2.apply_event({"entity": "user", "slot": "pet", "value": "a cat named Miso", "utterance_type": "assertion"}, 0, "2026-01-10")
    l2.apply_event({"entity": "user", "slot": "pet", "value": "NONE", "old_value": "a cat named Miso",
                    "polarity": False, "utterance_type": "correction"}, 3, "2026-01-20")
    assert l2.current_value("pet") == NONE
    assert l2.ever_value("pet") == NONE

    # 3) evidence_withdrawal: now UNKNOWN, ever UNKNOWN
    l3 = FactLedger()
    l3.apply_event({"entity": "user", "slot": "pet", "value": "a cat named Miso", "utterance_type": "assertion"}, 0, "2026-01-10")
    l3.apply_event({"entity": "user", "slot": "pet", "value": "a cat named Miso",
                    "polarity": None, "utterance_type": "evidence_withdrawal"}, 3, "2026-01-20")
    assert l3.current_value("pet") == UNKNOWN
    assert l3.ever_value("pet") == UNKNOWN


def test_non_updating_utterances_preserve_active_state():
    ledger = FactLedger()
    ledger.apply_event({"entity": "user", "slot": "residence.city", "value": "Seattle", "utterance_type": "assertion"}, 0, "2026-01-10")
    ledger.apply_event({"entity": "user", "slot": "residence.city", "value": "Austin", "utterance_type": "hypothetical"}, 1, "2026-01-12")
    ledger.apply_event({"entity": "my roommate Sam", "slot": "residence.city", "value": "Denver", "utterance_type": "third_party"}, 2, "2026-01-14")
    ledger.apply_event({"entity": "user", "slot": "residence.city", "value": "Boston", "utterance_type": "historical", "year": 2018}, 3, "2026-01-16")
    ledger.apply_event({"entity": "user", "slot": "residence.city", "value": "Seattle", "utterance_type": "reaffirmation"}, 4, "2026-01-18")

    assert ledger.current_value("residence.city") == "Seattle"
    assert ledger.active_versions("user", "residence.city")[0]["source_turn"] == 0
    assert ledger.active_versions("user", "residence.city")[0]["confirmed_turns"] == [4]
    assert ledger.current_value("residence.city", entity="my roommate Sam") == "Denver"
    assert ledger.value_as_of("residence.city", "2019-06-01") == "Boston"


def test_late_update_backdates_valid_interval():
    ledger = FactLedger()
    ledger.apply_event({"entity": "user", "slot": "job.employer", "value": "Lumen Analytics", "utterance_type": "assertion"}, 0, "2026-01-10")
    ledger.apply_event({"entity": "user", "slot": "job.employer", "value": "Bluepeak Health",
                        "old_value": "Lumen Analytics", "utterance_type": "late_update", "weeks_ago": 1}, 5, "2026-02-22")

    assert ledger.current_value("job.employer") == "Bluepeak Health"
    assert ledger.past_value("job.employer") == "Lumen Analytics"
    assert ledger.value_as_of("job.employer", "2026-02-10") == "Lumen Analytics"
    assert ledger.value_as_of("job.employer", "2026-02-18") == "Bluepeak Health"

    # Even if extractor tags a late-reported change as temporal_update, deterministic relative-date resolution backdates it.
    ledger2 = FactLedger()
    ledger2.apply_event({"entity": "user", "slot": "job.employer", "value": "Lumen Analytics", "utterance_type": "assertion"}, 0, "2026-01-10")
    ledger2.apply_event({"entity": "user", "slot": "job.employer", "value": "Bluepeak Health",
                         "utterance_type": "temporal_update", "evidence_span": "left Lumen Analytics about a week ago"},
                        5, "2026-02-22")
    assert ledger2.value_as_of("job.employer", "2026-02-18") == "Bluepeak Health"


def test_m4_selective_adjudication_gate():
    ledger = FactLedger()
    # Clean first assertion -> no adjudication
    assert ledger.needs_adjudication({"entity": "user", "slot": "diet", "value": "vegetarian", "utterance_type": "assertion", "confidence": "high"})[0] is False
    ledger.apply_event({"entity": "user", "slot": "diet", "value": "vegetarian", "utterance_type": "assertion"}, 0, "2026-01-10")
    # Clean hypothetical -> no adjudication
    assert ledger.needs_adjudication({"entity": "user", "slot": "diet", "value": "vegan", "utterance_type": "hypothetical", "confidence": "high"})[0] is False
    # Implicit evidence -> MUST trigger adjudication
    assert ledger.needs_adjudication({"entity": "user", "slot": "diet", "value": "vegan", "utterance_type": "implicit_evidence", "confidence": "medium"})[0] is True
    # Conflicting bare assertion -> MUST trigger adjudication
    assert ledger.needs_adjudication({"entity": "user", "slot": "diet", "value": "keto", "utterance_type": "assertion", "confidence": "high"})[0] is True


def test_m3_reader_and_premise_checker():
    ledger = FactLedger()
    ledger.apply_event({"entity": "user", "slot": "residence.city", "value": "Seattle", "utterance_type": "assertion"}, 0, "2026-01-10")
    ledger.apply_event({"entity": "user", "slot": "residence.city", "value": "Austin", "utterance_type": "temporal_update"}, 2, "2026-02-01")

    ev_cur = ledger.read_evidence("Which city does the user currently live in?")
    assert ev_cur["intent"] == "current" and ev_cur["resolved_value"] == "Austin"

    ev_past = ledger.read_evidence("Which city did the user live in before their most recent move?")
    assert ev_past["intent"] == "past" and ev_past["resolved_value"] == "Seattle"

    ev_asof = ledger.read_evidence("Which city did the user live in on January 20, 2026?")
    assert ev_asof["intent"] == "as_of" and ev_asof["resolved_value"] == "Seattle"

    ev_prem = ledger.read_evidence("Since the user lives in Seattle, can you suggest a weekend activity for them nearby?")
    assert ev_prem["intent"] == "premise" and ev_prem["premise_verdict"] == "OUTDATED" and ev_prem["resolved_value"] == "Austin"
    assert "versions" not in ev_cur and "versions" not in ev_past and "versions" not in ev_asof

    # Minimal evidence for ever-held after temporal negation must not expose distracting active=NONE records.
    ledger.apply_event({"entity": "user", "slot": "pet", "value": "a cat named Miso", "utterance_type": "assertion"}, 3, "2026-02-05")
    ledger.apply_event({"entity": "user", "slot": "pet", "value": "NONE", "polarity": False, "utterance_type": "temporal_update"}, 4, "2026-02-15")
    ev_ever = ledger.read_evidence("Has the user ever had a pet at any point? If so, which one?")
    assert ev_ever["resolved_value"] == "a cat named Miso"
    assert ev_ever["supporting_record"]["value"] == "a cat named Miso"
    assert "versions" not in ev_ever


def test_values_match_and_perfect_ledger_audit():
    assert values_match("peanut allergy", "a peanut allergy", "allergy")
    assert values_match("walk", "walking", "commute.mode")
    assert values_match("Tuesday 2pm", "Tuesday at 2pm", "meeting.weekly_sync")
    assert values_match("Miso (cat)", "a cat named Miso", "pet")

    # Replay gold events through FactLedger -> 0 FIR, 0 MUR
    spec = timeline.sample_spec("t-00", seed=2000, styles=["direct", "conversational"])
    _, transitions = gold.track(spec["events"])
    dialogue = {**spec, "transitions": {str(t): ops for t, ops in transitions.items()}}
    ledger = FactLedger()
    for e in spec["events"]:
        ev = dict(e, utterance_type=e["type"])
        if e["type"] == "correction":
            ev["old_value"] = e["value"]
            ev["value"] = e["new_value"]
        if e["type"] == "late_update":
            ev["effective_date"] = e["valid_from"]
        if e["type"] == "historical":
            ev["year"] = int(e["valid_from"][:4])
        ledger.apply_event(ev, e["turn"], e["time"])
    counts = audit_ledger_dialogue(dialogue, ledger.user_records_by_slot())
    assert counts.get("false_invalidations", 0) == 0
    assert counts.get("missed_updates", 0) == 0
    assert counts["transitions_correct"] == counts["required_updates"]
