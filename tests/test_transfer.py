import json

import pytest

from scripts.run_transfer import messages, visible_data
from stateledger.open_ledger import active_facts, apply_session, extract_message, retrieve, topic_match, user_turns
from stateledger.replay import CacheReplay


def test_only_input_text_reaches_predictions():
    hidden = "DO_NOT_SHOW"
    example = dict(question_id="u1", question="Where?", answer=hidden, question_date="2026-03-01",
                   answer_session_ids=[hidden], haystack_dates=["2026-01-01"],
                   haystack_sessions=[[dict(role="assistant", content=hidden),
                                       dict(role="user", content="I live in Oslo.", has_answer=hidden)]])
    item = visible_data(example, "lme")
    assert hidden not in json.dumps(item)
    public = user_turns(item["sessions"], item["dates"])
    assert public[0]["turn"] == 1
    msg = extract_message(item["sessions"][0], 0, item["dates"][0])
    assert msg[1]["content"] == "Session 1 (Date: 2026-01-01):\n- I live in Oslo."
    stale = dict(uid="u2", M_old=hidden, M_new=hidden, explanation=hidden, relevant_session_index=[0, 1],
                 timestamps=item["dates"], haystack_session=example["haystack_sessions"],
                 probing_queries={f"dim{i}_query": f"Q{i}" for i in range(1, 4)})
    assert hidden not in json.dumps(visible_data(stale, "stale"))
    assert "relevant_session_index" not in visible_data(stale, "stale")


def test_open_topic_rules_and_corrections():
    assert topic_match("best_5k_time", "personal_best_time")
    assert not topic_match("city", "car")
    ledger = {}
    def write(kind, value, i):
        apply_session(ledger, {"events": [dict(utterance_type=kind, topic="Home City", value=value)]}, i, str(i))
    write("assertion", "Oslo", 0)
    write("historical", "New York", 1)
    write("hypothetical", "Milan", 2)
    write("reaffirmation", "Oslo", 3)
    write("third_party", "Cairo", 4)
    write("correction", "Berlin", 5)
    assert [v["status"] for v in ledger["home_city"]] == ["retracted", "superseded", "active"]
    assert active_facts(ledger) == [{"session": 5, "text": "home_city: Berlin (updated 5)"}]


def test_retrieval_order_and_hybrid_context():
    turns = [dict(text="first"), dict(text="second"), dict(text="third")]
    vectors = [[0.7, 0.3], [0, 1], [1, 0]]
    assert retrieve(turns, vectors, [1, 0], 2, True) == [turns[0], turns[2]]
    assert retrieve(turns, vectors, [1, 0], 2, False) == [turns[2], turns[0]]
    with pytest.raises(ValueError):
        retrieve(turns, vectors[:2], [1, 0], 2, False)
    facts = [dict(text="active")]
    def content(method):
        return messages("lme", method, turns, facts, "qa", "What?", "2026")[1]["content"]
    assert "active" not in content("rag") and "third" not in content("stateledger_open")
    assert content("hybrid").count("active") == 1 and content("hybrid").count("third") == 1


def test_cache_replay_must_stop_on_missing_model_output():
    with pytest.raises(FileNotFoundError, match="cache"):
        CacheReplay("unit-test-never-loaded").chat_batch([[{"role": "user", "content": "test"}]])


def test_untruncated_control_includes_assistant_without_annotations():
    from scripts.run_transfer import lme_controls

    row = dict(question_id="x", question="When?", answer="hidden",
               question_date="2026-01-06", haystack_dates=["2026-01-01"],
               haystack_sessions=[[dict(role="assistant", content="opening" + "a" * 15000),
                                   dict(role="user", content="Hello", has_answer="hidden")]])
    result = lme_controls([row], [visible_data(row, "lme")])
    assert "opening" in result["untruncated"][0][1]["content"]
    assert "opening" not in result["all_user"][0][1]["content"]
    assert "hidden" not in json.dumps(result)


