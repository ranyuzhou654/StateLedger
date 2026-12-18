import pytest

from scripts.audit_preservation import B3, SL, distractors, preservation, provenance
from stateledger.ledger import FactLedger


def test_existing_errors_are_not_new_losses_and_joint_denominators_match():
    d = dict(id="t", events=[dict(type="historical", slot="pet", turn=1)],
             ledger={"user|pet": [dict(status="active", value="a dog named Pepper", source_turn=0)]})
    version = dict(value="Pepper", status="superseded", source_turn=0, closed_turn=1)
    rows = distractors(d, {SL: {"pet": [version]}, B3: {}})
    result = preservation(rows)
    assert result[SL]["lost"] == 1 and result[B3]["missed_both"] == 1
    assert result["matched"] == 0 and result[SL]["matched_lost"] == 0
    assert preservation(rows, "_strict")[SL]["before"] == 0
    d["ledger"]["user|pet"][0]["source_turn"] = 1
    with pytest.raises(ValueError, match="before"):
        distractors(d, {SL: {}, B3: {}})


def test_provenance_requires_value_then_source_then_literal_evidence():
    p = dict(id="a", slot="diet", gold="vegan", question="What diet does the user currently follow?")
    ref = dict(status="active", value="vegan", source_turn=0)
    d = dict(id="t", probes=[p, dict(p, id="b", gold="UNKNOWN")], ledger={"user|diet": [ref]},
             turns=[dict(user="I am vegan.")])
    ledger = FactLedger()
    ledger.apply_event(dict(slot="diet", utterance_type="assertion", value="vegan",
                            evidence_span="I am vegan."), 0, "2026-01-03")
    row, = provenance(d, ledger.user_records_by_slot())
    assert row["verbatim"] == row["correct"] == row["joint"] == 1
    d["turns"][0]["user"] = "Vegan here."
    row, = provenance(d, ledger.user_records_by_slot())
    assert row["verbatim"] == 0 and row["joint"] == 1
    ref["source_turn"] = 1
    row, = provenance(d, ledger.user_records_by_slot())
    assert row["correct"] == 1 and row["joint"] == 0
    d["ledger"]["user|diet"].append(dict(ref))
    with pytest.raises(ValueError, match="Ambiguous gold"):
        provenance(d, ledger.user_records_by_slot())
