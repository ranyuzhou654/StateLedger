import csv
import json

import pytest

from scripts import review_packet as review


@pytest.mark.parametrize("task,agree", [("test", 166), ("replication", 168)])
def test_existing_checks_can_validate_blind_form_without_disclosing_labels(task, agree):
    sample, reference = review.prepare(task)
    assert len(sample["items"]) == 180
    assert all(set(q) == {"id", "question", "type", "gold", "stale", "wrong", "answer"}
               for q in sample["items"])
    with (review.ROOT / f"docs/report/evidence/{task}-audit.csv").open() as stream:
        ratings = [(r["id"], {f: r[f] == "1" for f in review.check_judge.FLAGS}) for r in csv.DictReader(stream)]
    labels = review.validate(sample, dict(sha256=sample["sha256"], ratings=ratings))
    assert review.score(sample, reference, labels)["correct"]["agree"] == agree
    assert review.score(sample, labels, labels)["correct"]["pct"] == 100.0


def test_message_review_contains_only_user_text_and_masked_id():
    sample, reference = review.prepare("messages")
    assert len(sample["items"]) == 705
    assert all(set(item) == {"id", "user"} for item in sample["items"])
    with (review.ROOT / "docs/report/evidence/text-review.csv").open() as stream:
        labels = {r["id"]: r["observed"] for r in csv.DictReader(stream)}
    result = review.score(sample, reference, labels)
    assert result["agree"] == 705 and result["ambiguous"] == [0, 41]
    assert result["kappa"] == 1.0
    flat = {key: "?" for key in labels}
    assert review.score(sample, flat, flat)["kappa"] is None


def test_incomplete_or_mismatched_records_cannot_be_scored():
    sample, reference = review.prepare("replication")
    rows = list(reference.items())
    def check(ratings):
        return review.validate(sample, dict(sha256=sample["sha256"], ratings=ratings))

    with pytest.raises(ValueError, match="different sample"):
        review.validate(sample, dict(sha256="other", ratings=rows))
    with pytest.raises(ValueError, match="Partial"):
        check(rows[:-1])
    with pytest.raises(ValueError, match="Repeated"):
        check(rows + [rows[0]])
    key = next(item["id"] for item in sample["items"] if not item["stale"])
    with pytest.raises(ValueError, match="empty reference"):
        check([(key, dict(reference[key], used_stale=True))])
    with pytest.raises(ValueError, match="malformed"):
        check([(key, dict(reference[key], correct=1))])
    assert check(json.loads(json.dumps(rows))) == reference


def test_message_review_rejects_unrecognized_codes():
    sample = dict(task="messages", sha256="a", items=[dict(id="row")])
    with pytest.raises(ValueError, match="Invalid event"):
        review.validate(sample, dict(sha256="a", ratings=[["row", "N*"]]))
    assert review.validate(sample, dict(sha256="a", ratings=[["row", "Np*"]])) == {"row": "Np*"}
