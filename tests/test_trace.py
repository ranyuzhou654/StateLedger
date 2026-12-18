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
