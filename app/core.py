"""Funkcyjny rdzeń: niemutowalne typy i czyste reguły, bez HTTP, bazy i zegara."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date
from itertools import groupby

NAME_LIMIT = 60


# Typy produktowe


@dataclass(frozen=True, slots=True)
class NewHabit:
    name: str
    start: date


@dataclass(frozen=True, slots=True)
class Habit:
    id: int
    name: str
    start: date


@dataclass(frozen=True, slots=True)
class Entry:
    habit_id: int
    day: date


@dataclass(frozen=True, slots=True)
class WeekCount:
    year: int
    week: int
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
    streak: Streak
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


def start_errors(start: date, today: date) -> tuple[DomainError, ...]:
    return (StartInFuture(start),) if start > today else ()


def validate_habit(name: str, start: date, today: date) -> Result[NewHabit]:
    """Zbiera błędy nazwy i daty zamiast kończyć na pierwszym."""
    trimmed = name.strip()
    match name_errors(trimmed) + start_errors(start, today):
        case (first, *rest):
            return Err(first, tuple(rest))
        case _:
            return Ok(NewHabit(trimmed, start))


def validate_day(habit: Habit, day: date, today: date) -> Result[Entry]:
    if day < habit.start:
        return Err(DayBeforeStart(day, habit.start))
    if day > today:
        return Err(DayInFuture(day))
    return Ok(Entry(habit.id, day))


def require_habit(habit_id: int, found: Option[Habit]) -> Result[Habit]:
    match found:
        case Some(habit):
            return Ok(habit)
        case Nothing():
            return Err(HabitNotFound(habit_id))


# Statystyki


def day_runs(days: frozenset[date]) -> tuple[DayRun, ...]:
    """Dzieli dni na serie: w ciągu kolejnych dni różnica numeru dnia i pozycji jest stała."""
    numbered = enumerate(sorted(days))
    groups = groupby(numbered, key=lambda pair: pair[1].toordinal() - pair[0])
    runs = (tuple(day for _, day in group) for _, group in groups)
    return tuple(DayRun(first, tuple(rest)) for first, *rest in runs)


def current_streak(days: frozenset[date], today: date) -> Streak:
    """Ostatnia seria, o ile kończy się dziś albo wczoraj. Trwający dzień jej nie zeruje."""
    match day_runs(frozenset(day for day in days if day <= today)):
        case (*_, last) if (today - last.until).days <= 1:
            return last
        case _:
            return NoStreak()


def weekly_counts(days: frozenset[date]) -> Iterator[WeekCount]:
    """Leniwie grupuje dni według roku i tygodnia ISO, od najstarszego."""
    weeks = (day.isocalendar()[:2] for day in sorted(days))
    return (
        WeekCount(year, week, sum(1 for _ in group))
        for (year, week), group in groupby(weeks)
    )


def summarize(habit: Habit, days: frozenset[date], today: date) -> Summary:
    return Summary(habit, current_streak(days, today), len(days))
