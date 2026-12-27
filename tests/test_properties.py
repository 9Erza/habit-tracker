from datetime import date, timedelta

from hypothesis import given
from hypothesis import strategies as st

from app.core import (
    DayRun,
    NewHabit,
    NoStreak,
    Ok,
    current_streak,
    validate_habit,
    weekly_counts,
)

TODAY = date(2027, 1, 5)


def day_ago(n: int) -> date:
    return TODAY - timedelta(days=n)


def days_ago(min_value: int):
    return st.frozensets(st.integers(min_value, 1000).map(day_ago))


@given(st.integers(0, 365), st.integers(0, 1), st.data())
def test_streak_has_exactly_the_length_before_the_gap(length, last, data):
    streak = frozenset(day_ago(last + n) for n in range(length))
    # Dzień last + length to luka. Przy pustej serii wolne muszą być dziś i wczoraj.
    older = data.draw(days_ago(max(last + length + 1, 2)))

    result = current_streak(streak | older, TODAY)
    if length == 0:
        assert result == NoStreak()
    else:
        assert (result.length, result.since) == (length, min(streak))


@given(days_ago(1))
def test_marking_today_extends_streak_by_one(past):
    def length(days):
        match current_streak(days, TODAY):
            case DayRun() as run:
                return run.length
            case NoStreak():
                return 0

    assert length(past | {TODAY}) == length(past) + 1


@given(st.frozensets(st.dates()))
def test_weekly_counts_keep_every_day_in_order(days):
    weeks = tuple(weekly_counts(days))
    keys = [(w.year, w.week) for w in weeks]

    assert sum(w.count for w in weeks) == len(days)
    assert keys == sorted(set(keys))
    assert all(1 <= w.count <= 7 for w in weeks)


@given(st.text(max_size=60).filter(str.strip), st.dates(max_value=TODAY))
def test_every_valid_habit_is_accepted_with_trimmed_name(name, start):
    assert validate_habit(name, start, TODAY) == Ok(NewHabit(name.strip(), start))
