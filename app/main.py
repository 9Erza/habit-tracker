"""Powłoka: HTTP, zegar, logowanie i zamiana wyników rdzenia na odpowiedzi."""

import logging
import re
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path as FilePath
from time import perf_counter
from typing import Annotated

from fastapi import Depends, FastAPI, Path, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.sse import EventSourceResponse
from pydantic import AfterValidator, BaseModel, BeforeValidator

from app import db
from app.core import (
    NAME_LIMIT,
    BlankName,
    DayBeforeStart,
    DayInFuture,
    DayRun,
    DomainError,
    Entry,
    EntryAlreadyExists,
    EntryNotFound,
    Err,
    Habit,
    HabitNotFound,
    NameTooLong,
    NoStreak,
    Ok,
    Result,
    StartInFuture,
    Summary,
    WeekCount,
    require_habit,
    summarize,
    validate_habit,
    weekly_counts,
)

logger = logging.getLogger("uvicorn.error")

# Górna granica to największa liczba całkowita w SQLite.
HabitId = Annotated[int, Path(ge=1, le=2**63 - 1)]


def iso_date_text(value: object) -> object:
    # Pydantic przyjąłby też liczby i znaczniki czasu, np. 0 jako 1970-01-01.
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return value
    raise ValueError("oczekiwano daty w formacie RRRR-MM-DD")


IsoDate = Annotated[date, BeforeValidator(iso_date_text)]


def encodable(text: str) -> str:
    # JSON dopuszcza samotne surogaty, których SQLite nie zapisze. UnicodeEncodeError daje tu 422.
    text.encode()
    return text


class HabitIn(BaseModel):
    name: Annotated[str, AfterValidator(encodable)]
    start: IsoDate


class EntryIn(BaseModel):
    day: IsoDate


class SummaryOut(BaseModel):
    habit: Habit
    streak_length: int
    streak_since: date | None
    total: int


class ErrorOut(BaseModel):
    code: str
    message: str


class ErrorsOut(BaseModel):
    errors: list[ErrorOut]


class DomainFailure(Exception):
    """Przenosi błędy dziedziny do obsługi wyjątków FastAPI. Występuje tylko w tym module."""

    def __init__(self, errors: tuple[DomainError, ...]) -> None:
        self.errors = errors


def unwrap[T](result: Result[T]) -> T:
    match result:
        case Ok(value):
            return value
        case Err() as failure:
            raise DomainFailure(failure.errors)


def status_of(error: DomainError) -> int:
    match error:
        case HabitNotFound() | EntryNotFound():
            return 404
        case EntryAlreadyExists():
            return 409
        case _:
            return 422


def message_of(error: DomainError) -> str:
    match error:
        case BlankName():
            return "Nazwa nie może być pusta."
        case NameTooLong(length):
            return f"Nazwa ma {length} znaków, a limit to {NAME_LIMIT}."
        case StartInFuture(start):
            return f"Data startu {start} jest w przyszłości."
        case DayBeforeStart(day, start):
            return f"Dzień {day} jest przed startem nawyku {start}."
        case DayInFuture(day):
            return f"Dzień {day} jest w przyszłości."
        case HabitNotFound(habit_id):
            return f"Nie ma nawyku {habit_id}."
        case EntryNotFound(entry):
            return f"Nawyk {entry.habit_id} nie ma wpisu z dnia {entry.day}."
        case EntryAlreadyExists(entry):
            return f"Nawyk {entry.habit_id} ma już wpis z dnia {entry.day}."


def error_response(status: int, errors: list[ErrorOut]) -> JSONResponse:
    return JSONResponse(ErrorsOut(errors=errors).model_dump(), status)


def on_domain_failure(_: Request, failure: DomainFailure) -> JSONResponse:
    errors = [ErrorOut(code=type(e).__name__, message=message_of(e)) for e in failure.errors]
    return error_response(status_of(failure.errors[0]), errors)


def on_invalid_format(_: Request, failure: RequestValidationError) -> JSONResponse:
    errors = [
        ErrorOut(code="InvalidFormat", message=f"{'.'.join(map(str, e['loc']))}: {e['msg']}")
        for e in failure.errors()
    ]
    return error_response(422, errors)


def errors_doc(*statuses: int) -> dict:
    """Opis odpowiedzi z błędem w OpenAPI."""
    return {status: {"model": ErrorsOut} for status in statuses}


