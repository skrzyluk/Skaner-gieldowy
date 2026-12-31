# Skaner giełdowy – dokumentacja techniczna

Stan na: 2026-12-17 · Pozostałe dokumenty: [plan i rejestr decyzji](PLAN.md) · [historia i rozwój](HISTORIA_I_ROZWOJ.md) · [pomiary źródeł](ANALIZA.md)

Dla osoby, która rozwija kod. Decyzje (Dxx) i ich uzasadnienia są w [PLAN.md](PLAN.md); tu jest mapa kodu, przepływ danych i miejsca, w które trzeba zajrzeć przy zmianie.

## 1. Uruchomienie i proces

- `Skaner giełdowy.exe` (D103) albo `start.bat` → `app.py main()`: serwer FastAPI (uvicorn) tylko na `127.0.0.1:8010` i okno WebView2 (`okno.py`, pywebview). Gdy port jest zajęty, otwiera istniejącą instancję w przeglądarce.
- `Skaner giełdowy.exe` to program startowy z `narzedzia/uruchom.cs`: uruchamia `.venv\Scripts\python.exe app.py` bez konsoli (okno monitoringu otwiera sama aplikacja, D135), czeka na koniec i przy kodzie innym niż 0 pokazuje ostatnie wiersze błędu. Argumenty przekazuje dalej (`--port`, `--przegladarka`). Po zmianie `uruchom.cs` albo `static/ikona.ico`: `.venv\Scripts\python.exe narzedzia\zbuduj_exe.py`; zmiany w kodzie Pythona budowania nie wymagają.
- `app.utworz(folder_danych, port, …)` składa aplikację. Wszystkie źródła danych i funkcje AI są parametrami z domyślnymi wartościami: testy podstawiają atrapy (`Skaner-testy/tests/test_app.py`). Bramka D30: `app.ZRODLA_FUNKCJI` przypisuje parametr do źródła z Ustawień (albo reguły od argumentów), `app.BEZ_BRAMKI` wymienia parametry bez bramki z powodem; nowy parametr musi trafić do jednej z tabel (`test_kazda_funkcja_ma_bramke`). Trasy dodają moduły `trasy/*` funkcją `dodaj(app, kt)` (D111).
- Trasy API muszą być zarejestrowane przed `app.mount("/", StaticFiles(...))` na końcu `utworz`.

## 2. Mapa modułów

