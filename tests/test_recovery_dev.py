from scripts.check_recovery_dev import PROPER_NAMES, accepted_type


def test_current_reference_open_is_required_for_a_match():
    assert PROPER_NAMES == {"residence.city", "job.employer"}
    event = dict(slot="residence.city", value="Juneau")
    dialogue = dict(events=[dict(type="filler"), dict(type="third_party"), dict(type="assertion")],
                    transitions={"0": [], "1": [dict(event, op="open", entity="sister")],
                                 "2": [dict(event, op="open", entity="user")]})
    assert [accepted_type(dialogue, i, event) for i in range(3)] == ["filler", "other", "matched"]
    assert accepted_type(dialogue, 2, dict(event, value="Anchorage")) == "other"
    assert accepted_type(dialogue, 2, dict(event, slot="job.employer")) == "other"
