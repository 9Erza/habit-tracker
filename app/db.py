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
    HabitDraft,
    History,
    Ink,
    NewHabit,
    Nothing,
    Ok,
    Option,
    Result,
    Some,
    bind,
    require_history,
    schedule_of,
    validate_day,
    validate_habit,
    weekdays_of,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS habits (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    start TEXT NOT NULL,
    weekdays TEXT NOT NULL DEFAULT '1234567',
    ink TEXT NOT NULL DEFAULT 'blue'
);
CREATE TABLE IF NOT EXISTS entries (
    habit_id INTEGER NOT NULL REFERENCES habits(id),
    day TEXT NOT NULL,
    PRIMARY KEY (habit_id, day)
);
"""

# Kolumny dodane po pierwszej wersji schematu. Wartości domyślne zachowują sens starych nawyków.
ADDED_COLUMNS = {
    "weekdays": "ALTER TABLE habits ADD COLUMN weekdays TEXT NOT NULL DEFAULT '1234567'",
    "ink": "ALTER TABLE habits ADD COLUMN ink TEXT NOT NULL DEFAULT 'blue'",
}

SELECT_HABITS = "SELECT id, name, start, weekdays, ink FROM habits"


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
    """Tworzy tabele albo uzupełnia starszą bazę o brakujące kolumny, bez utraty danych."""
    with connect(path) as conn:
        conn.executescript(SCHEMA)
    with transaction(path) as conn:
        existing = {column[1] for column in conn.execute("PRAGMA table_info(habits)")}
        for column, statement in ADDED_COLUMNS.items():
            if column not in existing:
                conn.execute(statement)


def to_habit(row: tuple[int, str, str, str, str]) -> Habit:
    habit_id, name, start, weekdays, ink = row
    schedule = schedule_of(frozenset(map(int, weekdays)))
    return Habit(habit_id, name, date.fromisoformat(start), schedule, Ink(ink))


def to_row(new: NewHabit) -> tuple[str, str, str, str]:
    weekdays = "".join(map(str, sorted(weekdays_of(new.schedule))))
    return new.name, new.start.isoformat(), weekdays, new.ink.value


def select_history(conn: sqlite3.Connection, habit_id: int) -> Option[History]:
    row = conn.execute(f"{SELECT_HABITS} WHERE id = ?", (habit_id,)).fetchone()
    if row is None:
        return Nothing()
    days = conn.execute("SELECT day FROM entries WHERE habit_id = ?", (habit_id,))
    return Some(History(to_habit(row), frozenset(date.fromisoformat(day) for (day,) in days)))


def insert_entry(conn: sqlite3.Connection, entry: Entry) -> Result[Entry]:
    inserted = conn.execute(
        "INSERT INTO entries (habit_id, day) VALUES (?, ?) ON CONFLICT DO NOTHING",
        (entry.habit_id, entry.day.isoformat()),
    ).rowcount
    return Ok(entry) if inserted else Err(EntryAlreadyExists(entry))


def add_habit(path: Path, new: NewHabit) -> Habit:
    with transaction(path) as conn:
        cursor = conn.execute(
            "INSERT INTO habits (name, start, weekdays, ink) VALUES (?, ?, ?, ?)", to_row(new)
        )
        return Habit(cursor.lastrowid, new.name, new.start, new.schedule, new.ink)


def update_habit(path: Path, habit_id: int, draft: HabitDraft, today: date) -> Result[Habit]:
    def save(new: NewHabit) -> Result[Habit]:
        conn.execute(
            "UPDATE habits SET name = ?, start = ?, weekdays = ?, ink = ? WHERE id = ?",
            (*to_row(new), habit_id),
        )
        return Ok(Habit(habit_id, new.name, new.start, new.schedule, new.ink))

    with transaction(path) as conn:
        history = require_history(habit_id, select_history(conn, habit_id))
        valid = bind(history, lambda found: validate_habit(draft, today, found.days))
        return bind(valid, save)


def list_habits(path: Path) -> tuple[Habit, ...]:
    with connect(path) as conn:
        return tuple(map(to_habit, conn.execute(f"{SELECT_HABITS} ORDER BY id")))


def find_history(path: Path, habit_id: int) -> Option[History]:
    """Czyta nawyk i wpisy z jednej migawki, więc równoczesne usunięcie nie rozdzieli danych."""
    with connect(path) as conn:
        conn.execute("BEGIN")
        return select_history(conn, habit_id)


def delete_habit(path: Path, habit_id: int) -> Result[Habit]:
    with transaction(path) as conn:
        history = require_history(habit_id, select_history(conn, habit_id))
        conn.execute("DELETE FROM entries WHERE habit_id = ?", (habit_id,))
        conn.execute("DELETE FROM habits WHERE id = ?", (habit_id,))
        return bind(history, lambda found: Ok(found.habit))


def add_entry(path: Path, habit_id: int, day: date, today: date) -> Result[Entry]:
    with transaction(path) as conn:
        history = require_history(habit_id, select_history(conn, habit_id))
        entry = bind(history, lambda found: validate_day(found.habit, day, today))
        return bind(entry, lambda valid: insert_entry(conn, valid))


def delete_entry(path: Path, entry: Entry) -> Result[Entry]:
    with transaction(path) as conn:
        deleted = conn.execute(
            "DELETE FROM entries WHERE habit_id = ? AND day = ?",
            (entry.habit_id, entry.day.isoformat()),
        ).rowcount
        return Ok(entry) if deleted else Err(EntryNotFound(entry))