| Plik | Rola |
|---|---|
| `app.py` | `utworz()`: tabela źródeł i bramka źródeł wyłączonych (D30), wspólny kontekst `kt`, straż hosta, montowanie `static/`; `main()` (D111) |
| `trasy/` | trasy API w modułach (D111): `portfel` (stan, mapa, wyszukiwarka, obserwowane), `spolka` (wykres, profil, raporty, kalendarz, zdarzenia, projekcje, fundamenty, konkurencja, rekomendacje GPW), `jakosc` (kontrola jakości, właściciele), `wiadomosci`, `ai_spolki` (wydarzenia, streszczenia, podsumowania, analiza), `zrodla` (baza źródeł, portale, pokrycie), `ustawienia`; `wspolne` – stałe i funkcje bez stanu. Funkcje potrzebne innym modułom w kontekście `kt` (`kt.wiadomosci`, `kt.raporty`…) |
| `dziennik.py` | dziennik `dane/dziennik.log`: `zapisz` – błąd (D130), `wpis` – zdarzenie w pracy aplikacji (D135); przechwycenie nieobsłużonych wyjątków, także w wątkach |
| `terminal.py` | okna terminala czytające dziennik (D135): `monitoring` przy starcie i z Ustawień (D137), `logi` z Ustawień; osobny proces, który dziennika nie zmienia |
| `zadania.py` | `Zadania` – zadania w tle według klucza: jedno naraz, wątek, błąd z czasem (D111) |
| `pamiec.py` | `Pamiec` – pamięć wyników z ważnością i regułą `trzymaj` (D111) |
| `portfel.py` | wyciąg XTB: najnowszy `*.xlsx`, arkusz Open Positions, pozycje STOCK/ETF (D2) i liczba akcji z kolumny Volume (D70); plik tylko czytany |
| `tickery.py`, `gieldy.py`, `mapowanie.json` | symbol XTB → Yahoo / USA / giełda (16 giełd, D61; wyjątki w `mapowanie.json`, także symbole z końcowym A lub B, które nie jest klasą akcji, D100); kryptowaluty `.KR` i pary walut `.FX` – stała lista `INSTRUMENTY` z zapytaniami Google News, poza `GIELDY` (D84); godziny sesji (`w_sesji_xtb`: krypto całą dobę, waluty nd 23:00 – pt 23:00), zegary, stan rynku |
| `ustawienia.py` | `dane/ustawienia.json`: folder wyciągów, adres dla SEC, klucze API w DPAPI (D8), wyłączone źródła (D30) |
| `odswiezanie.py` | `Odswiezacz` – co 5 min kursy instrumentów w sesji, wszystkie co 30 min i po „Odśwież kursy” (D84); `KontrolaZrodel` – kontrola bazy źródeł co 7 dni (D50) |
| `baza.py` | SQLite `dane/skaner.db`, migracje w `Baza.__init__`, połączenie na każdą operację |
| `ai.py` | `claude -p` (D4, D14, D56): ocena i tłumaczenie tytułów, wątki, opisy serwisów, szukanie portali i ich branża (`branze_portali`, D110), analiza treści, wydarzenia (D63), streszczenia raportów i rozmów o wynikach (D64), podsumowania z Wnioskami (D65); `KolejkaOceny` – jedno wywołanie naraz; `zakoncz` przerywa działające `claude.exe` przy zamknięciu aplikacji (D100); modele OpenAI przez `codex exec` (D105) |
| `raport.py` | raport analizy (D48) jako HTML; każdy tekst przez `html.escape`; tylko artykuły z przeczytaną treścią (D98), bez fragmentów opartych wyłącznie na nieprzeczytanych (D99); przypisy `[n]` jako linki, numer to pozycja na liście źródeł (D94) |
| `kalendarz.py` | nadchodzące zdarzenia i podsumowanie dywidend |
| `reakcje.py` | zdarzenia na wykresie i reakcja kursu (D107): pierwsza i piąta sesja po wydarzeniu, próg zwykłego dziennego ruchu, godzina wyników z raportu spółki |
| `podsumowania.py` | D65: wejście podsumowań (zdarzenia z okresu, wydarzenia, raporty, kalendarz) i zmiana kursu ze świec dziennych |
| `zrodla/yahoo.py` | kursy, wykres, profil, kalendarz, projekcje, fundamenty, porównanie, wyszukiwarka, lista spółek z GPW ze screenera (`spolki_gpw`, D83), statystyki instrumentu ze świec (`statystyki_ze_swiec`, D84), klasyfikacja z kapitalizacją (yfinance); zamrożone świece dzienne składane z godzinowych (D69) |
| `zrodla/finnhub.py`, `zrodla/fmp.py` | metryki, trend rekomendacji, transakcje insiderów; drugi cel analityków i wartość z modelu DCF (FMP) |
| `zrodla/jakosc.py` | Kontrola jakości (D60, D62): Piotroski F i Altman Z ze sprawozdań rocznych Yahoo (`altman_spolki`: kapitalizacja w walucie sprawozdań, D100), wskaźniki z oceną względem branży albo progów ogólnych, ocena DCF z FMP; pola Yahoo do wyceny |
| `zrodla/damodaran.py` | średnie branżowe Damodarana (NYU Stern) w `dane/damodaran/`; spółka po symbolu na swojej giełdzie albo po nazwie (D62); mnożniki, koszt kapitału branży i rentowność obligacji USA do wyceny (D72); branża spółki, gdy nie poda jej Yahoo (D106) |
| `zrodla/wycena.py` | wartość godziwa skanera (D72): DCF z przedziałem ±1 pkt proc. i założeniami, ceny przy średnich mnożnikach branży, jawne stany zamiast wyniku |
| `zrodla/rekomendacje_gpw.py` | rekomendacje biur maklerskich dla GPW (D80, D81): tabela ze strony spółki na Bankier.pl (`z_bankiera`, bez powtórzeń jednej rekomendacji pod dwoma podmiotami grupy), lista z 12 miesięcy ze Strefy Inwestorów z plikami PDF (`ze_strefy`, tylko linki do strefainwestorow.pl), `polacz` – link do raportu przy tym samym celu i dacie w ciągu 10 dni; User-Agent „SkanerGieldowy” |
| `zrodla/jakosc_zysku.py` | nowe oceny Kontroli jakości (D77): ROIC wobec kosztu kapitału branży, jakość zysku i rozwodnienie (FCF/zysk, Sloan, liczba akcji, SBC), bezpieczeństwo (pokrycie odsetek, dywidenda z FCF, Beneish M-Score), krótka sprzedaż (USA); banki i ubezpieczyciele – „nie dotyczy” |
| `zrodla/konkurencja.py` | konkurencja (D73, D74): wyszukiwarka spółek Yahoo w branży spółki w USA i Europie, tylko notowania główne z listy Damodarana (bez OTC), kolejność po kapitalizacji w USD |
| `zrodla/wlasciciele.py` | Właściciele (D60): struktura i inwestorzy z Yahoo, insiderzy z Finnhub (zapas: Yahoo), 13D/13G z SEC, akcjonariusze i komunikaty GPW z Bankier.pl |
| `zrodla/raporty.py` | SEC EDGAR (USA) i ESPI/EBI z Bankier.pl (GPW), D29; treść komunikatów o wynikach do streszczeń (D64) |
| `zrodla/roic.py` | zapis rozmowy o wynikach z ROIC.ai (D123) |
| `zrodla/wiadomosci.py` | kanały wiadomości, strony HTML bez RSS (D40), deduplikacja (D37, D41; link bezpośredni zastępuje link Google News, D95), tytuły Reutera i AP z Google News (D95), pamięć kanałów 30 min wspólna dla spółek; `tylko_publiczne` – hook httpx bez zapytań do tego komputera i sieci lokalnej, także po przekierowaniu (adresy z obcej treści); kolejność krajów (`Artykul.grupa`, D125): 0 = kraj giełdy, 1 = USA i Europa (limit 200, `LIMIT_ZACHODU`), 2 = 13 krajów – w tej kolejności tytuły idą do oceny AI i pokazuje je lista (`wgKraju` w `static/js/wiadomosci.js`, D126); strony samej spółki (`strona_spolki`) tylko z wydań angielskich i kraju giełdy |
| `zrodla/lokalne.py` | wydania USA i Europy (`ZACHOD`), „new information” w językach wydań (`NOWE_INFORMACJE`, D126) i nazwa bez formy prawnej (`bez_formy_prawnej`, D125); prasa z 13 krajów (D117): kraje, wydania Google News i rynki Bing News, rozpoznanie kraju artykułu (`kraj_artykulu`, D118), kraj wydawcy do plakietki (`kraj_wydawcy`, lista znanych wydawców `_SIEDZIBY`, D127), nazwy spółek w językach lokalnych z Wikidata z kontrolą symbolu (`z_wikidata`, `nazwy_spolki`, D120). Kanały i limit 500 (`LIMIT_LOKALNYCH`, D119) w `wiadomosci.zbierz`, które szuka w 13 krajach tylko z argumentem `lokalne` (spółki, także z GPW; bez ETF-ów, kryptowalut i walut) |
| `zrodla/branzowe.py` | lista startowa serwisów branżowych i reguły branż (D35, D39, D50, D51, D82, D88 – każda ze 145 branż Yahoo ma sekcję; D93 – prasa DE, FR, IT, ES z P20; D121 – `KANALY_P28` i `KRAJ_KANALU`: portale z 13 krajów, pomijane przez `serwisy_spolki` dla GPW, kryptowalut i ETF-ów; D95 – sekcja `ustawienia.AGENCJE` dla wszystkich spółek spoza GPW, dokładana w `app.z_agencjami`), podział dużych sekcji (`PODZIAL`, `podziel`, D102), połączenie sekcji (`POLACZONE`, D88), serwisy do sprawdzenia ręcznie (D38) |
| `zrodla/portale.py` | kontrola kandydata na portal: RSS zgłoszony albo pod typowym adresem, lista artykułów ze strony (D102), robots.txt, świeżość, trafienia (D47, D55); opis własny ze strony głównej do wyboru branży (`opisy_wlasne`, D110); klient z `tylko_publiczne` |
| `zrodla/tresc.py` | treść artykułów do analizy z poszanowaniem robots.txt (D49); klient z `tylko_publiczne` – link z kanału do adresu lokalnego ma stan „adres lokalny zablokowany” |
| `static/js/*.js` | interfejs (czysty JS, zwykłe skrypty bez budowania, D111): `wspolne` (`el()` ustawia tylko `textContent`, `ponow` – odpytywanie strony spółki), `pasek`, `spolka`, `wiadomosci`, `zrodla`, `jakosc`, `ustawienia`, `wyszukiwarka`, `mapa`, `start` (ostatni: kod wykonywany przy ładowaniu); kolejność w `index.html` |
| `static/opisy.js`, `static/dymki.js` | treść i obsługa dymków (D31) |
| `static/wykres.js`, `static/lib/` | wykres Heikin Ashi na Lightweight Charts (D27) |
| `skille/bigdata-company-brief/` | metoda raportu analizy (D58, D59) |
| `narzedzia/` | źródło i budowanie pliku exe (`uruchom.cs`, `zbuduj_exe.py`, D103) oraz jednorazowe skrypty pomiarów (P0–P31), które nie są częścią aplikacji. `p19_portale_us_eu.main(kandydaci, folder)` mierzy kanały portali także dla P20 |

