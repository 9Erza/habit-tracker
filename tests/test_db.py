import sqlite3
from datetime import date

import pytest

from app import db
from app.core import Entry, Habit, NewHabit, Nothing, Ok, Some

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

    assert db.find_habit(path, habit.id) == Some(Habit(habit.id, "Czytanie", START))
    assert db.load_days(path, habit.id) == frozenset({TODAY})


def test_delete_removes_habit_with_its_entries_only(path):
    first = db.add_habit(path, NewHabit("Czytanie", START))
    second = db.add_habit(path, NewHabit("Bieganie", START))
    db.add_entry(path, first.id, TODAY, TODAY)
    db.add_entry(path, second.id, TODAY, TODAY)

    assert db.delete_habit(path, first.id) == Ok(first)

    assert db.find_habit(path, first.id) == Nothing()
    assert db.load_days(path, first.id) == frozenset()
    assert db.load_days(path, second.id) == frozenset({TODAY})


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

    assert db.find_habit(path, habit.id) == Some(habit)
    assert db.load_days(path, habit.id) == frozenset({TODAY})


def test_foreign_keys_are_enforced(path):
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        with db.transaction(path) as conn:
            db.insert_entry(conn, Entry(99, TODAY))
