import csv
import json

import pytest

from scripts.trace_extras import REWORDED, VIEWS, attach, collect_wording
from stateledger.ledgerdial.explorer import archive_trace


def test_followups_remain_separate_and_have_matching_labels(tmp_path):
    d = dict(id="replication-1", split="replication", questions=[dict(id="q", type="stable", answers={})])
    data = [dict(split="test", questions=[{"id": "a"}]), d]
    assert attach(data, tmp_path) == 0
    v = dict(probe="q", answer="Lisbon", correct=True, used_stale=False, used_wrong=False, dialogue=d["id"])
    p = dict(id=d["id"], qwen=dict(records={}), answers={"q": v})
    store = dict(state=dict(uid=d["id"], ledger={}), answers={m: [v] for m in VIEWS})
    archive_trace([p], tmp_path/"policy.jsonl.xz")
    archive_trace([{}, store], tmp_path/"views.jsonl.xz")
    (tmp_path/"wording.jsonl").write_text(json.dumps(dict(id=d["id"], probes=[dict(id="q", question="My city?")])))
    for m in REWORDED:
        (tmp_path/f"judged_{m}.jsonl").write_text(json.dumps(dict(v, method=m)))
    archive_trace(collect_wording(tmp_path), tmp_path/"wording-answers.jsonl.xz")
    score = dict(probe="q", group=d["id"], type="stable", concern="")
    for m in REWORDED:
        score.update({m: 1, m+"_smr": 0})

    def write_scores():
        with (tmp_path/"wording.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, list(score))
            writer.writeheader()
            writer.writerow(score)
    write_scores()
    assert attach(data, tmp_path, tmp_path) == 1
    q = d["questions"][0]
    assert not q["answers"] and "extra" not in data[0]["questions"][0]
    assert q["extra"]["question"] == "My city?"
    assert len(q["extra"]["views"]) == len(q["extra"]["wording"]) == 4
    score["assisted"] = 0
    write_scores()
    with pytest.raises(ValueError, match="published split"):
        attach(data, tmp_path)


def test_reject_missing_reworded_predictions(tmp_path):
    (tmp_path/"wording.jsonl").write_text(json.dumps(dict(id="d", probes=[dict(id="q", question="My city?")])))
    for m in REWORDED:
        (tmp_path/f"judged_{m}.jsonl").write_text("")
    with pytest.raises(ValueError, match="Missing wording"):
        collect_wording(tmp_path)


def test_recovery_attach_includes_both_the_extra_proposal_and_filler_scope(tmp_path):
    from scripts.trace_extras import attach_recovery
    example = {"slot": "hobby", "value": "cooking"}
    d = dict(id="example", split="test",
             steps=[dict(turn=0, candidates=[], reference=dict(type="filler")),
                    dict(turn=1, candidates=[example], reference=dict(type="assertion"))],
             questions=[dict(id="q", slot="hobby"), dict(id="p", slot="diet")])
    grade = dict(answer="cooking", correct=False, used_stale=False, used_wrong=True)
    marked = dict(turn=0, decision="accepted", response=example)
    row = dict(tag="test", id=d["id"], candidates=[[], [example]], second=[marked], answers={"q": grade, "p": grade})
    path = tmp_path/"recovery.jsonl.xz"
    assert attach_recovery([d], tmp_path) == 0
    archive_trace([{"test": {"judge": "mock"}}, row], path)
    assert attach_recovery([d], tmp_path) == 2
    assert d["steps"][0]["retry"] == marked and "retry" not in d["steps"][1]
    assert [q["fillerAddition"] for q in d["questions"]] == [True, False]
    source = tmp_path/"named-answers.jsonl.xz"
    limited = dict(tag="test", store={"dialogue": d["id"]}, answers={"q": grade})
    archive_trace([{}, limited], source)
    with pytest.raises(ValueError, match="Missing two-attribute"):
        attach_recovery([d], tmp_path)
    limited["answers"]["p"] = grade
    archive_trace([{}, limited], source)
    assert attach_recovery([d], tmp_path) == 2
    assert d["questions"][1]["restricted"] == grade
    marked["turn"] = 1
    archive_trace([{"test": {"judge": "mock"}}, row], path)
    with pytest.raises(ValueError, match="Incorrect second-read turn"):
        attach_recovery([d], tmp_path)
