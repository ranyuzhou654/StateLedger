import hashlib
import itertools

import pytest

from scripts.verify_report import check_hashes, check_misuse, collapse_sets, exact_tail, factorial, paired, stale_macro


def test_recount_handles_claims_withdrawn_and_caught_mislabels():
    labels = [dict(blind="1", label="U"), dict(blind="2", label="O")]
    row = dict(probe="p", known="0", type="evidence_withdrawal", stateledger_blind="1", stateledger_label="U",
               stateledger="0", stateledger_correct="1", stateledger_abstain="0", llm_free_blind="2",
               llm_free_label="O", llm_free="0", llm_free_correct="0", llm_free_abstain="0")
    check_misuse([row], labels)
    for change in [dict(stateledger_abstain="1"), dict(llm_free_label="U"), dict(known="1")]:
        with pytest.raises(ValueError):
            check_misuse([dict(row, **change)], labels)


def test_unsigned_subset_enumeration_matches_direct_randomization():
    values = [-2, 5, 0, -1, 3, 1]
    permutations = list(itertools.product((-1, 1), repeat=len(values)))
    n = sum(abs(sum(a * b for a, b in zip(sign, values))) >= abs(sum(values)) for sign in permutations)
    assert exact_tail(values) == n / len(permutations)
    assert exact_tail([0, 0, 0]) == 1


def test_independent_check_uses_ratio_of_sums_and_skips_empty_draws():
    summary = paired([3, 0, 0], [1, 1, 0], [4, 1, 0], [[0, 0], [1, 1], [2, 2]])
    assert summary["pp"] == "20.000"
    assert (summary["lo"], summary["hi"]) == ("-100.000", "50.000")
    with pytest.raises(ValueError, match="Illegal"):
        paired([2], [1], [1], [[0]])
    with pytest.raises(ValueError, match="nonempty"):
        paired([0], [0], [0], [[0]])


def test_crossed_effects_with_different_writer_and_reader_gains():
    methods = ("stateledger_never", "never_full", "rewrite_m3", "ablation_no_det")
    rows = [dict(dialogue="x", method=m, ok=x, n=3) for m, x in zip(methods, [3, 2, 1, 1])]
    effects = factorial(list(reversed(rows)))
    assert effects["writer"]["pct"] == 50
    assert effects["reader"]["pct"] == 16.667
    assert effects["interaction"]["ci"] == [33.333, 33.333]
    rows[0]["n"] = 4
    with pytest.raises(ValueError, match="Invalid crossed"):
        factorial(rows)


def test_continuation_sets_and_macro_are_not_question_means():
    rows = [dict(group="g", family="existence", probe=str(i), m=str(int(i != 0))) for i in range(6)]
    assert collapse_sets(rows, ["m"], True) == [dict(group="g", m=0)]
    with pytest.raises(ValueError, match="repeated"):
        collapse_sets(rows[:-1] + [rows[0]], ["m"], True)
    rows = [dict(group=str(i), type="T1" if i == 0 else "T2", dimension=dim, m=int(i > 0))
            for i in range(3) for dim in ("A", "B", "C")]
    assert stale_macro(rows, "m")["Overall"] == 50
    with pytest.raises(ValueError, match="Incomplete"):
        stale_macro(rows[1:], "m")


def test_binary_drift_is_detectable_without_a_model(tmp_path):
    data = b"evidence\n"
    (tmp_path / "file.csv").write_bytes(data)
    (tmp_path / "SHA256SUMS").write_text(f"{hashlib.sha256(data).hexdigest()}  file.csv\n")
    check_hashes(tmp_path)
    (tmp_path / "file.csv").write_bytes(b"evidence\r\n")
    with pytest.raises(ValueError, match="checksum"):
        check_hashes(tmp_path)


