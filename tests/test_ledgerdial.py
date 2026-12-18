from stateledger.ledgerdial import gold, probes, timeline
from stateledger.ledgerdial.gold import NONE, UNKNOWN

STYLES = ["direct", "conversational"]


def ev(turn, type_, slot, value, entity="user", **kw):
    day = f"2026-02-{turn + 1:02d}"
    return {"turn": turn, "time": day, "type": type_, "entity": entity, "slot": slot, "value": value,
            "valid_from": kw.pop("valid_from", day), **kw}


def test_update_supersedes_and_keeps_history():
    led, trans = gold.track([ev(0, "assertion", "diet", "keto"), ev(3, "temporal_update", "diet", "vegan")])
    recs = led["user|diet"]
    assert [r["status"] for r in recs] == ["superseded", "active"]
    assert recs[0]["valid_to"] == "2026-02-04"
    assert gold.current_value(led, "user|diet") == "vegan"
    assert gold.value_at(led, "user|diet", "2026-02-02") == "keto"
    assert [o["op"] for o in trans[3]] == ["supersede", "open"]


def test_three_ways_a_pet_claim_can_end():
    cat = "a cat named Miso"
    start = [ev(0, "assertion", "pet", cat)]
    ended, _ = gold.track(start + [ev(2, "temporal_update", "pet", NONE, old_value=cat)])
    corrected, _ = gold.track(start + [ev(2, "correction", "pet", cat, new_value=NONE)])
    withdrawn, _ = gold.track(start + [ev(2, "evidence_withdrawal", "pet", cat)])
    k = "user|pet"
    assert gold.current_value(ended, k) == NONE and gold.ever_value(ended, k) == cat
    assert gold.current_value(corrected, k) == NONE and gold.ever_value(corrected, k) == NONE
    assert gold.current_value(withdrawn, k) == UNKNOWN and gold.ever_value(withdrawn, k) == UNKNOWN


def test_correction_with_replacement_backdates_the_true_value():
    led, trans = gold.track([ev(0, "assertion", "residence.city", "Boston"),
                             ev(4, "correction", "residence.city", "Boston", new_value="Denver")])
    assert gold.current_value(led, "user|residence.city") == "Denver"
    assert gold.value_at(led, "user|residence.city", "2026-02-02") == "Denver"
    assert [o["op"] for o in trans[4]] == ["retract", "open"]


def test_non_updating_utterances_leave_user_state_alone():
    led, trans = gold.track([
        ev(0, "assertion", "residence.city", "Austin"),
        ev(1, "hypothetical", "residence.city", "Boston"),
        ev(2, "third_party", "residence.city", "Denver", entity="their sister Lena"),
        ev(3, "historical", "residence.city", "Chicago", valid_from="2015-01-01", valid_to="2017-01-01"),
        ev(4, "reaffirmation", "residence.city", "Austin"),
    ])
    assert gold.current_value(led, "user|residence.city") == "Austin"
    assert gold.current_value(led, "their sister Lena|residence.city") == "Denver"
    assert gold.value_at(led, "user|residence.city", "2016-06-01") == "Chicago"
    assert trans[1] == [] and [o["op"] for o in trans[4]] == ["confirm"]


def test_late_update_backdates_the_change():
    led, _ = gold.track([ev(0, "assertion", "job.employer", "Northwind Labs"),
                         ev(9, "late_update", "job.employer", "Orbital Freight", valid_from="2026-02-05")])
    assert gold.value_at(led, "user|job.employer", "2026-02-07") == "Orbital Freight"
    assert gold.value_at(led, "user|job.employer", "2026-02-03") == "Northwind Labs"


def test_sampled_specs_are_valid_and_deterministic():
    for seed in range(60):
        spec = timeline.sample_spec("t", seed, STYLES)
        assert spec == timeline.sample_spec("t", seed, STYLES)
        assert 10 <= len(spec["events"]) <= 20
        ps = probes.make_probes(spec, gold.track(spec["events"])[0])
        assert ps and all(p["gold"] is not None and p["gold"] not in p["stale"] + p["wrong"] for p in ps)


def test_one_probe_per_slot_and_question():
    for seed in range(60):
        spec = timeline.sample_spec("t", seed, STYLES)
        ps = probes.make_probes(spec, gold.track(spec["events"])[0])
        pairs = [(p["slot"], p["question"]) for p in ps]
        assert len(pairs) == len(set(pairs))


def test_existence_endings_are_balanced():
    endings = []
    for seed in range(30):
        spec = timeline.sample_spec("t", seed, STYLES)
        types = {e["type"] for e in spec["events"] if e.get("slot") in ("pet", "allergy")}
        endings.append(tuple(sorted(types)))
    assert len(set(endings)) >= 3


def test_styles_are_balanced():
    styles = [timeline.sample_spec("t", seed, STYLES)["style"] for seed in range(20)]
    assert styles.count("direct") == styles.count("conversational") == 10


def test_test_styles_cross_all_three_existence_endings():
    from collections import Counter

    counts = Counter()
    styles = [*STYLES, "indirect"]
    for seed in range(3000, 3060):
        spec = timeline.sample_spec("t", seed, styles)
        ending = next(e["type"] for e in spec["events"] if e.get("slot") in ("pet", "allergy")
                      and e["type"] in ("correction", "temporal_update", "evidence_withdrawal"))
        counts[spec["style"], ending] += 1
    assert len(counts) == 9
    assert set(counts.values()) == {6, 7}
    assert all(sum(n for (s, _), n in counts.items() if s == style) == 20 for style in styles)


def test_saved_split_validation_rejects_shifted_dates_and_labels():
    import pytest
    from stateledger.ledgerdial.validate import check_data

    d = timeline.sample_spec("dev-00", 2000, STYLES)
    ledger, transitions = gold.track(d["events"])
    d.update(ledger=ledger, transitions={str(t): ops for t, ops in transitions.items()},
             probes=probes.make_probes(d, ledger), verification={"unresolved": {}},
             turns=[dict(turn=e["turn"], time=e["time"], user="u", assistant="a") for e in d["events"]])
    assert check_data({"dev-00": d}, "dev")["turns"] == len(d["events"])
    d["turns"][0]["time"] = "2001-01-01"
    with pytest.raises(ValueError, match="misaligned"):
        check_data({"dev-00": d}, "dev")
    d["turns"][0]["time"] = d["events"][0]["time"]
    d["probes"][0]["gold"] = "damaged"
    with pytest.raises(ValueError, match="Probe mismatch"):
        check_data({"dev-00": d}, "dev")
