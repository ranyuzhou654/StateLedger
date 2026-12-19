"""Atomic, file-backed SQLite checkpoints for the short FactLedger conversations."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from stateledger.history import version_at
from stateledger.ledger import FactLedger

# slot_keys preserves empty lists and insertion order, even for third-party entities.
SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS sl_dialogues (
    dialogue TEXT PRIMARY KEY, through_turn INTEGER NOT NULL, slot_keys TEXT NOT NULL,
    next_id INTEGER NOT NULL, audit_count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sl_versions (
    dialogue TEXT NOT NULL REFERENCES sl_dialogues(dialogue), id INTEGER NOT NULL,
    entity TEXT NOT NULL, slot TEXT NOT NULL, value TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('active','superseded','retracted','needs_review')),
    valid_from TEXT NOT NULL, valid_to TEXT, source_turn INTEGER NOT NULL, recorded_date TEXT NOT NULL,
    closed_turn INTEGER, confirmed_turns TEXT NOT NULL, evidence TEXT NOT NULL,
    PRIMARY KEY (dialogue, id)
);
CREATE TABLE IF NOT EXISTS sl_audit (
    dialogue TEXT NOT NULL REFERENCES sl_dialogues(dialogue), seq INTEGER NOT NULL, turn INTEGER NOT NULL,
    day TEXT NOT NULL, type TEXT NOT NULL, entity TEXT NOT NULL, slot TEXT NOT NULL, ops TEXT NOT NULL,
    reason TEXT, evidence TEXT NOT NULL, PRIMARY KEY (dialogue, seq)
);
"""


def _read(db: sqlite3.Connection, dialogue: str) -> tuple[FactLedger, int]:
    args = (dialogue,)
    header = db.execute("SELECT * FROM sl_dialogues WHERE dialogue=?", args).fetchone()
    if header is None:
        return FactLedger(), -1
    ledger = FactLedger()
    ledger.records = {k: [] for k in json.loads(header["slot_keys"])}
    for record in db.execute("SELECT * FROM sl_versions WHERE dialogue=? ORDER BY id", args):
        row = dict(record)
        del row["dialogue"]
        row["confirmed_turns"] = json.loads(row["confirmed_turns"])
        if row["id"] != ledger._next_id:
            raise ValueError("Missing or reordered version")
        ledger.records[ledger._key(row["entity"], row["slot"])].append(row)
        ledger._next_id += 1
    for record in db.execute("SELECT * FROM sl_audit WHERE dialogue=? ORDER BY seq", args):
        entry = dict(record)
        del entry["dialogue"]
        if entry.pop("seq") != len(ledger.audit_log):
            raise ValueError("Missing or reordered audit event")
        if entry["reason"] is None:
            del entry["reason"]
        entry["ops"] = json.loads(entry["ops"])
        ledger.audit_log.append(entry)
    if (ledger._next_id, len(ledger.audit_log)) != (header["next_id"], header["audit_count"]):
        raise ValueError("Incomplete saved ledger")
    return ledger, header["through_turn"]


def load_ledger(path: str | Path, dialogue: str) -> tuple[FactLedger, int]:
    """Return a new ledger and its last complete turn. Reading never creates a missing file."""
    uri = Path(path).resolve(strict=True).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        ledger, turn = _read(db, dialogue)
        if turn == -1:
            raise KeyError(dialogue)
        return ledger, turn


def _check_prefix(old: FactLedger, ledger: FactLedger, cutoff: int, through_turn: int) -> None:
    if ledger.audit_log[:len(old.audit_log)] != old.audit_log or list(ledger.records)[:len(old.records)] != list(old.records):
        raise ValueError("Saved history diverges from the proposed checkpoint")
    for key, rows in ledger.records.items():
        for v in rows:
            turns = [v["source_turn"], *v["confirmed_turns"]]
            if v["closed_turn"] is not None:
                turns.append(v["closed_turn"])
            if not 0 <= turns[0] <= turns[-1] <= through_turn or turns != sorted(turns):
                raise ValueError("Version references an invalid turn")
        prior = [version_at(v, cutoff) for v in rows if v["source_turn"] <= cutoff]
        if prior != old.records.get(key, []):
            raise ValueError("Cannot rewrite a past version")


def save_ledger(path: str | Path, dialogue: str, ledger: FactLedger, through_turn: int, *, expected_turn: int = -1) -> None:
    """Commit completed turns. Pass the cutoff returned by load_ledger when continuing a dialogue.

    The first save uses -1. A stale writer cannot replace a newer checkpoint. This stores facts
    and audit events, not model credentials, usage counters, prompts or the whole transcript.
    """
    if (not isinstance(dialogue, str) or not dialogue.strip() or type(through_turn) is not int
            or type(expected_turn) is not int or not -1 <= expected_turn < through_turn):
        raise ValueError("Expected a named dialogue and a later completed turn")
    path = Path(path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        old, last = _read(db, dialogue)
        if last != expected_turn:
            raise ValueError(f"Stale checkpoint: expected {expected_turn}, found {last}")
        _check_prefix(old, ledger, last, through_turn)
        start = len(old.audit_log)
        fresh = ledger.audit_log[start:]
        event_turns = [entry["turn"] for entry in fresh]
        if any(not last < turn <= through_turn for turn in event_turns) or event_turns != sorted(event_turns):
            raise ValueError("Audit event outside the new turns")
        db.execute("""INSERT INTO sl_dialogues VALUES(?,?,?,?,?) ON CONFLICT(dialogue) DO UPDATE SET
                      through_turn=excluded.through_turn, slot_keys=excluded.slot_keys,
                      next_id=excluded.next_id, audit_count=excluded.audit_count""",
                   (dialogue, through_turn, json.dumps(list(ledger.records)), ledger._next_id, len(ledger.audit_log)))
        # Replacing the small materialized view handles closures and confirmations in the same transaction.
        db.execute("DELETE FROM sl_versions WHERE dialogue=?", (dialogue,))
        db.executemany("""INSERT INTO sl_versions VALUES(:dialogue,:id,:entity,:slot,:value,:status,
                       :valid_from,:valid_to,:source_turn,:recorded_date,:closed_turn,:confirmed_turns,:evidence)""",
                       (dict(v, dialogue=dialogue, confirmed_turns=json.dumps(v["confirmed_turns"]))
                        for rows in ledger.records.values() for v in rows))
        db.executemany("""INSERT INTO sl_audit VALUES(:dialogue,:seq,:turn,:day,:type,:entity,:slot,
                       :ops,:reason,:evidence)""",
                       (dict(e, dialogue=dialogue, seq=i, ops=json.dumps(e["ops"], ensure_ascii=False),
                             reason=e.get("reason")) for i, e in enumerate(fresh, start)))
        saved, _ = _read(db, dialogue)
        if saved.records != ledger.records or saved.audit_log != ledger.audit_log:
            raise ValueError("Checkpoint changed ledger fields")
