import json
import logging
from datetime import date
from threading import Barrier

import anyio
import pytest
from fastapi.testclient import TestClient

from app.core import DayRun, Habit, History, Nothing, Some, Summary
from app.main import create_app, summarize_all

TODAY = date(2027, 1, 5)
HABIT = {"name": "Czytanie", "start": "2027-01-01"}
SAVED = {"id": 1, **HABIT, "weekdays": [1, 2, 3, 4, 5, 6, 7], "ink": "blue"}


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(tmp_path / "test.db", lambda: TODAY))


@pytest.fixture
def habit_url(client):
    habit = client.post("/api/habits", json=HABIT).json()
    return f"/api/habits/{habit['id']}"


def mark(client, habit_url, *days):
    for day in days:
        response = client.post(f"{habit_url}/entries", json={"day": day})
        assert response.status_code == 201


def codes(response):
    return [error["code"] for error in response.json()["errors"]]


def test_docs_are_available(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").json()["info"]["title"] == "Habit Tracker"


def test_interface_is_served_with_its_modules(client):
    page = client.get("/")
    script = client.get("/static/app.js")

    assert page.headers["content-type"].startswith("text/html")
    assert "/static/app.js" in page.text
    assert script.headers["content-type"].startswith("text/javascript")
    assert script.headers["cache-control"] == "no-cache"


def test_create_list_and_get_habit(client):
    assert client.get("/api/habits").json() == []

    created = client.post("/api/habits", json=HABIT)

    assert created.status_code == 201
    assert created.json() == SAVED
    assert client.get("/api/habits").json() == [created.json()]
    assert client.get("/api/habits/1").json() == created.json()


def test_blank_name_and_future_start_are_reported_together(client):
    response = client.post("/api/habits", json={"name": " ", "start": "2027-01-06"})

    assert response.status_code == 422
    assert codes(response) == ["BlankName", "StartInFuture"]
    assert client.get("/api/habits").json() == []


def test_mark_summarize_and_unmark(client, habit_url):
    mark(client, habit_url, "2027-01-02", "2027-01-04", "2027-01-05")
    summary = client.get(f"{habit_url}/summary").json()
    assert summary == {
        "habit": SAVED,
        "scheduled_today": True,
        "done_today": True,
        "streak_length": 2,
        "streak_since": "2027-01-04",
        "longest_streak": 2,
        "total": 3,
    }

    removed = client.delete(f"{habit_url}/entries/2027-01-04")

    assert (removed.status_code, removed.json()) == (200, {"habit_id": 1, "day": "2027-01-04"})
    summary = client.get(f"{habit_url}/summary").json()
    assert (summary["streak_length"], summary["total"]) == (1, 2)


def test_summary_without_entries(client, habit_url):
    summary = client.get(f"{habit_url}/summary").json()

    assert (summary["streak_length"], summary["streak_since"], summary["total"]) == (0, None, 0)


def test_delete_habit(client, habit_url):
    mark(client, habit_url, "2027-01-05")

    deleted = client.delete(habit_url)

    assert (deleted.status_code, deleted.json()) == (200, SAVED)
    assert client.get(habit_url).status_code == 404


def test_duplicate_day_is_a_conflict(client, habit_url):
    mark(client, habit_url, "2027-01-05")

    response = client.post(f"{habit_url}/entries", json={"day": "2027-01-05"})

    assert (response.status_code, codes(response)) == (409, ["EntryAlreadyExists"])
    assert client.get(f"{habit_url}/summary").json()["total"] == 1


@pytest.mark.parametrize(
    ("day", "code"), [("2026-12-31", "DayBeforeStart"), ("2027-01-06", "DayInFuture")]
)
def test_day_outside_allowed_range(client, habit_url, day, code):
    response = client.post(f"{habit_url}/entries", json={"day": day})

    assert (response.status_code, codes(response)) == (422, [code])


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/api/habits/9", None),
        ("DELETE", "/api/habits/9", None),
        ("PUT", "/api/habits/9", HABIT),
        ("GET", "/api/habits/9/months", None),
        ("GET", "/api/habits/9/summary", None),
        ("GET", "/api/habits/9/entries", None),
        ("GET", "/api/habits/9/weeks", None),
        ("POST", "/api/habits/9/entries", {"day": "2027-01-05"}),
        ("DELETE", "/api/habits/9/entries/2027-01-05", None),
    ],
)
def test_unknown_habit(client, method, path, body):
    response = client.request(method, path, json=body)

    assert (response.status_code, codes(response)) == (404, ["HabitNotFound"])


