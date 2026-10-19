from stateledger.ledgerdial import gold, probes, timeline


def ev(turn, type_, slot, value, entity="user", **kw):
    day = f"2026-02-{turn + 1:02d}"
    return {"turn": turn, "time": day, "type": type_, "entity": entity, "slot": slot, "value": value,
            "valid_from": kw.pop("valid_from", day), **kw}


def test_update_supersedes_and_keeps_history():
    led = gold.track([ev(0, "assert", "diet", "keto"), ev(3, "update", "diet", "vegan")])
    recs = led["user|diet"]
    assert [r["status"] for r in recs] == ["superseded", "active"]
    assert recs[0]["valid_to"] == "2026-02-04"
    assert gold.current_value(led, "user|diet") == "vegan"
    assert gold.value_at(led, "user|diet", "2026-02-02") == "keto"


def test_retraction_leaves_no_value():
    led = gold.track([ev(0, "assert", "pet", "a cat named Miso"), ev(2, "retract", "pet", "a cat named Miso")])
    assert gold.current_value(led, "user|pet") is None


def test_hypothetical_third_party_and_history_do_not_overwrite():
    led = gold.track([
        ev(0, "assert", "residence.city", "Austin"),
        ev(1, "hypothetical", "residence.city", "Boston"),
        ev(2, "third_party", "residence.city", "Denver", entity="their sister Lena"),
        ev(3, "historical", "residence.city", "Chicago", valid_from="2015-01-01", valid_to="2017-01-01"),
    ])
    assert gold.current_value(led, "user|residence.city") == "Austin"
    assert gold.current_value(led, "their sister Lena|residence.city") == "Denver"
    assert gold.value_at(led, "user|residence.city", "2016-06-01") == "Chicago"


def test_moving_makes_commute_unknown():
    led = gold.track([ev(0, "assert", "residence.city", "Austin"), ev(1, "assert", "commute.mode", "bikes to work"),
                      ev(4, "update", "residence.city", "Denver")])
    assert gold.current_value(led, "user|commute.mode") == gold.UNKNOWN


def test_delayed_report_backdates_the_change():
    led = gold.track([ev(0, "assert", "job.employer", "Northwind Labs"),
                      ev(9, "delayed_report", "job.employer", "Orbital Freight", valid_from="2026-02-05")])
    assert gold.value_at(led, "user|job.employer", "2026-02-07") == "Orbital Freight"
    assert gold.value_at(led, "user|job.employer", "2026-02-03") == "Northwind Labs"


def test_sampled_specs_are_valid_and_deterministic():
    for seed in range(30):
        spec = timeline.sample_spec("t", seed)
        assert spec == timeline.sample_spec("t", seed)
        assert 10 <= len(spec["events"]) <= 20
        ps = probes.make_probes(spec, gold.track(spec["events"]))
        assert ps and all(p["gold"] is not None and p["gold"] not in p["stale"] + p["wrong"] for p in ps)


def test_one_probe_per_slot_and_question():
    for seed in range(30):
        spec = timeline.sample_spec("t", seed)
        ps = probes.make_probes(spec, gold.track(spec["events"]))
        pairs = [(p["slot"], p["question"]) for p in ps]
        assert len(pairs) == len(set(pairs))
