# Habit Tracker

Dziennik codziennych nawyków: REST API (FastAPI, SQLite) pisane w stylu funkcyjnym.
Projekt semestralny z przedmiotu „Programowanie aplikacji internetowych w językach funkcyjnych”.

Stan: szkielet techniczny, bez funkcji biznesowych.

## Wymagania

- Python 3.14
- [uv](https://docs.astral.sh/uv/)

## Instalacja

```powershell
uv sync --frozen
```

## Uruchomienie

```powershell
uv run uvicorn app.main:create_app --factory
```

Interfejs Swagger UI: <http://127.0.0.1:8000/docs> (strona pobiera skrypty z CDN, więc wymaga internetu).
Specyfikacja OpenAPI: <http://127.0.0.1:8000/openapi.json>. Serwer zatrzymuje Ctrl+C.

## Testy i pokrycie

```powershell
uv run coverage run -m pytest
uv run coverage report -m
```
