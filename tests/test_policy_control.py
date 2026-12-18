import json
from copy import deepcopy

import pytest

from scripts import audit_policy as audit, run_policy_control as run


def test_policy_alters_only_the_system_part_of_writes():
    captured = []

    class Fake:
        def chat_json_batch(self, requests, max_tokens):
            captured.extend(requests)
            return [({"ops": []}, [{"usage": {"completion_tokens": 12}}])]

        def chat_batch(self, requests, **kwargs):
            return requests

    payload = {"role": "user", "content": json.dumps(dict(turn=1, date="2026-01-01", user_message="Hi",
                                                          current_memory={"pet": "cat"}))}
    queries = [[{"role": "system", "content": run.BASE}, payload]]
    frozen = deepcopy(queries)
    engine = run.PolicyInput(Fake(), True, "\n"+run.EXTRA)
    engine.chat_json_batch(queries, max_tokens=384)
    assert captured == [[dict(frozen[0][0], content=run.BASE+"\n"+run.EXTRA), payload]]
    assert engine.chat_batch(queries, max_tokens=160) == frozen
    assert queries == frozen and engine.calls["items"] == 1
    with pytest.raises(ValueError, match="limit"):
        engine.chat_json_batch(queries, max_tokens=768)
    with pytest.raises(ValueError, match="disabled"):
        run.PolicyInput(Fake(), False, run.EXTRA).chat_batch(queries)


def test_unchanged_b3_as_control_gives_zero_and_reproduces_reference_counts():
    ds = list(map(json.loads, audit.SOURCE.read_text().splitlines()))
    prior = audit.reference(audit.EVIDENCE)
    observed = []
    for d, base in zip(ds, prior, strict=True):
        same = dict(id=d["id"], records=base["stores"][audit.B3], usage=base["usage"][audit.B3])
        observed.append(audit.measure(d, base, same))
    res = audit.contrasts(observed, {"fir": audit.FIELDS["fir"], "lost": ("lost", "common")}, [list(range(60))])
    assert res["effects"]["fir_policy"]["a"] == res["effects"]["fir_policy"]["b"] == 511
    assert res["effects"]["fir_stateledger"]["a"] == 259
    assert res["effects"]["lost_policy"]["pp"] == "0.000"
    assert res["effects"]["lost_policy"]["a"] == 73
    assert res["effects"]["lost_stateledger"]["a"] == 1
    assert res["effects"]["lost_stateledger"]["den"] == 89


def test_equal_answers_must_share_the_same_judgment():
    d = json.loads(audit.SOURCE.read_text().splitlines()[0])
    t = next(r for r in audit.load_trace(audit.EVIDENCE/"primary-trace.jsonl.xz") if r["id"] == d["id"])
    same = {q["id"]: dict(q["answers"][audit.B3]) for q in t["questions"]}
    assert audit.check_answers(d, t, same)[audit.NEW]["n"] == len(d["probes"])
    v = same[d["probes"][0]["id"]]
    v["correct"] = not v["correct"]
    with pytest.raises(ValueError, match="different grades"):
        audit.check_answers(d, t, same)
    same.pop(d["probes"][0]["id"])
    with pytest.raises(ValueError, match="incomplete"):
        audit.check_answers(d, t, same)
