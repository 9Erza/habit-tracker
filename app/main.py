"""Powłoka: HTTP, zegar, logowanie i zamiana wyników rdzenia na odpowiedzi."""

import logging
import mimetypes
import re
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import partial
from pathlib import Path as FilePath
from time import perf_counter
from typing import Annotated

from fastapi import Depends, FastAPI, Path, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.sse import EventSourceResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AfterValidator, BaseModel, BeforeValidator, Field

from app import db
from app.core import (
    EVERY_DAY,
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
    HabitDraft,
    HabitNotFound,
    History,
    Ink,
    MonthCount,
    NameTooLong,
    NoStreak,
    NoWeekdays,
    Ok,
    Option,
    Result,
    Some,
    StartAfterEntry,
    StartInFuture,
    Streak,
    Summary,
    WeekCount,
    monthly_counts,
    require_history,
    summarize,
    validate_habit,
    weekdays_of,
    weekly_counts,
)

logger = logging.getLogger("uvicorn.error")

STATIC = FilePath(__file__).parent / "static"
# Bez tego przeglądarka mogłaby po aktualizacji mieszać stare i nowe pliki interfejsu.
REVALIDATE = {"Cache-Control": "no-cache"}

# Rejestr Windows potrafi przypisać .js typ text/plain, a wtedy przeglądarka odrzuca moduły.
mimetypes.add_type("text/javascript", ".js")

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
    weekdays: frozenset[Annotated[int, Field(strict=True, ge=1, le=7)]] = EVERY_DAY
    ink: Ink = Ink.BLUE


class EntryIn(BaseModel):
    day: IsoDate


class HabitOut(BaseModel):
    id: int
    name: str
    start: date
    weekdays: list[int]
    ink: Ink


class SummaryOut(BaseModel):
    habit: HabitOut
    scheduled_today: bool
    done_today: bool
    streak_length: int
    streak_since: date | None
    longest_streak: int
    total: int


class TodayOut(BaseModel):
    today: date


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
        case StartAfterEntry(start, first_entry):
            return f"Data startu {start} jest późniejsza niż pierwsze wykonanie {first_entry}."
        case NoWeekdays():
            return "Wybierz co najmniej jeden dzień tygodnia."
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


def to_draft(body: HabitIn) -> HabitDraft:
    return HabitDraft(body.name, body.start, body.weekdays, body.ink)


def to_habit_out(habit: Habit) -> HabitOut:
    return HabitOut(
        id=habit.id,
        name=habit.name,
        start=habit.start,
        weekdays=sorted(weekdays_of(habit.schedule)),
        ink=habit.ink,
    )


def length_and_start(streak: Streak) -> tuple[int, date | None]:
    match streak:
        case DayRun() as run:
            return run.length, run.since
        case NoStreak():
            return 0, None


def to_summary_out(summary: Summary) -> SummaryOut:
    streak_length, streak_since = length_and_start(summary.current)
    longest_streak, _ = length_and_start(summary.longest)
    return SummaryOut(
        habit=to_habit_out(summary.habit),
        scheduled_today=summary.scheduled_today,
        done_today=summary.done_today,
        streak_length=streak_length,
        streak_since=streak_since,
        longest_streak=longest_streak,
        total=summary.total,
    )


def summarize_all(
    habits: tuple[Habit, ...], find_history: Callable[[int], Option[History]], today: date
) -> tuple[Summary, ...]:
    """Każda historia jest czytana w osobnym zadaniu. Nawyk usunięty w międzyczasie jest pomijany."""
    with ThreadPoolExecutor(max_workers=4) as pool:
        found = tuple(pool.map(lambda habit: find_history(habit.id), habits))
    return tuple(summarize(option.value, today) for option in found if isinstance(option, Some))


class Assets(StaticFiles):
    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers.update(REVALIDATE)
        return response


def create_app(
    db_path: FilePath = FilePath("habits.db"), today: Callable[[], date] = date.today
) -> FastAPI:
    db.create_schema(db_path)

    app = FastAPI(title="Habit Tracker", version="0.1.0")
    app.middleware("http")(log_request)
    app.add_exception_handler(DomainFailure, on_domain_failure)
    app.add_exception_handler(RequestValidationError, on_invalid_format)

    app.mount("/static", Assets(directory=STATIC))

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC / "index.html", headers=REVALIDATE)

    def existing_history(habit_id: HabitId) -> History:
        return unwrap(require_history(habit_id, db.find_history(db_path, habit_id)))

    ExistingHistory = Annotated[History, Depends(existing_history)]

    @app.get("/api/today")
    def get_today() -> TodayOut:
        return TodayOut(today=today())

    @app.post("/api/habits", status_code=201, responses=errors_doc(422))
    def create_habit(body: HabitIn) -> HabitOut:
        new = unwrap(validate_habit(to_draft(body), today()))
        return to_habit_out(db.add_habit(db_path, new))

    @app.get("/api/habits")
    def list_habits() -> list[HabitOut]:
        return list(map(to_habit_out, db.list_habits(db_path)))

    @app.get("/api/habits/{habit_id}", responses=errors_doc(404, 422))
    def get_habit(history: ExistingHistory) -> HabitOut:
        return to_habit_out(history.habit)

    @app.put("/api/habits/{habit_id}", responses=errors_doc(404, 422))
    def edit_habit(habit_id: HabitId, body: HabitIn) -> HabitOut:
        return to_habit_out(unwrap(db.update_habit(db_path, habit_id, to_draft(body), today())))

    @app.delete("/api/habits/{habit_id}", responses=errors_doc(404, 422))
    def delete_habit(habit_id: HabitId) -> HabitOut:
        return to_habit_out(unwrap(db.delete_habit(db_path, habit_id)))

    @app.post(
        "/api/habits/{habit_id}/entries", status_code=201, responses=errors_doc(404, 409, 422)
    )
    def mark_day(habit_id: HabitId, body: EntryIn) -> Entry:
        return unwrap(db.add_entry(db_path, habit_id, body.day, today()))

    @app.delete("/api/habits/{habit_id}/entries/{day}", responses=errors_doc(404, 422))
    def unmark_day(history: ExistingHistory, day: IsoDate) -> Entry:
        return unwrap(db.delete_entry(db_path, Entry(history.habit.id, day)))

    @app.get("/api/habits/{habit_id}/summary", responses=errors_doc(404, 422))
    def get_summary(history: ExistingHistory) -> SummaryOut:
        return to_summary_out(summarize(history, today()))

    @app.get("/api/habits/{habit_id}/months", responses=errors_doc(404, 422))
    def get_months(history: ExistingHistory) -> tuple[MonthCount, ...]:
        return monthly_counts(history.days)

    @app.get("/api/summary")
    def get_all_summaries() -> list[SummaryOut]:
        reference_day = today()
        habits = db.list_habits(db_path)
        summaries = summarize_all(habits, partial(db.find_history, db_path), reference_day)
        return list(map(to_summary_out, summaries))

    @app.get(
        "/api/habits/{habit_id}/entries",
        response_class=EventSourceResponse,
        responses=errors_doc(404, 422),
    )
    def stream_entries(history: ExistingHistory) -> Iterator[Entry]:
        yield from (Entry(history.habit.id, day) for day in sorted(history.days))

    @app.get(
        "/api/habits/{habit_id}/weeks",
        response_class=EventSourceResponse,
        responses=errors_doc(404, 422),
    )
    def stream_weeks(history: ExistingHistory) -> Iterator[WeekCount]:
        yield from weekly_counts(history.days)

    return app
