import sqlite3
from contextlib import closing
from datetime import date

import pytest

from app import db
from app.core import (
    Daily,
    Entry,
    Err,
    Habit,
    HabitDraft,
    History,
    Ink,
    NewHabit,
    Nothing,
    Ok,
    OnWeekdays,
    Some,
    StartAfterEntry,
)

START = date(2027, 1, 1)
TODAY = date(2027, 1, 5)


@pytest.fixture
def path(tmp_path):
    path = tmp_path / "test.db"
    db.create_schema(path)
    return path


def test_data_survives_reopening(path):
    habit = db.add_habit(path, NewHabit("Czytanie", START))
    db.add_entry(path, habit.id, TODAY, TODAY)

    db.create_schema(path)

    assert db.find_history(path, habit.id) == Some(
        History(Habit(habit.id, "Czytanie", START), frozenset({TODAY}))
    )


def test_schedule_and_ink_are_restored(path):
    new = NewHabit("Basen", START, OnWeekdays(frozenset({3, 1})), Ink.TEAL)

    assert db.list_habits(path) == ()
    db.add_habit(path, new)

    assert db.list_habits(path) == (Habit(1, new.name, new.start, new.schedule, new.ink),)


def test_old_database_is_upgraded_without_losing_data(tmp_path):
    old = tmp_path / "old.db"
    with db.connect(old) as conn:
        conn.executescript(
            """
            CREATE TABLE habits (id INTEGER PRIMARY KEY, name TEXT NOT NULL, start TEXT NOT NULL);
            CREATE TABLE entries (
                habit_id INTEGER NOT NULL REFERENCES habits(id),
                day TEXT NOT NULL,
                PRIMARY KEY (habit_id, day)
            );
            INSERT INTO habits VALUES (5, 'Czytanie', '2027-01-01');
            INSERT INTO entries VALUES (5, '2027-01-05');
            """
        )

    db.create_schema(old)
    db.create_schema(old)

    habit = Habit(5, "Czytanie", START, Daily(), Ink.BLUE)
    assert db.find_history(old, 5) == Some(History(habit, frozenset({TODAY})))


def test_rejected_edit_changes_nothing(path):
    habit = db.add_habit(path, NewHabit("Czytanie", START))
    db.add_entry(path, habit.id, START, TODAY)

    result = db.update_habit(path, habit.id, HabitDraft("Bieganie", TODAY), TODAY)

    assert result == Err(StartAfterEntry(TODAY, START))
    assert db.list_habits(path) == (habit,)


def test_delete_removes_habit_with_its_entries_only(path):
    first = db.add_habit(path, NewHabit("Czytanie", START))
    second = db.add_habit(path, NewHabit("Bieganie", START))
    db.add_entry(path, first.id, TODAY, TODAY)
    db.add_entry(path, second.id, TODAY, TODAY)

    assert db.delete_habit(path, first.id) == Ok(first)

    assert db.find_history(path, first.id) == Nothing()
    assert db.find_history(path, second.id) == Some(History(second, frozenset({TODAY})))
    with db.connect(path) as conn:
        assert conn.execute("SELECT habit_id FROM entries").fetchall() == [(second.id,)]


def test_failed_delete_rolls_back_removed_entries(path):
    habit = db.add_habit(path, NewHabit("Czytanie", START))
    db.add_entry(path, habit.id, TODAY, TODAY)
    # Wyzwalacz sprawdza, że wpisy już usunięto, i przerywa drugi krok transakcji.
    with db.connect(path) as conn:
        conn.execute(
            """CREATE TRIGGER fail BEFORE DELETE ON habits
               WHEN NOT EXISTS (SELECT 1 FROM entries WHERE habit_id = OLD.id)
               BEGIN SELECT RAISE(ABORT, 'awaria po usunięciu wpisów'); END"""
        )

    with pytest.raises(sqlite3.IntegrityError, match="awaria po usunięciu wpisów"):
        db.delete_habit(path, habit.id)

    assert db.find_history(path, habit.id) == Some(History(habit, frozenset({TODAY})))


def test_foreign_keys_are_enforced(path):
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        with db.transaction(path) as conn:
            db.insert_entry(conn, Entry(99, TODAY))


def test_transaction_locks_out_other_writers_from_its_first_read(path):
    with db.transaction(path), closing(sqlite3.connect(path, timeout=0)) as other:
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            other.execute("BEGIN IMMEDIATE")
