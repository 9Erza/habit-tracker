# Habit Tracker

Dziennik codziennych nawyków: aplikacja internetowa z REST API (FastAPI, SQLite), napisana w stylu funkcyjnym.
Projekt semestralny z przedmiotu „Programowanie aplikacji internetowych w językach funkcyjnych”.

![Otwarty zeszyt: po lewej plan na dziś, po prawej nawyki z kratkami kolejnych dni, seriami i sumami](docs/lista.jpg)

## Funkcje

- zakładanie, edycja i usuwanie nawyków, z wyborem dni tygodnia i koloru pisaka
- zaznaczanie i cofanie wykonania jednym kliknięciem, także za minione dni
- obecna i najdłuższa seria, liczone według planu nawyku
- kalendarz miesiąca oraz wykonania w tygodniach i miesiącach
- filtrowanie i sortowanie listy, jasny i ciemny motyw, obsługa klawiaturą, układ na telefon

Aplikacja obsługuje jednego lokalnego użytkownika i działa bez internetu. Nie ma logowania, więc nie wystawiaj jej publicznie.

## Technologie

Python, FastAPI, Uvicorn, Pydantic i wbudowany `sqlite3`. Interfejs to HTML, CSS i JavaScript bez bibliotek i bez kroku budowania.
Testy: pytest, Hypothesis i coverage.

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

- Aplikacja: <http://127.0.0.1:8000/>
- Swagger UI: <http://127.0.0.1:8000/docs> (pobiera skrypty z CDN, więc wymaga internetu)
- OpenAPI: <http://127.0.0.1:8000/openapi.json>

Baza `habits.db` powstaje w bieżącym katalogu. Baza z wcześniejszej wersji zostanie uzupełniona o nowe kolumny bez utraty danych. Serwer zatrzymuje Ctrl+C.

## Endpointy

|Metoda|Ścieżka|Działanie|Kody|
|---|---|---|---|
|GET|`/api/today`|bieżąca data serwera|200|
|POST|`/api/habits`|dodaje nawyk|201, 422|
|GET|`/api/habits`|lista nawyków|200|
|GET|`/api/habits/{habit_id}`|jeden nawyk|200, 404, 422|
|PUT|`/api/habits/{habit_id}`|zmienia nawyk|200, 404, 422|
|DELETE|`/api/habits/{habit_id}`|usuwa nawyk razem z wpisami|200, 404, 422|
|POST|`/api/habits/{habit_id}/entries`|zaznacza wykonanie|201, 404, 409, 422|
|DELETE|`/api/habits/{habit_id}/entries/{day}`|cofa wykonanie|200, 404, 422|
|GET|`/api/habits/{habit_id}/summary`|serie i liczba wykonań|200, 404, 422|
|GET|`/api/habits/{habit_id}/months`|liczba wykonań w miesiącach|200, 404, 422|
|GET|`/api/summary`|podsumowania wszystkich nawyków, liczone współbieżnie|200|
|GET|`/api/habits/{habit_id}/entries`|**SSE**: historia dzień po dniu|200, 404, 422|
|GET|`/api/habits/{habit_id}/weeks`|**SSE**: liczba wykonań w tygodniach ISO|200, 404, 422|

Przykładowy nawyk: `{"name": "Basen", "start": "2026-12-01", "weekdays": [1, 3, 5], "ink": "teal"}`.
Pola `weekdays` (1 to poniedziałek) i `ink` można pominąć. Przykładowy wpis: `{"day": "2026-12-27"}`.
Błędy mają postać `{"errors": [{"code": "...", "message": "..."}]}`.

Seria to kolejne wykonania w zaplanowanych dniach. Dzień, który jeszcze trwa, jej nie zeruje.
Wykonanie poza planem liczy się do sumy, ale nie do serii. Zmiana planu przelicza serie także wstecz.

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
- `app/static/`: interfejs. `api.js` rozmawia z serwerem, `dates.js` liczy na datach, `views.js` i `forms.js` budują widoki, `app.js` trzyma stan

Rdzeń nie zna HTTP, bazy ani zegara. Interfejs nie powiela reguł: serie i statystyki zawsze liczy serwer.

## Licencje zasobów

Krój pisma [Signika](https://github.com/googlefonts/Signika) jest dołączony na licencji SIL OFL 1.1 (`app/static/fonts/OFL.txt`).
Rysunki i ikona powstały dla tego projektu.
