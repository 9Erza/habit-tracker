"""Funkcyjny rdzeń: niemutowalne typy i czyste reguły, bez HTTP, bazy i zegara."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import count, groupby, takewhile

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


# Seria: nieaktywna nie ma ani długości, ani daty początku


@dataclass(frozen=True, slots=True)
class NoStreak:
    pass


@dataclass(frozen=True, slots=True)
class ActiveStreak:
    length: int
    since: date

    def __post_init__(self) -> None:
        # Naruszenie to błąd programisty, a nie błąd dziedziny.
        if self.length < 1:
            raise ValueError("Aktywna seria musi mieć dodatnią długość")


type Streak = NoStreak | ActiveStreak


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
    errors: tuple[DomainError, ...]

    def __post_init__(self) -> None:
        if not self.errors:
            raise ValueError("Err musi zawierać co najmniej jeden błąd")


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
    errors = name_errors(trimmed) + start_errors(start, today)
    return Err(errors) if errors else Ok(NewHabit(trimmed, start))


def validate_day(habit: Habit, day: date, today: date) -> Result[Entry]:
    if day < habit.start:
        return Err((DayBeforeStart(day, habit.start),))
    if day > today:
        return Err((DayInFuture(day),))
    return Ok(Entry(habit.id, day))


def require_habit(habit_id: int, found: Option[Habit]) -> Result[Habit]:
    match found:
        case Some(habit):
            return Ok(habit)
        case Nothing():
            return Err((HabitNotFound(habit_id),))


# Statystyki


def current_streak(days: frozenset[date], today: date) -> Streak:
    """Liczy kolejne dni wstecz od dziś albo od wczoraj, jeśli dziś jeszcze nie ma wpisu."""
    last = today if today in days else today - timedelta(days=1)
    backwards = (last - timedelta(days=n) for n in count())
    length = sum(1 for _ in takewhile(days.__contains__, backwards))
    if length == 0:
        return NoStreak()
    return ActiveStreak(length, since=last - timedelta(days=length - 1))


def weekly_counts(days: frozenset[date]) -> Iterator[WeekCount]:
    """Leniwie grupuje dni według roku i tygodnia ISO, od najstarszego."""
    weeks = (day.isocalendar()[:2] for day in sorted(days))
    return (
        WeekCount(year, week, sum(1 for _ in group))
        for (year, week), group in groupby(weeks)
    )


def summarize(habit: Habit, days: frozenset[date], today: date) -> Summary:
    return Summary(habit, current_streak(days, today), len(days))
