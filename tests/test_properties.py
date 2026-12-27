from datetime import date, timedelta

from hypothesis import given
from hypothesis import strategies as st

from app.core import (
    Daily,
    HabitDraft,
    NewHabit,
    NoStreak,
    Ok,
    OnWeekdays,
    current_streak,
    day_runs,
    is_scheduled,
    longest_streak,
    monthly_counts,
    validate_habit,
    weekly_counts,
)

TODAY = date(2027, 1, 5)

weekdays = st.frozensets(st.integers(1, 7), min_size=1)
schedules = st.just(Daily()) | weekdays.map(OnWeekdays)


def day_ago(n: int) -> date:
    return TODAY - timedelta(days=n)


def days_ago(min_value: int):
    return st.frozensets(st.integers(min_value, 1000).map(day_ago))


def length(streak) -> int:
    return 0 if streak == NoStreak() else streak.length


@given(st.integers(0, 365), st.integers(0, 1), st.data())
def test_streak_has_exactly_the_length_before_the_gap(expected, last, data):
    streak = frozenset(day_ago(last + n) for n in range(expected))
    # Dzień last + expected to luka. Przy pustej serii wolne muszą być dziś i wczoraj.
    older = data.draw(days_ago(max(last + expected + 1, 2)))

    result = current_streak(Daily(), streak | older, TODAY)

    assert length(result) == expected
    assert expected == 0 or result.since == min(streak)


@given(schedules, days_ago(1))
def test_marking_today_extends_streak_by_one_on_scheduled_days(schedule, past):
    before = length(current_streak(schedule, past, TODAY))
    after = length(current_streak(schedule, past | {TODAY}, TODAY))

    assert after - before == (1 if is_scheduled(schedule, TODAY) else 0)


@given(schedules, st.integers(0, 400), st.integers(0, 400))
def test_completing_every_scheduled_day_gives_one_unbroken_run(schedule, first, count):
    days = frozenset(day_ago(first + n) for n in range(count))
    planned = tuple(sorted(day for day in days if is_scheduled(schedule, day)))

    runs = day_runs(schedule, days)

    assert len(runs) == (1 if planned else 0)
    assert length(longest_streak(schedule, days)) == len(planned)


@given(schedules, days_ago(0))
def test_runs_split_scheduled_days_without_loss(schedule, days):
    runs = day_runs(schedule, days)
    in_runs = [day for run in runs for day in (run.since, *run.next_days)]

    assert in_runs == sorted(day for day in days if is_scheduled(schedule, day))
    assert length(current_streak(schedule, days, TODAY)) <= length(longest_streak(schedule, days))


@given(days_ago(0))
def test_daily_schedule_equals_all_weekdays(days):
    all_weekdays = OnWeekdays(frozenset(range(1, 8)))

    assert day_runs(Daily(), days) == day_runs(all_weekdays, days)


@given(st.frozensets(st.dates()))
def test_weekly_and_monthly_counts_keep_every_day_in_order(days):
    weeks = tuple(weekly_counts(days))
    months = monthly_counts(days)
    week_keys = [(w.year, w.week) for w in weeks]
    month_keys = [(m.year, m.month) for m in months]

    assert sum(w.count for w in weeks) == sum(m.count for m in months) == len(days)
    assert week_keys == sorted(set(week_keys))
    assert month_keys == sorted(set(month_keys))
    assert all(1 <= w.count <= 7 for w in weeks)


@given(st.text(max_size=60).filter(str.strip), st.dates(max_value=TODAY))
def test_every_valid_habit_is_accepted_with_trimmed_name(name, start):
    assert validate_habit(HabitDraft(name, start), TODAY) == Ok(NewHabit(name.strip(), start))
