import json

import pytest

from scripts.verify_report import check_predictions


def test_recount_matches_each_saved_answer_and_original_wording(tmp_path):
    ref = dict(id="q", slot="pet", type="evidence_withdrawal", gold="UNKNOWN", stale=["fish"], wrong=[])
    refs = {"q": (dict(id="d"), ref)}
    answer = dict(probe="q", dialogue="d", answer="A fish", method="m")
    label = dict(answer, **ref, correct=False, used_stale=True, used_wrong=False, reason="withdrawn")
    (tmp_path / "answers_m.jsonl").write_text(json.dumps(answer))
    (tmp_path / "judged_m.jsonl").write_text(json.dumps(label))
    row = dict(probe="q", type=ref["type"], group="d", stale="1", m_original="0", m_original_smr="1")
    check_predictions(tmp_path, "m", [row], refs, "m_original")
    for change in (dict(group="wrong"), dict(m_original_smr="0"), dict(m_original="1")):
        with pytest.raises(ValueError):
            check_predictions(tmp_path, "m", [dict(row, **change)], refs, "m_original")
    for change in (dict(answer="No idea"), dict(used_stale=1), dict(correct="false"), dict(gold="NONE")):
        (tmp_path / "judged_m.jsonl").write_text(json.dumps(dict(label, **change)))
        with pytest.raises(ValueError, match="verdict"):
            check_predictions(tmp_path, "m", [row], refs, "m_original")


def test_continuations_reject_swapped_groups_and_duplicate_ids(tmp_path):
    d = dict(id="d", family="existence", group="g", condition="correction")
    probe = dict(id="p", slot="pet", type="ever_after_correction", gold="NONE", stale=["fish"], wrong=[])
    refs = {"p": (d, probe)}
    answer = dict(probe="p", dialogue="d", answer="None", method="m")
    label = dict(answer, **probe, correct=True, used_stale=False, used_wrong=False, reason="never")
    (tmp_path / "answers_m.jsonl").write_text(json.dumps(answer))
    path = tmp_path / "judged_m.jsonl"
    path.write_text(json.dumps(label))
    row = dict(d, probe="p", query="ever", slot="pet", m="1")
    check_predictions(tmp_path, "m", [row], refs, "m")
    for change in (dict(query="current"), dict(condition="withdrawal"), dict(group="other")):
        with pytest.raises(ValueError, match="continuation"):
            check_predictions(tmp_path, "m", [dict(row, **change)], refs, "m")
    path.write_text((json.dumps(label)+"\n") * 2)
    with pytest.raises(ValueError, match="Duplicate"):
        check_predictions(tmp_path, "m", [row], refs, "m")