## 3. Przepływ danych

1. **Portfel:** `portfel()` czyta najnowszy wyciąg tylko po zmianie pliku. Do interfejsu trafia nazwa pliku, nie ścieżka.
2. **Kursy:** `Odswiezacz` pobiera kursy w tle i zapisuje do `notowania` z czasem i błędem. `/api/stan` składa listę i oznacza kurs nieaktualny (> 20 min w sesji). Po błędzie pobrania stan rynku jest pusty i sesję wyznaczają godziny giełdy (D100).
3. **Wiadomości:** `/api/wiadomosci` → `wiadomosci.zbierz` (kanały główne według giełdy, wydania krajowe Google News i Bing News, portale branżowe spółki) → grupa krajów → deduplikacja → limity → oceny z bazy i kraj wydawcy. Zapytania do wydań krajowych (D126): „nazwa + new information” w języku wydania, bez cudzysłowu i bez `OR` (Bing News zwraca wtedy 0 wpisów); nazwa w innym piśmie to w Google osobne zapytanie; w kraju giełdy dodatkowo nazwa w cudzysłowie, w Google ze słowem giełdowym. To ok. 63–71 zapytań na spółkę, do Google najwyżej 2 naraz (`_google_naraz`) i jedna ponowna próba po HTTP 429 (Reuters, AP i tematy poza tym limitem). Artykuł z wydania krajowego musi mieć pełną nazwę spółki w tytule albo opisie. Tytuły bez oceny idą do `KolejkaOceny` (Haiku w tle), od kraju giełdy. Interfejs dopytuje, dopóki kolejka pracuje.
4. **AI:** każde wywołanie to `ai._wywolaj`: pusty folder `dane/claude/`, prompt systemowy, wejście jako JSON na stdin, wynik wymuszony schematem JSON. Narzędzia: tylko WebSearch i WebFetch; analiza D48 dodatkowo 4 narzędzia Bigdata.com do odczytu. Model `gpt-…` (D105) idzie przez `_wywolaj_openai`: `codex exec` z planem ChatGPT, prompt i ścisły schemat w plikach tymczasowych, wejście na stdin, wynik i błąd ze zdarzeń JSONL. Model ocen wskazuje `ai.model_oceny()` (pole `model_oceny` w ustawieniach), a wyłączenie w Ustawieniach działa według dostawcy modelu (`ai.dostawca`).
5. **Wydarzenia (D63):** `/api/wydarzenia` (GET) bierze artykuły z `/api/wiadomosci`, składa wejście (`ai.zdarzenia_spolki`) i – gdy Haiku skończył ocenę, a nie ma wyniku albo doszły nowe zdarzenia wartościowe i minęły 2 godz. – uruchamia w tle `ai.wydarzenia` (Sonnet). Wynik w tabeli `wydarzenia`. POST to „Sprawdź w sieci”: to samo z siecią. Interfejs łączy wydarzenia z artykułami po nazwach zdarzeń.
6. **Streszczenia raportów (D64):** `/api/streszczenia` (GET) bierze listę z `/api/raporty`, wybiera komunikaty o wynikach (`raporty.streszczalny`) i najnowszy bez streszczenia streszcza w tle: `raporty.tresc_raportu` (EX-99 z SEC albo strona ESPI z Bankier.pl) → `ai.streszczenie_raportu` (Sonnet). POST: „Streść” (starszy raport) albo „rozmowa” → `roic.rozmowa` (zapis z ROIC.ai: szukanie symbolu, lista rozmów, tekst; dopasowanie do daty komunikatu ±3 dni; przy HTTP 429 jedno czekanie według `Retry-After`) → `ai.rozmowa_o_wynikach` (Sonnet, D123); brak zapisu nie uruchamia AI. Pole `serwis` mówi, skąd jest zapis; wpisy bez niego to Bigdata.com sprzed D123. Wynik w tabeli `streszczenia`.
7. **Podsumowania (D65):** `/api/wiadomosci` zapisuje artykuły w tabeli `archiwum` (90 dni). `/api/podsumowania` (GET, `okres` d/t/m) składa wejście (`podsumowania.wejscie`: artykuły bieżące i z archiwum z ocenami, wydarzenia, streszczenia raportów z okresu, kalendarz, kurs ze świec dziennych) i dla dnia uruchamia w tle `ai.podsumowanie` (Sonnet), gdy nie ma podsumowania z dziś albo doszły nowe zdarzenia wartościowe i minęły 2 godz. POST – „Podsumuj” dla dowolnego okresu. Wynik w tabeli `podsumowania`.
8. **Analiza treści (D48, D86, D92, D96, D98, D99):** `/api/analiza` (POST: `ticker`, `okres` – 1, 3, 7 albo 365 dni, `model`) → `app.do_analizy` (wszystkie artykuły o spółce z okresu, z portali branżowych i pozostałych, bez rekomendacji i szumu, jeden na zdarzenie: najnowszy z `tresc.otwieralny`, a bez takiego – najnowszy; artykuł bez daty tylko w okresie „wszystkie”; w `static/js/wiadomosci.js` liczba w `liczbaDoAnalizy`) → wątek w tle: treść stron (`tresc.py`) → `ai.analiza` (do `PACZKA_ANALIZY` = 25 artykułów jedno wywołanie; więcej – paczki, `ROWNOLEGLE_ANALIZY` = 3 naraz, i wywołanie scalające bez narzędzi Bigdata.com; numery artykułów wspólne; wejście z domeną wydawcy – `ai.domena_wydawcy` – i powodem braku treści; wysiłek z `ai.WYSILEK_ANALIZY`) → `raport.zloz` → `dane/raporty/*.html`, serwowane przez `/raporty/{plik}` z nagłówkiem CSP. Wynik w bazie pod kluczem okresu (przed D96 `rodzaj:okres`); nieudana analiza zachowuje plik poprzedniej, a GET `/api/analiza` zwraca go w polu `raport`.
9. **Odświeżanie artykułów na żądanie (D87):** `/api/wiadomosci?odswiez=true` pomija 30-minutową pamięć wiadomości spółki i przez `wiadomosci.zapomnij` – pamięć kanałów branżowych spółki.
10. **Rekomendacje biur maklerskich dla GPW (D80, D81):** `/api/rekomendacje_gpw` (tylko `.PL`) – Bankier.pl i lista Strefy Inwestorów, każde w pamięci 6 godz. (`z_pamieci_lub_blad`: błąd jawny, bez zapisu w pamięci); źródło „rekomendacje” do wyłączenia w Ustawieniach. Interfejs: sekcja w Projekcjach zamiast pustych zmian z Yahoo, potencjał od bieżącego kursu Yahoo w PLN, rekomendacje starsze niż 6 mies. wyszarzone, NIEAKTUALNE gdy brak nowszych.
11. **Wyszukiwarka i rynki (D83, D84):** `/api/szukaj` – kryptowaluty i waluty z `tickery.INSTRUMENTY`, spółki z GPW z listy screenera Yahoo (pamięć 24 godz., `bez_ogonkow` + `trafienie`), potem Yahoo Search bez powtórzeń; błąd listy albo Yahoo – dopisek `blad_gpw` / `blad_yahoo`. `/api/stan` – `rynki` i `sesja_walut`; `/api/spolka` dla `.KR`/`.FX` – statystyki ze świec dziennych z roku; `/api/wiadomosci` – Yahoo Finance i Google News EN/PL z zapytań instrumentu; kryptowaluty także z portali sekcji „kryptowaluty” (D109), pary walut bez portali branżowych.
12. **Mapa portfela (D78):** `/api/mapa` – wszystkie pozycje wyciągu: kurs i zmiana z `notowania`, sektor i kapitalizacja z `yahoo.klasyfikacja` (pamięć 6 godz.), wartość w USD z kursem walut Yahoo (pamięć 1 godz., notowania w pensach / 100). Pozycja bez wartości zostaje z powodem (`blad`, `blad_kap`); interfejs rysuje squarified treemap według sektora. Parametr `okres` (D79, inny niż `d`): zmiana ze świec dziennych z 2 lat (`swiece_z_pamieci`, pamięć wspólna z `/api/wykres`) wobec zamknięcia z ostatniej sesji przed początkiem okresu (`poczatek_okresu`, `zmiana_okresu`).
13. **Zdarzenia na wykresie (D107):** `/api/zdarzenia` – kalendarz Yahoo, świece dzienne z całej historii i `raporty.historia` (SEC, Bankier.pl) → `reakcje.zdarzenia`; pamięć 30 min, wynik z brakami poza pamięcią. Interfejs pobiera je po kalendarzu i wypełnia też kolumny „Kurs” w tabeli wyników.