def test_unmarking_missing_day(client, habit_url):
    response = client.delete(f"{habit_url}/entries/2027-01-05")

    assert (response.status_code, codes(response)) == (404, ["EntryNotFound"])


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("POST", "/api/habits", {"name": "Czytanie", "start": "wczoraj"}),
        ("POST", "/api/habits", {}),
        ("GET", "/api/habits/abc", None),
        ("GET", f"/api/habits/{2**63}", None),
        ("DELETE", "/api/habits/1/entries/2027-02-30", None),
    ],
)
def test_invalid_format_uses_common_error_shape(client, habit_url, method, path, body):
    response = client.request(method, path, json=body)

    assert response.status_code == 422
    assert set(codes(response)) == {"InvalidFormat"}


BAD_DATES = [
    0,
    -86400,
    True,
    None,
    "0",
    "86400",
    "20270105",
    "2027-1-5",
    " 2027-01-05 ",
    "2027-01-05\n",
    "2027-01-05T00:00:00",
    "2027-02-29",
    "٢٠٢٧-٠١-٠٥",
]


@pytest.mark.parametrize("value", BAD_DATES)
def test_only_iso_dates_are_accepted_in_json(client, habit_url, value):
    habit = client.post("/api/habits", json={"name": "Czytanie", "start": value})
    entry = client.post(f"{habit_url}/entries", json={"day": value})

    assert (habit.status_code, codes(habit)) == (422, ["InvalidFormat"])
    assert (entry.status_code, codes(entry)) == (422, ["InvalidFormat"])


def test_malformed_day_in_path_removes_nothing(client):
    habit = client.post("/api/habits", json={"name": "Czytanie", "start": "1970-01-01"}).json()
    url = f"/api/habits/{habit['id']}"
    mark(client, url, "1970-01-01")

    for value in ("0", "1970-01-01T00:00:00", "19700101"):
        response = client.delete(f"{url}/entries/{value}")
        assert (response.status_code, codes(response)) == (422, ["InvalidFormat"])

    assert client.get(f"{url}/summary").json()["total"] == 1
    assert client.delete(f"{url}/entries/1970-01-01").status_code == 200


def test_leap_day_is_accepted(client):
    response = client.post("/api/habits", json={"name": "Czytanie", "start": "2024-02-29"})

    assert (response.status_code, response.json()["start"]) == (201, "2024-02-29")


def test_dates_stay_described_in_openapi(client):
    schemas = client.get("/openapi.json").json()["components"]["schemas"]

    assert schemas["HabitIn"]["properties"]["start"]["format"] == "date"
    assert schemas["EntryIn"]["properties"]["day"]["format"] == "date"


def test_too_long_name_is_explained(client):
    response = client.post("/api/habits", json={**HABIT, "name": "x" * 61})

    assert (response.status_code, codes(response)) == (422, ["NameTooLong"])
    assert "61" in response.json()["errors"][0]["message"]


def test_name_with_broken_unicode_is_rejected(client):
    response = client.post(
        "/api/habits",
        content=r'{"name": "\ud800", "start": "2027-01-01"}',
        headers={"Content-Type": "application/json"},
    )

    assert (response.status_code, codes(response)) == (422, ["InvalidFormat"])


def events(response):
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    lines = response.text.splitlines()
    return [json.loads(line.removeprefix("data: ")) for line in lines if line]


def test_entries_are_streamed_in_order(client, habit_url):
    mark(client, habit_url, "2027-01-05", "2027-01-01", "2027-01-03")

    assert events(client.get(f"{habit_url}/entries")) == [
        {"habit_id": 1, "day": "2027-01-01"},
        {"habit_id": 1, "day": "2027-01-03"},
        {"habit_id": 1, "day": "2027-01-05"},
    ]


def test_weeks_are_streamed_with_iso_year(client, habit_url):
    mark(client, habit_url, "2027-01-04", "2027-01-01", "2027-01-05")

    assert events(client.get(f"{habit_url}/weeks")) == [
        {"year": 2026, "week": 53, "count": 1},
        {"year": 2027, "week": 1, "count": 2},
    ]


@pytest.mark.parametrize("stream", ["entries", "weeks"])
def test_stream_of_empty_history_has_no_events(client, habit_url, stream):
    assert events(client.get(f"{habit_url}/{stream}")) == []


