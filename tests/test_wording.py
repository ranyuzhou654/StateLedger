import json
from pathlib import Path

import pytest

from scripts.check_query_templates import originals
from stateledger.assisted_read import read_assisted
from stateledger.ledger import FactLedger
from stateledger.ledgerdial.wording import parse_form, rephrase

DATA = Path(__file__).resolve().parents[1] / "data/ledgerdial"
FORMS = {(v["slot"], v["intent"]): v["source"] for v in originals().values()}


def test_canonical_recovery_uses_only_the_inferred_slot_intent_and_date():
    ledger = FactLedger()
    ledger.apply_event(dict(utterance_type="assertion", slot="residence.city", value="Seattle"), 0, "2026-01-01")
    ledger.apply_event(dict(utterance_type="temporal_update", slot="residence.city", value="Boston"), 1, "2026-02-01")
    q = "Where was the user based on January 3, 2026?"
    assert read_assisted(ledger, q, ("residence.city", "current"), FORMS)["resolved_value"] == "Seattle"
    q = "Where is the user based?"
    assert read_assisted(ledger, q, ("residence.city", "as_of"), FORMS)["resolved_value"] == "Boston"
    q = "What was the user's old hometown?"
    assert read_assisted(ledger, q, ("residence.city", "past"), FORMS)["resolved_value"] == "Seattle"


def test_missing_claim_does_not_default_to_an_outdated_verdict():
    ledger = FactLedger()
    ledger.apply_event(dict(utterance_type="assertion", slot="diet", value="vegan"), 0, "2026-01-01")
    ledger.apply_event(dict(utterance_type="temporal_update", slot="diet", value="keto"), 1, "2026-02-01")
    for text, result in [("vegan", "OUTDATED"), ("keto", "SUPPORTED"), ("different", "UNRESOLVED"),
                         ("vegan or keto", "UNRESOLVED")]:
        q = f"Any dinner suggestions for the user's {text} diet?"
        assert read_assisted(ledger, q, ("diet", "premise"), FORMS)["premise_verdict"] == result


def test_rewording_keeps_data_and_references_and_only_changes_questions():
    forms = json.loads((DATA / "query_variants_repeat.json").read_text())
    ds = [json.loads(line) for line in (DATA / "replication.jsonl").read_text().splitlines()]
    seen = {q["source"] for q in forms.values()}
    changed, info, supported = rephrase(ds, forms, seen)
    assert len(info) == 784 and len(supported) == 78 and all(i["fresh"] for i in info)
    assert len(set(r["template"] for r in info)) == 22
    assert rephrase(ds, forms, seen)[0] == changed
    for before, after in zip(ds, changed, strict=True):
        for p, q in zip(before["probes"], after["probes"], strict=True):
            assert q["question"] != p["question"]
            q["question"] = p["question"]
    assert ds == changed
    with pytest.raises(ValueError, match="source template"):
        parse_form("Unknown template.", forms)


def test_fresh_templates_cover_all_histories_with_fixed_concern_subset():
    import csv
    import hashlib

    path = DATA / "query_variants_challenge.json"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == "a5465dd2e877791966bcae23cc3d168b5daf32d27556057ad74d74c76fd6ea8d"
    prior = [json.loads((DATA / f"query_variants{tag}.json").read_text()) for tag in ("", "_repeat")]
    seen = {x for forms in prior for v in forms.values() for x in [v["source"], *v["variants"]]}
    forms = json.loads(path.read_text())
    ds = list(map(json.loads, (DATA / "replication.jsonl").read_text().splitlines()))
    _, mapping, _ = rephrase(ds, forms, seen)
    with (DATA.parents[1] / "docs/report/evidence/wording-review.csv").open() as file:
        flags = {(r["template"], int(r["style"])) for r in csv.DictReader(file)}
    clear = [r for r in mapping if (r["template"], r["style"]) not in flags]
    assert len(clear) == 494 and len({r["probe"].split("-p")[0] for r in clear}) == 60
    assert len({(r["template"], r["style"]) for r in mapping}) == 69
    assert all(r["fresh"] for r in mapping)