## 4. Dane lokalne (`dane/`, poza gitem)

| Plik | Zawartość |
|---|---|
| `skaner.db` | tabele `notowania`, `tlumaczenia`, `oceny`, `watki`, `serwisy`, `kandydaci`, `szukania`, `analizy`, `wydarzenia`, `streszczenia`, `archiwum`, `podsumowania`, `cele` (historia celu analityków, D128) |
| `ustawienia.json` | folder wyciągów, `sec_user_agent`, `klucze` (DPAPI, prefiks `dpapi:`), `kontrola_kluczy`, `wylaczone_zrodla` |
| `obserwowane.json`, `przegladane.json` | spółki spoza portfela: obserwowane (D23) i 10 ostatnio otwartych z wyszukiwarki (D97); uszkodzone przeglądane zaczynają się od pustej listy, uszkodzone obserwowane dają `blad_obserwowanych` w `/api/stan` i HTTP 409 przy zapisie |
| `branze_spolek.json`, `tematy_spolek.json` | branże i tematy spółek; prywatne, bo zawierają spółki z wyciągu. Wpis ręczny – lista sekcji, automatyczny – `{branze, auto: "Yahoo: Sektor / Branża", data}`, z zapasu (D106) `auto: "Damodaran: Branża"`. Start aplikacji zamienia sekcje z `branzowe.POLACZONE` na nowe w pliku i w bazie (D88). Odczyt i zapis tylko przez `branzowe.wczytaj_mape` i `zapisz_mape` |
| `nazwy_lokalne.json` | nazwy spółek z Wikidata (D120), także potoczna nazwa angielska pod kluczem `en` (D125): `{ticker: {nazwy: {język: [...]}, data}}`; prywatne jak wyżej, wpis można poprawić ręcznie; pusty jest sprawdzany ponownie po 30 dniach |
| `dziennik.log` | praca aplikacji z czasem trwania (D135) i błędy: czas, wersja, typ wyjątku i miejsce w kodzie, bez treści wyjątku (D130); bez spółek i adresów zapytań; najwyżej 2 × 1 MB |
| `claude/` | pusty folder roboczy `claude -p` i `codex exec` |
| `raporty/` | raporty analiz D48 |
| `okno/` | profil WebView2 |
| `damodaran/` | pliki `.xls` Damodarana (lista firm, średnie branż według regionu) i `firmy.json` – szybszy odczyt listy firm; odświeżane najwyżej co 7 dni |

