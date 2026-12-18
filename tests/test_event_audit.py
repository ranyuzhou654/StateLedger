from scripts.audit_event_labels import event_audit, target
from stateledger.ledgerdial.diagnostics import live_op_accuracy


def test_role_and_slot_diagnostics_use_the_same_candidate():
    e = dict(type="third_party", entity="Sam", slot="diet")
    c = event_audit(e, [dict(entity="self", slot="diet", utterance_type="third_party"),
                        dict(entity="Sam", slot="pet", utterance_type="third_party")])
    assert c["slot"] == 1 and not c["slot_role"] and not c["exact_type_slot_role"]
    assert c["user_if_other"] == 1
    assert not event_audit(e, [])["detected"]
    assert event_audit(dict(type="filler"), [dict(slot="diet")])["filler_positive"] == 1
    assert target(dict(type="temporal_update", slot="pet", value="NONE")) == "Np"
    assert target(dict(type="evidence_withdrawal", slot="pet")) == "Wp"
    assert target(dict(type="assertion", slot="pet")) == "p"


def test_no_op_accuracy_excludes_past_insertions_and_counts_invented_updates():
    d = dict(events=[dict(turn=i) for i in range(3)],
             transitions={"0": [dict(entity="user", op="open", slot="diet", value="keto")],
                          "1": [dict(entity="user", op="add_past", slot="diet", value="vegan")], "2": []})
    records = {"diet": [dict(value="keto", status="active", source_turn=0, closed_turn=None),
                         dict(value="vegan", status="superseded", source_turn=1, closed_turn=1)],
               "pet": [dict(value="Goldfish", status="active", source_turn=2, closed_turn=None)]}
    assert live_op_accuracy(d, records) == dict(op_n=3, op_ok=2, noop_n=2, noop_ok=1)
