import json

import pytest

from scripts.check_query_templates import TEMPLATES, evaluate, originals, routing, validate


def test_all_question_variants_preserve_design_and_placeholders():
    variants = json.loads(TEMPLATES.read_text())
    items = [dict(id=k, variants=row["variants"]) for k, row in variants.items()]
    assert variants == validate(originals(), items)
    assert len(variants) == 22
    row = next(r for r in items if "{stale}" in r["variants"][0])
    row["variants"][0] = row["variants"][0].replace("{stale}", "Austin")
    with pytest.raises(ValueError, match="placeholders"):
        validate(originals(), items)


def test_score_requires_slot_intent_and_date_without_model_calls():
    x = evaluate(json.loads(TEMPLATES.read_text()))
    assert x["groups"]["original"]["joint"] == 22
    assert x["groups"]["changed_wording"]["n"] < x["groups"]["all_variants"]["n"] == 88
    p = ("diet", "as_of", "2026-04-15", None)
    assert not routing("", "diet", "as_of", p)["joint"]
    assert not routing("Where does the user live?", "residence.city", "premise")["joint"]


def test_rule_cues_have_priority_over_neighbor():
    from scripts.check_query_templates import combine

    proposed = ("diet", "premise", None, None)
    assert combine("What was their diet before the change?", proposed)[:2] == ("diet", "past")
    assert combine("What was their diet on March 12, 2026?", proposed)[:3] == ("diet", "as_of", "2026-03-12")
    assert combine("Recommend a dinner recipe for this vegan user.", proposed)[:2] == ("diet", "premise")
    assert combine("Which city is home?", proposed)[:2] == ("residence.city", "current")


def test_repeat_excludes_previously_observed_wording():
    first = json.loads(TEMPLATES.read_text())
    repeat = json.loads(TEMPLATES.with_stem("query_variants_repeat").read_text())
    assert repeat == validate(originals(), [dict(id=k, variants=v["variants"]) for k, v in repeat.items()])
    seen = {f for q in first.values() for f in [q["source"], *q["variants"]]}
    novel = [f for q in repeat.values() for f in q["variants"] if f not in seen]
    assert evaluate(repeat, seen=seen)["groups"]["new_wording"]["n"] == len(set(novel)) == 75
