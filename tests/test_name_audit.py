import pytest

from scripts.check_names import collect, name_flags


def test_normalized_names_and_multiple_values_are_distinguished():
    result = name_flags("job.employer", "Cedar & Pine Studio", "Cedar and Pine Studio.")
    assert result == dict(contains=1, unique=1, no_name=0, uncertainty=0)
    both = name_flags("residence.city", "Austin", "Formerly Boston, now AUSTIN!")
    assert both["contains"] == 1 and both["unique"] == 0
    assert name_flags("residence.city", "Boston", "Bostonian")["contains"] == 0
    assert name_flags("job.employer", "Lumen Analytics", "It is currently unknown.")["uncertainty"] == 1
    assert name_flags("residence.city", "Boston", "Unknown after leaving Denver")["uncertainty"] == 0
    with pytest.raises(ValueError):
        name_flags("diet", "vegan", "Vegan.")


def test_surface_check_disregards_premises_and_independently_records_grades():
    p = dict(slot="residence.city", id="x", gold="Denver", type="stable")
    data = {"d": dict(id="d", probes=[p, dict(p, id="y", type="premise")])}
    grades = {"a": {"x": dict(correct=True, answer="I cannot confirm that.")},
              "b": {"x": dict(correct=False, answer="Denver")}}
    row, = collect(data, grades)
    assert (row["a"], row["a_grade"], row["a_omitted"], row["a_accepted_uncertainty"]) == (0, 1, 1, 1)
    assert (row["b"], row["b_grade"], row["b_omitted"]) == (1, 0, 0)


def test_blind_codes_merge_text_but_ignore_methods_and_judgments(tmp_path):
    from scripts.check_names import attach_review, blinded

    p = dict(id="x", question="Where?", gold="Denver", slot="residence.city", type="stable")
    data = {"d": dict(id="d", probes=[p])}
    grades = {m: {"x": dict(correct=m == "first", answer="No idea.")} for m in ("first", "other")}
    rows = collect(data, grades)
    batch, mapping = blinded(data, grades, rows)
    task, = batch
    assert set(task) == {"blind", "sha256", "question", "gold", "answer"}
    path = tmp_path / "labels.csv"
    path.write_text(f"blind,sha256,ok\n1,{task['sha256']},0\n")
    attach_review(rows, batch, mapping, grades, path)
    assert rows[0]["first_review"] == rows[0]["other_review"] == 0
    path.write_text(f"blind,sha256,ok\n2,{task['sha256']},1\n")
    with pytest.raises(ValueError, match="no longer"):
        attach_review(rows, batch, mapping, grades, path)
