import json
from collections import Counter, defaultdict
from pathlib import Path

from stateledger.ledgerdial.contrast import ENDINGS, contrasts
from stateledger.ledgerdial.gold import NONE, UNKNOWN
from stateledger.ledgerdial.ontology import keyword

DATA = Path(__file__).resolve().parents[1] / "data/ledgerdial/replication.jsonl"


def test_continuations_have_identical_questions_and_prefixes():
    families = Counter()
    for d in map(json.loads, DATA.read_text().splitlines()):
        branches = defaultdict(list)
        for row in contrasts(d):
            branches[row["family"]].append(row)
            assert d["turns"][:len(row["turns"]) - 1] == row["turns"][:-1]
        assert len(branches) == 3
        for family, rows in branches.items():
            families[family] += 1
            first = rows[0]
            for r in rows[1:]:
                assert first["turns"][:-1] == r["turns"][:-1]
                assert first["turns"][-1]["assistant"] == r["turns"][-1]["assistant"]
                assert [p["question"] for p in first["probes"]] == [p["question"] for p in r["probes"]]
            if family == "existence":
                assert tuple(r["condition"] for r in rows) == ENDINGS
                val = first["events"][-1]["old_value"]
                assert [[p["gold"] for p in r["probes"]] for r in rows] == [
                    [NONE, val], [NONE, NONE], [UNKNOWN, UNKNOWN]]
            else:
                keep, change = rows
                a, b = keep["probes"][0], change["probes"][0]
                assert a["gold"] != b["gold"] and [a["gold"]] == b["stale"] and [b["gold"]] == a["wrong"]
                val = b["gold"]
            assert all(keyword(r["probes"][0]["slot"], val) in r["turns"][-1]["user"] for r in rows)
    assert families == dict(existence=60, historical=60, hypothetical=41, third_party=19)