@pytest.mark.parametrize("stream", ["entries", "weeks"])
def test_each_event_is_sent_separately(client, habit_url, stream):
    # TestClient skleja odpowiedź, więc tu czytamy komunikaty wysyłane przez aplikację ASGI.
    mark(client, habit_url, "2027-01-01", "2027-01-05")
    messages = []

    async def receive():
        await anyio.sleep_forever()

    async def send(message):
        messages.append(message)

    scope = {
        "type": "http",
        "method": "GET",
        "path": f"{habit_url}/{stream}",
        "query_string": b"",
        "headers": [],
    }
    anyio.run(client.app, scope, receive, send)

    chunks = [m["body"] for m in messages if m["type"] == "http.response.body" and m["body"]]
    assert [chunk.count(b"data: ") for chunk in chunks] == [1, 1]


def test_summary_of_all_habits(client, habit_url):
    client.post("/api/habits", json={**HABIT, "name": "Bieganie"})
    mark(client, habit_url, "2027-01-04", "2027-01-05")

    summaries = client.get("/api/summary").json()

    assert [(s["habit"]["name"], s["streak_length"], s["total"]) for s in summaries] == [
        ("Czytanie", 2, 2),
        ("Bieganie", 0, 0),
    ]


def test_summary_without_habits(client):
    assert client.get("/api/summary").json() == []


def test_habits_are_summarized_concurrently():
    # Bariera przepuszcza dopiero dwa wątki naraz. Wykonanie po kolei skończyłoby się wyjątkiem.
    barrier = Barrier(2, timeout=5)
    habits = (Habit(1, "Czytanie", TODAY), Habit(2, "Bieganie", TODAY))

    def find_history(habit_id):
        barrier.wait()
        return Some(History(habits[habit_id - 1], frozenset({TODAY})))

    assert summarize_all(habits, find_history, TODAY) == tuple(
        Summary(
            habit,
            scheduled_today=True,
            done_today=True,
            current=DayRun(TODAY),
            longest=DayRun(TODAY),
            total=1,
        )
        for habit in habits
    )


def test_habit_deleted_during_summary_is_skipped():
    assert summarize_all((Habit(1, "Czytanie", TODAY),), lambda _: Nothing(), TODAY) == ()


def test_today_comes_from_the_server_clock(client):
    assert client.get("/api/today").json() == {"today": "2027-01-05"}


def test_edit_habit(client, habit_url):
    mark(client, habit_url, "2027-01-04")
    changes = {"name": " Basen ", "start": "2027-01-02", "weekdays": [4, 1], "ink": "teal"}

    edited = client.put(habit_url, json=changes)

    expected = {"id": 1, "name": "Basen", "start": "2027-01-02", "weekdays": [1, 4], "ink": "teal"}
    assert (edited.status_code, edited.json()) == (200, expected)
    summary = client.get(f"{habit_url}/summary").json()
    assert (summary["habit"], summary["scheduled_today"]) == (expected, False)
    assert (summary["done_today"], summary["streak_length"], summary["total"]) == (False, 1, 1)


def test_edit_reports_all_errors_and_changes_nothing(client, habit_url):
    mark(client, habit_url, "2027-01-04")

    response = client.put(habit_url, json={"name": "", "start": "2027-01-05", "weekdays": []})

    assert response.status_code == 422
    assert codes(response) == ["BlankName", "StartAfterEntry", "NoWeekdays"]
    assert client.get(habit_url).json() == SAVED


@pytest.mark.parametrize(
    "extra", [{"weekdays": [0]}, {"weekdays": [8]}, {"weekdays": ["1"]}, {"ink": "pink"}]
)
def test_unknown_weekday_or_ink_is_invalid_format(client, extra):
    response = client.post("/api/habits", json={**HABIT, **extra})

    assert (response.status_code, set(codes(response))) == (422, {"InvalidFormat"})


def test_done_today_changes_with_marking(client, habit_url):
    def done():
        return client.get("/api/summary").json()[0]["done_today"]

    mark(client, habit_url, "2027-01-04")
    assert done() is False
    mark(client, habit_url, "2027-01-05")
    assert done() is True
    client.delete(f"{habit_url}/entries/2027-01-05")
    assert done() is False


def test_months(client, habit_url):
    assert client.get(f"{habit_url}/months").json() == []
    mark(client, habit_url, "2027-01-01", "2027-01-05")

    assert client.get(f"{habit_url}/months").json() == [{"year": 2027, "month": 1, "count": 2}]


def test_requests_are_logged(client, caplog):
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        client.get("/api/habits")

    assert "GET /api/habits 200" in caplog.text
