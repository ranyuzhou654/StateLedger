import json
from collections import Counter

import pytest

from scripts.analyze_ledgerdial import distractor_state, exact_flip, index_rows, late_group, paired, resamples
from scripts.cross_ledger_readers import message


def test_exact_flip_uses_dialogues_and_ties():
    assert exact_flip([0] * 20) == 1
    assert exact_flip([1, 1, 1, 1, 1] + [0] * 55) == 0.0625
    assert exact_flip([2, -2, 1]) == 1


def test_paired_rate_is_probe_weighted():
    a = [Counter(ok=2, n=3), Counter(ok=0, n=1)]
    b = [Counter(ok=1, n=3), Counter(ok=1, n=1)]
    idx = resamples(2, 100)
    assert paired(a, b, "overall", idx)["pct"] == 0
    with pytest.raises(ValueError, match="denominator"):
        paired(a, list(reversed(b)), "overall", idx)


def test_reject_duplicate_rows(tmp_path):
    path = tmp_path / "rows.jsonl"
    path.write_text('{"key": "a"}\n' * 2)
    with pytest.raises(ValueError, match="Duplicate"):
        index_rows(path, "key")


def test_loss_is_conditioned_on_a_correct_preceding_value():
    d = {"events": [{"type": "historical", "turn": 2, "slot": "diet"}],
         "ledger": {"user|diet": [{"value": "vegan", "status": "active", "source_turn": 0}]}}
    old = dict(value="vegan", source_turn=0, closed_turn=2, status="superseded")
    assert distractor_state(d, {})[2] == (False, False)
    assert distractor_state(d, {"diet": [old]})[2] == (True, False)
    assert distractor_state(d, {"diet": [dict(old, closed_turn=None, status="active")]})[2] == (True, True)


def test_late_report_buckets():
    event = dict(turn=0, slot="job.employer", type="late_update", time="2026-01-15", valid_from="2026-01-02")
    question = dict(slot="job.employer", type="as_of")
    d = {"events": [event], "turns": [{"user": "I forgot to tell you."}]}
    assert late_group(d, question) == "untimed"
    d["turns"][0]["user"] = "I switched jobs two weeks ago."
    assert late_group(d, question) == "timed"
    event["valid_from"] = event["time"]
    assert late_group(d, question) == "same_day"


def test_reader_cross_keeps_writer_evidence_and_filters_metadata():
    version = dict(value="vegan", status="active", valid_from="2026-01-01", valid_to=None,
                   source_turn=1, closed_turn=None, evidence="writer-specific evidence")
    records = {"diet": [version]}
    question = "What diet does the user currently follow?"
    minimal = json.loads(message(records, question, "m3")[1]["content"])
    assert minimal["ledger_evidence"]["resolved_value"] == "vegan"
    full = message(records, question, "full")[1]["content"]
    assert "writer-specific" not in full and '"source_turn": 1' in full


def test_strict_and_dangling_slot_counts():
    from stateledger.ledgerdial.diagnostics import dense_checkpoints

    d = dict(events=[dict(turn=0, type="assertion")],
             transitions={"0": [dict(entity="user", op="open", slot="pet", value="a dog named Pepper")]})
    v = dict(value="Pepper", status="active", source_turn=0, closed_turn=None)
    result = dense_checkpoints(d, {"pet": [v], "diet": [dict(v, value="keto")]})
    assert result["expected_live"] == 1 and result["strict_miss"] == 1 and result["loose_miss"] == 0
    assert result["expected_empty"] == 7 and result["spurious_live"] == 1


def test_gate_does_not_conflate_trigger_and_repair():
    from stateledger.ledgerdial.diagnostics import gate_outcomes

    d = dict(events=[dict(turn=0, type="hypothetical")], transitions={"0": []})
    bad = {"diet": [dict(source_turn=0, closed_turn=None, status="active", value="keto")]}
    stores = {"always": {}, "never": bad, "selective": bad}
    result = gate_outcomes(d, stores, set())
    assert result["always_improved"] == 1 and result["always_improved_on_reviewed"] == 0
    assert result["selective_improved"] == 0 and result["required"] == 0


def test_ablation_masks_types_without_altering_candidates():
    from stateledger.ledgerdial.diagnostics import assertion_only

    turn = dict(turn=0, time="2026-01-01", user="Imagine trying a keto diet.")
    event = dict(utterance_type="hypothetical", slot="diet", value="keto", entity="user")
    records = assertion_only([turn], [[event]])
    assert records["diet"][0]["value"] == "keto"
    assert event["utterance_type"] == "hypothetical"


