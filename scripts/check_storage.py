"""Resume every archived A/R turn in a separate SQLite connection and verify all queries."""
import argparse
import json
import sqlite3
import tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path

from scripts.replay_trace import ROOT, replay_turn
from stateledger.ledger import FactLedger
from stateledger.ledgerdial.explorer import load_trace
from stateledger.storage import load_ledger, save_ledger

SOURCE = ROOT / "docs/report/evidence/primary-trace.jsonl.xz"


def verify(path: Path, dialogues: list) -> dict:
    if path.exists():
        raise FileExistsError(f"Choose a new file for a clean replay: {path}")
    stats = {}
    for d in dialogues:
        direct, restored, last = FactLedger(), FactLedger(), -1
        counts = stats.setdefault(d["split"], Counter())
        for step in d["steps"]:
            turn = step["turn"]
            replay_turn(direct, step)
            replay_turn(restored, step)
            save_ledger(path, d["id"], restored, turn, expected_turn=last)
            restored, last = load_ledger(path, d["id"])
            if last != turn or vars(direct) != vars(restored) or list(direct.records) != list(restored.records):
                raise ValueError(f"Persistence mismatch: {d['id']} turn {turn}")
            for q in d["questions"]:
                packet = restored.read_evidence(q["question"])
                if packet != direct.read_evidence(q["question"]) or packet["resolved_value"] != q["snapshots"][turn]:
                    raise ValueError(f"Read mismatch: {q['id']} turn {turn}")
            counts.update(turns=1, reads=len(d["questions"]))
        if restored.user_records_by_slot() != d["records"]:
            raise ValueError(f"Final user export changed: {d['id']}")
        counts.update(dialogues=1, versions=sum(map(len, restored.records.values())), events=len(restored.audit_log))
    with closing(sqlite3.connect(path)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)] or db.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("SQLite integrity check failed")
        for tag, table in (("dialogues", "sl_dialogues"), ("versions", "sl_versions"), ("events", "sl_audit")):
            if db.execute("SELECT count(*) FROM "+table).fetchone()[0] != sum(c[tag] for c in stats.values()):
                raise ValueError(f"Inconsistent total: {tag}")
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, help="Keep the SQLite database in a new file")
    parser.add_argument("--summary", type=Path, help="Save the counts")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        path = args.database or Path(tmp) / "ledger.sqlite3"
        stats = verify(path, load_trace(SOURCE))
        output = json.dumps(stats, indent=2)
        if args.summary:
            args.summary.parent.mkdir(parents=True, exist_ok=True)
            args.summary.write_text(output + "\n")
        print(output)


if __name__ == "__main__":
    main()
