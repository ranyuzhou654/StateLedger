import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier

import pytest

from scripts.check_storage import verify
from stateledger.history import evidence_at
from stateledger.ledger import FactLedger
from stateledger.storage import load_ledger, save_ledger


def write(book, turn, kind, value, **kw):
    book.apply_event(dict(slot="residence.city", value=value, utterance_type=kind, **kw),
                     turn, f"2026-02-{1+turn*3:02d}")


def test_resume_late_change_preserves_both_clocks_and_ids(tmp_path):
    path = tmp_path / "用户 ?#1" / "local.sqlite3"
    book = FactLedger()
    write(book, 0, "assertion", "Austin", evidence_span="I live in Austin.")
    write(book, 1, "reaffirmation", "Austin")
    save_ledger(path, "one", book, 1)
    resumed, last = load_ledger(path, "one")
    assert last == 1 and vars(resumed) == vars(book)
    write(resumed, 2, "late_update", "Seattle", effective_date="2026-02-05")
    save_ledger(path, "one", resumed, 2, expected_turn=last)
    copy, _ = load_ledger(path, "one")
    assert vars(copy) == vars(resumed) and copy._next_id == 3
    original, new = copy.records["user|residence.city"]
    assert original["confirmed_turns"] == [1] and original["valid_to"] == new["valid_from"] == "2026-02-05"
    assert new["recorded_date"] == "2026-02-07"
    question = "Where did the user live on February 6, 2026?"
    assert [evidence_at(copy.user_records_by_slot(), question, t)["resolved_value"] for t in (1, 2)] == ["Austin", "Seattle"]


def test_entities_audit_and_empty_slots_round_trip(tmp_path):
    path = tmp_path / "state.sqlite3"
    book = FactLedger()
    write(book, 0, "evidence_withdrawal", "Dallas")
    write(book, 1, "third_party", "Los Angeles", entity="A | B")
    write(book, 2, "historical", "Los Angeles", year=2021)
    write(book, 3, "hypothetical", "Dallas")
    write(book, 3, "implicit_evidence", "Chicago")
    write(book, 4, "assertion", "Austin")
    write(book, 5, "correction", "Chicago", old_value="Austin")
    write(book, 6, "evidence_withdrawal", "Chicago")
    book.apply_event(dict(slot="diet", utterance_type="evidence_withdrawal"), 6, "2026-02-19")
    save_ledger(path, "a' OR 1=1", book, 6)
    save_ledger(path, "other", FactLedger(), 2)
    copy, turn = load_ledger(path, "a' OR 1=1")
    assert turn == 6 and vars(copy) == vars(book)
    assert list(copy.records) == list(book.records) and copy.records["user|diet"] == []
    assert copy.current_value("residence.city") == "UNKNOWN"
    assert copy.current_value("residence.city", "A | B") == "Los Angeles"
    assert copy.audit_log[3]["reason"] == "hypothetical_ignored"
    empty, t = load_ledger(path, "other")
    assert t == 2 and vars(empty) == vars(FactLedger())
    assert len(copy.audit_log) == 9
    with pytest.raises(KeyError):
        load_ledger(path, "unknown")


def test_old_writers_and_edits_to_saved_history_are_rejected(tmp_path):
    path = tmp_path / "db"
    with pytest.raises(FileNotFoundError):
        load_ledger(path, "a")
    assert not path.exists()
    book = FactLedger()
    write(book, 0, "assertion", "Portland")
    save_ledger(path, "a", book, 0)
    first, _ = load_ledger(path, "a")
    second, _ = load_ledger(path, "a")
    save_ledger(path, "a", first, 1, expected_turn=0)
    with pytest.raises(ValueError, match="Stale"):
        save_ledger(path, "a", second, 2, expected_turn=0)
    first.records["user|residence.city"][0]["value"] = "Seattle"
    with pytest.raises(ValueError, match="rewrite"):
        save_ledger(path, "a", first, 2, expected_turn=1)
    second.audit_log.clear()
    with pytest.raises(ValueError, match="diverges"):
        save_ledger(path, "a", second, 2, expected_turn=1)
    write(book, 3, "assertion", "Baltimore")
    with pytest.raises(ValueError, match="turn"):
        save_ledger(path, "a", book, 2, expected_turn=1)
    clean, last = load_ledger(path, "a")
    assert last == 1 and clean.current_value("residence.city") == "Portland"


def test_a_failed_event_insert_rolls_back_the_changes_to_facts_and_cutoff(tmp_path):
    path = tmp_path / "db"
    a = FactLedger()
    write(a, 0, "assertion", "Denver")
    save_ledger(path, "d", a, 0)
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TRIGGER stop BEFORE INSERT ON sl_audit BEGIN SELECT RAISE(ABORT, 'stop'); END")
    b, _ = load_ledger(path, "d")
    write(b, 1, "assertion", "Seattle")
    with pytest.raises(sqlite3.IntegrityError):
        save_ledger(path, "d", b, 1, expected_turn=0)
    check, last = load_ledger(path, "d")
    assert last == 0 and vars(check) == vars(a)
    with pytest.raises(FileExistsError):
        verify(path, [])


def test_only_one_of_two_concurrent_writers_can_advance(tmp_path):
    path = tmp_path / "shared.sqlite3"
    save_ledger(path, "d", FactLedger(), 0)
    barrier = Barrier(2)

    def update(city):
        book, last = load_ledger(path, "d")
        write(book, 1, "assertion", city)
        barrier.wait(timeout=10)
        try:
            save_ledger(path, "d", book, 1, expected_turn=last)
        except ValueError as e:
            assert "Stale" in str(e)
            return None
        return city

    with ThreadPoolExecutor(max_workers=2) as pool:
        winners = [city for city in pool.map(update, ("Austin", "Seattle")) if city]
    restored, last = load_ledger(path, "d")
    assert winners == [restored.current_value("residence.city")]
    assert last == 1 and len(restored.audit_log) == 1