def test_mask_counting_includes_inert_candidates():
    from scripts.verify_report import allocation_mass

    turns = [dict(k=2, outcomes="0110", chosen=1, reviewed=1),
             dict(k=2, outcomes="0000", chosen=3, reviewed=2),
             dict(k=1, outcomes="10", chosen=0, reviewed=0)]
    from collections import Counter
    scores = Counter()
    for subset in itertools.combinations(range(5), 3):
        scores[int((0 in subset) != (1 in subset)) + int(4 not in subset)] += 1
    assert allocation_mass(turns) == scores
    with pytest.raises(ValueError, match="mask"):
        allocation_mass([dict(turns[0], chosen=0)])


def test_reproduction_of_route_pairs_requires_both_in_the_same_question():
    from scripts.verify_report import verify_routes

    checks = [dict(reader="a", probe=i, paired=1, routed=1, outdated=i, supported=1-i) for i in (0, 1)]
    stats = dict(a=dict(total=2, routes=2, outdated=1, supported=1, both=0))
    verify_routes(checks, {0, 1}, {0, 1}, stats)
    with pytest.raises(ValueError, match="counts"):
        verify_routes(checks, {0, 1}, {0, 1}, dict(a=dict(stats["a"], both=1)))
    with pytest.raises(ValueError, match="IDs"):
        verify_routes(checks[:1], {0, 1}, {0, 1}, stats)


def test_reproduction_rejects_missing_or_unlisted_evidence(tmp_path):
    mark = tmp_path / "SHA256SUMS"
    mark.write_text("")
    with pytest.raises(ValueError, match="Empty"):
        check_hashes(tmp_path)
    mark.write_text(f"{hashlib.sha256(b'').hexdigest()}  one.csv\n")
    with pytest.raises(ValueError, match="checksum"):
        check_hashes(tmp_path)
    (tmp_path / "one.csv").write_bytes(b"")
    (tmp_path / "two.csv").write_bytes(b"")
    with pytest.raises(ValueError, match="Unlisted"):
        check_hashes(tmp_path)

def test_query_costs_pool_queries_and_include_answers_and_writes():
    from scripts.verify_report import query_costs

    rows = []
    for group, n, f, w, read in [("a", 1, 10, 14, 5), ("b", 3, 40, 26, 15)]:
        for m in ("llm_free", "stateledger_never", "stateledger", "stateledger_always", "full_context"):
            is_full = m == "full_context"
            rows.append(dict(dialogue=group, method=m, n=n, write_prompt_tokens=0 if is_full else w - 2,
                             write_completion_tokens=0 if is_full else 2, read_calls=n,
                             read_prompt_tokens=(f if is_full else read) - n, read_completion_tokens=n))
    estimates = query_costs(rows[::-1], draws=200)["stateledger"]
    assert estimates["break_even"] == {"value": 2.6667, "ci": [2.6667, 3.12]}
    assert estimates["read_saving"]["value"] == 60
    assert estimates["total_change"]["value"] == 20
    assert estimates["cheaper"] == 0
    with pytest.raises(ValueError, match="Repeated"):
        query_costs(rows + rows[:1], draws=5)
    with pytest.raises(ValueError, match="Missing"):
        query_costs(rows[1:], draws=5)
    with pytest.raises(ValueError, match="Unpaired"):
        query_costs([dict(rows[0], read_calls=2)] + rows[1:], draws=5)
    with pytest.raises(ValueError, match="Invalid"):
        query_costs([dict(rows[0], write_completion_tokens=-1)] + rows[1:], draws=5)
    bad = [dict(row, read_prompt_tokens=99) if row["method"] == "stateledger" else row for row in rows]
    assert query_costs(bad, draws=5)["stateledger"]["break_even"] == dict(value=None, ci=[None, None])


