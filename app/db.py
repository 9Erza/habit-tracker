"""Powłoka: SQLite, mapowanie wierszy na rekordy i transakcje."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import date
from pathlib import Path

from app.core import (
    Entry,
    EntryAlreadyExists,
    EntryNotFound,
    Err,
    Habit,
    NewHabit,
    Nothing,
    Ok,
    Option,
    Result,
    Some,
    bind,
    require_habit,
    validate_day,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS habits (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    start TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS entries (
    habit_id INTEGER NOT NULL REFERENCES habits(id),
    day TEXT NOT NULL,
    PRIMARY KEY (habit_id, day)
);
"""


@contextmanager
def connect(path: Path) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        yield conn


@contextmanager
def transaction(path: Path) -> Iterator[sqlite3.Connection]:
    """Zatwierdza zmiany na końcu bloku, a przy wyjątku je wycofuje.

    Zwrócenie Err nie wycofuje zmian, więc wszystkie sprawdzenia muszą poprzedzać zapis.
    """
    with connect(path) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        yield conn


def create_schema(path: Path) -> None:
    with connect(path) as conn:
        conn.executescript(SCHEMA)


def to_habit(row: tuple[int, str, str]) -> Habit:
    habit_id, name, start = row
    return Habit(habit_id, name, date.fromisoformat(start))


def select_habit(conn: sqlite3.Connection, habit_id: int) -> Option[Habit]:
    row = conn.execute("SELECT id, name, start FROM habits WHERE id = ?", (habit_id,)).fetchone()
    return Some(to_habit(row)) if row else Nothing()


def insert_entry(conn: sqlite3.Connection, entry: Entry) -> Result[Entry]:
    inserted = conn.execute(
        "INSERT INTO entries (habit_id, day) VALUES (?, ?) ON CONFLICT DO NOTHING",
        (entry.habit_id, entry.day.isoformat()),
    ).rowcount
    return Ok(entry) if inserted else Err((EntryAlreadyExists(entry),))


def add_habit(path: Path, new: NewHabit) -> Habit:
    with transaction(path) as conn:
        cursor = conn.execute(
            "INSERT INTO habits (name, start) VALUES (?, ?)", (new.name, new.start.isoformat())
        )
        return Habit(cursor.lastrowid, new.name, new.start)


def list_habits(path: Path) -> tuple[Habit, ...]:
    with connect(path) as conn:
        return tuple(map(to_habit, conn.execute("SELECT id, name, start FROM habits ORDER BY id")))


def find_habit(path: Path, habit_id: int) -> Option[Habit]:
    with connect(path) as conn:
        return select_habit(conn, habit_id)


def delete_habit(path: Path, habit_id: int) -> Result[Habit]:
    with transaction(path) as conn:
        habit = require_habit(habit_id, select_habit(conn, habit_id))
        conn.execute("DELETE FROM entries WHERE habit_id = ?", (habit_id,))
        conn.execute("DELETE FROM habits WHERE id = ?", (habit_id,))
        return habit


def add_entry(path: Path, habit_id: int, day: date, today: date) -> Result[Entry]:
    with transaction(path) as conn:
        habit = require_habit(habit_id, select_habit(conn, habit_id))
        entry = bind(habit, lambda found: validate_day(found, day, today))
        return bind(entry, lambda valid: insert_entry(conn, valid))


def delete_entry(path: Path, entry: Entry) -> Result[Entry]:
    with transaction(path) as conn:
        deleted = conn.execute(
            "DELETE FROM entries WHERE habit_id = ? AND day = ?",
            (entry.habit_id, entry.day.isoformat()),
        ).rowcount
        return Ok(entry) if deleted else Err((EntryNotFound(entry),))


def load_days(path: Path, habit_id: int) -> frozenset[date]:
    with connect(path) as conn:
        rows = conn.execute("SELECT day FROM entries WHERE habit_id = ?", (habit_id,))
        return frozenset(date.fromisoformat(day) for (day,) in rows)
