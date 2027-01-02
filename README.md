# Drakoria

Lokalne MVP gry przeglądarkowej w Django, Channels i JavaScript. Sprawdzone z Pythonem 3.13.

## Start

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

Otwórz http://127.0.0.1:8000/ i utwórz konto. Zacznij inkubację Astry. Po 20 sekundach smok wykluje się automatycznie; wtedy i wybierz wyprawę lub wzrost. Za 100 złota kupisz kolejne jajo.

## Mechanika

Czas i nagrody oblicza serwer w game/rules.py. Termin zakończenia akcji zapisuje się w SQLite i obowiązuje także po wylogowaniu. Zakończone zadania rozliczają się automatycznie. Skarbiec gromadzi przedmioty bez limitu. Pojemność smoka ogranicza jeden lot.

POST /state/ obsługuje akcje grow, fly, collect i buy. GET /state/ zwraca stan gracza. Kanał /ws/events/ wymaga sesji Django i sygnalizuje zmiany oraz zakończenie akcji. Po ponownym połączeniu przypomina o nieodebranych wynikach.

## Testy

```sh
.venv/bin/python manage.py test
```

## Symulacja giełdy

Lokalnie możesz dodać przykładowe oferty kupna i sprzedaży oraz historię transakcji z ostatnich dni:

```sh
.venv/bin/python manage.py seed_market
```

Polecenie można uruchomić ponownie bez tworzenia duplikatów. Tworzy wyłącznie nieaktywne konta symulacyjne; zajęte nazwy użytkowników powodują bezpieczne przerwanie. Przykładowa historia pojawia się w siedmiodniowym wykresie i z czasem z niego wypada.

Konfiguracja służy do pracy lokalnej. Przed publicznym wdrożeniem ustaw prywatny SECRET_KEY, DEBUG=False, domeny, HTTPS i obsługę plików statycznych. Dla wielu procesów zastąp warstwę kanałów w pamięci współdzielonym backendem, np. Redis.

## Smocza Dolina

Na start masz osiem miejsc i jajo Astry. Każde jajo i każdy smok zajmują po jednym miejscu. W gnieździe możesz ustawić drużynę do sześciu smoków. Panel „Moje smoki” pokazuje jej skład. Tylko członkowie drużyny wyruszają na wyprawy, walczą na arenie, trenują i rozpoczynają odpoczynek. W zakładce Jaja opiekun przyjmuje oddawane jaja i sprzedaje losowe jaja T1 za 100 złota. W jaju wszystkie perki są ukryte. Pierwszy odkrywa się po wykluciu, drugi na etapie młodego smoka, a trzeci po osiągnięciu dorosłości. Pierwsze dodatkowe miejsce kosztuje 250 złota, a każde kolejne o 100 więcej. W zakładce Wyprawy wybierz region, a następnie smoka z listy lub opcję „Wszystkie” dla dostępnych smoków drużyny. Mnożnik ×1–×8 zwiększa czas, koszt HP oraz liczbę losowań złota, przedmiotów i sławy. Cały koszt HP jest pobierany przy wylocie, a łupy otrzymujesz automatycznie po zakończeniu. Poznanie regionu wzrasta raz za odbiór, niezależnie od mnożnika. Każdy odbiór łupów zwiększa poznanie tego regionu o 5 punktów procentowych dla całego konta, do 100%. Pełne poznanie podwaja złoto. Premia jest ustalana przy wylocie. Dostępne są las, rzeka, góry, morze, wulkan i wyspy. Każdy smok może lecieć niezależnie od pozostałych.

## Genetyka i hodowla

Migrację 0014 stosuje się przez `.venv/bin/python manage.py migrate`. Istniejące smoki i jaja otrzymują T1 i zachowują kolejność perków. Dawna data utworzenia pozostaje nieznana. Nowe jaja startowe i sklepowe mają T1.

W gnieździe wybierz dwoje wolnych dorosłych rodziców. Panel pokazuje rozkład jakości potomstwa i cechy pary. Jajo dostaje po jednym perku od matki i ojca. Trzeci pochodzi z pozostałych unikalnych cech rodziców (70%) albo spoza ich zestawu (30%). Jeśli jedna pula jest pusta, gra korzysta z drugiej.

W `game/genetics.py` znajdują się tabele szans, premia za tier, etapy ujawniania i katalog perków. Klucze katalogu są trwałymi identyfikatorami. Aby wycofać perk z nowych losowań i mutacji, ustaw `available=False`, pozostawiając wpis dla dotychczasowych posiadaczy i ich potomstwa. Do tworzenia jaj startowych potrzeba co najmniej trzech dostępnych perków.

Bazowe statystyki wypraw i walki zyskują 5% za każdy tier. Wzrost, treningi i efekty cech są doliczane osobno. Dziedziczeniu podlegają surowe wartości z bazy. Gra zapisuje wynik przy tworzeniu jaja, a podczas inkubacji i wzrostu zmienia etap tego samego rekordu.

Formularz pobiera z `/state/` numer próby `breeding_id`. Przy ponowieniu wyślij ten sam numer, rodziców i imię. Serwer zwróci istniejący wynik. Nowy numer oznacza kolejne jajo.

Nowe losowe jaja mają bazowe statystyki wypraw 1–15: suma rzutów 1–8 i 0–7 daje najczęściej 8 (12,5%), a najrzadziej 1 i 15 (po 1,5625%). Potomstwo dziedziczy każdą bazową statystykę wypraw i areny niezależnie od losowego rodzica, z mutacją −1/0/+1 (25%/50%/25%). Wyprawy są ograniczone do 1–15, baza areny ma minimum 0. Trening rodziców nie jest dziedziczony. Dotychczasowe smoki zachowują swoje wartości.

Trening areny nie ma limitu poziomu. Cena każdego punktu wynosi `round((1 + n / 10) ** 3)` złota, gdzie `n` to liczba już kupionych punktów danej umiejętności smoka. Pierwszy punkt kosztuje 1 złota. Bazowe wartości areny są zapisane osobno od treningu; brak wpisu oznacza standardową wartość początkową danej umiejętności.

Losowe jaja otrzymują również zapisane bazowe statystyki areny: każda jest losowana niezależnie wokół standardowej wartości, z rozkładem trójkątnym i odchyleniem ±25% (zaokrąglonym do punktów, minimum ±1). Już istniejące jaja i smoki zachowują swoje wartości.

## Profile graczy

Nazwa konta w nagłówku otwiera własny profil jako widok gry (`/#profil/ID`), ze wspólnym menu, drużyną i powiadomieniami. Opis zapisuje się bez przeładowania strony. Profile opiekunów są także dostępne z rankingu i widoczne dla zalogowanych graczy. Właściciel może zapisać lub wyczyścić opis (do 2000 znaków, zwykły tekst). Profil pokazuje także aktualną drużynę gracza: imiona smoków, żywioły, jakość, etap rozwoju i sławę. Sekcja odznaczeń i osiągnięć jest zapowiedzią przyszłej funkcji.

## Automatyczne zakończenia

Uruchom w drugim terminalu `.venv/bin/python manage.py process_activities`. Proces co sekundę rozlicza zakończone wyprawy, odpoczynek, inkubację i wzrost także dla wylogowanych graczy. Po restarcie nadrabia zaległości. Opcja `--once` wykonuje jeden przebieg. Odczyt `/state/` również rozlicza zaległe zadania. Łupy i raport są zapisywane automatycznie; powiadomienie wyprawy otwiera jej raport. Proces musi działać, aby rozliczać zadania bez otwartej gry.