def test_four_action_control_varies_only_the_type_field():
    from scripts.run_operation_control import show_candidates

    msgs = [dict(role="system", content="controller"), dict(role="user", content='{"turn": 1}')]
    events = [dict(entity="user", slot="diet", value="keto", utterance_type="historical",
                   evidence_span="I used to eat keto", confidence="low", year=2017)]
    values = show_candidates(msgs, events, False)
    labels = show_candidates(msgs, events, True)
    assert labels[0] == values[0]
    assert labels[1]["content"] != values[1]["content"]
    typed = json.loads(labels[1]["content"])
    assert typed["candidate_mentions"][0].pop("utterance_type") == "historical"
    assert typed == json.loads(values[1]["content"])
    assert "confidence" not in typed["candidate_mentions"][0]
    assert json.loads(msgs[1]["content"]) == {"turn": 1}
    assert show_candidates(msgs, [], True) == show_candidates(msgs, [], False)


def test_controller_includes_extractor_cost():
    from scripts.run_operation_control import ControllerInput

    class FakeClient:
        def chat_json_batch(self, requests, max_tokens):
            assert len(requests) == 1 and max_tokens == 384
            return [({"ops": []}, ["decision"])]

    wrapper = ControllerInput(FakeClient(), {(0, "2026-01-01", "hello"): ([], ["extraction"])}, False)
    payload = dict(turn=0, date="2026-01-01", user_message="hello")
    result = wrapper.chat_json_batch([[dict(content="sys"), dict(content=json.dumps(payload))]], 384)
    assert result == [({"ops": []}, ["extraction", "decision"])]


def test_same_judge_input_has_one_unknown_label_for_both_methods():
    from scripts.analyze_ledgerdial import judge_consistency

    ds = {"d": {"probes": [{"id": "p1", "question": "q"}, {"id": "p2", "question": "q"}]}}
    r = dict(type="stable", gold="green", stale=["red"], wrong=[], answer="green",
             correct=True, used_stale=False, used_wrong=False)
    judged = dict(stateledger={"p1": r, "p2": r},
                  llm_free={"p1": dict(r, correct=False), "p2": dict(r, answer="red", correct=False, used_stale=True)})
    audit = judge_consistency(ds, judged)
    assert (audit["distinct"], audit["conflicts"], audit["affected_rows"]) == (2, 1, 3)
    assert audit["bounds"]["correct"]["paired"]["stateledger-llm_free"] == dict(observed=2, minimum=0, maximum=1)
    assert audit["bounds"]["used_stale"]["paired"]["stateledger-llm_free"] == dict(observed=-1, minimum=-1, maximum=-1)
    assert "used_wrong" not in audit["bounds"]
    judged["llm_free"]["p2"] = dict(r, correct=False)
    audit = judge_consistency(ds, judged)
    assert audit["bounds"]["correct"]["paired"]["stateledger-llm_free"] == dict(observed=2, minimum=0, maximum=0)
    judged["llm_free"].pop("p2")
    with pytest.raises(ValueError, match="Nonmatching"):
        judge_consistency(ds, judged)


def test_cli_passes_both_matched_controls(monkeypatch, tmp_path):
    import sys
    from scripts import analyze_ledgerdial as mod

    expected = dict(quality=dict(dialogues=1, probes=1), all=dict(paired={}))
    calls = []
    def fake_analysis(split, cross, operations):
        calls.append((split, cross, operations))
        return expected, [dict(ok=1)]
    (tmp_path / "results").mkdir()
    monkeypatch.setattr(mod, "analyze", fake_analysis)
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["analyze_ledgerdial.py", "test", "--cross", "--operations"])
    mod.main()
    assert calls == [("test", True, True)]


def test_crossed_effects_keep_the_four_cells_and_probe_weights_aligned():
    from scripts.analyze_ledgerdial import crossed_effects

    cells = ["stateledger_never", "never_full", "rewrite_m3", "ablation_no_det"]
    counts = [(3, 1), (1, 1), (2, 0), (0, 1)]
    scores = {m: {"a": dict(ok=a, n=3), "b": dict(ok=b, n=1)}
              for m, (a, b) in zip(cells, counts)}
    effects = crossed_effects(scores, ["a", "b"], resamples(2, 1000))
    assert effects["writer"]["pct"] == 37.5
    assert effects["reader"]["pct"] == 37.5
    assert effects["interaction"]["pct"] == 25
    assert effects["interaction"]["ci"] == [0, 100]
    scores[cells[-1]]["b"]["n"] = 2
    with pytest.raises(ValueError, match="denominators"):
        crossed_effects(scores, ["a", "b"], resamples(2, 100))