Pliki JSON zapisywane są przez plik tymczasowy i `os.replace`.

## 5. Pamięć wyników (`pamiec.Pamiec` w `trasy/`)

Wykres: 60 s (świece dzienne 15 min) · profil: 15 min · wiadomości i raporty IR: 30 min · kalendarz i projekcje: 1 godz. · fundamenty, konkurencja, kontrola jakości i właściciele: 6 godz. Wydarzenia: w bazie, nowe ułożenie najwyżej co 2 godz. (D63). Błąd źródła nie trafia do pamięci: następne otwarcie próbuje ponownie (w kontroli jakości i właścicielach także błąd jednej sekcji i źródło wyłączone w Ustawieniach). Reguła w parametrze `trzymaj` przy `Pamiec.pobierz`; ujemna ważność to odświeżenie na żądanie, przeterminowane wpisy znikają przy zapisie.

## 6. Bezpieczeństwo (zasady z CLAUDE.md w kodzie)

- **Straż hosta** (`straz_hosta`): Host spoza `127.0.0.1/localhost:port` → 400; obcy `Origin` albo `Sec-Fetch-Site: cross-site/same-site` → 403; każda zmiana stanu wymaga nagłówka `X-Skaner: 1`.
- **Strony z obcych adresów** (D138, D139, `wiadomosci.nowy_klient`): połączenie tylko ze sprawdzonym, publicznym adresem IP, także po przekierowaniu; najwyżej 15 MB na stronę po rozpakowaniu (`MAX_STRONY`). Ten klient pomija serwer proxy z ustawień systemu.
- **Nagłówki odpowiedzi** (D138): `Content-Security-Policy` (`app.CSP`, skrypty tylko z plików aplikacji) i `X-Content-Type-Options: nosniff`. Bez CSP są tylko makiety, bo mają skrypty w treści strony.
- **Treść z sieci to dane:** w interfejsie tylko `textContent`, linki wyłącznie `http(s)`; w raporcie `html.escape` i CSP; w AI wejście jako JSON, polecenie tylko w prompcie systemowym.
- **Klucze:** DPAPI (klucz konta Windows), nigdy w odpowiedzi API ani w komunikacie błędu; błędy sieci pokazują typ wyjątku, nie treść (adres mógłby zawierać klucz).
- **`claude -p`:** `--tools WebSearch,WebFetch`, `--setting-sources project` w pustym folderze, `ai.IZOLACJA` (bez hooków, `CLAUDE.md` i pamięci Claude Code, D138), `--strict-mcp-config` bez konektorów, `--no-session-persistence`.
- **`codex exec`** (D105): sandbox `read-only`, `approval_policy=never`, bez konfiguracji użytkownika; wyłączone powłoka, podgląd plików, przeglądarka, konektory, wtyczki, hooki i podagenci (`WYLACZONE_CODEX`, `USTAWIENIA_CODEX`). Z sieci tylko wyszukiwarka OpenAI. Narzędzie `apply_patch` zostaje na liście, ale zapis blokuje sandbox; może najwyżej sprawdzić, czy podany wiersz jest w podanym pliku. Wymagane logowanie planem ChatGPT; `CODEX_API_KEY` nie trafia do procesu. Po aktualizacji Codex CLI uruchom `narzedzia/p23_codex.py` (bez zużycia planu), bo nazwy funkcji się zmieniają.
- **Źródła:** robots.txt i blokady robotów są przestrzegane (D35); serwisy płatne i Seeking Alpha pomijane w analizie treści.