def test_grouped_observations_check_intervals_and_paired_counts(tmp_path):
    import json
    from scripts.verify_report import verify_grouped

    (tmp_path / "toy.csv").write_text("group,m,b\na,1,0\nb,0,1\n")
    estimate = dict(num=1, den=2, pct=50.0, ci=[0.0, 100.0])
    delta = dict(num=0, den=2, pct=0.0, ci=[-100.0, 100.0], p_flip=1.0, gained=1, lost=1)
    data = {"all": dict(n=2, groups=2, methods={"m": estimate, "b": estimate}, against="b", deltas={"m": delta})}
    target = tmp_path / "toy-scores.json"
    target.write_text(json.dumps(data))
    verify_grouped(tmp_path, "toy")
    delta.update(gained=2, lost=2)
    target.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="discordant"):
        verify_grouped(tmp_path, "toy")
    estimate["ci"] = [50.0, 50.0]
    target.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="estimate"):
        verify_grouped(tmp_path, "toy")


def test_report_inputs_preserve_dialogue_weights_and_empty_slots():
    from scripts.report_inputs import grouped
    from scripts.verify_report import FIELDS

    empty = {field: 0 for pair in FIELDS.values() for field in pair}
    rows = [dict(empty, source_checks=0, dialogue=str(i), method=m, ok=a, n=n)
            for m, values in (("stateledger", (1, 0)), ("llm_free", (0, 1)))
            for i, (a, n) in enumerate(zip(values, [1, 9]))]
    table = grouped(rows, [])
    assert table["methods"]["stateledger"]["metrics"]["overall"]["pct"] == 10
    assert "fir" not in table["methods"]["stateledger"]["metrics"]
    diff = table["paired"]["stateledger-llm_free/overall"]
    assert diff["pct"] == 0.0 and diff["ci"] == [-11.111, 100.0]
    assert diff["wins"] == diff["losses"] == 1
    with pytest.raises(ValueError, match="Unaligned"):
        grouped(rows[:-1], [])
    with pytest.raises(ValueError, match="interval"):
        grouped(rows, [dict(left="stateledger", right="llm_free", metric="overall", lo=0, hi=100, pp=0)])


def test_query_embedding_is_shared_by_both_sources():
    from scripts.verify_report import check_usage

    def row(n):
        return dict(calls=n, cached_calls=0, prompt_tokens=3*n, completion_tokens=0)

    usage = dict(extraction=row(8), indexing=row(4), query=row(3), generation=row(9),
                 write=row(12), read=row(12))
    extractions = dict(ranked_histories=1, sessions=6, retries=2)
    check_usage({"hybrid": usage}, extractions, 3, 9)
    with pytest.raises(ValueError, match="Call count"):
        check_usage({"hybrid": dict(usage, query=row(4), read=row(13))}, extractions, 3, 9)
    with pytest.raises(ValueError, match="accounting"):
        check_usage({"hybrid": dict(usage, read=row(11))}, extractions, 3, 9)


def test_cache_report_rejects_inconsistent_medians_or_unmatched_answers():
    from scripts.verify_report import check_timing

    bucket = dict(calls=1, cached_calls=1, prompt_tokens=2, completion_tokens=3)
    run = dict(seconds=1, sha256="x", usage={side: bucket for side in ("write", "read", "adjudicator")})
    single = dict(cold=run, warm=[dict(run, seconds=t) for t in (4, 1, 2)], warm_median_s=2)
    report = dict(config={"methods": list(range(9)), "warm_repeats": 3}, methods={m: single for m in range(9)})
    check_timing(report)
    for wrong in (dict(warm_median_s=1), dict(cold=dict(run, sha256="different"))):
        report["methods"][0] = dict(single, **wrong)
        with pytest.raises(ValueError, match="mismatch"):
            check_timing(report)


def test_report_comparison_rejects_extras_omissions_and_changed_bytes(tmp_path):
    from scripts.build_report_data import compare_tables

    source = tmp_path / "paper"
    rebuilt = tmp_path / "verified"
    source.mkdir()
    rebuilt.mkdir()
    (source / "a.tex").write_bytes(b"1\n")
    with pytest.raises(ValueError, match="a.tex"):
        compare_tables(source, rebuilt)
    (rebuilt / "a.tex").write_bytes(b"1\n")
    compare_tables(source, rebuilt)
    (rebuilt / "a.tex").write_bytes(b"1\r\n")
    (rebuilt / "outdated.tex").write_bytes(b"2\n")
    with pytest.raises(ValueError, match="a.tex.*outdated.tex"):
        compare_tables(source, rebuilt)


