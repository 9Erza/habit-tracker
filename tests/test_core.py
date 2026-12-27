from dataclasses import FrozenInstanceError
from datetime import date

import pytest

from app.core import (
    BlankName,
    Daily,
    DayBeforeStart,
    DayInFuture,
    DayRun,
    Entry,
    Err,
    Habit,
    HabitDraft,
    HabitNotFound,
    History,
    Ink,
    MonthCount,
    NameTooLong,
    NewHabit,
    NoStreak,
    Nothing,
    NoWeekdays,
    Ok,
    OnWeekdays,
    Some,
    StartAfterEntry,
    StartInFuture,
    Summary,
    WeekCount,
    bind,
    current_streak,
    longest_streak,
    monthly_counts,
    require_history,
    schedule_of,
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
    assert validate_habit(HabitDraft("  Czytanie ", TODAY), TODAY) == Ok(NewHabit("Czytanie", TODAY))


def test_validation_collects_all_errors():
    draft = HabitDraft("   ", TOMORROW, frozenset())

    assert validate_habit(draft, TODAY) == Err(
        BlankName(), (StartInFuture(TOMORROW), NoWeekdays())
    )


def test_edited_start_cannot_skip_existing_entries():
    days = frozenset({YESTERDAY, TODAY})

    assert validate_habit(HabitDraft("Czytanie", TODAY), TODAY, days) == Err(
        StartAfterEntry(TODAY, YESTERDAY)
    )
    assert validate_habit(HabitDraft("Czytanie", YESTERDAY), TODAY, days) == Ok(
        NewHabit("Czytanie", YESTERDAY)
    )


def test_schedule_is_daily_only_for_the_whole_week():
    assert schedule_of(frozenset(range(1, 8))) == Daily()
    assert schedule_of(frozenset({1, 3})) == OnWeekdays(frozenset({1, 3}))


def test_name_length_limit():
    assert validate_habit(HabitDraft("x" * 60, TODAY), TODAY) == Ok(NewHabit("x" * 60, TODAY))
    assert validate_habit(HabitDraft("x" * 61, TODAY), TODAY) == Err(NameTooLong(61))


def test_day_must_be_between_start_and_today():
    before = date(2026, 12, 31)

    assert validate_day(HABIT, HABIT.start, TODAY) == Ok(Entry(1, HABIT.start))
    assert validate_day(HABIT, TODAY, TODAY) == Ok(Entry(1, TODAY))
    assert validate_day(HABIT, before, TODAY) == Err(DayBeforeStart(before, HABIT.start))
    assert validate_day(HABIT, TOMORROW, TODAY) == Err(DayInFuture(TOMORROW))


def test_missing_habit_becomes_error():
    history = History(HABIT, frozenset())

    assert require_history(1, Some(history)) == Ok(history)
    assert require_history(7, Nothing()) == Err(HabitNotFound(7))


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
    assert current_streak(Daily(), frozenset(days), TODAY) == expected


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
    assert current_streak(Daily(), frozenset(days), today) == expected


def test_days_after_today_do_not_count_to_streak():
    assert current_streak(Daily(), frozenset({TODAY, TOMORROW}), TODAY) == DayRun(TODAY)


def test_streak_crosses_year_boundary():
    days = frozenset({date(2026, 12, 30), date(2026, 12, 31), date(2027, 1, 1)})

    assert current_streak(Daily(), days, date(2027, 1, 1)) == DayRun(
        date(2026, 12, 30), (date(2026, 12, 31), date(2027, 1, 1))
    )


# 4 stycznia 2027 to poniedziałek, więc MONDAYS_THURSDAYS to 28.12, 31.12, 4.01, 7.01 i dalej.
MONDAYS_THURSDAYS = OnWeekdays(frozenset({1, 4}))
DEC_28, DEC_31, JAN_4 = date(2026, 12, 28), date(2026, 12, 31), date(2027, 1, 4)


@pytest.mark.parametrize(
    ("days", "today", "expected"),
    [
        # Dni wolne między planowanymi nie przerywają serii.
        ({DEC_28, DEC_31, JAN_4}, JAN_4, DayRun(DEC_28, (DEC_31, JAN_4))),
        ({DEC_28, DEC_31}, date(2027, 1, 3), DayRun(DEC_28, (DEC_31,))),
        # Planowany dzień jeszcze trwa.
        ({DEC_28, DEC_31}, JAN_4, DayRun(DEC_28, (DEC_31,))),
        # Pominięty poniedziałek przerywa serię już we wtorek.
        ({DEC_28, DEC_31}, date(2027, 1, 5), NoStreak()),
        # Wykonanie w dniu wolnym nie zastępuje planowanego.
        ({DEC_28, DEC_31, date(2027, 1, 5)}, date(2027, 1, 5), NoStreak()),
    ],
)
def test_streak_follows_the_schedule(days, today, expected):
    assert current_streak(MONDAYS_THURSDAYS, frozenset(days), today) == expected


def test_longest_streak():
    days = frozenset(date(2027, 1, n) for n in (1, 2, 3, 5))

    assert longest_streak(Daily(), days).length == 3
    assert longest_streak(Daily(), frozenset()) == NoStreak()


def test_monthly_counts():
    days = frozenset({date(2027, 1, 31), date(2026, 12, 31), date(2027, 1, 1)})

    assert monthly_counts(days) == (MonthCount(2026, 12, 1), MonthCount(2027, 1, 2))
    assert monthly_counts(frozenset()) == ()


def test_weekly_counts_of_empty_history():
    assert tuple(weekly_counts(frozenset())) == ()


def test_weekly_counts_use_iso_year():
    # 1–3 stycznia 2027 należą do tygodnia 53 roku 2026.
    days = frozenset({date(2027, 1, 4), date(2027, 1, 1), date(2026, 12, 31)})

    assert tuple(weekly_counts(days)) == (WeekCount(2026, 53, 2), WeekCount(2027, 1, 1))


def test_summary_combines_all_statistics():
    days = frozenset({date(2027, 1, 1), YESTERDAY, TODAY})
    run = DayRun(YESTERDAY, (TODAY,))

    assert summarize(History(HABIT, days), TODAY) == Summary(
        HABIT, scheduled_today=True, done_today=True, current=run, longest=run, total=3
    )


@pytest.mark.parametrize(("days", "done"), [(set(), False), ({YESTERDAY}, False), ({TODAY}, True)])
def test_done_today_is_independent_from_streak(days, done):
    assert summarize(History(HABIT, frozenset(days)), TODAY).done_today is done


def test_day_off_is_reported():
    habit = Habit(1, "Basen", date(2027, 1, 1), MONDAYS_THURSDAYS, Ink.TEAL)

    assert not summarize(History(habit, frozenset()), TODAY).scheduled_today