## 7. Testy

Wszystkie testy są w osobnym folderze `../Skaner-testy`, poza tym repozytorium (D132); polecenia uruchamia się tam.

- `npm run test:python` (pytest) – bez internetu: parser wyciągu na syntetycznym XLSX, API z atrapami źródeł i AI, straż hosta, DPAPI, deduplikacja, raport.
- pytest z `-m siec` – po jednym symbolu z każdej giełdy przez prawdziwe źródła (wymaga kluczy).
- Interfejs (`static/js/`): testy Playwright (D131), `npm test`. Do tego test ręczny użytkownika.
- GitHub Actions (`.github/workflows/kontrola.yml`): zadanie `kontrola` (D133) – instalacja zależności, składnia Pythona i JavaScriptu, start aplikacji z pustymi danymi; zadanie `playwright` (D136) – testy interfejsu z prywatnego repozytorium `Skaner-testy`. Oba są wymagane do scalenia.
- Zmiana aplikacji, która wymaga zmiany testów: gałąź o tej samej nazwie w obu repozytoriach; po scaleniu aplikacji scal też gałąź testów do `main`. Zasady pisania testów: README w `Skaner-testy`.

## 8. Typowe zmiany

- **Nowa wersja (D129, D134):** podnieś `WERSJA` w `app.py`, raz na pull request:
  - mała zmiana – liczba po kropce o 1 (1.00 → 1.01): poprawka błędu, zmiana wyglądu, nowy wskaźnik, wykres albo źródło w istniejącym widoku;
  - duża zmiana – liczba przed kropką o 1 i 00 po kropce (1.07 → 2.00): nowa zakładka albo widok, przebudowa działania aplikacji, zmiana wymagająca działania użytkownika (np. nowa konfiguracja);
  - bez zmiany numeru – sama dokumentacja, testy albo GitHub Actions.

  Przy wątpliwości decyduje użytkownik. Po scaleniu tag `vX.YY`.
- **Nowy przycisk zmieniający stan:** `wykonaj(opis, adres, dane)` z `wspolne.js`; powód niepowodzenia trafia na pasek błędu (D130).
- **Nowe źródło danych:** moduł w `zrodla/`, parametr w `utworz`, nazwa do dziennika w `OPISY_FUNKCJI`, bramka `brama(...)` z id z `ustawienia.ZRODLA`, wiersz w `ZRODLA` (sekcja „Źródła danych” w Ustawieniach), dymek w `opisy.js`, wiersz w README (konta i klucze).
- **Nowy model AI:** pomiar, decyzja w rejestrze, zmiana stałych w `ai.py` (`MODEL_OCENY`, `MODEL_PORTALI`, `MODEL_WYDARZEN`, `MODEL_RAPORTOW`, `MODEL_PODSUMOWAN`, `MODELE`); interfejs bierze nazwy z `ai.MODELE`.
- **Nowy serwis branżowy:** `zrodla/branzowe.py` (lista startowa, sekcja po podziale D102) – migracja w `Baza.uzupelnij_serwisy` doda go przy starcie.
- **Zmiana wyglądu:** najpierw makieta w `static/makieta_*.html` do akceptacji użytkownika.