async def log_request(request: Request, call_next):
    started = perf_counter()
    response = await call_next(request)
    elapsed = (perf_counter() - started) * 1000
    logger.info("%s %s %d %.1f ms", request.method, request.url.path, response.status_code, elapsed)
    return response


def to_summary_out(summary: Summary) -> SummaryOut:
    match summary.streak:
        case DayRun() as run:
            streak_length, streak_since = run.length, run.since
        case NoStreak():
            streak_length, streak_since = 0, None
    return SummaryOut(
        habit=summary.habit,
        streak_length=streak_length,
        streak_since=streak_since,
        total=summary.total,
    )


def summarize_all(
    habits: tuple[Habit, ...], load_days: Callable[[int], frozenset[date]], today: date
) -> tuple[Summary, ...]:
    """Każdy nawyk jest liczony w osobnym zadaniu, które czyta własne dane i zwraca nową wartość."""
    with ThreadPoolExecutor(max_workers=4) as pool:
        return tuple(pool.map(lambda habit: summarize(habit, load_days(habit.id), today), habits))


def create_app(
    db_path: FilePath = FilePath("habits.db"), today: Callable[[], date] = date.today
) -> FastAPI:
    db.create_schema(db_path)

    app = FastAPI(title="Habit Tracker", version="0.1.0")
    app.middleware("http")(log_request)
    app.add_exception_handler(DomainFailure, on_domain_failure)
    app.add_exception_handler(RequestValidationError, on_invalid_format)

    def existing_habit(habit_id: HabitId) -> Habit:
        return unwrap(require_habit(habit_id, db.find_habit(db_path, habit_id)))

    ExistingHabit = Annotated[Habit, Depends(existing_habit)]

    def history(habit: ExistingHabit) -> frozenset[date]:
        return db.load_days(db_path, habit.id)

    History = Annotated[frozenset[date], Depends(history)]

    @app.post("/api/habits", status_code=201, responses=errors_doc(422))
    def create_habit(body: HabitIn) -> Habit:
        return db.add_habit(db_path, unwrap(validate_habit(body.name, body.start, today())))

    @app.get("/api/habits")
    def list_habits() -> tuple[Habit, ...]:
        return db.list_habits(db_path)

    @app.get("/api/habits/{habit_id}", responses=errors_doc(404, 422))
    def get_habit(habit: ExistingHabit) -> Habit:
        return habit

    @app.delete("/api/habits/{habit_id}", responses=errors_doc(404, 422))
    def delete_habit(habit_id: HabitId) -> Habit:
        return unwrap(db.delete_habit(db_path, habit_id))

    @app.post(
        "/api/habits/{habit_id}/entries", status_code=201, responses=errors_doc(404, 409, 422)
    )
    def mark_day(habit_id: HabitId, body: EntryIn) -> Entry:
        return unwrap(db.add_entry(db_path, habit_id, body.day, today()))

    @app.delete("/api/habits/{habit_id}/entries/{day}", responses=errors_doc(404, 422))
    def unmark_day(habit: ExistingHabit, day: IsoDate) -> Entry:
        return unwrap(db.delete_entry(db_path, Entry(habit.id, day)))

    @app.get("/api/habits/{habit_id}/summary", responses=errors_doc(404, 422))
    def get_summary(habit: ExistingHabit, days: History) -> SummaryOut:
        return to_summary_out(summarize(habit, days, today()))

    @app.get("/api/summary")
    def get_all_summaries() -> list[SummaryOut]:
        reference_day = today()
        summaries = summarize_all(
            db.list_habits(db_path), lambda habit_id: db.load_days(db_path, habit_id), reference_day
        )
        return list(map(to_summary_out, summaries))

    @app.get(
        "/api/habits/{habit_id}/entries",
        response_class=EventSourceResponse,
        responses=errors_doc(404, 422),
    )
    def stream_entries(habit: ExistingHabit, days: History) -> Iterator[Entry]:
        yield from (Entry(habit.id, day) for day in sorted(days))

    @app.get(
        "/api/habits/{habit_id}/weeks",
        response_class=EventSourceResponse,
        responses=errors_doc(404, 422),
    )
    def stream_weeks(days: History) -> Iterator[WeekCount]:
        yield from weekly_counts(days)

    return app
