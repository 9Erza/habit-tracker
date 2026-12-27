# Habit Tracker

Dziennik codziennych nawyków: REST API (FastAPI, SQLite) napisane w stylu funkcyjnym.
Projekt semestralny z przedmiotu „Programowanie aplikacji internetowych w językach funkcyjnych”.

Aplikacja zapisuje nawyki i dni ich wykonania, liczy bieżącą serię oraz wykonania w tygodniach.
Obsługuje jednego lokalnego użytkownika. Interfejsem jest Swagger UI.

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

- Swagger UI: <http://127.0.0.1:8000/docs> (pobiera skrypty z CDN, więc wymaga internetu)
- OpenAPI: <http://127.0.0.1:8000/openapi.json>

Baza `habits.db` powstaje w bieżącym katalogu. Serwer zatrzymuje Ctrl+C.

## Endpointy

|Metoda|Ścieżka|Działanie|Kody|
|---|---|---|---|
|POST|`/api/habits`|dodaje nawyk|201, 422|
|GET|`/api/habits`|lista nawyków|200|
|GET|`/api/habits/{habit_id}`|jeden nawyk|200, 404, 422|
|DELETE|`/api/habits/{habit_id}`|usuwa nawyk razem z wpisami|200, 404, 422|
|POST|`/api/habits/{habit_id}/entries`|zaznacza wykonanie|201, 404, 409, 422|
|DELETE|`/api/habits/{habit_id}/entries/{day}`|cofa wykonanie|200, 404, 422|
|GET|`/api/habits/{habit_id}/summary`|seria i liczba wykonań|200, 404, 422|
|GET|`/api/summary`|podsumowania wszystkich nawyków, liczone współbieżnie|200|
|GET|`/api/habits/{habit_id}/entries`|**SSE**: historia dzień po dniu|200, 404, 422|
|GET|`/api/habits/{habit_id}/weeks`|**SSE**: liczba wykonań w tygodniach ISO|200, 404, 422|

Przykładowe dane: `{"name": "Czytanie", "start": "2026-12-01"}` dla nawyku i `{"day": "2026-12-27"}` dla wpisu.
Błędy mają postać `{"errors": [{"code": "...", "message": "..."}]}`.

Seria to kolejne dni kończące się dziś albo wczoraj, więc trwający dzień jej nie zeruje.

### Strumienie SSE

Strumień wysyła kolejno zapisane dane i się kończy. Nie czeka na przyszłe zmiany.

```powershell
curl.exe -N http://127.0.0.1:8000/api/habits/1/entries
```

## Testy i pokrycie

```powershell
uv run coverage run -m pytest
```

```powershell
uv run coverage report -m --include=app/core.py
```

## Budowa

- `app/core.py`: czysty rdzeń, czyli typy, walidacja, serie i statystyki
- `app/db.py`: SQLite, mapowanie na niemutowalne rekordy, transakcje
- `app/main.py`: HTTP, zegar, logowanie, zamiana błędów na kody odpowiedzi
