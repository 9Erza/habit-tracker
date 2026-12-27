"""Funkcyjny rdzeń: niemutowalne typy i czyste reguły, bez HTTP, bazy i zegara."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from itertools import groupby

NAME_LIMIT = 60


# Harmonogram: codziennie albo w wybrane dni tygodnia (ISO: 1 to poniedziałek, 7 to niedziela)

EVERY_DAY = frozenset(range(1, 8))


@dataclass(frozen=True, slots=True)
class Daily:
    pass


@dataclass(frozen=True, slots=True)
class OnWeekdays:
    days: frozenset[int]


type Schedule = Daily | OnWeekdays


class Ink(StrEnum):
    BLUE = "blue"
    RED = "red"
    GREEN = "green"
    VIOLET = "violet"
    ORANGE = "orange"
    TEAL = "teal"


# Typy produktowe


@dataclass(frozen=True, slots=True)
class HabitDraft:
    """Dane z formularza przed walidacją."""

    name: str
    start: date
    weekdays: frozenset[int] = EVERY_DAY
    ink: Ink = Ink.BLUE


@dataclass(frozen=True, slots=True)
class NewHabit:
    name: str
    start: date
    schedule: Schedule = Daily()
    ink: Ink = Ink.BLUE


@dataclass(frozen=True, slots=True)
class Habit:
    id: int
    name: str
    start: date
    schedule: Schedule = Daily()
    ink: Ink = Ink.BLUE


@dataclass(frozen=True, slots=True)
class Entry:
    habit_id: int
    day: date


@dataclass(frozen=True, slots=True)
class History:
    """Nawyk razem ze wszystkimi dniami wykonania."""

    habit: Habit
    days: frozenset[date]


@dataclass(frozen=True, slots=True)
class WeekCount:
    year: int
    week: int
    count: int


@dataclass(frozen=True, slots=True)
class MonthCount:
    year: int
    month: int
    count: int


# Seria: brak serii nie ma dni, a istniejąca zawsze ma pierwszy dzień, więc jej długość jest dodatnia


@dataclass(frozen=True, slots=True)
class NoStreak:
    pass


@dataclass(frozen=True, slots=True)
class DayRun:
    since: date
    next_days: tuple[date, ...] = ()

    @property
    def length(self) -> int:
        return 1 + len(self.next_days)

    @property
    def until(self) -> date:
        return self.next_days[-1] if self.next_days else self.since


type Streak = NoStreak | DayRun


@dataclass(frozen=True, slots=True)
class Summary:
    habit: Habit
    scheduled_today: bool
    done_today: bool
    current: Streak
    longest: Streak
    total: int


# Błędy dziedziny


@dataclass(frozen=True, slots=True)
class BlankName:
    pass


@dataclass(frozen=True, slots=True)
class NameTooLong:
    length: int


@dataclass(frozen=True, slots=True)
class StartInFuture:
    start: date


@dataclass(frozen=True, slots=True)
class StartAfterEntry:
    start: date
    first_entry: date


@dataclass(frozen=True, slots=True)
class NoWeekdays:
    pass


@dataclass(frozen=True, slots=True)
class DayBeforeStart:
    day: date
    start: date


@dataclass(frozen=True, slots=True)
class DayInFuture:
    day: date


@dataclass(frozen=True, slots=True)
class HabitNotFound:
    habit_id: int


@dataclass(frozen=True, slots=True)
class EntryNotFound:
    entry: Entry


@dataclass(frozen=True, slots=True)
class EntryAlreadyExists:
    entry: Entry


type DomainError = (
    BlankName
    | NameTooLong
    | StartInFuture
    | StartAfterEntry
    | NoWeekdays
    | DayBeforeStart
    | DayInFuture
    | HabitNotFound
    | EntryNotFound
    | EntryAlreadyExists
)


# Jawny brak wartości i wynik operacji


@dataclass(frozen=True, slots=True)
class Some[T]:
    value: T


@dataclass(frozen=True, slots=True)
class Nothing:
    pass


type Option[T] = Some[T] | Nothing


@dataclass(frozen=True, slots=True)
class Ok[T]:
    value: T


@dataclass(frozen=True, slots=True)
class Err:
    first: DomainError
    rest: tuple[DomainError, ...] = ()

    @property
    def errors(self) -> tuple[DomainError, ...]:
        return (self.first, *self.rest)


type Result[T] = Ok[T] | Err


def bind[A, B](result: Result[A], step: Callable[[A], Result[B]]) -> Result[B]:
    """Wykonuje kolejny krok tylko po sukcesie poprzedniego."""
    match result:
        case Ok(value):
            return step(value)
        case Err():
            return result


# Walidacja


def name_errors(name: str) -> tuple[DomainError, ...]:
    if not name:
        return (BlankName(),)
    if len(name) > NAME_LIMIT:
        return (NameTooLong(len(name)),)
    return ()


def start_errors(start: date, today: date, days: frozenset[date]) -> tuple[DomainError, ...]:
    if start > today:
        return (StartInFuture(start),)
    if days and start > min(days):
        return (StartAfterEntry(start, min(days)),)
    return ()


def weekday_errors(weekdays: frozenset[int]) -> tuple[DomainError, ...]:
    return () if weekdays else (NoWeekdays(),)


def schedule_of(weekdays: frozenset[int]) -> Schedule:
    return Daily() if weekdays == EVERY_DAY else OnWeekdays(weekdays)


def weekdays_of(schedule: Schedule) -> frozenset[int]:
    match schedule:
        case Daily():
            return EVERY_DAY
        case OnWeekdays(weekdays):
            return weekdays


def validate_habit(
    draft: HabitDraft, today: date, days: frozenset[date] = frozenset()
) -> Result[NewHabit]:
    """Zbiera błędy wszystkich pól zamiast kończyć na pierwszym.

    Argument days to istniejące wpisy: przy edycji start nie może ich wyprzedzić.
    """
    name = draft.name.strip()
    errors = (
        name_errors(name)
        + start_errors(draft.start, today, days)
        + weekday_errors(draft.weekdays)
    )
    match errors:
        case (first, *rest):
            return Err(first, tuple(rest))
        case _:
            return Ok(NewHabit(name, draft.start, schedule_of(draft.weekdays), draft.ink))


def validate_day(habit: Habit, day: date, today: date) -> Result[Entry]:
    if day < habit.start:
        return Err(DayBeforeStart(day, habit.start))
    if day > today:
        return Err(DayInFuture(day))
    return Ok(Entry(habit.id, day))


def require_history(habit_id: int, found: Option[History]) -> Result[History]:
    match found:
        case Some(history):
            return Ok(history)
        case Nothing():
            return Err(HabitNotFound(habit_id))


# Statystyki


def is_scheduled(schedule: Schedule, day: date) -> bool:
    return day.isoweekday() in weekdays_of(schedule)


def scheduled_until(schedule: Schedule, day: date) -> int:
    """Liczba dni harmonogramu od początku kalendarza do podanego dnia włącznie."""
    weekdays = weekdays_of(schedule)
    # Kalendarz zaczyna się w poniedziałek 0001-01-01, więc tygodnie dzielą się równo.
    full_weeks, days_after_monday = divmod(day.toordinal() - 1, 7)
    return full_weeks * len(weekdays) + sum(n <= days_after_monday + 1 for n in weekdays)


def day_runs(schedule: Schedule, days: frozenset[date]) -> tuple[DayRun, ...]:
    """Dzieli wykonania na serie dni harmonogramu bez przerw.

    W jednej serii numer dnia w harmonogramie rośnie tak samo jak pozycja na liście,
    więc ich różnica jest stała. Wykonania poza harmonogramem nie wpływają na serie.
    """
    planned = sorted(day for day in days if is_scheduled(schedule, day))
    groups = groupby(
        enumerate(planned), key=lambda pair: scheduled_until(schedule, pair[1]) - pair[0]
    )
    runs = (tuple(day for _, day in group) for _, group in groups)
    return tuple(DayRun(first, tuple(rest)) for first, *rest in runs)


def current_streak(schedule: Schedule, days: frozenset[date], today: date) -> Streak:
    """Ostatnia seria, jeśli nie pominięto po niej żadnego dnia. Trwający dzień jej nie zeruje."""
    match day_runs(schedule, frozenset(day for day in days if day <= today)):
        case (*_, last):
            unmarked = scheduled_until(schedule, today) - scheduled_until(schedule, last.until)
            still_open = 1 if is_scheduled(schedule, today) else 0
            return last if unmarked <= still_open else NoStreak()
        case _:
            return NoStreak()


def longest_streak(schedule: Schedule, days: frozenset[date]) -> Streak:
    return max(day_runs(schedule, days), key=lambda run: run.length, default=NoStreak())


def weekly_counts(days: frozenset[date]) -> Iterator[WeekCount]:
    """Leniwie grupuje dni według roku i tygodnia ISO, od najstarszego."""
    weeks = (day.isocalendar()[:2] for day in sorted(days))
    return (
        WeekCount(year, week, sum(1 for _ in group))
        for (year, week), group in groupby(weeks)
    )


def monthly_counts(days: frozenset[date]) -> tuple[MonthCount, ...]:
    months = groupby(sorted(days), key=lambda day: (day.year, day.month))
    return tuple(MonthCount(year, month, len(tuple(group))) for (year, month), group in months)


def summarize(history: History, today: date) -> Summary:
    habit, days = history.habit, history.days
    return Summary(
        habit,
        scheduled_today=is_scheduled(habit.schedule, today),
        done_today=today in days,
        current=current_streak(habit.schedule, days, today),
        longest=longest_streak(habit.schedule, days),
        total=len(days),
    )
