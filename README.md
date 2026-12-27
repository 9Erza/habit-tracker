# Habit Tracker

A daily habit journal that runs on your own computer. You pick the weekdays for each habit, colour in a box when you do it, and see your streaks and statistics. The interface is in Polish.

![Today's plan on the left page, the habit table with the last 14 days, streaks and totals on the right](docs/screenshots/today-light.jpg)

|Dark theme|Habit details|Phone|
|---|---|---|
|![The same view in the dark theme](docs/screenshots/today-dark.jpg)|![Streak, calendar, weekly and monthly charts](docs/screenshots/details-light.jpg)|![Today's plan on a phone](docs/screenshots/mobile.jpg)|

## Features

- habits with a weekday schedule and a pen colour
- one click to mark or unmark a day, including past days
- current and longest streak, counted over scheduled days only
- month calendar, weekly and monthly charts
- filtering, sorting, light and dark theme, keyboard support, phone layout

It serves one local user and has no login, so do not expose it to the internet.

## Run it

You need [uv](https://docs.astral.sh/uv/). It downloads Python 3.14 if you do not have it.

```
git clone https://github.com/9Erza/habit-tracker.git
cd habit-tracker
uv sync --frozen
uv run uvicorn app.main:create_app --factory
```

- app: <http://127.0.0.1:8000/>
- API documentation: <http://127.0.0.1:8000/docs> (this page needs internet access, the app does not)

Your data stays in `habits.db` in the current folder. Stop the server with Ctrl+C.

## Tests

```
uv run coverage run -m pytest
uv run coverage report -m
```

The suite covers the Python code with unit, property-based (Hypothesis) and API tests. There are no automated tests for the JavaScript.

## How it is built

Python, FastAPI and the built-in `sqlite3`. The interface is plain HTML, CSS and JavaScript with no build step.

The code follows the "functional core, imperative shell" style:

- `app/core.py` is the core: immutable types, validation, streaks and statistics as pure functions. Errors are returned as values.
- `app/db.py` handles SQLite, transactions and mapping rows to the core types.
- `app/main.py` handles HTTP, the clock, logging and turning errors into status codes.
- `app/static/` is the interface. It never recalculates streaks, it asks the API.

The API has 13 operations. Two of them stream their results as Server-Sent Events: `/api/habits/{habit_id}/entries` and `/api/habits/{habit_id}/weeks`.

## About

This is a university project for a course on web programming in functional languages. The code was written by an AI assistant (Claude) under the author's direction and reviewed with other AI tools.

## License

The code is available under the [MIT License](LICENSE). The bundled [Signika](https://github.com/googlefonts/Signika) font has its own license, [SIL OFL 1.1](app/static/fonts/OFL.txt).
