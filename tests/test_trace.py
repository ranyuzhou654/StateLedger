import json

import pytest

from stateledger.ledgerdial.explorer import archive_trace, as_html, load_trace


def test_offline_archive_round_trip_matches_html(tmp_path):
    path = tmp_path / "sample.jsonl.xz"
    records = [{"id": "a", "raw": "</script>\n&\u2028"}, {"id": "b", "raw": "记录"}]
    archive_trace(records, path)
    assert load_trace(path) == records
    view = path.with_suffix(".html")
    view.write_text(as_html(load_trace(path), '<script id="data" type="application/json">__TRACE_DATA__</script>'))
    assert load_trace(view) == records
    with pytest.raises(ValueError):
        archive_trace(records, view)
    with pytest.raises(ValueError):
        archive_trace([], path)


def test_embedded_trace_preserves_text_without_terminating_script():
    rows = [{"answer": "</script><img src=x onerror=alert(1)> ' & 中文"}]
    markup = as_html(rows, "<script>__TRACE_DATA__</script>")
    assert markup.count("</script>") == 1 and "<img" not in markup
    assert json.loads(markup.removeprefix("<script>").removesuffix("</script>")) == rows
    with pytest.raises(ValueError):
        as_html(rows, "missing payload")


def test_replay_uses_original_gate_order_and_preserves_unreviewed_events():
    from scripts.replay_trace import FactLedger, replay_turn

    direct = dict(utterance_type="assertion", entity="user", slot="diet", value="vegan")
    gated = dict(direct, confidence="low", value="vegetarian")
    step = dict(user="I am vegetarian.", time="2026-03-01", turn=0, candidates=[gated, direct],
                reviews=[dict(candidate=gated, decision=dict(should_apply=True, event=gated))])
    ledger = FactLedger()
    replay_turn(ledger, step)
    assert ledger.current_value("diet") == "vegetarian"
    denied = FactLedger()
    replay_turn(denied, dict(step, reviews=[dict(candidate=gated, decision=dict(should_apply=False))]))
    assert denied.current_value("diet") == "vegan"
    with pytest.raises(ValueError, match="gate"):
        replay_turn(FactLedger(), dict(step, reviews=[]))


def test_offline_trace_recounts_only_eligible_stale_values():
    from scripts.replay_trace import recount

    q = dict(id="x", type="evidence_withdrawal", stale=["A"], wrong=[])
    row = dict(correct=False, used_stale=True, used_wrong=False)
    counts = recount(q, row)
    assert counts["stale_bad"] == counts["current_n"] == counts["pro_bad"] == 1
    assert counts["ok"] == counts["current_ok"] == counts["wrong_n"] == 0
    with pytest.raises(ValueError, match="outside"):
        recount(q, dict(row, used_wrong=True))

def test_question_only_ceiling_includes_singletons_and_swaps_exclude_self():
    from scripts.replay_trace import history_controls

    def history(uid, answer):
        records = {"residence.city": [dict(value=answer, valid_from="2026-01-01", valid_to=None,
                                          status="active", source_turn=0)]}
        return dict(id=uid, split="test", records=records, others=dict(llm_free=records),
                    questions=[dict(question="Which city does the user currently live in?", gold=answer)])

    sample = [history("1", "Oslo"), history("2", "Paris"), history("3", "oslo")]
    sample[0]["questions"].append(dict(question="Which company does the user currently work for?", gold="Firm"))
    report = history_controls(sample)
    assert report["all"]["probes"] == 4
    assert report["all"]["ceiling"] == 3
    assert report["varying"]["ceiling"] == 2 and report["varying"]["swaps"] == 6
    assert report["varying"]["methods"]["stateledger"] == dict(own=3, swapped=2)
    assert report == history_controls(list(reversed(sample)))
    with pytest.raises(ValueError):
        history_controls(sample[:1])
    with pytest.raises(ValueError):
        history_controls([sample[0], sample[0]])
    with pytest.raises(ValueError):
        history_controls([sample[0], dict(sample[1], split="replication")])

def test_guard_replay_ties_answer_quality_to_chosen_evidence():
    from scripts.replay_diagnostics import check_guard

    old = dict(correct=False, used_stale=True, used_wrong=True)
    full = dict(correct=True, used_stale=False, used_wrong=False)
    probe = dict(id="xy", type="correction", stale=["Oslo"], wrong=["Boston"], gold="Paris",
                 question="Which city does the user currently live in?", answers=dict(stateledger=old, full_context=full))
    history = dict(id="1", records={}, steps=[], questions=[probe])
    expected = dict(totals=dict(n=1, ok=1, current_n=1, current_ok=1, stale_n=1, wrong_n=1, pro_n=1,
                                gained=1, fallback_correct=1, routed=1), paired={})
    for k, sign in [("overall", 1), ("cfa", 1), ("smr", -1), ("wrong", -1), ("pro", -1)]:
        expected["paired"][k] = dict(num=sign, den=1, pct=100*sign, p_flip=1, ci=[100*sign, 100*sign])
    check_guard([history], "stateledger", expected)
    expected["paired"]["smr"]["ci"][0] = -30
    with pytest.raises(ValueError, match="contrast"):
        check_guard([history], "stateledger", expected)
    probe["answers"]["full_context"]["used_stale"] = True
    with pytest.raises(ValueError, match="totals"):
        check_guard([history], "stateledger", expected)
