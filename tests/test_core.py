from dataclasses import FrozenInstanceError
from datetime import date

import pytest

from app.core import (
    BlankName,
    DayBeforeStart,
    DayInFuture,
    DayRun,
    Entry,
    Err,
    Habit,
    HabitNotFound,
    NameTooLong,
    NewHabit,
    NoStreak,
    Nothing,
    Ok,
    Some,
    StartInFuture,
    Summary,
    WeekCount,
    bind,
    current_streak,
    require_habit,
    summarize,
    validate_day,
    validate_habit,
    weekly_counts,
)

TODAY = date(2027, 1, 5)
YESTERDAY = date(2027, 1, 4)
TOMORROW = date(2027, 1, 6)
HABIT = Habit(1, "Czytanie", date(2027, 1, 1))


def test_records_are_immutable():
    with pytest.raises(FrozenInstanceError):
        HABIT.name = "Bieganie"


def test_every_run_and_every_failure_is_non_empty():
    assert DayRun(TODAY).length == 1
    assert Err(BlankName()).errors == (BlankName(),)


def test_valid_habit_has_trimmed_name_and_may_start_today():
    assert validate_habit("  Czytanie ", TODAY, TODAY) == Ok(NewHabit("Czytanie", TODAY))


def test_validation_collects_all_errors():
    assert validate_habit("   ", TOMORROW, TODAY) == Err(BlankName(), (StartInFuture(TOMORROW),))


def test_name_length_limit():
    assert validate_habit("x" * 60, TODAY, TODAY) == Ok(NewHabit("x" * 60, TODAY))
    assert validate_habit("x" * 61, TODAY, TODAY) == Err(NameTooLong(61))


def test_day_must_be_between_start_and_today():
    before = date(2026, 12, 31)

    assert validate_day(HABIT, HABIT.start, TODAY) == Ok(Entry(1, HABIT.start))
    assert validate_day(HABIT, TODAY, TODAY) == Ok(Entry(1, TODAY))
    assert validate_day(HABIT, before, TODAY) == Err(DayBeforeStart(before, HABIT.start))
    assert validate_day(HABIT, TOMORROW, TODAY) == Err(DayInFuture(TOMORROW))


def test_missing_habit_becomes_error():
    assert require_habit(1, Some(HABIT)) == Ok(HABIT)
    assert require_habit(7, Nothing()) == Err(HabitNotFound(7))


def test_bind_runs_next_step_only_after_success():
    failure = Err(BlankName())

    assert bind(Ok(2), lambda n: Ok(n + 1)) == Ok(3)
    assert bind(failure, lambda _: pytest.fail("krok nie powinien się wykonać")) == failure


@pytest.mark.parametrize(
    ("days", "expected"),
    [
        (set(), NoStreak()),
        ({TODAY}, DayRun(TODAY)),
        ({YESTERDAY}, DayRun(YESTERDAY)),
        ({date(2027, 1, 3)}, NoStreak()),
        ({date(2027, 1, 2), YESTERDAY, TODAY}, DayRun(YESTERDAY, (TODAY,))),
    ],
)
def test_current_streak(days, expected):
    assert current_streak(frozenset(days), TODAY) == expected


@pytest.mark.parametrize(
    ("days", "today", "expected"),
    [
        (set(), date.min, NoStreak()),
        ({date.min}, date.min, DayRun(date.min)),
        ({date.min}, date(1, 1, 2), DayRun(date.min)),
        ({date.min, date(1, 1, 2)}, date(1, 1, 2), DayRun(date.min, (date(1, 1, 2),))),
        ({date.max}, date.max, DayRun(date.max)),
    ],
)
def test_streak_at_calendar_limits(days, today, expected):
    assert current_streak(frozenset(days), today) == expected


def test_days_after_today_do_not_count_to_streak():
    assert current_streak(frozenset({TODAY, TOMORROW}), TODAY) == DayRun(TODAY)


def test_streak_crosses_year_boundary():
    days = frozenset({date(2026, 12, 30), date(2026, 12, 31), date(2027, 1, 1)})

    assert current_streak(days, date(2027, 1, 1)) == DayRun(
        date(2026, 12, 30), (date(2026, 12, 31), date(2027, 1, 1))
    )


def test_weekly_counts_of_empty_history():
    assert tuple(weekly_counts(frozenset())) == ()


def test_weekly_counts_use_iso_year():
    # 1–3 stycznia 2027 należą do tygodnia 53 roku 2026.
    days = frozenset({date(2027, 1, 4), date(2027, 1, 1), date(2026, 12, 31)})

    assert tuple(weekly_counts(days)) == (WeekCount(2026, 53, 2), WeekCount(2027, 1, 1))


def test_summary_combines_streak_and_total():
    days = frozenset({date(2027, 1, 1), YESTERDAY, TODAY})

    assert summarize(HABIT, days, TODAY) == Summary(HABIT, DayRun(YESTERDAY, (TODAY,)), 3)