def test_history_grouping_is_transitive_and_deltas_are_question_weighted():
    from scripts.analyze_transfer import comparisons, history_groups

    cases = {q: {"haystack_session_ids": ss}
             for q, ss in [("a", ["1"]), ("b", ["2"]), ("a_abs", ["3"]), ("c", ["2", "3"]), ("d", ["4"])]}
    groups = history_groups(cases)
    assert groups["a"] == groups["c"] == groups["b"] == groups["a_abs"] != groups["d"]
    rows = [{"group": g, "one": int(uid != "d"), "two": int(uid == "d")} for uid, g in groups.items()]
    result = comparisons(rows, ["one", "two"], "two")
    assert result["groups"] == 2 and result["deltas"]["one"]["pct"] == 60


def test_selected_then_active_then_older_no_user_turns_added():
    from scripts.run_transfer import history_context

    ledger = {}
    for i, name in enumerate(("Oslo", "Berlin")):
        apply_session(ledger, {"events": [dict(topic="city", value=name)]}, i, str(i))
    apply_session(ledger, {"events": [dict(topic="pet", value="cat")]}, 1, "1")
    selected = active_facts(ledger)[1:]
    full, older = history_context(ledger, selected)
    assert full[0] == selected[0] and len(full) == 2
    before = messages("lme", "stateledger_open", [], selected, "qa", "Q", "2026")[1]["content"]
    after = messages("lme", "all_active", [dict(text="hidden")], full, "qa", "Q", "2026", older)[1]["content"]
    final = messages("lme", "all_versions", [dict(text="hidden")], full, "qa", "Q", "2026", older)[1]["content"]
    assert "Berlin" not in before and "Berlin" in after and "Oslo" not in after
    assert "Oslo" in final and "superseded" in final and "hidden" not in after + final
    assert final.startswith(after.split("\n\nQuestion")[0])
    assert before == messages("lme", "all_active", [], selected, "qa", "Q", "2026")[1]["content"]


def test_open_review_maps_active_and_global_indices_separately():
    from scripts.audit_open_failures import locate

    ledger = {"a": [{"status": "retracted"}, {"status": "active"}], "b": [{"status": "active"}]}
    assert locate(ledger, [1], "direct", [2]) == "visible"
    assert locate(ledger, [1], "derived", [1, 2]) == "ranked_out"
    assert locate(ledger, [1], "derived", [0, 2]) == "inactive"
    assert locate(ledger, [1], "absent", []) == "absent"
    assert locate(ledger, [1], "partial", [1]) == "partial"
    for category, refs in [("direct", []), ("absent", [1]), ("partial", [-1]), ("typo", [])]:
        with pytest.raises(ValueError):
            locate(ledger, [1], category, refs)
    with pytest.raises(ValueError):
        locate(ledger, [2], "direct", [2])


def test_stale_user_transcript_keeps_all_turns_with_no_ledger_or_embedding_cost(tmp_path, monkeypatch):
    from scripts import run_transfer as r

    def fake_embed(texts, **kwargs):
        return {"vectors": [[1, 0]] * len(texts), "usage": {"prompt_tokens": len(texts)}}

    monkeypatch.setattr(r.llm, "embed", fake_embed)
    item = dict(uid="s", sessions=[[dict(role="user", content=f"fact{i}")] for i in range(8)],
                dates=[str(i) for i in range(8)], today=None, queries={k: f"q{k}" for k in r.DIMS})
    ledger = dict(uid="s", ledger={"key": [dict(status="active", session=1, date="d", value="private")]},
                  write=r.llm.sum_usage([]))
    coords, prompts, usage = r.contexts([item], [ledger], "stale", ("all_user", "rag"), tmp_path)
    assert len(coords) == 3
    for i in range(3):
        text = prompts["all_user"][i][1]["content"]
        assert all(f"fact{j}" in text for j in range(8))
        assert "private" not in text
        assert "fact7" not in prompts["rag"][i][1]["content"]
    assert not any(usage["all_user"].values()) and usage["rag"]["query"]


