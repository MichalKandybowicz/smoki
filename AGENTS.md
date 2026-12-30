# Instrukcje dla agentów AI

## Projekt

Drakoria to lokalne MVP gry przeglądarkowej: Python, Django, Channels, SQLite i JavaScript. Najpierw przeczytaj `README.md` oraz kod i testy dotyczące zadania; zmieniaj tylko to, co jest potrzebne. Zachowuj istniejący styl i polski język komunikatów interfejsu. Nie zakładaj, że README opisuje wszystkie aktualne funkcje — w razie rozbieżności sprawdź implementację.

## Gdzie szukać

- `config/settings.py`, `config/urls.py`, `config/asgi.py` — konfiguracja, ścieżki HTTP i routing WebSocket.
- `game/models.py`, `game/migrations/` — dane gry i historia schematu.
- `game/views.py` — widoki i endpoint `GET/POST /state/`; logika gry znajduje się również w `game/rules.py`.
- `game/genetics.py`, `game/arena.py`, `game/exchange.py`, `game/item_exchange.py`, `game/notifications.py` — odpowiednio genetyka, arena, handel i powiadomienia.
- `game/consumers.py` — komunikacja Channels; `/ws/events/` korzysta z sesji Django.
- `game/templates/`, `game/static/` — szablony, JavaScript i zasoby interfejsu.
- `game/tests.py`, `game/test_*.py` — istniejące testy funkcjonalne i testy poszczególnych mechanik.

## Uruchamianie i weryfikacja

Polecenia wykonuj z katalogu głównego projektu. README podaje Pythona 3.13 jako sprawdzoną wersję:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver 127.0.0.1:8000
.venv/bin/python manage.py test
```

Korzystaj z istniejącego środowiska, jeśli jest dostępne. W trakcie pracy uruchamiaj najpierw testy odpowiedniego modułu lub klasy, np. `.venv/bin/python manage.py test game.test_genetics`, a następnie szerszy zestaw, jeśli zakres zmiany tego wymaga. Przy zmianach modeli sprawdź migracje za pomocą `.venv/bin/python manage.py makemigrations --check --dry-run`. Dla zmian wyłącznie dokumentacyjnych testy aplikacji nie są konieczne. Jeżeli weryfikacja jest niemożliwa, podaj przyczynę i zakres niewykonanych kontroli.

## Zasady zmian

- Logika, czas i nagrody gry muszą być rozstrzygane po stronie serwera. Przy zmianie akcji sprawdź walidację, własność obiektów, wymagany stan smoka i zachowanie przy ponowieniu żądania.
- Zachowuj transakcyjność i istniejące mechanizmy idempotencji: tokeny operacji oraz `breeding_id` mają znaczenie dla ochrony przed ponownym wykonaniem. Nie zakładaj, że żądania są wykonywane pojedynczo.
- Przy zmianach `/state/` lub powiadomień sprawdź zarówno strukturę odpowiedzi i korzystający z niej JavaScript, jak i odpowiednie zdarzenia WebSocket. Nie osłabiaj uwierzytelniania, kontroli pochodzenia ani ochrony CSRF.
- Zmiany modeli dostarczaj z nową migracją; nie modyfikuj istniejących migracji bez wyraźnej potrzeby. Chroń dane użytkownika: nie usuwaj ani nie resetuj `db.sqlite3` bez zgody.
- Identyfikatory perków w `game/genetics.py` są trwałe. Wycofywany perk pozostaw w katalogu i ustaw `available=False`, aby zachować zgodność z istniejącymi danymi.
- Dodawaj testy dla zmienionej logiki, w tym przypadków błędnych i granicznych; dla czasu i losowości stosuj deterministyczne podejście zgodne z istniejącymi testami. Nie osłabiaj testów, aby ukryć błędy.
- Konfiguracja jest lokalna: `DEBUG`, klucz deweloperski i pamięciowa warstwa Channels nie są konfiguracją produkcyjną. Nie dodawaj sekretów do repozytorium i nie przedstawiaj tej konfiguracji jako gotowej do wdrożenia.
- Po zakończeniu opisz istotne zmiany i rzeczywiście wykonane kontrole; zgłoś ograniczenia lub problemy zamiast zakładać, że testy przeszły.