def test_withdrawal_denominator_excludes_corrected_answers_and_checks_eligibility():
    from scripts.report_inputs import withdrawal_counts

    q = dict(type="evidence_withdrawal", stale=["cat"], gold="UNKNOWN", id="q1",
             answers={"a": dict(used_stale=True), "b": dict(used_stale=False)})
    other = dict(q, id="q2", type="correction")
    assert withdrawal_counts([{"questions": [q, other]}]) == {"a": dict(num=1, den=1), "b": dict(num=0, den=1)}
    with pytest.raises(ValueError):
        withdrawal_counts([{"questions": [q, q]}])
    with pytest.raises(ValueError):
        withdrawal_counts([{"questions": [dict(q, stale=[])]}])
    with pytest.raises(ValueError):
        withdrawal_counts([{"questions": [dict(q, gold="NONE")]}])


def test_external_budget_requires_exact_question_grid_limit_and_input_lengths():
    from copy import deepcopy
    from scripts.verify_report import check_transfer

    cfg = dict(uids=["A"], n=1, dataset="stale", phase="main", temperature=0,
               model="stub", methods=["rag", "all_user"], data_sha256="x",
               answer_max_tokens=2048, extract_max_tokens=1024)
    rows = [{"id": "A", "dimension": key} for key in ("SR", "PR", "IPA")]
    budget = dict(input_sha256="x", all_user=dict(capped=0, items=3, maximum=20, retained=55),
                  index=dict(retained=10), query=dict(retained=5))
    records = {k: dict(method=k, model="stub", capped=[], max_length_outputs=0, max_input_tokens=20,
                       answer_max_tokens=2048, extract_max_tokens=1024, answers_sha256="a"*64,
                       verdicts_sha256="b"*64) for k in cfg["methods"]}
    usage = dict(rag=dict(indexing=dict(prompt_tokens=10), query=dict(prompt_tokens=5)),
                 all_user=dict(generation=dict(prompt_tokens=55)))
    report = dict(config=cfg, answers=records, judge="gemini-3.1-flash-lite")
    check_transfer(report, budget, rows, usage, "stale")
    for altered in (rows[:-1], rows + rows[:1]):
        with pytest.raises(ValueError, match="grid"):
            check_transfer(report, budget, altered, usage, "stale")
    for field, value in (("answer_max_tokens", 384), ("max_input_tokens", 19), ("capped", [{"uid": "B", "dim": "qa"}])):
        bad = deepcopy(report)
        bad["answers"]["all_user"][field] = value
        with pytest.raises(ValueError):
            check_transfer(bad, budget, rows, usage, "stale")

def test_continuations_require_the_same_questions_under_distinct_endings():
    from scripts.verify_report import check_continuations

    endings = ["temporal_negation", "correction", "evidence_withdrawal"]
    methods = dict.fromkeys(["llm_free", "full_context", "stateledger_never", "stateledger"], "1")
    spec = {k: dict(against="full_context" if k.endswith("_full") else "llm_free", methods=methods)
            for k in ["all", "pairs", "existence", "current", "ever", "pairs_full", "existence_full",
                      "keep", "change", *endings]}
    branches = list(itertools.product(["existence"], endings, ["current", "ever"]))
    branches.extend(itertools.product(["historical", "third_party"], ["keep", "change"], ["current"]))
    rows = [dict(group=g, family=f, condition=c, query=q, slot=f, probe=(g, f, c, q), **methods)
            for g in range(60) for f, c, q in branches]
    check_continuations(rows, spec)
    for field, value in [("condition", "keep"), ("query", "ever"), ("slot", "another")]:
        with pytest.raises(ValueError, match="Unmatched"):
            check_continuations([*rows[:-1], {**rows[-1], field: value}], spec)
    with pytest.raises(ValueError, match="Wrong comparison"):
        check_continuations(rows, {**spec, "pairs_full": spec["pairs"]})