def test_common_lme_judgments_are_checked_by_question_and_answer():
    from scripts.analyze_transfer import check_lme_grades

    rec = dict(question="Where?", gold="Paris", answer="Paris", correct=True)
    rows = dict(rag={"1": rec}, stateledger_open={"1": rec}, full_context={"1": dict(rec, answer="Lyon", correct=False)})
    copies = {m: v for m, v in rows.items() if m != "full_context"}
    summary = dict(n=1, judge="same", ok=dict(rag=1, stateledger_open=1))
    assert check_lme_grades(rows, copies, summary, "same") == 2
    with pytest.raises(ValueError, match="Changed grade"):
        check_lme_grades(rows, dict(copies, rag={"1": dict(rec, correct=False)}), summary, "same")
    with pytest.raises(ValueError, match="duplicate"):
        check_lme_grades(dict(rows, full_context={"1": dict(rec, correct=False)}), copies, summary, "same")


def test_external_overlap_counts_each_dimension_and_rejects_duplicate_answers():
    from scripts.verify_report import overlap

    rows = [dict(id=i//3, dimension=i%3, rag=a, stateledger_open=b, hybrid=h, all_user=1-h)
            for i, (a, b, h) in enumerate(((1, 1, 1), (1, 0, 1), (0, 1, 0), (0, 0, 1), (1, 0, 0)))]
    cells = overlap(rows)
    assert cells["raw_only"] == {"n": 2, "hybrid": 1, "all_user": 1}
    assert cells["neither"] == {"n": 1, "hybrid": 1, "all_user": 0}
    with pytest.raises(ValueError, match="Repeated"):
        overlap(rows + [rows[0]])


def test_stale_budget_and_final_attempt_audit(tmp_path):
    from scripts.run_transfer import ANSWER_LIMIT, EXTRACTION_LIMIT, extract
    from scripts.check_input_budget import budget

    assert ANSWER_LIMIT == {"stale": 2048, "lme": 160}
    assert EXTRACTION_LIMIT == {"stale": 1024, "lme": 512}
    assert budget([3, 4, 7], 4) == dict(items=3, minimum=3, maximum=7, limit=4,
                                        capped=1, discarded=3, retained=11)
    for lengths in ([], [0]):
        with pytest.raises(ValueError):
            budget(lengths, 5)

    item = dict(uid="abc", dates=["2026-01-01"], sessions=[[dict(role="user", content="Hi")]])

    class Engine:
        def chat_json_batch(self, requests, max_tokens):
            assert len(requests) == 1 and max_tokens == 1024
            return [({"events": []}, [dict(usage=dict(prompt_tokens=13, completion_tokens=n),
                                           latency=2.5, cached=False) for n in (1024, 15)])]

    case, = extract([item], Engine(), tmp_path, 1024)
    audit = case["audit"]
    assert case["write"]["calls"] == 2
    assert audit["attempts_at_limit"] == audit["retries"] == 1
    assert audit["final_at_limit"] == 0


def test_transfer_rejects_mismatched_generation_limits(tmp_path):
    import hashlib
    from scripts.analyze_transfer import audit_store

    data = tmp_path / "source.json"
    data.write_text("[]")
    (tmp_path / "config.json").write_text(json.dumps(dict(phase="main", model="fake", uids=["a"],
        data_sha256=hashlib.sha256(data.read_bytes()).hexdigest(), active_limit=10, methods=["rag"],
        answer_max_tokens=2048, extract_max_tokens=1024)))
    (tmp_path / "ledgers.json").write_text(json.dumps([dict(uid="a", audit=dict(active=0))]))
    folder = tmp_path / "rag"
    folder.mkdir()
    summary = dict(method="rag", model="fake", answer_max_tokens=384, extract_max_tokens=1024,
                   capped=[], max_length_outputs=0)
    (folder / "answers.json").write_text(json.dumps(dict(summary=summary)))
    with pytest.raises(ValueError, match="Budget mismatch"):
        audit_store(tmp_path, data)
