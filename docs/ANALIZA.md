# Skaner giełdowy – dokumentacja analityczna

Stan na: 2026-12-02 · Pozostałe dokumenty: [plan i rejestr decyzji](PLAN.md) · [historia i rozwój](HISTORIA_I_ROZWOJ.md)

Ten dokument zbiera pomiary i analizy, które decydują o kształcie aplikacji. Numery decyzji prowadzą do rejestru w [PLAN.md](PLAN.md).

Spółki z próbek pomiarowych występują jako „przykładowy ticker” – z numerem, gdy w jednym rozdziale jest ich kilka (numery nie łączą rozdziałów) – bez tickerów, nazw i cech, po których dałoby się je rozpoznać (D112, D113). Zamiast liczby spółek z próbki: wszystkie, prawie wszystkie, większość, część. Branże, portale i tematy branżowe zostają. Duże spółki podane jako przykład ogólny występują z nazwy.

---

## 1. P0 – pomiar źródeł danych (2026-12-02, ok. 20:40 UTC)

**Metoda.** Skrypt [`narzedzia/p0_zrodla.py`](../narzedzia/p0_zrodla.py) dla każdej spółki z próbki (akcje i ETF z kilku giełd) odpytał każde źródło. Zapisał, czy są dane, ile ich jest, jak stare są najnowsze i ile trwało zapytanie. Surowe wyniki leżą w `dane/p0/` (poza repozytorium). Pomiar odbył się po zamknięciu sesji w Europie, w trakcie sesji w USA.

**Stan kluczy:** SEC EDGAR – tak. Finnhub i FMP zmierzone w drugiej rundzie (2026-12-02, ok. 21:25 UTC) – rozdział 1.4.

### 1.1. Źródła per spółka (ile spółek ma dane)

| Źródło | USA | GPW | inne giełdy europejskie | ETF | Mediana wieku najnowszych danych | Mediana czasu zapytania |
|---|---|---|---|---|---|---|
| Yahoo – kurs | wszystkie | wszystkie | wszystkie | wszystkie | bieżący | 0,23 s |
| Yahoo – historia 5 lat (dzienna) | wszystkie | wszystkie | wszystkie | wszystkie | ostatnia sesja | 0,24 s |
| Yahoo – wiadomości (yfinance) | wszystkie | większość | wszystkie | żadna | 2,5 h | 0,15 s |
| Yahoo – kalendarz (wyniki, dywidenda) | wszystkie | wszystkie | wszystkie | żadna | – | 0,07 s |
| Yahoo – cele i rekomendacje | wszystkie | wszystkie | wszystkie | żadna | – | 0,16 s |
| Yahoo – fundamenty (rachunek wyników) | wszystkie | wszystkie | wszystkie | żadna | – | 0,38 s |
| Yahoo – dywidendy (historia) | wszystkie | wszystkie | wszystkie | wszystkie | – | 0,24 s |
| Yahoo Finance RSS | wszystkie | większość | wszystkie | żadna | 2,5 h | 0,24 s |
| Google News EN (7 dni) | wszystkie | część | wszystkie | żadna | 2,8 h | 0,30 s |
| Google News PL (7 dni) | – | wszystkie | – | – | 27 h | 0,22 s |
| Seeking Alpha RSS | wszystkie | – | – | – | 10 h | 0,24 s |
| Nasdaq RSS | wszystkie | – | – | – | 3,8 h | 2,30 s |
| SEC EDGAR (raporty) | wszystkie | – | – | – | 9 dni (najnowszy raport) | 0,35 s |
| Bankier.pl – komunikaty ESPI/EBI | – | wszystkie | – | – | – | 0,57 s |

### 1.2. Kanały ogólne (jeden kanał dla wszystkich spółek)

| Kanał | Wpisów | Z ostatnich 24 h |
|---|---|---|
| Motley Fool | 50 | 50 |
| Benzinga | 25 | 25 |
| MarketWatch | 10 | 10 |
| Investing.com | 10 | 10 |
| Bankier.pl – wiadomości | 50 | 43 |
| Bankier.pl – ESPI (wszystkie spółki GPW) | 10 | 10 |
| Strefa Inwestorów | 10 | 8 |

### 1.3. Ustalenia

1. **Yahoo Finance pokrywa wszystkie spółki z próbki** (kurs, historia, dywidendy), a wszystkie poza ETF także w kalendarzu, celach i fundamentach. Wyjątek to ETF: dla niego Yahoo nie ma fundamentów, celów ani wiadomości, co jest zrozumiałe dla funduszu.
2. **Mapowanie tickerów działa bez wyjątków.** Reguły z `tickery.py` dają właściwe spółki dla wszystkich spółek z próbki. Sprawdzone także nietypowe symbole: wskazują właściwe spółki. Plik `mapowanie.json` nie jest teraz potrzebny; kod go obsługuje, gdy pojawi się wyjątek.
3. **Kursy z Londynu bywają w pensach (GBp), nie w funtach.** Interfejs musi to pokazać wprost albo przeliczyć (1 GBP = 100 GBp).
4. **Stooq odpada jako zapas.** Pobieranie CSV zwraca 404, a strony wymagają JavaScriptu (zabezpieczenie przed automatami). Zapasem kursu dla USA może być Finnhub; dla GPW i innych giełd europejskich darmowego zapasu nie ma. Gdy Yahoo nie odpowie, aplikacja pokaże jawny stan „brak danych z Yahoo” i ostatni kurs z bazy z godziną.
5. **SEC EDGAR obejmuje wszystkie spółki z USA**, także emitentów zagranicznych (składają 6-K/20-F/40-F). Limit SEC (10 zapytań/s) wystarczy z zapasem.
6. **ESPI/EBI dla GPW: Bankier.pl** ma stronę komunikatów każdej spółki pod symbolem XTB (`/gielda/notowania/akcje/{SYMBOL}/komunikaty`), po 25–29 ostatnich komunikatów. Do tego kanał RSS `espi.xml` z 10 najnowszymi komunikatami całej giełdy, przydatny do szybkiego wykrywania nowych. Biznesradar nie odpowiada pod sprawdzonymi adresami.
7. **Wiadomości o spółkach z GPW są rzadsze.** Google News PL daje 1–33 wpisy z 7 dni na spółkę, a część dotyczy innych firm o podobnej nazwie. StockWatch.pl nie ma działającego RSS, ale jego artykuły przychodzą przez Google News PL.
8. **Rekomendacje dla GPW.** Yahoo podaje średni cel także dla spółek z GPW, ale bez dat pojedynczych rekomendacji. Reguły „rekomendacja starsza niż 6 miesięcy = NIEAKTUALNE” nie da się na tym sprawdzić. Źródło rekomendacji GPW z datami – luka do rozwiązania w etapie 5.

### 1.4. Finnhub i FMP (darmowe klucze, tylko spółki z USA)

| Źródło | USA | Mediana wieku | Mediana czasu |
|---|---|---|---|
| Finnhub – kurs | 100% | 0,4 h | 1,29 s* |
| Finnhub – wiadomości z 7 dni | 100% | 3,3 h | 1,27 s* |
| Finnhub – trendy rekomendacji (z okresem) | 100% | – | 1,25 s* |
| Finnhub – niespodzianki EPS | wszystkie z USA poza jedną (brak historii) | – | 1,23 s* |
| Finnhub – transakcje insiderów | wszystkie z USA poza emitentami zagranicznymi | – | 1,26 s* |
| Finnhub – konkurencja (peers) | 100% | – | 1,27 s* |
| FMP – profil | 100% | – | 0,47 s |
| FMP – cel konsensus, wskaźniki TTM, rachunek wyników | część | – | 0,12 s |

\* Czas zawiera celową przerwę 1,1 s (limit darmowego planu Finnhub: 60 zapytań/min).

**Ustalenia:**

1. **Finnhub to główne źródło dla USA** w rekomendacjach, niespodziankach EPS, insiderach i konkurencji. Trendy rekomendacji mają okres (np. 2026-12-01), więc dla spółek z USA da się stosować regułę „starsze niż 6 miesięcy = NIEAKTUALNE”. Wiadomości Finnhub pochodzą z: Benzinga, CNBC, ChartMill, Fintel, SeekingAlpha, Yahoo.
2. **Darmowy plan FMP obejmuje tylko część dużych spółek z USA**. Dla pozostałych zwraca HTTP 402 (wymagany plan płatny). Te same dane (cele, wskaźniki, sprawozdania) Yahoo daje dla wszystkich spółek z próbki poza ETF, więc FMP niewiele wnosi.
3. **Pełne odświeżenie Finnhub** (6 zapytań na każdą spółkę z USA) trwa minuty z powodu limitu 60 zapytań/min. Kursy to jedno zapytanie na spółkę, więc odświeżanie co 5 min jest możliwe.

### 1.5. Inne źródła: media społecznościowe, komunikaty prasowe, blogi (sonda 2026-12-02, ok. 22:30 CET)

| Źródło | Dostęp bez opłat | Wynik sondy | Ocena |
|---|---|---|---|
| X.com (API) | Nie. Od 2026 tylko płatność za użycie: 0,005 USD za odczytany wpis; darmowy plan bez odczytu (dokumentacja X, źródła zewnętrzne niezgodne co do szczegółów) | nie sprawdzano (wymaga płatnego konta) | ok. 100 USD/mies. przy 20 wpisach dziennie na spółkę. Firmy publikują na X zwykle to samo co w komunikatach prasowych i newsroomach (niżej) |
| Reddit | Tylko z kluczem OAuth po zatwierdzeniu wniosku przez Reddit (samoobsługowe klucze wyłączone 2025-11-11), użytek niekomercyjny, 100 zapytań/min | RSS 404/429, JSON 403 – bez klucza zablokowane | możliwe po złożeniu wniosku przez użytkownika |
| StockTwits | Tak, publiczny strumień per symbol, bez klucza | 200, 30 wiadomości dla jednej spółki | szybki, ale głównie opinie inwestorów indywidualnych; tylko USA |
| Bluesky | Wyszukiwanie wymaga konta (hasło aplikacji) | 403 bez logowania | mała obecność spółek |
| Hacker News (Algolia) | Tak, bez klucza | 200, 20 artykułów o jednej spółce | przydatne tylko dla spółek technologicznych |
| Newsroom spółki (RSS) | Tak | jedna spółka (kanał RSS newsroomu): 200, 20 komunikatów, najnowszy sprzed 30 min; druga: 404 | **najszybsze oficjalne źródło**, ten sam komunikat co na X; adresy per spółka do zebrania w `zrodla_ir.json` |
| PR Newswire (RSS) | Tak | 200, 20 wpisów | kanał ogólny, do filtrowania po nazwie spółki |
| GlobeNewswire, Business Wire (RSS) | – | 403 / pusty | odpadają w tej postaci |
| Parkiet, PAP Biznes, Money.pl, Business Insider PL, Comparic (RSS) | Tak | 200, 15–30 wpisów, świeże | uzupełnienie dla GPW |
| Blogi Substack (np. Fabricated Knowledge) | Tak, RSS | 200, 20 wpisów, najnowszy sprzed 4 mies. | analizy branżowe; lista blogów do wyboru, rzadkie wpisy |

**Alpha Vantage i Marketaux (darmowe klucze, sonda 2026-12-03):**

| Źródło | Wynik | Ocena |
|---|---|---|
| Alpha Vantage NEWS_SENTIMENT | 4 sprawdzone spółki: 0 artykułów, odpowiedź „This is a premium endpoint” | wiadomości z sentymentem tylko w planie płatnym – odpada |
| Marketaux `news/all` | do 3 artykułów na spółkę (limit darmowego planu), źródła przypadkowe (np. expansion.com, noticiasaominuto.com); spółki z GPW: 0. Wyszukiwarka nie zna spółek z GPW albo zwraca tylko notowanie we Frankfurcie | mało, przypadkowe źródła, brak GPW – nic nie dodaje do Yahoo, Google News i Finnhub |

Nie sprawdzone: Polygon/Massive – wiadomości.

## 2. P0 – AI przez `claude -p` (subskrypcja Pro)

Pomiar trzech sposobów wywołania (model Sonnet, pusty folder roboczy `dane/claude/`). „Koszt” to równowartość w cenach API, którą Claude Code podaje w wyniku; przy subskrypcji Pro nie jest to opłata, ale miara zużycia limitów planu.

| Wariant | Czas | Tury | Kontekst na turę | Koszt (równowartość) | Wynik |
|---|---|---|---|---|---|
| A. Bigdata.com, ustawienia użytkownika bez ograniczeń (spółka z USA) | 31 s | 6 | ok. 100 tys. tokenów | 1,02 USD | 5 trafnych wiadomości z 7 dni |
| B. Bigdata.com, ścisłe uprawnienia, wtyczki wyłączone (spółka z GPW) | 41 s | 17 | ok. 48 tys. tokenów | 0,62 USD | 3 wpisy, w tym 2 powtórzenia |
| C. Bez narzędzi: klasyfikacja 20 nagłówków z Google News (spółka z USA) | 17 s | 2 | ok. 5 tys. tokenów | 0,04 USD | 20/20: tytuł PL, typ, sentyment, waga, streszczenie dnia |

**Ustalenia:**

1. **Wariant C jest ok. 15–25 razy tańszy** od wywołań z Bigdata.com i daje komplet pól potrzebnych w widoku Artykuły.
2. **Bigdata.com dla spółek z GPW jest słaby** (3 wpisy, głównie automatyczne zestawienia wyników). Dla spółek z USA wyniki są trafne i świeże.
3. **Bezpieczeństwo.** Ustawienia użytkownika mają `defaultMode: auto`, przez co w wariancie A narzędzia działały mimo pustej listy dozwolonych. Proces, który czyta treści z sieci, musi mieć wymuszone `--permission-mode default`, `--permission-prompts none`, jawną listę dozwolonych narzędzi Bigdata.com (tylko odczyt) i zakaz pozostałych konektorów (Gmail, Kalendarz, Canva, Claude Docs). W wariancie B niedozwolone narzędzie zostało poprawnie odrzucone.
4. **Konektory claude.ai ładują się tylko z ustawieniami użytkownika** (`--setting-sources project` je wyłącza), więc ich nie pomijamy; wyłączamy za to hooki i wtyczki w `--settings`.
5. Google News zwraca ten sam artykuł z kilku serwisów – deduplikacja przed wysłaniem do AI obniży koszt i poprawi wynik.

## 3. P1 – źródła branżowe (2026-12-03, D35)

Skrypt `narzedzia/p1_branzowe.py`: 106 serwisów w 15 branżach. Dla każdego kanał RSS (podany, znaleziony na stronie głównej albo pod typową ścieżką), liczba wpisów, wiek najnowszego wpisu i zgoda `robots.txt` dla kanału. Lista według branż.

### 3.1. Wynik

| Branża | Działa (RSS) | Bez RSS, lista w HTML | Odrzucone |
|---|---|---|---|
| półprzewodniki | Semiconductor Engineering, EE Times, Tom's Hardware, TechPowerUp, ServeTheHome, Chips and Cheese, SemiAnalysis, TrendForce, DigiTimes Asia, IEEE Spectrum, TheElec, BusinessKorea, Bits&Chips, Electronics Weekly | – | The Next Platform, Blocks & Files, The Register (`robots.txt` zabrania), HPCwire (HTTP 403 – ochrona przed robotami), Fabricated Knowledge (ostatni wpis 112 dni temu) |
| oprogramowanie, AI, chmura | TechCrunch, The Verge, Ars Technica, VentureBeat, SiliconANGLE, GeekWire, Diginomica, CX Today, No Jitter, Import AI, Simon Willison, Data Center Dynamics, Data Center Frontier, Breaking Defense, Defense One | – | – |
| farmacja i ochrona zdrowia | Fierce Healthcare, Endpoints News, STAT, BioPharma Dive, Healthcare Dive, FDA – komunikaty, BioSpace | – | Fierce Pharma, Fierce Biotech (HTTP 403) |
| nieruchomości (REIT) | Commercial Observer, Bisnow | GlobeSt (4 tytuły, bez dat) | Nareit (brak listy), Net Lease Advisor (błąd połączenia) |
| energetyka i uran | World Nuclear News, NucNet, ANS Nuclear Newswire, Utility Dive, Canary Media, POWER Magazine, Electrek, Mining.com, Neutron Bytes | – | – |
| przemysł i dystrybucja | IndustryWeek, Supply Chain Dive, Manufacturing Dive, Facilities Dive, EHS Today, Electrical Wholesaling, Electronic Design | OH&S Online (30 tytułów, bez dat) | – |
| banki i płatności | Banking Dive, Payments Dive, Finextra | – | American Banker (pusty kanał) |
| edukacja | EdSurge, The PIE News, ICEF Monitor | – | – |
| dobra luksusowe | Luxury Daily, WWD, Business of Fashion | FashionNetwork (48, bez dat), Jing Daily (9, z datami) | – |
| Chiny – gospodarka | SCMP – gospodarka, Sixth Tone | Caixin Global (21, bez dat) | China Briefing (pusty kanał) |
| Polska – rynek (D21) | Parkiet, PAP Biznes, Money.pl, Business Insider Polska, Comparic | Puls Biznesu (73, z datami), StockWatch.pl (lista ESPI, z datami) | ISBnews (błąd połączenia) |
| Polska – ubezpieczenia | Gazeta Ubezpieczeniowa, Polska Izba Ubezpieczeń | – | – |
| Polska – budownictwo i infrastruktura | Rynek Infrastruktury, Inżynieria.com, Rynek Kolejowy, WNP.pl | Builder (46, bez dat) | – |
| Polska – IT i rynek pracy | ITwiz, CRN Polska, Telko.in, PulsHR, HR Dive | – | – |
| wyświetlacze OLED i elektronika drukowana | OLED-Info, Perovskite-Info | – | Printed Electronics Now (HTTP 526), IDTechEx (HTTP 404), Display Daily (ostatni wpis 246 dni temu) |

Razem: 88 kanałów RSS działa, 8 serwisów do odczytu listy z HTML, 15 odrzuconych.

### 3.2. Ustalenia

- Kanały branżowe zwracają wszystkie artykuły serwisu, nie tylko o spółce. Potrzebny filtr: nazwa spółki, produkty i tematy technologiczne (D35, lista tematów w `dane/`), a w etapie 6 ocena trafności przez AI.
- Część kanałów ma błędną strefę czasową (TheElec, BusinessKorea: wpisy „z przyszłości” o 6–7 godz., Finextra – o 76 dni, Comparic – o pół godziny). Czas z przyszłości trzeba korygować albo traktować jako nieznany.
- Strony HTML bez dat (GlobeSt, OH&S, FashionNetwork, Caixin, Builder) wymagają odczytu daty ze strony artykułu (meta `article:published_time`) – jedno dodatkowe zapytanie na nowy artykuł.
- Odrzucone przez `robots.txt` albo ochronę przed robotami (HTTP 403) nie są obchodzone (D35). Żadna strona z listy nie wymaga przeglądarki z JavaScriptem.

### 3.3. Serwisy bez RSS – odczyt ze strony (2026-12-03)

Lista artykułów ze strony głównej (odnośniki w nagłówkach i elementach `article`, ta sama domena, do 30), tytuł i data ze strony artykułu (`og:title`, JSON-LD `datePublished`, meta, `time`, data w adresie). Każdy artykuł czytany raz; najwyżej 4 zapytania naraz do serwisu. Wszystkie strony dozwolone w `robots.txt`.

| Serwis | Artykułów | Data | Pierwsze czytanie |
|---|---|---|---|
| GlobeSt | 4 | pełna | 1,8 s |
| OH&S Online | 29 | 25 tylko dzień (z adresu), 4 bez daty | 5,0 s |
| FashionNetwork | 29 | pełna | 2,5 s |
| Caixin Global | 21 | tylko dzień | 1,9 s |
| Puls Biznesu | 30 | pełna | 2,0 s (ponownie 0,5 s) |
| Builder | 30 | pełna | 25,9 s – wolny serwis |

Odrzucone: StockWatch.pl (strona wiadomości bez listy artykułów; komunikaty ESPI daje Bankier.pl), Jing Daily (strona główna to jeden biuletyn z kotwicami, bez osobnych artykułów).

### 3.4. P2 – nowe branże i sektory (2026-12-04, D51)

Skrypt `narzedzia/p2_branze.py` (te same kryteria co P1: kanał RSS albo autodiscovery na stronie, liczba wpisów, wiek najnowszego wpisu, `robots.txt`). Do bazy źródeł trafia serwis z działającym kanałem, zgodą `robots.txt` i wpisem młodszym niż 30 dni: 59 serwisów w 18 branżach. CIRE.pl odrzucony mimo działającego kanału – najnowszy wpis sprzed 164 dni. Strony bez RSS to kandydaci do odczytu HTML (jak 3.3), jeszcze niewdrożeni. HTTP 403 nie jest obchodzony (D35).

| Branża | Serwis | Kanał | Wpisów | Najnowszy (h temu) | robots.txt | Uwagi |
|---|---|---|---|---|---|---|
| ropa i gaz | OilPrice.com | https://oilprice.com/rss/main | 15 | 0.0 | tak | OK |
| ropa i gaz | Rigzone | https://www.rigzone.com/news/rss/rigzone_latest.aspx | 20 | 2.0 | tak | OK |
| ropa i gaz | Offshore Technology | https://www.offshore-technology.com/feed/ | 0 | – | ? | HTTP 403 |
| ropa i gaz | Energy Voice | https://www.energyvoice.com/feed/ | 0 | – | ? | HTTP 403 |
| ropa i gaz | Offshore Energy | https://www.offshore-energy.biz/feed/ | 50 | 1.3 | tak | OK |
| ropa i gaz | Natural Gas Intelligence | – | 0 | – | tak | brak RSS na stronie – kandydat do odczytu HTML |
| górnictwo i metale | Mining Technology | https://www.mining-technology.com/feed/ | 0 | – | ? | HTTP 403 |
| górnictwo i metale | The Northern Miner | https://www.northernminer.com/feed/ | 20 | 14.0 | tak | OK |
| górnictwo i metale | Mining Weekly | – | 0 | – | tak | brak RSS na stronie – kandydat do odczytu HTML |
| górnictwo i metale | Kitco News | – | 0 | – | tak | brak RSS na stronie – kandydat do odczytu HTML |
| górnictwo i metale | Mining.com | https://www.mining.com/feed/ | 36 | 14.1 | tak | OK |
| chemia i materiały | Chemistry World | – | 0 | – | tak | brak RSS na stronie – kandydat do odczytu HTML |
| chemia i materiały | C&EN | https://cen.acs.org/content/cen/rss/latestnews.xml | 0 | – | ? | HTTP 404 |
| chemia i materiały | Plastics News | – | 0 | – | ? | HTTP 403 |
| chemia i materiały | Packaging Dive | https://www.packagingdive.com/feeds/news/ | 10 | 17.9 | tak | OK |
| chemia i materiały | Construction Dive | https://www.constructiondive.com/feeds/news/ | 10 | 13.6 | tak | OK |
| lotnictwo i obronność | Breaking Defense | https://breakingdefense.com/feed/ | 15 | 13.2 | tak | OK |
| lotnictwo i obronność | Defense One | https://www.defenseone.com/rss/all/ | 23 | 12.4 | tak | OK |
| lotnictwo i obronność | Defense News | https://www.defensenews.com/arc/outboundfeeds/rss/?outputType=xml | 10 | 13.4 | tak | OK |
| lotnictwo i obronność | Simple Flying | https://simpleflying.com/feed/ | 10 | 1.5 | tak | OK |
| lotnictwo i obronność | SpaceNews | https://spacenews.com/feed/ | 13 | 16.2 | tak | OK |
| lotnictwo i obronność | Aerospace Global News | https://aerospaceglobalnews.com/feed/ | 10 | 0.4 | tak | OK |
| lotnictwo i obronność | The War Zone | https://www.twz.com/feed | 37 | 9.6 | tak | OK |
| transport i logistyka | FreightWaves | https://www.freightwaves.com/news/feed | 56 | 10.3 | tak | OK |
| transport i logistyka | The Loadstar | https://theloadstar.com/feed/ | 10 | 14.6 | tak | OK |
| transport i logistyka | Splash247 | https://splash247.com/feed/ | 10 | 1.1 | tak | OK |
| transport i logistyka | Railway Age | https://www.railwayage.com/feed/ | 0 | – | ? | HTTP 403 |
| transport i logistyka | Supply Chain Dive | https://www.supplychaindive.com/feeds/news/ | 10 | 13.5 | tak | OK |
| transport i logistyka | Trucking Dive | https://www.truckingdive.com/feeds/news/ | 10 | 19.3 | tak | OK |
| motoryzacja i pojazdy elektryczne | InsideEVs | https://insideevs.com/rss/articles/all/ | 20 | 11.0 | tak | OK |
| motoryzacja i pojazdy elektryczne | electrive | https://www.electrive.com/feed/ | 30 | 16.0 | tak | OK |
| motoryzacja i pojazdy elektryczne | CleanTechnica | https://cleantechnica.com/feed/ | 45 | 5.8 | tak | OK |
| motoryzacja i pojazdy elektryczne | Electrek | https://electrek.co/feed/ | 150 | 9.8 | tak | OK |
| motoryzacja i pojazdy elektryczne | Teslarati | https://www.teslarati.com/feed/ | 10 | 4.9 | tak | OK |
| motoryzacja i pojazdy elektryczne | Autoblog | – | 0 | – | ? | HTTP 403 |
| handel detaliczny i e-commerce | Retail Dive | https://www.retaildive.com/feeds/news/ | 10 | 16.2 | tak | OK |
| handel detaliczny i e-commerce | Modern Retail | https://www.modernretail.co/feed/ | 10 | 5.5 | tak | OK |
| handel detaliczny i e-commerce | Retail Gazette | https://www.retailgazette.co.uk/feed/ | 0 | – | ? | HTTP 403 |
| handel detaliczny i e-commerce | Grocery Dive | https://www.grocerydive.com/feeds/news/ | 10 | 17.5 | tak | OK |
| handel detaliczny i e-commerce | Marketplace Pulse | https://www.marketplacepulse.com/articles/recent.atom | 20 | 21.0 | tak | OK |
| żywność i dobra codziennego użytku | Food Dive | https://www.fooddive.com/feeds/news/ | 10 | 14.5 | tak | OK |
| żywność i dobra codziennego użytku | Just Food | https://www.just-food.com/feed/ | 0 | – | ? | HTTP 403 |
| żywność i dobra codziennego użytku | Food Navigator | – | 0 | – | tak | brak RSS na stronie – kandydat do odczytu HTML |
| żywność i dobra codziennego użytku | Beverage Daily | – | 0 | – | tak | brak RSS na stronie – kandydat do odczytu HTML |
| żywność i dobra codziennego użytku | CosmeticsDesign | – | 0 | – | ? | HTTP 410 |
| hotele, podróże i rozrywka | Skift | https://skift.com/feed/ | 10 | 12.1 | tak | OK |
| hotele, podróże i rozrywka | Hotel Dive | https://www.hoteldive.com/feeds/news/ | 10 | 19.8 | tak | OK |
| hotele, podróże i rozrywka | PhocusWire | – | 0 | – | tak | brak RSS na stronie – kandydat do odczytu HTML |
| hotele, podróże i rozrywka | Restaurant Dive | https://www.restaurantdive.com/feeds/news/ | 10 | 15.3 | tak | OK |
| hotele, podróże i rozrywka | CDC Gaming Reports | https://cdcgaming.com/feed/ | 20 | 15.1 | tak | OK |
| media i telekomunikacja | Light Reading | – | 0 | – | tak | brak RSS na stronie – kandydat do odczytu HTML |
| media i telekomunikacja | Mobile World Live | https://www.mobileworldlive.com/feed/ | 30 | 0.6 | tak | OK |
| media i telekomunikacja | Deadline | https://deadline.com/feed/ | 12 | 0.9 | tak | OK |
| media i telekomunikacja | The Hollywood Reporter | https://www.hollywoodreporter.com/feed/ | 10 | 1.3 | tak | OK |
| media i telekomunikacja | Telecompetitor | https://www.telecompetitor.com/feed/ | 10 | 14.3 | tak | OK |
| media i telekomunikacja | Digiday | https://digiday.com/feed/ | 15 | 5.5 | tak | OK |
| gry wideo | GamesIndustry.biz | https://www.gamesindustry.biz/feed | 100 | 1.7 | tak | OK |
| gry wideo | Game Developer | https://www.gamedeveloper.com/rss.xml | 50 | 14.0 | tak | OK |
| gry wideo | VGC | https://www.videogameschronicle.com/feed/ | 10 | 0.0 | tak | OK |
| gry wideo | PC Gamer | https://www.pcgamer.com/rss/ | 50 | 5.1 | tak | OK |
| gry wideo | Gry Online – newsy | https://www.gry-online.pl/rss/news.xml | 30 | 13.1 | tak | OK |
| cyberbezpieczeństwo | The Record | https://therecord.media/feed | 5 | 14.2 | brak pliku | OK |
| cyberbezpieczeństwo | BleepingComputer | https://www.bleepingcomputer.com/feed/ | 15 | 0.8 | tak | OK |
| cyberbezpieczeństwo | SecurityWeek | https://www.securityweek.com/feed/ | 10 | 1.6 | tak | OK |
| cyberbezpieczeństwo | Dark Reading | https://www.darkreading.com/rss.xml | 50 | 11.7 | tak | OK |
| cyberbezpieczeństwo | Cybersecurity Dive | https://www.cybersecuritydive.com/feeds/news/ | 10 | 18.8 | tak | OK |
| wyroby medyczne | MedTech Dive | https://www.medtechdive.com/feeds/news/ | 10 | 13.5 | tak | OK |
| wyroby medyczne | MassDevice | https://www.massdevice.com/feed/ | 0 | – | ? | HTTP 403 |
| wyroby medyczne | Medical Device Network | https://www.medicaldevice-network.com/feed/ | 0 | – | ? | HTTP 403 |
| ubezpieczenia | Insurance Journal | https://www.insurancejournal.com/rss/news/ | 30 | 4.3 | tak | OK |
| ubezpieczenia | Artemis | https://www.artemis.bm/feed/ | 10 | 0.5 | tak | OK |
| ubezpieczenia | Reinsurance News | https://www.reinsurancene.ws/feed/ | 10 | 0.0 | tak | OK |
| ubezpieczenia | Insurance Business | – | 0 | – | tak | brak RSS na stronie – kandydat do odczytu HTML |
| zarządzanie aktywami i kryptowaluty | InvestmentNews | – | 0 | – | tak | brak RSS na stronie – kandydat do odczytu HTML |
| zarządzanie aktywami i kryptowaluty | CoinDesk | https://www.coindesk.com/arc/outboundfeeds/rss/ | 0 | – | ? | HTTP 429 |
| zarządzanie aktywami i kryptowaluty | The Block | https://www.theblock.co/rss.xml | 20 | 3.1 | tak | OK |
| zarządzanie aktywami i kryptowaluty | Ledger Insights | https://www.ledgerinsights.com/feed/ | 1 | 15.3 | tak | OK |
| Polska – energetyka | WysokieNapiecie.pl | https://wysokienapiecie.pl/feed/ | 10 | 0.6 | tak | OK |
| Polska – energetyka | BiznesAlert | https://biznesalert.pl/feed/ | 10 | 3.7 | tak | OK |
| Polska – energetyka | Gramwzielone.pl | – | 0 | – | tak | brak RSS na stronie – kandydat do odczytu HTML |
| Polska – energetyka | CIRE.pl | https://www.cire.pl/rss/kraj.xml | 30 | 3940.5 | tak | OK |
| Polska – banki i finanse | Bank.pl | https://bank.pl/feed/ | 0 | – | tak | kanał bez wpisów |
| Polska – banki i finanse | Obserwator Finansowy | https://www.obserwatorfinansowy.pl/feed/ | 0 | – | tak | kanał bez wpisów |
| Polska – banki i finanse | Comparic.pl | https://comparic.pl/feed/ | 20 | -0.1 | tak | OK |
| Polska – handel | wiadomoscihandlowe.pl | – | 0 | – | tak | brak RSS na stronie – kandydat do odczytu HTML |
| Polska – handel | dlahandlu.pl | https://www.dlahandlu.pl/rss/nowoczesny.xml | 20 | 0.2 | tak | OK |
| Polska – handel | Retailnet.pl | https://retailnet.pl/feed/ | 10 | 2.5 | tak | OK |

Razem 87 serwisów, działa 60.

### 3.5. Kandydaci HTML z P2 i TrendForce (2026-12-05)

Pomiar tym samym kodem co aplikacja (`lista_z_html`, `artykul_z_html`, robots.txt): lista artykułów ze strony głównej, daty z 4 pierwszych artykułów, wiek najnowszego.

| Branża | Serwis | Artykułów na stronie | Daty | Najnowszy (h temu) | Wynik |
|---|---|---|---|---|---|
| ropa i gaz | Natural Gas Intelligence | 30 | 4/4 | 15 | dodany |
| górnictwo i metale | Mining Weekly | 0 | – | – | odrzucony: lista ładowana skryptem |
| górnictwo i metale | Kitco News | 0 | – | – | odrzucony: lista ładowana skryptem |
| chemia i materiały | Chemistry World | 30 | 0/4 | – | odrzucony: artykuły bez daty |
| żywność i dobra codziennego użytku | Food Navigator | 19 | 4/4 | 37 | dodany |
| żywność i dobra codziennego użytku | Beverage Daily | 20 | 4/4 | 37 | dodany |
| hotele, podróże i rozrywka | PhocusWire | 1 | 1/1 | 32 | odrzucony: 1 artykuł na stronie |
| media i telekomunikacja | Light Reading | 3 | 2/3 | 44 | odrzucony: 3 artykuły na stronie |
| ubezpieczenia | Insurance Business | 0 | – | – | odrzucony: lista ładowana skryptem |
| zarządzanie aktywami i kryptowaluty | InvestmentNews | 23 | 4/4 | 21 | dodany |
| Polska – energetyka | Gramwzielone.pl | 30 | 4/4 | 6 | dodany |
| Polska – handel | wiadomoscihandlowe.pl | 30 | 4/4 | 1 | dodany |

TrendForce: kanał RSS (`/news/rss`, `/news/feed/`) oddaje stałą kopię z 01.07.2026. Strony z listą artykułów są aktualne: `/news/` (7 artykułów, 2 z nich w karuzeli poza nagłówkami – odczyt bierze też odnośniki z datą w adresie) i `/presscenter/news` (5 komunikatów prasowych z danymi o rynku pamięci).

Odczyt treści do analizy D48: TheElec – pierwszy element `article` to menu; po zmianie (element z największą ilością tekstu) 1,4–3 tys. znaków zamiast 0. TechPowerUp – ok. 950 znaków, po kilku zapytaniach z rzędu HTTP 403 (bez obchodzenia, D35).

## 4. P4 – Właściciele i Kontrola jakości (2026-12-06, etap 5b, D33)

**Metoda.** Skrypt [`narzedzia/p4_wlasciciele_jakosc.py`](../narzedzia/p4_wlasciciele_jakosc.py) dla próbki spółek sprawdził źródła akcjonariatu i transakcji insiderów oraz to, czy sprawozdania roczne Yahoo mają pola do Piotroski F i Altman Z. Surowe wyniki w `dane/p4/` (poza repozytorium). Strony akcjonariatu GPW sprawdzone osobno, po kontroli robots.txt, z jawnym nagłówkiem `SkanerGieldowy`.

### 4.1. Właściciele

| Źródło | USA | GPW | inne giełdy europejskie | ETF | Świeżość |
|---|---|---|---|---|---|
| Yahoo – struktura (% insiderów, % instytucji, liczba instytucji) | wszystkie | wszystkie | wszystkie | żadna | – |
| Yahoo – 10 największych instytucji (z 13F) | prawie wszystkie | część | wszystkie | żadna | mediana 67 dni od daty stanu |
| Yahoo – 10 największych funduszy | prawie wszystkie | część | wszystkie | żadna | mediana 67 dni |
| Yahoo – transakcje insiderów | prawie wszystkie | żadna | żadna | żadna | mediana 17 dni |
| Finnhub – transakcje insiderów | prawie wszystkie | – | – | – | mediana 9 dni |
| Finnhub – akcjonariusze, fundusze | żadna (HTTP 403 – plan płatny) | – | – | – | – |
| SEC EDGAR – Form 4 z 12 mies. | prawie wszystkie | – | – | – | – |
| SEC EDGAR – Schedule 13D/13G z 12 mies. | prawie wszystkie | – | – | – | – |
| Bankier.pl – tabela „Najwięksi akcjonariusze” z datą zmiany | – | wszystkie | – | – | daty zmian od 2016 do 2026-11 |
| Bankier.pl – komunikaty, kategoria „Akcjonariusze” (`main_category=27`) | – | wszystkie | – | – | kategorie od listopada 2025 |

**Ustalenia:**

1. **Brak Form 4 i transakcji insiderów to emitenci zagraniczni** (składają 20-F/40-F/6-K; ich insiderzy nie składają Form 4). Spółki, które debiutowały niedawno, mają krótką listę zgłoszeń – nie jest to obcięcie danych przez SEC.
2. **Akcjonariusze w USA:** Finnhub ma ich tylko w planie płatnym. Yahoo podaje 10 największych instytucji i funduszy z datą stanu (raporty 13F, kwartalne, z opóźnieniem do 45 dni) oraz strukturę procentową. Pełne 13F z SEC wymagałoby przeszukania zgłoszeń wszystkich funduszy – pominięte.
3. **Akcjonariusze na GPW:** Bankier.pl (strona `/akcjonariat`) daje tabelę z liczbą akcji, głosów, udziałem i datą zmiany dla wszystkich spółek; robots.txt pozwala. BiznesRadar i Strefa Inwestorów mają te same dane (robots.txt pozwala; adres Strefy wymaga nazwy spółki w ścieżce). StockWatch: HTTP 404 pod sprawdzanym adresem. Yahoo dla GPW podaje tylko strukturę procentową, a instytucje tylko dla nielicznych.
4. **Zmiany w akcjonariacie i transakcje zarządu na GPW:** kategoria „Akcjonariusze” w komunikatach Bankier.pl zbiera zawiadomienia z art. 69 ustawy o ofercie i z art. 19 MAR (dla jednej ze spółek 13 komunikatów od listopada 2025). Wcześniejsze komunikaty nie mają kategorii; reguły na tytule dają fałszywe trafienia (np. „zawiadomienie akcjonariuszy o zamiarze połączenia”).
5. **Inne giełdy europejskie:** tylko Yahoo (struktura i 10 instytucji). ETF: brak danych o właścicielach – jawny brak.

### 4.2. Kontrola jakości

| Dane | USA | GPW | inne giełdy europejskie |
|---|---|---|---|
| Piotroski F – komplet pól z dwóch ostatnich lat | prawie wszystkie | większość | wszystkie |
| Altman Z – komplet pól | prawie wszystkie | prawie wszystkie | wszystkie |
| Lata sprawozdań rocznych w Yahoo | 3–5 (mediana 5) | 4–5 | 5 |
| Wskaźniki z `info` Yahoo (ROE, ROA, marże, dług/kapitał, płynność bieżąca, FCF, wzrost przychodów i zysku, wypłata dywidendy) | prawie wszystkie | większość – wszystkie | wszystkie |
| FMP – wartość godziwa DCF | część (reszta HTTP 402 – plan płatny) | – | – |

Mediana czasu pobrania sprawozdań Yahoo: 0,72 s na spółkę.

**Ustalenia:**

1. **Braki w Piotroski F:** „Long Term Debt” brak u kilku spółek (najpewniej bez długu długoterminowego, ale Yahoo tego nie mówi wprost); „Gross Profit” brak u instytucji finansowych i u jednej spółki spoza finansów. Podstawienie zera byłoby wartością zmyśloną – kryterium bez danych trzeba pokazać jako brak.
2. **Instytucje finansowe:** brak aktywów i zobowiązań bieżących, u banku także EBIT. Altman Z i część kryteriów Piotroskiego nie mają dla nich sensu – trzeba je oznaczyć „nie dotyczy”, nie „brak danych”.
3. **Wartość godziwa:** jedyne gotowe źródło (FMP DCF) obejmuje część spółek z USA i żadnej spoza USA. Własny model DCF z Yahoo (wolne przepływy, prognozy wzrostu) jest możliwy, ale wynik zależy od założeń (stopa dyskontowa, wzrost), więc wymaga decyzji o metodzie i pokazania założeń.

### 4.3. Inne giełdy akcji z oferty XTB (2026-12-06)

Pytanie użytkownika: co, jeśli w wyciągu pojawią się spółki z innych giełd dostępnych w XTB (XTB podaje 16 giełd akcji). Skaner obsługuje 6 (USA, GPW, Paryż, Londyn, Frankfurt, Amsterdam); symbol XTB z innym przyrostkiem przerywa budowę listy spółek (`tickery.rozbij` zgłasza błąd poza obsługą wyjątku w `/api/stan`). Pomiar Yahoo na jednej dużej spółce z każdej giełdy (te same funkcje co P4):

| Giełda | Symbol Yahoo | Waluta | Kurs, historia 5 l., wiadomości, kalendarz, cel | Piotroski F / Altman Z | Struktura / instytucje |
|---|---|---|---|---|---|
| Madryt | SAN.MC | EUR | tak | brak (bank – nie dotyczy) | tak / tak |
| Mediolan | ENI.MI | EUR | tak | tak / tak | tak / tak |
| Zurych | NESN.SW | CHF | tak | brak „Long Term Debt” / tak | tak / tak |
| Kopenhaga | NOVO-B.CO | DKK | tak | tak / tak | tak / tak |
| Sztokholm | VOLV-B.ST | SEK | tak | tak / tak | tak / tak |
| Oslo | EQNR.OL | NOK | tak | tak / tak | tak / tak |
| Helsinki | NOKIA.HE | EUR | tak | tak / tak | tak / tak |
| Praga | CEZ.PR | CZK | tak | tak / tak | tak / tak |
| Bruksela | ABI.BR | EUR | tak | tak / tak | tak / tak |
| Lizbona | EDP.LS | EUR | tak | tak / tak | tak / tak |
| Frankfurt (kontrola) | SAP.DE | EUR | tak | tak / tak | tak / tak |
| Amsterdam (kontrola) | duża spółka z Amsterdamu | EUR | tak | tak / tak | tak / tak |

**Ustalenia:** Yahoo pokrywa wszystkie sprawdzone giełdy tak samo jak obsługiwane. Źródła dodatkowe zostają lokalne: Finnhub, FMP i SEC tylko USA, Bankier.pl tylko GPW, raporty IR dla innych giełd – jawny brak (D29). Przyrostki giełd w symbolach XTB i godziny sesji potwierdza specyfikacja instrumentów XTB (rynek zorganizowany, 12.2024), przekazana przez użytkownika 2026-12-06 (D61).

### 4.4. P5 – symbol XTB → symbol Yahoo dla nowych giełd (2026-12-06, D61)

Próbka: 94 symbole akcji ze specyfikacji instrumentów XTB (dokument publiczny XTB). Skrypt: `narzedzia/p5_gieldy_xtb.py`. Kandydat jest trafny, gdy Yahoo podaje kurs w walucie giełdy; nazwa spółki sprawdzona ręcznie.

| Sposób | Trafienia | Przykłady |
|---|---|---|
| symbol wprost + przyrostek Yahoo | 71 | ITX.ES → ITX.MC, NESN.CH → NESN.SW, WRT1V.FI → WRT1V.HE |
| myślnik przed klasą akcji A/B (Kopenhaga, Sztokholm) | 11 | NOVOB.DK → NOVO-B.CO, VOLVB.SE → VOLV-B.ST |
| bez końcowej cyfry (Madryt) | 5 | SAN1.ES → SAN.MC, ACX1.ES → ACX.MC |
| brak trafienia | 7 | ROG.CH, SIK.CH, NDA.DK, HMB.SE, NOKIASEK.SE, AKERBP.NO, NDA.FI |

**Ustalenia:**

- Reguła z myślnikiem nie jest jednoznaczna: ALFA.SE, GMAB.DK i PNDORA.DK to symbole wprost. Trafiły do wyjątków w `mapowanie.json`.
- Brakujące symbole sprawdzono ręcznie: SIKA.SW, NDA-DK.CO, HM-B.ST, NOKIA-SEK.ST, AKRBP.OL i NDA-FI.HE trafiły do wyjątków.
- ROG.CH to walory Roche bez prawa głosu, a Yahoo nie ma dla ROG.SW notowań. RO.SW to akcje na okaziciela, inny instrument z inną ceną. ROG.CH dostaje więc jawny brak, bez podstawiania RO.SW.
- Spółki spoza próbki z nietypowym symbolem pokażą „brak danych z Yahoo”, nie dane innej spółki. Poprawka to nowy wyjątek w `mapowanie.json`.
- Godziny sesji ciągłej według specyfikacji XTB (czas środkowoeuropejski):
  - Madryt, Mediolan, Bruksela, Lizbona: 9:00–17:30;
  - Zurych: 9:00–17:20;
  - Sztokholm i Helsinki: 9:00–17:25;
  - Kopenhaga: 9:00–16:55;
  - Oslo: 9:00–16:20.

  W `gieldy.py` są przeliczone na czas lokalny: Helsinki 10:00–18:25, Lizbona 8:00–16:30.
- Dla Pragi specyfikacja nie podaje sesji akcji. Sesja ciągła PSE trwa 9:00–16:10 (Investiční centrum, Fio). Godziny są tylko zapasem; stan sesji pochodzi z Yahoo.

### 4.5. P6 – progi ocen według branży (2026-12-06, D62)

Pytanie użytkownika: czy da się oceniać wskaźniki względem branży spółki zamiast progów ogólnych. Źródło: zbiory Aswatha Damodarana (NYU Stern), darmowe, aktualizowane co styczeń. Obecne mają datę 06.01.2026 (`Last-Modified` 08.01.2026). robots.txt pozwala. Pliki `.xls` wymagają biblioteki `xlrd` (2.0.2, zainstalowana do pomiaru, poza `requirements.txt`). Skrypt: `narzedzia/p6_progi_branzowe.py`, pliki w `dane/p6/`.

| Zbiór | Co daje | Regiony |
|---|---|---|
| `indname.xls` (22 MB) | 48 157 spółek: ticker giełdowy, branża (94 branże), kraj, region | wszystkie |
| `margin*.xls` | marża brutto, operacyjna, netto – średnia ważona branży | USA, Europa, rynki wschodzące, Japonia, Kanada i Australia, Chiny, Indie, świat |
| `roe*.xls` | ROE branży | jw. |
| `dbtfund*.xls` | dług do kapitału (księgowy i rynkowy), pokrycie odsetek | jw. |
| brak | płynność bieżąca, ROA, wzrost r/r | – |

**Pokrycie próbki:** prawie wszystkie spółki mają branżę i komplet średnich (giełdy europejskie w regionie „Developed Europe”). Bez dopasowania zostają spółki spoza listy Damodarana – dla nich progi ogólne. Najmniejsza branża w próbce ma 14 firm, mediana ok. 100.

**Ustalenia:**

- Dopasowanie po tickerze działa dla spółek notowanych na swojej giełdzie macierzystej.
- Emitenci zagraniczni notowani w USA są na liście pod giełdą macierzystą i innym symbolem. Samo dopasowanie po symbolu dało też złe spółki (ten sam symbol na innej giełdzie). Zapas musi więc porównywać nazwę z Yahoo (pierwsze 3 słowa, dokładnie jedno trafienie). Ta reguła znalazła emitentów zagranicznych bez pomyłek.
- Średnia Damodarana to średnia ważona (suma zysków do sumy przychodów), nie mediana. Duże spółki mają w niej większą wagę. Przykład: Semiconductor w USA – marża brutto 59,0%, ROE 31,4%; Insurance (General) w Europie – marża netto 8,2%, ROE 18,7%.
- Dług do kapitału Damodarana to D/(D+E), a Yahoo podaje D/E. Przeliczenie: D/E = DC / (1 − DC).

**13D/13G (przy okazji pomiaru nazw do makiety):** lista zgłoszeń z `data.sec.gov/submissions` spółki zawiera też zgłoszenia złożone przez samą spółkę o innych emitentach. Przykład: przykładowy ticker o dwóch innych emitentach. Licznik 13D/G z P4 obejmował oba rodzaje. Rozdzielenie wymaga pola `issuerCik` z dokumentu `primary_doc.xml`. Nazwa inwestora i udział są w polach `reportingPersonName` i `classPercent`.

## 5. P7 – Wydarzenia z tytułów artykułów (2026-12-06, etap 6, D63)

Pytanie: czy Claude złoży z artykułów spółki wydarzenia (kategoria, streszczenie po polsku, wpływ na biznes, siła i kierunek wpływu) i ile to kosztuje z limitu Pro. Skrypt: `narzedzia/p7_wydarzenia.py`, wyniki w `dane/p7/` (poza repozytorium).

**Wejście:**
- artykuły z 7 dni po ocenie Haiku (D42–D46), zgrupowane po zdarzeniu (D37);
- bez artykułów „nie o tej spółce”, szumu, powtórzonych rekomendacji i artykułów tematycznych z portali branżowych;
- dla każdego zdarzenia: nazwa, wątek, wydawcy, do 5 tytułów, czas pierwszej publikacji.

| Spółka · wariant | Model, wysiłek | Czas | Koszt (równowartość) | Zdarzeń → wydarzeń | Siła: wysoki / średni / niski |
|---|---|---|---|---|---|
| Przykładowy ticker 1 · A | Sonnet, low | 21 s | 0,136 USD | 102 → 15 | 5 / 6 / 4 |
| Przykładowy ticker 1 · B (sieć dla „wysoki”) | Sonnet, medium | 55 s | 0,229 USD | 102 → 20 (3 sprawdzone) | 4 / 12 / 4 |
| Przykładowy ticker 1 · C | Haiku, low | 66 s | 0,015 USD | 102 → 23 | 10 / 10 / 3 |
| Przykładowy ticker 2 · A | Sonnet, low | 30 s | 0,122 USD | 84 → 22 | 4 / 11 / 7 |
| Przykładowy ticker 3 · A | Sonnet, low | 5 s | 0,019 USD | 3 → 2 | 0 / 0 / 2 |

**Ustalenia:**

- **Sonnet z tytułów (A):** wydarzenia trafne i zwięzłe. Przedruki i omówienia tego samego wydarzenia łączy (np. jedno wydarzenie z 10 źródeł). Zdarzenia bez nowej informacji pomija – wydarzenia obejmują ok. połowę zdarzeń.
- **Sprawdzenie w sieci (B):** konkretne daty, liczby i nazwy dokumentów (np. nazwy formularzy SEC, terminy raportów, spadek kursu w dniu ogłoszenia). Doniesienia z anonimowych źródeł model oznacza jako takie.
- **Haiku (C):** tańszy, ale wolniejszy na tym zadaniu. Zawyża siłę wpływu (10 z 23 „wysoki”, w tym wydarzenie z 1 źródła bez szczegółów) i dokleja do streszczenia fakty z innych zdarzeń.
- **GPW:** mało artykułów o spółce (przykładowy ticker 3: 6 w 7 dni), więc widok będzie ubogi.
- **Koszt:** jedno przeliczenie A to do ok. 0,14 USD równowartości na spółkę z limitu Pro (tabela wyżej). Stąd liczenie tylko przy otwarciu spółki i tylko przy nowych zdarzeniach (D63).


## 6. P8 – Podsumowanie raportów wynikowych (2026-12-06, etap 6, D64)

Pytanie: czy Claude streści raport o wynikach z treści, którą skaner już umie pobrać, i czy Bigdata.com ma zapis rozmowy o wynikach (transkrypcję), z której da się odczytać nastrój zarządu. Skrypt: `narzedzia/p8_raporty.py`, wyniki w `dane/p8/` (poza repozytorium).

**Treść raportu:**
- USA: załączniki 99.x do 8-K (punkt 2.02) i 6-K z SEC EDGAR – komunikat prasowy, u jednej spółki także komentarz CFO z prognozą. 12–46 tys. znaków na raport.
- GPW: strona komunikatu ESPI na Bankier.pl. Zawiera tylko „Wybrane dane finansowe” (tabela, ok. 8 tys. znaków), bez komentarza zarządu i prognozy. Pełne sprawozdanie jest w PDF; skaner nie ma biblioteki do czytania PDF.
- Emitent zagraniczny: wyniki są w 6-K „quarterly filings” (załącznik 99.1). Lista raportów nie oznacza ich jako wynikowych, bo 6-K nie ma punktów jak 8-K.

| Spółka · wariant | Model | Wejście | Czas | Koszt (równowartość) | Liczby · prognoza · nastrój |
|---|---|---|---|---|---|
| Przykładowy ticker 1 · A | Sonnet | 46 tys. znaków (komunikat, komentarz CFO) | 13 s | 0,113 USD | 8 · tak · optymistyczny |
| Przykładowy ticker 1 · C | Haiku | jak wyżej | 10 s | 0,008 USD | 8 · tak · optymistyczny |
| Przykładowy ticker 1 · T | Sonnet + Bigdata.com | transkrypcja rozmowy (Quartr) | 43 s | 0,881 USD | 8 · tak · optymistyczny, z zastrzeżeniami |
| Przykładowy ticker 2 · A | Sonnet | 19 tys. znaków | 13 s | 0,063 USD | 8 · tak · optymistyczny |
| Przykładowy ticker 3 · A | Sonnet | 12 tys. znaków | 10 s | 0,042 USD | 8 · tak · optymistyczny |
| Przykładowy ticker 4 · A | Sonnet | 8 tys. znaków (wybrane dane) | 9 s | 0,042 USD | 8 · nie · brak |
| Przykładowy ticker 4 · C | Haiku | jak wyżej | 13 s | 0,003 USD | 8 · nie · brak |

**Ustalenia:**

- **Zgodność liczb:** wszystkie sprawdzone liczby zgadzają się z dokumentami. Sprawdzone: przychody, zysk operacyjny, EPS, wolne przepływy, prognoza przykładowego tickera 1 i zyski przykładowego tickera 4. Zmianę r/r model liczy z podanych liczb (np. wolne przepływy r/r).
- **Prognoza:** spółki z USA – z liczbami z raportu (przychody z przedziałem i przedział marży). Spółka z GPW – brak, bo komunikat ESPI jej nie zawiera; model mówi to wprost.
- **Nastrój zarządu z komunikatu:** opiera się na cytatach prezesa, więc w USA prawie zawsze wychodzi „optymistyczny”. Zastrzeżenia zarządu widać dopiero w zapisie rozmowy.
- **Rozmowa o wynikach (T):** Bigdata.com ma transkrypcję przykładowego tickera 1 z dnia publikacji. Daje to, czego nie ma w komunikacie: podniesioną prognozę na kolejny rok obrotowy, pytania analityków i ton z zastrzeżeniami. Kosztuje ok. 8 razy więcej niż streszczenie komunikatu. Dla GPW Bigdata.com jest słaby (P0).
- **Haiku (C):** liczby i prognoza tak samo trafne, koszt ok. 15 razy niższy. Raz popełnił błąd językowy w słowie („niewiastko”). Sonnet pisze staranniej.
- **Koszt:** raport wynikowy wychodzi raz na kwartał na spółkę; streszczenie Sonnetem to 0,04–0,11 USD równowartości na raport (tabela wyżej).

## 7. P9 – Podsumowania dzienne, tygodniowe i miesięczne z Wnioskami (2026-12-07, etap 6)

Pytanie: czy Claude złoży z danych, które skaner już ma, podsumowanie „co się działo ze spółką” za dzień, tydzień i miesiąc oraz wnioski dla inwestora (argumenty za, argumenty przeciw, co obserwować), ile to trwa i kosztuje. Wejście bez nowych zapytań do sieci (wybór użytkownika 2026-12-06): zdarzenia z ocenionych artykułów z okresu (jak wejście Wydarzeń, D63, najwyżej 60), wydarzenia ułożone przez Sonnet, streszczenia raportów wynikowych z okresu (D64), zmiana kursu w okresie (Yahoo, świece dzienne) i nadchodzące wydarzenia z kalendarza. Jedno wywołanie daje podsumowanie i Wnioski. Skrypt: `narzedzia/p9_podsumowania.py`, wyniki w `dane/p9/` (poza repozytorium). Pomiar w niedzielę 06.12.2026 wieczorem.

| Spółka · okres | Model | Wejście | Czas | Koszt (równowartość) |
|---|---|---|---|---|
| Przykładowy ticker 1 · dzień | Sonnet | 35 zdarzeń, 10 wydarzeń, 15 tys. znaków | 10 s | 0,069 USD |
| Przykładowy ticker 1 · dzień | Haiku | jak wyżej | 14 s | 0,005 USD |
| Przykładowy ticker 1 · tydzień | Sonnet | 60 zdarzeń (ze 108), 18 wydarzeń, 27 tys. znaków | 11 s | 0,086 USD |
| Przykładowy ticker 1 · miesiąc | Sonnet | jak tydzień + 1 raport wynikowy, 30 tys. znaków | 12 s | 0,094 USD |
| Przykładowy ticker 2 · dzień | Sonnet | 6 zdarzeń, 2 tys. znaków | 9 s | 0,027 USD |
| Przykładowy ticker 2 · dzień | Haiku | jak wyżej | 18 s | 0,003 USD |
| Przykładowy ticker 2 · tydzień / miesiąc | Sonnet | 60 zdarzeń (z 84), 17 tys. znaków – to samo wejście | 10 s | 0,063 USD |
| Przykładowy ticker 3 · dzień | – | 0 zdarzeń – bez wywołania | – | – |
| Przykładowy ticker 3 · tydzień | Sonnet | 3 zdarzenia, 2 wydarzenia | 7 s | 0,025 USD |
| Przykładowy ticker 3 · miesiąc | Sonnet | jak tydzień + raport wynikowy III kw. | 9 s | 0,033 USD |

**Ustalenia:**

- **Historia wiadomości kończy się po ok. 7 dniach.** Kanały (Finnhub, RSS, Google News) zwracają artykuły z ostatniego tygodnia, a skaner nie zapisuje artykułów w bazie. Przykładowy ticker 1: 108 zdarzeń z 7 dni, 108 z 14 dni, 110 z 30 dni; przykładowy ticker 2: 84 / 84 / 84; przykładowy ticker 3: 3 / 3 / 3. Podsumowanie miesięczne z samych artykułów byłoby kopią tygodniowego – różni się tylko raportem wynikowym i zmianą kursu.
- **Treść:** Sonnet trzyma się danych: fakty z datami, kierunek każdego punktu, argumenty za i przeciw z wejścia, w „co obserwować” daty z kalendarza (terminy raportów i daty wyników z konsensusem). Przy małej liczbie danych pisze krócej (przykładowy ticker 3: 3 punkty, 1 argument za).
- **Haiku (dzień):** treść podobna, ale dopisuje uwagi o samych danych („analiza opiera się wyłącznie na tytułach”, „kurs wymaga sprawdzenia”) i raz zrobił argument z tytułu bez potwierdzenia („tytuły podają rekordowe przychody”). Wolniejszy od Sonneta (14–18 s wobec 9–10 s), koszt ok. 10 razy niższy.
- **Kurs w podsumowaniu dziennym:** w weekend okno 24 godz. nie ma sesji – skrypt podał 0,0%. Dzienne podsumowanie ma brać ostatnią sesję wobec poprzedniej (z datą), nie dobę kalendarzową.
- **Yahoo: zamrożone świece dzienne jednej spółki z GPW.** Od października kilkadziesiąt świec z wolumenem 0 i stałą ceną o ok. 7% wyższą od bieżącego kursu z Yahoo. Inne spółki z GPW i z innych giełd europejskich mają poprawne świece. Podsumowanie musi traktować świece z wolumenem 0 i jedną ceną jako brak danych, nie jako „bez zmian”. Ten sam błąd widać na jej wykresie dziennym – osobna sprawa.
- **Koszt:** dzienne Sonnetem 0,03–0,07 USD równowartości na spółkę; przy otwieraniu 10 spółek dziennie ok. 0,5 USD dziennie z limitu Claude Pro. Tygodniowe i miesięczne na żądanie – pojedyncze centy.

## 8. P10 – Kalendarz portfela (2026-12-07)

Pomiar przed makietą kalendarza portfela: `/api/kalendarz` (Yahoo Finance, D29) dla wszystkich spółek z wyciągu naraz.

- **Czas:** kilka sekund przy 8 wątkach; potem pamięć 1 godz. jak w zakładce Kalendarz spółki. Bez błędów HTTP.
- **Zdarzenia:** terminy wyników (większość z datą szacowaną przez Yahoo, część potwierdzona), dni ex-dywidendy i wypłaty dywidend.
- **Bez zdarzeń:** ETF, spółka po niedawnym debiucie i część spółek z GPW (Yahoo nie podaje terminów raportów). Część spółek z GPW ma szacowany termin wyników.
- **Kwota dywidendy przed dniem ex:** Yahoo jej nie podaje (`dividends` ma tylko wypłaty po dniu ex, `calendar` samą datę). Jest `lastDividendValue` – ostatnia wypłacona kwota; w makiecie pokazana z podpisem „ostatnia”, nie jako kwota tej dywidendy.
- **Konsensus:** EPS i przychody są dla wszystkich terminów wyników z USA; poza USA – sama data, bez EPS.

## 9. P11 – Wartość godziwa bez FMP: DCF skanera i mnożniki branży (2026-12-07)

Pomiar przed decyzją D72. FMP w planie darmowym daje DCF dla części spółek z USA i dla żadnej spoza USA. Innego darmowego źródła wartości godziwej dla wszystkich giełd nie znaleziono. Skrypt `narzedzia/p11_wycena.py`, wynik w `dane/p11/` (poza repozytorium). Wyniki jako stosunek wartości do kapitalizacji (1,00 = wycena równa kursowi), liczone w USD – bez liczby akcji i przeliczenia ADR.

**Wejście:** Yahoo Finance (przepływy i przychody roczne, przychody 12 mies., prognoza przychodów analityków na kolejny rok, dług i gotówka, zysk netto, EBITDA, kapitał własny), Damodaran ze stycznia 2026 (koszt kapitału branży w USD, C/Z, EV/EBITDA i C/WK branży w regionie: USA, Europa, rynki wschodzące, Kanada/Australia; rentowność 10-letnich obligacji USA 3,95%). Pliki mnożników mają nazwy nieregularne: `pedata.xls` dla USA, `peEurope.xls`, `peemerg.xls`, `peRest.xls`; `vebitda*.xls`, `pbvdata.xls`/`pbv*.xls`. Raz serwer zwrócił stronę 404 z kodem 200 – plik trzeba sprawdzać (nagłówek XLS), nie tylko kod odpowiedzi.

**DCF – pierwsza wersja (średni FCF z 4 lat, wzrost zysku +1y):** zaniża spółki szybko rosnące (wyniki 0,07–0,22), bo średnia z lat wzrostu jest daleko pod bieżącym przepływem.

**DCF – wersja poprawiona:** podstawa = średnia marża FCF z 3–4 lat × przychody 12 mies.; wzrost lat 1–5 = prognoza przychodów analityków na kolejny rok (zapas: oczekiwany wzrost branży Damodarana), ograniczona do 0–20%; lata 6–10 liniowo do 3,95%; Gordon po 10. roku; stopa = koszt kapitału branży; minus dług netto. Przedział dla kosztu kapitału ±1 pkt proc.
- Spółki z wynikiem bez zastrzeżeń: **ok. jedna trzecia spółek**, wyniki od 0,42 do 2,86.
- **Przepływy zmienne** (rok z ujemną marżą FCF albo najwyższa marża ponad 3 razy większa od najniższej): ok. jedna czwarta spółek, wyniki od 0,17 do 3,88 (np. marże FCF od −39% do 44% w jednej spółce). Wynik niewiarygodny w spółkach cyklicznych.
- **Wynik zbyt wrażliwy** (przedział szerszy niż ×2 albo koszt kapitału − 1 pkt bliżej niż 2 pkt od wzrostu końcowego): kilka spółek.
- **Nie dotyczy:** banki i ubezpieczyciele, REIT, energetyka – przepływy instytucji finansowych i spółek regulowanych to nie wolne przepływy w sensie modelu. Pozostałe bez wyniku: średnia marża FCF ujemna, spoza zbioru Damodarana, ETF.
- **Rozbieżność z FMP:** Przykładowy ticker 1 – skaner prawie 2 razy więcej niż FMP; przykładowy ticker 2 – oba modele prawie równo. Modele DCF różnią się założeniami o rzędy wielkości – stąd przedział i lista założeń zamiast jednej liczby.

**Mnożniki branży:** cena przy średniej branży = zysk netto × C/Z branży (zagregowane, tylko firmy z zyskiem), EBITDA × EV/EBITDA branży − dług netto, dla banków i ubezpieczycieli kapitał × C/WK branży. Wynik dla **prawie wszystkich** (bez spółek ze stratą, spoza zbioru i ETF).
- Spółki dojrzałe zgodne z DCF co do kierunku: przykładowy ticker 3 (C/Z 1,04, EV/EBITDA 0,89), przykładowy ticker 4 (0,57/0,48), przykładowy ticker 5 (0,64/0,84).
- Spółki cykliczne na szczycie zysku (przykładowy ticker 6, przykładowy ticker 7, przykładowy ticker 8): 4,4–6,5 (C/Z) i 3,3–5,3 (EV/EBITDA) – zysk z jednego dobrego roku × średni mnożnik branży zawyża cenę. To samo w półprzewodnikach ogólnie: średnia C/Z branży (48,8) pochodzi ze stycznia 2026, a zyski spółek od tego czasu wzrosły.
- Średnie proste C/Z (kolumna „Trailing PE”) są zniekształcone przez spółki z bardzo wysokim C/Z (półprzewodniki 100, przykładowy ticker 8 dałby 34×) – do wyceny tylko średnie zagregowane.

**Wniosek:** żadna metoda nie jest wiarygodna sama. Wartość ma zestawienie: DCF skanera z przedziałem i założeniami (tam, gdzie przepływy są stabilne), DCF FMP (gdzie jest) i mnożniki branży z datą średnich, a powód braku każdej metody jawnie.

## 10. P12 – Konkurencja dla spółek spoza USA (2026-12-07)

Pomiar przed decyzją D73. Finnhub (`/stock/peers`) w planie darmowym obejmuje tylko USA, więc spółki spoza USA nie mają listy konkurentów. Skrypt `narzedzia/p12_konkurencja.py`.

**Źródło:** wyszukiwarka spółek Yahoo (`yf.screen`, `EquityQuery`) – filtr po branży Yahoo (`info.industry`, w filtrze z pauzą „—” zamiast „ - ”: „Software—Application”) i regionie (kraj giełdy), wynik z kapitalizacją i walutą. To samo źródło co reszta danych Yahoo (D3).

**Problemy surowego wyniku i rozwiązania:**
- Region to kraj giełdy, nie siedziby: na GPW są obce akcje (np. SAP.WA, UBER.WA). W Europie ta sama spółka występuje wielokrotnie (.F, .VI, .XC, .IL). Rozwiązanie: tylko **notowania główne** – symbol z listy firm Damodarana (`indname.xls`, Capital IQ: 5065 notowań głównych na giełdach europejskich obsługiwanych przez skaner) przełożony na symbol Yahoo. Odrzuca 40–60% wyników, zostają SAP.DE, ADYEN.AS, HAS.L.
- Sortowanie po kapitalizacji idzie w walucie lokalnej (Burberry przed LVMH). Rozwiązanie: zapytanie osobno dla każdego kraju (16 zapytań, równolegle 0,6–1,5 s) i sortowanie po kapitalizacji przeliczonej na USD.
- Londyn: kurs w pensach (GBp), ale **kapitalizacja Yahoo w funtach** (HAS.L: 76,4 p × 1,57 mld akcji = 1,2 mld GBP). Obecna tabela Konkurencji (USA) podpisuje ją „GBp” – błąd, do poprawy przy D73.
- Spółki z giełd spoza XTB (Wiedeń, Dublin) nie mają symbolu XTB – kliknięcie nie otworzy strony. Kraje ograniczone do giełd obsługiwanych przez skaner (`tickery.GIELDY`).

**Wynik (bez Wiednia i Dublina):** wszystkie spółki spoza USA mają konkurentów.
- Z kraju spółki: od 0 do 24 konkurentów na spółkę.
- Europa: każda spółka dostaje konkurentów z innych krajów.
- Branża Yahoo jest węższa niż Damodarana: przykładowy ticker („Insurance—Property & Casualty”) nie ma obok Allianz i AXA („Insurance—Diversified”).

## 11. P13 – Konkurencja dla USA, dane do nowych ocen jakości, przychody Yahoo (2026-12-08)

Pytania użytkownika z 2026-12-08: czy lista konkurentów jest wyczerpująca (Nike bez Adidasa i Pumy) i czy Kontrola jakości może dawać dokładniejszą ocenę. Skrypt `narzedzia/p13_jakosc.py` (próbka spółek, bez ETF), konkurencja sprawdzona funkcjami z `zrodla/konkurencja.py`.

### 11.1. Konkurencja dla spółek z USA

- **Finnhub (`/stock/peers`) podaje tylko spółki notowane w USA**, często małe: NKE – Deckers, Crocs, Steve Madden, Wolverine, Rocky Brands, Lakeland, Birkenstock (obok małych spółek z OTC), bez Adidasa, Pumy i On. JPM – same banki z USA.
- **Wyszukiwarka Yahoo z D73 rozszerzona o USA** (notowania główne z listy Damodarana, bez rynku OTC): NKE – Adidas, On, Deckers, Crocs, Birkenstock, Puma; JPM – BofA, HSBC, Wells Fargo, Santander, UBS. 0,7–4 s na spółkę.
- **25 wyników na kraj to za mało w USA i Niemczech:** pierwsze miejsca zajmują ADR-y z OTC (ADDYY, IDCBY), akcje uprzywilejowane (JPM-PC, BAC-PK) i kopie z innych giełd (NKE.F, ADS1.F). Puma jest na 42. miejscu w Niemczech, a część dużych spółek z USA poza pierwszą 25. Wystarcza 100 wyników na kraj.
- Ograniczenie: lista Damodarana jest ze stycznia, więc spółka po debiucie w ciągu roku wypada z listy konkurentów (analizowana spółka jest zawsze na liście).

### 11.2. Dane do nowych ocen jakości (próbka spółek)

| Ocena | Pola Yahoo | Spółek z danymi | Braki |
|---|---|---|---|
| ROIC | EBIT, Tax Rate For Calcs, Invested Capital (średnia z 2 lat) | wszystkie poza bankiem | bank (bez EBIT) |
| Konwersja zysku na gotówkę | Free Cash Flow / Net Income | prawie wszystkie | kilka spółek ze stratą |
| Rozliczenia memoriałowe (Sloan) | (Net Income − Operating Cash Flow) / Total Assets | wszystkie | – |
| Zmiana liczby akcji r/r | Ordinary Shares Number | wszystkie | – |
| Wynagrodzenia w akcjach (SBC) | Stock Based Compensation / przychody | prawie wszystkie | kilka spółek (Yahoo nie podaje SBC) |
| Pokrycie odsetek | EBIT / Interest Expense | wszystkie poza bankiem | bank |
| Dywidenda z FCF | Cash Dividends Paid / Free Cash Flow | wszystkie poza bankiem | bank |
| Beneish M-Score | 8 składników z 2 lat (należności, koszt sprzedaży, SG&A, amortyzacja – Depreciation And Amortization, PP&E, dług) | większość – komplet | dług długoterminowy, koszt sprzedaży (banki, ubezpieczyciele), aktywa i zobowiązania obrotowe |
| Krótka sprzedaż | shortPercentOfFloat, shortRatio, dateShortInterest | prawie wszystkie spółki z USA | giełdy poza USA i kilka spółek z USA; stan z 2026-11-13 (dane co 2 tygodnie) |

Zakres wartości: ROIC do ok. 95%, pokrycie odsetek od 3,4× do 55×, krótka sprzedaż poniżej 1% akcji w dużych spółkach.

### 11.3. Yahoo bez wiersza Total Revenue (2026-12-08)

Od 2026-12-08 roczny i kwartalny rachunek wyników Yahoo nie ma wiersza `Total Revenue`, jest `Operating Revenue` (wszystkie spółki). W spółkach niefinansowych to ta sama kwota: NKE 46,40 i 46,31 mld USD za lata obrotowe 2026 i 2025, u przykładowego tickera także. W bankach i ubezpieczycielach różni się o kilka procent od `info.totalRevenue` (przykładowy bank: ok. 2%). Skutek bez poprawki: pusty wiersz Przychody i marże w Fundamentach, brak marży brutto i rotacji aktywów w Piotroskim, brak składnika przychodów w Altmanie i brak DCF skanera dla wszystkich spółek (D75).

## 12. P14 – Rekomendacje biur maklerskich dla spółek z GPW (2026-12-09)

Odłożone z etapu 5 („rekomendacje z datą dla GPW”), wybór użytkownika 2026-12-09. Dziś Yahoo daje dla GPW tylko średni cel i rozkład rekomendacji, bez dat i nazw biur (`zmiany` puste dla sprawdzonych spółek). Skrypt `narzedzia/p14_rekomendacje_gpw.py`: próbka spółek z GPW, strona rekomendacji spółki w dwóch serwisach, zgoda robots.txt, przeglądarkowy User-Agent jak przy komunikatach ESPI (D12). Wychodzi tylko symbol.

| Serwis | Adres | robots.txt | Wynik |
|---|---|---|---|
| Bankier.pl | `/gielda/notowania/akcje/{symbol}/rekomendacje` | zgoda | wszystkie, HTTP 200, 0,4–1,7 s; 8–28 rekomendacji na spółkę (historia od 2022); kolumny: data wydania (ISO), charakter, cel, potencjał, kurs w dniu wydania, instytucja; z 6 mies.: 0–2 na spółkę |
| BiznesRadar | `/rekomendacje-spolki/{symbol}` | zgoda | wszystkie, HTTP 200, 0,2–0,6 s; 0–4 rekomendacji (tylko ok. rok historii; dla jednej spółki brak); pliki PDF raportów; daty „30 lis 2027” dla raportów BOS DM z przełomu listopada i grudnia 2025 (błąd serwisu); ceny docelowe korygowane o dywidendy (np. ok. 5% niżej niż w Bankier.pl) |
| StockWatch | `/gpw/{nazwa},notowania,rekomendacje.aspx` | zgoda | HTTP 403 – odpada (D35) |
| Strefa Inwestorów | lista zbiorcza | zgoda | tylko lista wszystkich spółek, bez strony spółki; jedna spółka nieobecna |

Zgodność Bankier.pl i BiznesRadar (ta sama cena docelowa): 9 z 12 rekomendacji BiznesRadaru jest w Bankier.pl. Brakuje w Bankier.pl: 2 raporty z błędną datą w BiznesRadarze i 1 z ceną skorygowaną o dywidendę. Bankier.pl podaje czasem tę samą rekomendację dwa razy, pod dwoma podmiotami jednej grupy (np. Erste Bank i Erste Securities Polska).

Aktualność (reguła 6 mies.): część spółek ma najnowszą rekomendację starszą niż 6 miesięcy, czyli nieaktualną; pozostałe – 1–2 rekomendacje z 6 miesięcy.

**Wniosek:** Bankier.pl jako jedyne źródło (pełna historia, daty bez błędów, cena z raportu). BiznesRadar odrzucony mimo plików PDF – błędne daty podważają zasadę „dane prawdziwe”. Propozycja: D80.

## 13. P15 – Więcej polskich źródeł rekomendacji (2026-12-09)

Prośba użytkownika przy akceptacji D80: „znajdź więcej źródeł polskich”. Sprawdzone strony (robots.txt, kod HTTP, zawartość); porównanie rekomendacja po rekomendacji skryptem `narzedzia/p15_rekomendacje_zrodla.py` (spółki z GPW, dopasowanie po celu i dacie ±3 dni, okno 12 miesięcy).

| Serwis | Wynik |
|---|---|
| Strefa Inwestorów (`/rekomendacje/lista-rekomendacji/wszystkie`) | jedna strona: 274 rekomendacje z 12 miesięcy dla 112 spółek, ISIN w linku, **plik PDF raportu przy każdej** (z ostatnich 12 mies. dla spółek z próbki: wszystkie); data publikacji zamiast daty wydania – 0–8 dni później niż w Bankier.pl (raz 5 dni wcześniej). Brak „wycen” zamawianych przez spółki (East Value Research, Edison) i części biur (Trigon, Citigroup). Każda rekomendacja ze Strefy jest w Bankier.pl. Strona spółki (`/notowania/spolki/{ISIN}`) bez tabeli rekomendacji |
| money.pl (`/gielda/rekomendacje/?isin=`) | te same rekomendacje co Bankier.pl – prawie wszystkie spółki identycznie (wspólny dostawca danych); nic nie dodaje |
| BiznesRadar | odrzucony w P14 (błędne daty, ceny korygowane o dywidendy, rok historii); rekomendacje z „30 lis 2027” to raporty BOS DM z 30.11–01.12.2025 |
| StockWatch | HTTP 403 |
| PAP Biznes (`biznes.pap.pl`) | strona ochrony antybotowej (Incapsula) zamiast treści |
| GPW – Giełdowy Program Wsparcia Pokrycia Analitycznego (`gpw.pl/gpwpa`) | robots.txt pozwala, ale serwer zrywa połączenie przy stronie programu (2 próby) – traktowane jak blokada |
| DM BOŚ (`bossa.pl/analizy/rekomendacje`) | rekomendacje tylko dla klientów po zalogowaniu |
| Parkiet (`parkiet.com/firmy/rekomendacje`) | artykuły o rekomendacjach (za opłatą), bez tabeli |
| mBank BM, Interia | HTTP 404 pod adresami z rekomendacjami |

**Wniosek:** z dostępnych polskich serwisów żaden nie ma rekomendacji spoza Bankier.pl. Strefa Inwestorów dodaje plik PDF raportu biura – propozycja D81: Bankier.pl zostaje źródłem głównym, Strefa Inwestorów daje link do raportu.


## 14. P16 – Więcej polskich portali branżowych (2026-12-09)

Prośba użytkownika: „wyszukaj więcej źródeł i portali branżowych dla spółek szczególnie polskich”. Skrypt `narzedzia/p16_portale_pl.py` (metoda P1/P2): kanał RSS z autodiscovery albo spod typowej ścieżki (`/feed/`, `/rss`), liczba wpisów, wiek najnowszego wpisu, robots.txt. Ostatnia kolumna: ile wpisów w kanale wymienia spółkę z GPW z próbki (nazwa bez słów ogólnych) – tylko liczba. Błędy połączenia i 403 nie są obchodzone (D35).

| Sekcja | Serwis | Kanał | Wpisów | Najnowszy (h temu) | robots.txt | Tytuły o spółkach z próbki (GPW) | Uwagi |
|---|---|---|---|---|---|---|---|
| Polska – rynek | ISBnews | – | 0 | – | ? | 0 | ConnectError |
| Polska – rynek | Rzeczpospolita – ekonomia | – | 0 | – | ? | 0 | HTTP 403 |
| Polska – rynek | Forsal | https://forsal.pl/.feed | 50 | 0.3 | tak | 0 | OK |
| Polska – rynek | Interia Biznes | https://biznes.interia.pl/feed | 50 | 0.7 | tak | 0 | OK |
| Polska – rynek | Bizblog (Spider's Web) | https://bizblog.spidersweb.pl/feed | 50 | 0.9 | tak | 0 | OK |
| Polska – rynek | Obserwator Finansowy | – | 0 | – | tak | 0 | brak RSS na stronie |
| Polska – rynek | Strefa Biznesu | https://strefabiznesu.pl/rss | 15 | 88.8 | tak | 0 | OK |
| Polska – rynek | Inwestycje.pl | – | 0 | – | tak | 0 | brak RSS na stronie |
| Polska – rynek | Wprost – biznes | https://biznes.wprost.pl/rss | 94 | 0.4 | tak | 0 | OK |
| Polska – rynek | Bankier.pl – giełda | – | 0 | – | tak | 0 | brak RSS na stronie |
| Polska – banki i finanse | aleBank.pl | https://alebank.pl/feed/ | 0 | – | ? | 0 | ConnectError |
| Polska – banki i finanse | Fintek.pl | https://fintek.pl/feed/ | 0 | – | ? | 0 | HTTP 404 |
| Polska – banki i finanse | Cashless.pl | https://www.cashless.pl/rss | 10 | 0.1 | tak | 0 | OK |
| Polska – banki i finanse | KNF – komunikaty | – | 0 | – | tak | 0 | brak RSS na stronie |
| Polska – ubezpieczenia | Miesięcznik Ubezpieczeniowy | – | 0 | – | ? | 0 | ConnectError |
| Polska – ubezpieczenia | Rzecznik Finansowy | https://rf.gov.pl/feed/ | 10 | 47.6 | tak | 0 | OK |
| Polska – ubezpieczenia | UFG | – | 0 | – | tak | 0 | brak RSS na stronie |
| Polska – ubezpieczenia | Bankier.pl – ubezpieczenia | – | 0 | – | tak | 0 | brak RSS na stronie |
| Polska – budownictwo i infrastruktura | Inżynier Budownictwa | https://inzynierbudownictwa.pl/feed/ | 10 | 18.4 | tak | 0 | OK |
| Polska – budownictwo i infrastruktura | PropertyNews | https://www.propertynews.pl/rss/najwazniejsze-informacje.xml | 20 | 1.3 | tak | 0 | OK |
| Polska – budownictwo i infrastruktura | Muratorplus | – | 0 | – | tak | 0 | brak RSS na stronie |
| Polska – budownictwo i infrastruktura | Kurier Kolejowy | https://kurier-kolejowy.pl/rss | 50 | 17.4 | tak | 0 | OK |
| Polska – budownictwo i infrastruktura | Transport Publiczny | https://www.transport-publiczny.pl/rss/rss.xml | 50 | 7507.7 | tak | 0 | OK |
| Polska – budownictwo i infrastruktura | Eurobuild CEE | – | 0 | – | tak | 0 | brak RSS na stronie |
| Polska – IT i rynek pracy | Computerworld | https://www.computerworld.pl/feed/ | 10 | 3.5 | NIE | 0 | OK |
| Polska – IT i rynek pracy | Brief | https://brief.pl/feed/ | 20 | 18.1 | tak | 0 | OK |
| Polska – IT i rynek pracy | Spider's Web | https://spidersweb.pl/feed | 50 | 1.3 | tak | 0 | OK |
| Polska – IT i rynek pracy | Antyweb | https://antyweb.pl/feed/ | 100 | 0.0 | tak | 0 | OK |
| Polska – IT i rynek pracy | Mamstartup | https://mamstartup.pl/feed/ | 448 | 0.8 | tak | 3 | OK |
| Polska – IT i rynek pracy | Wirtualnemedia | https://www.wirtualnemedia.pl/rss/aktualnosci | 15 | 0.3 | tak | 0 | OK |
| Polska – IT i rynek pracy | Nowymarketing | https://nowymarketing.pl/feed/ | 0 | – | ? | 0 | HTTP 500 |
| Polska – IT i rynek pracy | Telepolis | https://www.telepolis.pl/rss | 50 | 0.3 | tak | 0 | OK |
| Polska – IT i rynek pracy | HRpolska | – | 0 | – | brak pliku | 0 | brak RSS na stronie |
| Polska – IT i rynek pracy | Kadry (Infor) | https://kadry.infor.pl/.feed | 50 | 0.5 | tak | 0 | OK |
| Polska – IT i rynek pracy | Bulldogjob | – | 0 | – | ? | 0 | HTTP 404 |
| Polska – obronność i cyberbezpieczeństwo | Defence24 | https://defence24.pl/feed/ | 50 | 0.1 | tak | 0 | OK |
| Polska – obronność i cyberbezpieczeństwo | CyberDefence24 | https://cyberdefence24.pl/feed/ | 50 | 0.6 | tak | 0 | OK |
| Polska – obronność i cyberbezpieczeństwo | Sekurak | https://sekurak.pl/feed/ | 10 | 11.7 | tak | 0 | OK |
| Polska – obronność i cyberbezpieczeństwo | Niebezpiecznik | https://niebezpiecznik.pl/feed/ | 15 | 168.5 | tak | 0 | OK |
| Polska – obronność i cyberbezpieczeństwo | Zbiam | https://zbiam.pl/feed/ | 21 | 0.8 | tak | 0 | OK |
| Polska – obronność i cyberbezpieczeństwo | Altair Agencja Lotnicza | – | 0 | – | tak | 0 | brak RSS na stronie |
| Polska – chemia, materiały i elektronika | Evertiq | http://feeds2.feedburner.com/EvertiqPl/All | 10 | 1.8 | tak | 0 | OK |
| Polska – chemia, materiały i elektronika | Elektronika B2B | https://elektronikab2b.pl/rss | 300 | – | tak | 0 | OK |
| Polska – chemia, materiały i elektronika | Elektronika Praktyczna | – | 0 | – | tak | 0 | brak RSS na stronie |
| Polska – chemia, materiały i elektronika | Chemia i Biznes | – | 0 | – | tak | 0 | brak RSS na stronie |
| Polska – chemia, materiały i elektronika | Polski Przemysł | https://polskiprzemysl.com.pl/feed/ | 12 | 0.9 | tak | 0 | OK |
| Polska – chemia, materiały i elektronika | Biotechnologia.pl | – | 0 | – | tak | 0 | brak RSS na stronie |
| Polska – chemia, materiały i elektronika | Plastech | – | 0 | – | tak | 0 | brak RSS na stronie |
| Polska – energetyka | CIRE.pl | https://www.cire.pl/rss/kraj.xml | 30 | 4059.8 | tak | 0 | OK |
| Polska – energetyka | Energetyka24 | https://energetyka24.com/feed/ | 50 | 0.3 | tak | 0 | OK |

Kanał działa, ma wpis z 30 dni i robots.txt pozwala: 25 z 50. Wzmianki o spółkach z próbki: tylko Mamstartup (3 wpisy) – portale branżowe dają tło branży, nie wiadomości o konkretnej spółce (te przychodzą z Bankier.pl, Google News i ESPI).

Odpadają: ISBnews, aleBank.pl, Miesięcznik Ubezpieczeniowy (serwer zrywa połączenie), Rzeczpospolita (403), Computerworld (robots.txt zabrania), Fintek.pl i Bulldogjob (404), Nowymarketing (500), Transport Publiczny i CIRE.pl (najnowszy wpis sprzed 6–10 mies.), Elektronika B2B (wpisy bez dat), Niebezpiecznik (wpis raz w tygodniu), Strefa Biznesu (najnowszy sprzed prawie 4 dni), Polski Przemysł (przemysł ogólnie, bez spółki z próbki w tej branży); 14 serwisów bez RSS (m.in. Obserwator Finansowy, KNF, UFG, Eurobuild CEE, Altair, Chemia i Biznes) – kandydaci na odczyt HTML (jak D51), poza tą decyzją.

**Wniosek:** propozycja D82 – 22 kanały do sekcji polskich i nowa sekcja „Polska – obronność i cyberbezpieczeństwo”.

## 15. P17 – Wyszukiwanie spółek z GPW, kryptowaluty i pary walut (2026-12-09)

Prośba użytkownika: „skaner nie wyszukuje polskich spółek. trzeba je dodać. chciałbym dodać także podstawowe kryptowaluty i pary walut cfd – także podstawowe”. Pomiar ręczny przez `yfinance` (to samo źródło, które skaner już używa).

**Yahoo Search (dzisiejsza wyszukiwarka, 10 podpowiedzi, tylko akcje i ETF)** – 20 polskich fraz. Spółka z GPW (`.WA`) w wynikach dla 14 fraz, m.in. LPP, Kęty, Orange Polska, PKN, mBank, Asseco, 11 bit, Dom Development, Lubawa, Ten Square Games, Benefit Systems. Brak dla: Pekao, Żabka, „Grupa Kęty”, Text, Santander Bank Polska; „PKN Orlen” – tylko notowanie w Pradze (PKN.PR). Wyniki wypełniają notowania z innych giełd (Frankfurt, OTC), więc spółka z GPW wypada z listy 10.

**Screener Yahoo (`yf.screen`, giełda WSE)** – 733 spółki w 3 zapytaniach po 250, 1,5 s; symbol i pełna nazwa (bez polskich znaków: „Zabka Group S.A.”, „Grupa Kety S.A.”, „Powszechny Zaklad Ubezpieczen SA”). Są wszystkie spółki brakujące w Yahoo Search (PEO, ZAB, TXT, KTY, PKN); SPL.WA – bez nazwy. Wniosek: lokalna lista GPW ze screenera, szukanie bez polskich znaków.

**Kryptowaluty i pary walut – kurs przez `yahoo.kursy` (bez zmian w kodzie)** – 19 z 20 symboli z ceną, walutą, czasem i stanem rynku: BTC-USD, ETH-USD, SOL-USD, XRP-USD, BNB-USD, DOGE-USD, ADA-USD; EURUSD=X, GBPUSD=X, USDJPY=X, USDCHF=X, AUDUSD=X, USDCAD=X, NZDUSD=X, EURPLN=X, USDPLN=X, CHFPLN=X, GBPPLN=X, EURGBP=X. BTC-PLN – brak notowań (404). Świece dzienne z roku: BTC-USD 366 (notowania całą dobę), EURPLN=X 260 (dni robocze).

**Wniosek:** propozycje D83 (lista spółek z GPW w wyszukiwarce) i D84 (kryptowaluty i pary walut – wybór użytkownika: panel i wyszukiwarka, lista podstawowa, zakładki Przegląd i Wiadomości).

**Uzupełnienie przy budowie (2026-12-09).** Nazwa handlowa „Pekao” nie występuje w żadnym dostępnym spisie z symbolem: Yahoo – „Bank Polska Kasa Opieki S.A.”, lista spółek GPW (`gpw.pl/spolki`, zapytanie AJAX formularza) – „BANK POLSKA KASA OPIEKI SPÓŁKA AKCYJNA (PEO)”, Bankier.pl – symbol „PEKAO” bez symbolu giełdowego; Stooq – robots.txt zabrania. Santander Bank Polska (SPL.WA): Yahoo „Quote not found” (404) – brak w screenerze i bez kursu; lista GPW go ma. Screener w dniu budowy: 732 spółki, wszystkie z nazwą.

## 16. P18 – Czytanie treści w zbiorczej analizie (2026-12-09)

**Pytanie:** ile artykułów model naprawdę czyta w zbiorczej analizie (D85), gdy artykuł, którego skaner nie pobierze, szuka w Bigdata.com i u wydawcy (D86), i ile to trwa. Wcześniejsze raporty (D48): Bitcoin 5 z 7 i spółka z GPW 2 z 4 tylko z tytułu.

**Metoda:** `narzedzia/p18_tresc.py`. Wybór artykułów jak w D85: pozostałe wiadomości z 7 dni, bez artykułów nie o spółce, rekomendacji i szumu, jedno na zdarzenie, najwyżej 25. Treść najpierw przez `zrodla/tresc.py` jak w aplikacji, potem prompt D86 (Bigdata.com, następnie WebSearch po tytule i wydawcy i WebFetch strony wydawcy; artykuł nieprzeczytany poza wnioskami). Sonnet z wysiłkiem medium, Opus z high. Wyniki w `dane/p18/` (poza repozytorium).

| Instrument | Artykułów | Skaner pobrał | Sonnet: przeczytane, czas | Opus: przeczytane, czas |
|---|---|---|---|---|
| Przykładowy ticker 1 | 25 | 17–18 | 19 (18 ze strony, 1 z Bigdata.com), 69 s | 24 (17 ze strony, 6 z Bigdata.com, 1 z sieci), 170 s |
| Przykładowy ticker 2 | 5 | 0 | 5 (z sieci), 86 s | 5 (2 z Bigdata.com, 3 z sieci), 145 s |
| BTC | 25 | 5 | 8 (5 ze strony, 2 z Bigdata.com, 1 z sieci), 66 s | 12 (5 ze strony, 5 z Bigdata.com, 2 z sieci), 168 s |

Powody, dla których skaner nie pobrał treści: link Google News, którego robots.txt zabrania (przykładowy ticker 1: 2, przykładowy ticker 2: 5, BTC: 19), na stronie tylko zajawka (przykładowy ticker 1: 3), HTTP 403 (przykładowy ticker 1: 1–2), robots.txt wydawcy (przykładowy ticker 1: 1, BTC: 1).

**Wnioski:**

- Spółka z USA z bezpośrednimi linkami wydawców: model czyta 19–24 z 25 artykułów. Opus czyta więcej dzięki Bigdata.com.
- Bitcoin: prawie wszystkie artykuły to linki Google News (199 z 208 w puli wiadomości). Po samym tytule model ich nie znajduje, więc 13–17 z 25 zostaje „tylko z tytułu” i poza wnioskami.
- Kanał Google News podaje domenę wydawcy (pole `strona`). Propozycja dla D86: podać modelowi domenę i szukać z `site:`; do decyzji użytkownika, potem sprawdzenie na 2 analizach BTC.
- Przykładowy ticker 1 i BTC wyczerpały limit 25 artykułów już przy 7 dniach. Propozycja dla dłuższych okresów: tematy z największą liczbą źródeł zamiast 25 najnowszych; do decyzji użytkownika.
- Opus trwa 2–2,5 razy dłużej niż Sonnet. Oba mieszczą się w limitach wywołania (1200 s i 1800 s).

### P18b – po wdrożeniu D86 i D91 (2026-12-11)

**Zmiany od P18:**
- prompt aplikacji (`ai.PROMPT_ANALIZY`) zamiast próbnego;
- model dostaje domenę wydawcy (`ai.domena_wydawcy`, z pola `strona` kanału Google News) i powód braku treści, a artykułu szuka przez WebSearch z `site:domena`;
- u wydawcy, który odmawia robotom (robots.txt, HTTP 401/403), nie otwiera stron przez WebFetch;
- wybór D91: najpierw zdarzenia od najwięcej wydawców.

Skrypt `narzedzia/p18_tresc.py` używa `app.do_analizy`. BTC, pozostałe wiadomości z 7 dni. Spośród 25 wybranych artykułów zdarzenia miały od 9 wydawców w dół; 21 to linki Google News. Skaner pobrał 3, a 1 nie pobrał przez HTTP 403. Wyniki w `dane/p18b` i `dane/p18c` (poza repozytorium).

| Wariant | Przeczytane z 25 | Ze strony (skaner) | Z Bigdata.com | Z sieci | Tylko tytuł | Czas |
|---|---|---|---|---|---|---|
| P18 Sonnet, wysiłek średni (dla porównania) | 8 | 5 | 2 | 1 | 17 | 66 s |
| P18 Opus, wysiłek wysoki (dla porównania) | 12 | 5 | 5 | 2 | 13 | 168 s |
| P18b Sonnet, wysiłek średni | 7 | 3 | 1 | 3 | 18 | 94 s |
| P18b Opus, wysiłek wysoki | 21 | 3 | 4 | 14 | 4 | 220 s |
| P18c Sonnet, wysiłek wysoki (próba, kod bez zmian) | 23 | 3 | 6 | 14 | 2 | 263 s |

Powody „tylko tytuł” podane przez model:
- Opus: artykułu nie znalazł u wydawcy ani w Bigdata.com (3); WSJ – serwis płatny, nie otwierał go.
- Sonnet, wysiłek wysoki: Forbes zwrócił HTTP 403; WSJ płatny.
- Sonnet, wysiłek średni: przy wielu artykułach napisał „nie znaleziono” albo „nie sprawdzano” – przy wysiłku średnim nie szuka dalej.

**Wnioski:**

- D86 działa przy wysiłku wysokim: linki Google News przestają blokować analizę (Opus 21 z 25 zamiast 12; Sonnet 23 z 25). Wydawca znaleziony przez `site:` to główna droga (14 artykułów).
- Sonnet z wysiłkiem średnim nie korzysta z D86 (7 z 25). Wysiłek wysoki daje mu tyle co Opus, ale trwa dłużej niż Opus (263 s wobec 220 s). To jeden pomiar – czasy różnią się między przebiegami.
- Propozycja do decyzji użytkownika: Sonnet w analizie treści z wysiłkiem wysokim. Koszt: ok. 4–5 min zamiast 1,5 min i większe zużycie limitu planu Pro.
- Pule artykułów różnią się od P18 (inny dzień, wybór D91), więc porównanie dotyczy udziału przeczytanych, nie tych samych artykułów.

## 17. P19 – Portale branżowe z USA i Europy dla wszystkich sektorów i branż (2026-12-11)

Prośba użytkownika: „sprawdź internet głębiej w poszukiwaniu stron branżowych dla wszystkich sektorów (sector) i branż (Industry). Rynek amerykański i europejski”. Punkt wyjścia: 145 branż Yahoo w 11 sektorach (yfinance `Sector(...).industries`; Finviz używa tej samej klasyfikacji) przypisane do sekcji regułami `branzowe.REGULY`: **26 branż bez żadnej sekcji** (m.in. Engineering & Construction, Waste Management, Staffing & Employment Services, Financial Data & Stock Exchanges, Mortgage Finance, Consumer Electronics, Scientific & Technical Instruments, Paper & Paper Products, Furnishings, Fixtures & Appliances, Textile Manufacturing, Pharmaceutical Retailers) i **9 sekcji z 1–3 portalami** (wyroby medyczne 1; górnictwo i metale, chemia i materiały 2; nieruchomości, banki, żywność, ubezpieczenia, zarządzanie aktywami, edukacja 3). Istniejące portale głównie z USA.

Kandydaci: wyszukiwanie w sieci (28 zapytań, 2026-12-11: branże bez sekcji i serwisy europejskie dla każdego sektora) i znane serwisy branżowe; serwisy w całości płatne pominięte; serwisy już w bazie źródeł (ten sam host) pominięte. Skrypt `narzedzia/p19_portale_us_eu.py` (metoda P16): RSS z autodiscovery, a gdy strona go nie ogłasza – typowe ścieżki (`/feed/`, `/rss` …) tylko tam, gdzie robots.txt pozwala; liczba wpisów, najnowszy wpis, robots.txt; 403 i ochrona przed robotami nie obchodzone (D35). Wynik szczegółowy: `dane/p19/wynik.json` (poza repozytorium).

**Wynik: 374 kandydatów, 204 z działającym kanałem, wpisem z ostatnich 30 dni i zgodą robots.txt.** Odrzucone: brak kanału RSS (także pod typowymi ścieżkami), HTTP 403 (ochrona przed robotami), zakaz w robots.txt, kanał pusty albo stary, błędy połączenia.

| Sekcja | Przechodzą | USA | Europa | świat | Odrzucone (powód) |
|---|---|---|---|---|---|
| budownictwo i maszyny | 10 z 18 | 5 | 4 | 1 | Equipment World (HTTP 403); For Construction Pros (robots.txt zabrania); ENR (brak RSS na stronie); Farm Equipment (HTTP 403); Construction Briefing (KHL: Construction Europe, International Construction) (brak RSS na stronie); International Rental News (brak RSS na stronie); Global Cement (brak wpisu z 30 dni); World Cement (brak RSS na stronie) |
| odpady, woda i środowisko | 10 z 13 | 5 | 5 | 0 | Water Online (brak RSS na stronie); Resource (brak RSS na stronie); BusinessGreen (brak RSS na stronie) |
| rynek pracy i usługi dla firm | 4 z 8 | 1 | 3 | 0 | Staffing Industry Analysts (brak RSS na stronie); Recruiter (HTTP 403); Office Products International (HTTP 520); SHRM – wiadomości (brak RSS na stronie) |
| giełdy i rynki kapitałowe | 6 z 9 | 2 | 2 | 2 | The TRADE (brak RSS na stronie); Asset Servicing Times (brak RSS na stronie); SPACInsider – blog (brak RSS na stronie) |
| kredyty hipoteczne i mieszkalnictwo | 6 z 6 | 4 | 2 | 0 |  |
| elektronika użytkowa | 11 z 13 | 7 | 4 | 0 | Android Authority (HTTP 403); CRN (brak RSS na stronie) |
| przyrządy naukowe i laboratoria | 2 z 8 | 2 | 0 | 0 | Lab Manager (brak RSS na stronie); Technology Networks (HTTP 403); The Analytical Scientist (brak RSS na stronie); Chemistry World (brak RSS na stronie); SelectScience (brak RSS na stronie); Drug Discovery World (RemoteProtocolError) |
| papier i opakowania | 2 z 10 | 0 | 2 | 0 | Packaging World (robots.txt zabrania); Packaging Insights (robots.txt zabrania); Packaging Gateway (HTTP 403); PaperAge (brak RSS na stronie); Paper Advance (brak RSS na stronie); Pulp & Paper News (brak wpisu z 30 dni); Pulp & Paper Canada (robots.txt zabrania); Lesprom (brak RSS na stronie) |
| dom, meble i AGD | 4 z 8 | 4 | 0 | 0 | Furniture Today (HTTP 403); Business of Home (brak RSS na stronie); Furniture News (brak RSS na stronie); DIY Week (brak RSS na stronie) |
| moda i tekstylia | 7 z 9 | 4 | 2 | 1 | Just Style (HTTP 403); Fibre2Fashion (brak RSS na stronie) |
| rolnictwo i agrochemia | 5 z 9 | 1 | 2 | 2 | AgWeb (HTTP 403); Agri-Pulse (brak RSS na stronie); World Grain (brak RSS na stronie); Farmers Weekly (brak RSS na stronie) |
| hazard i zakłady | 5 z 8 | 1 | 2 | 2 | SBC News (robots.txt zabrania); Casino.org – wiadomości (ConnectTimeout); Global Gaming Business (brak RSS na stronie) |
| wyroby medyczne | 2 z 8 | 2 | 0 | 0 | MassDevice (HTTP 403); Medical Design & Outsourcing (brak wpisu z 30 dni); Medical Device Network (HTTP 403); Medical Product Outsourcing (HTTP 403); Medgadget (ConnectTimeout); Medical Plastics News (ConnectError) |
| górnictwo i metale | 5 z 12 | 2 | 2 | 1 | Mining Weekly – Europa (brak wpisu z 30 dni); Mining Technology (HTTP 403); Kitco News (brak RSS na stronie); Mining Magazine (brak RSS na stronie); GMK Center (stal) (kanał bez wpisów); SteelOrbis (brak RSS na stronie); Aluminium Insider (brak RSS na stronie) |
| chemia i materiały | 3 z 8 | 1 | 1 | 1 | C&EN (brak RSS na stronie); CHEManager International (brak RSS na stronie); Specialty Chemicals Magazine (brak wpisu z 30 dni); Coatings World (HTTP 403); Plastics News Europe (HTTP 403) |
| nieruchomości (REIT) | 3 z 7 | 1 | 2 | 0 | Connect CRE (HTTP 403); Nareit – REIT.com (brak RSS na stronie); Commercial Property Executive (robots.txt: brak pliku); Mingtiandi (robots.txt: brak pliku) |
| banki i płatności | 7 z 10 | 2 | 5 | 0 | The Paypers (brak RSS na stronie); The Financial Brand (brak RSS na stronie); Banking Exchange (brak RSS na stronie) |
| żywność i dobra codziennego użytku | 8 z 18 | 3 | 4 | 1 | Food Business News (brak RSS na stronie); Just Food (HTTP 403); Just Drinks (HTTP 403); The Drinks Business (brak RSS na stronie); The Spirits Business (brak RSS na stronie); Brewbound (HTTP 403); Food Manufacture (brak RSS na stronie); Confectionery News (brak RSS na stronie); Happi (Household & Personal Products) (HTTP 403); Global Cosmetic Industry (robots.txt zabrania) |
| ubezpieczenia | 3 z 9 | 2 | 0 | 1 | PropertyCasualty360 (brak RSS na stronie); InsuranceNewsNet (HTTP 403); ThinkAdvisor (brak RSS na stronie); Insurance Times (brak RSS na stronie); Insurance Post (brak RSS na stronie); Insurance ERM (brak RSS na stronie) |
| zarządzanie aktywami i kryptowaluty | 6 z 12 | 1 | 3 | 2 | ETF Stream (HTTP 403); Investment Week (brak RSS na stronie); ETF.com (HTTP 403); Institutional Investor (brak wpisu z 30 dni); PE Hub (brak RSS na stronie); CoinDesk (HTTP 429) |
| edukacja | 5 z 8 | 5 | 0 | 0 | University World News (brak RSS na stronie); FE Week (HTTP 403); Schools Week (HTTP 403) |
| energetyka i uran | 9 z 12 | 0 | 7 | 2 | Renewables Now (kanał bez wpisów); Current± (brak RSS na stronie); H2 View (HTTP 403) |
| ropa i gaz | 3 z 8 | 2 | 0 | 1 | Offshore Technology (HTTP 403); Energy Voice (HTTP 403); World Oil (brak RSS na stronie); Hart Energy (HTTP 403); Natural Gas World (brak wpisu z 30 dni) |
| motoryzacja i pojazdy elektryczne | 5 z 11 | 1 | 3 | 1 | Just Auto (HTTP 403); Autovista24 (HTTP 403); Automotive World (HTTP 403); Automotive Logistics (brak RSS na stronie); Tire Business (HTTP 403); RV PRO (HTTP 403) |
| transport i logistyka | 10 z 20 | 3 | 7 | 0 | Railway Technology (HTTP 403); Railway Age (HTTP 403); Progressive Railroading (ReadTimeout); ch-aviation – bezpłatne (HTTP 403); Airport Technology (brak wpisu z 30 dni); The Maritime Executive (brak RSS na stronie); Riviera Maritime Media (brak RSS na stronie); Ship Technology (HTTP 403); Port Technology (HTTP 403); Logistics Business (HTTP 403) |
| lotnictwo i obronność | 8 z 10 | 1 | 6 | 1 | Army Recognition (brak RSS na stronie); Aviation International News (HTTP 404) |
| media i telekomunikacja | 11 z 20 | 5 | 4 | 2 | RCR Wireless News (HTTP 403); Broadband TV News (HTTP 307); TheWrap (robots.txt zabrania); Press Gazette (HTTP 403); MediaPost (HTTP 403); The Drum (brak RSS na stronie); Campaign (brak RSS na stronie); Digital TV Europe (brak RSS na stronie); Publishers Weekly (brak RSS na stronie) |
| gry wideo | 3 z 4 | 0 | 3 | 0 | Insider Gaming (brak RSS na stronie) |
| hotele, podróże i rozrywka | 10 z 15 | 5 | 2 | 3 | PhocusWire (brak RSS na stronie); Travel Weekly (brak RSS na stronie); Hospitality Net (HTTP 403); Business Travel News (brak RSS na stronie); Big Hospitality (brak RSS na stronie) |
| handel detaliczny i e-commerce | 7 z 10 | 4 | 3 | 0 | RetailDetail EU (robots.txt zabrania); Drug Store News (HTTP 403); Practical Ecommerce (robots.txt zabrania) |
| dobra luksusowe | 1 z 5 | 0 | 0 | 1 | Jing Daily (brak RSS na stronie); National Jeweler (brak RSS na stronie); JCK (kanał bez wpisów); Professional Jeweller (HTTP 403) |
| farmacja i ochrona zdrowia | 7 z 15 | 5 | 2 | 0 | European Pharmaceutical Review (brak RSS na stronie); Pharmaceutical Technology (HTTP 403); Outsourcing-Pharma (HTTP 404); BioPharma-Reporter (HTTP 404); Becker's Hospital Review (HTTP 403); Healthcare IT News (HTTP 403); Digital Health (UK) (HTTP 403); The Pharmaceutical Journal (kanał bez wpisów) |
| oprogramowanie, AI, chmura | 7 z 13 | 3 | 4 | 0 | The Register (robots.txt zabrania); Tech.eu (robots.txt zabrania); ComputerWeekly (brak RSS na stronie); InfoQ (robots.txt: brak pliku); SDxCentral (robots.txt: brak pliku); Search Engine Land (HTTP 403) |
| półprzewodniki | 2 z 5 | 0 | 1 | 1 | Semiconductor Today (brak RSS na stronie); Silicon Semiconductor (brak wpisu z 30 dni); Electronics360 (HTTP 403) |
| przemysł i dystrybucja | 4 z 11 | 3 | 0 | 1 | Control Engineering (brak RSS na stronie); Industrial Distribution (HTTP 403); The Engineer (HTTP 403); Assembly Magazine (brak RSS na stronie); IFSEC Global (brak wpisu z 30 dni); Security Systems News (HTTP 403); Process Engineering (brak RSS na stronie) |
| cyberbezpieczeństwo | 3 z 4 | 1 | 2 | 0 | CSO Online (robots.txt zabrania) |

Portale, które przechodzą (najnowszy wpis w godzinach przed pomiarem; wartość ujemna = data z przyszłości w kanale):

| Sekcja | Serwis | Region | Kanał | Wpisów | Najnowszy (h) |
|---|---|---|---|---|---|
| budownictwo i maszyny | Construction Equipment | US | https://www.constructionequipment.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D | 25 | 4.6 |
| budownictwo i maszyny | Builder | US | https://www.builderonline.com/feed/ | 10 | 2.4 |
| budownictwo i maszyny | Pro Builder | US | https://www.probuilder.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D | 25 | 24.7 |
| budownictwo i maszyny | The Fabricator | US | https://www.thefabricator.com/metal_fabricating_news.rss | 100 | 2.6 |
| budownictwo i maszyny | Rental Equipment Register | US | https://www.rermag.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D | 25 | 20.8 |
| budownictwo i maszyny | Global Construction Review | EU | https://www.globalconstructionreview.com/feed/ | 24 | 28.4 |
| budownictwo i maszyny | Construction Enquirer | EU | https://www.constructionenquirer.com/feed/ | 10 | 6.7 |
| budownictwo i maszyny | HeavyQuip Magazine | EU | https://www.heavyquipmag.com/feed/ | 10 | 1.4 |
| budownictwo i maszyny | Machinery Trader UK | EU | https://www.machinerytrader.co.uk/blog/rss | 50 | 525.3 |
| budownictwo i maszyny | Construction Review Online | świat | https://constructionreviewonline.com/feed/ | 6 | 2.5 |
| odpady, woda i środowisko | Waste Dive | US | https://www.wastedive.com/feeds/news/ | 10 | 2.4 |
| odpady, woda i środowisko | Waste360 | US | https://www.waste360.com/rss.xml | 50 | -2.2 |
| odpady, woda i środowisko | Recycling Today | US | https://www.recyclingtoday.com/rss/ | 20 | 6.0 |
| odpady, woda i środowisko | WaterWorld | US | https://www.waterworld.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D | 25 | 2.6 |
| odpady, woda i środowisko | Environment + Energy Leader | US | https://www.environmentenergyleader.com/rss/articles | 30 | 1.4 |
| odpady, woda i środowisko | letsrecycle.com | EU | https://www.letsrecycle.com/news/feed/ | 12 | 7.5 |
| odpady, woda i środowisko | Circular Online (CIWM) | EU | https://www.circularonline.co.uk/feed/ | 18 | 7.3 |
| odpady, woda i środowisko | Recycling Magazine | EU | https://www.recycling-magazine.com/rss.xml | 21 | 2.9 |
| odpady, woda i środowisko | Smart Water Magazine | EU | https://smartwatermagazine.com/feed.xml | 30 | 4.6 |
| odpady, woda i środowisko | Envirotec | EU | https://envirotecmagazine.com/feed/ | 10 | 3.8 |
| rynek pracy i usługi dla firm | Consulting.us | US | https://www.consulting.us/rss/consultancy_rssfeed.xml | 20 | 9.4 |
| rynek pracy i usługi dla firm | Consultancy.eu | EU | https://www.consultancy.eu/rss/consultancy_rssfeed.xml | 20 | 61.3 |
| rynek pracy i usługi dla firm | Consultancy.uk | EU | https://www.consultancy.uk/rss/consultancy_rssfeed.xml | 20 | 11.3 |
| rynek pracy i usługi dla firm | Personnel Today | EU | https://www.personneltoday.com/feed/ | 15 | 0.1 |
| giełdy i rynki kapitałowe | Markets Media | US | https://www.marketsmedia.com/feed/ | 10 | 1.9 |
| giełdy i rynki kapitałowe | Traders Magazine | US | https://www.tradersmagazine.com/feed/ | 10 | 4.0 |
| giełdy i rynki kapitałowe | FinanceFeeds | świat | https://financefeeds.com/feed/ | 20 | 0.7 |
| giełdy i rynki kapitałowe | Finance Magnates | świat | https://www.financemagnates.com/feed | 20 | 0.5 |
| giełdy i rynki kapitałowe | Global Custodian | EU | https://www.globalcustodian.com/feed/ | 10 | 102.8 |
| giełdy i rynki kapitałowe | The Hedge Fund Journal | EU | https://thehedgefundjournal.com/feed/ | 10 | 209.6 |
| kredyty hipoteczne i mieszkalnictwo | HousingWire | US | https://www.housingwire.com/feed/ | 10 | 1.7 |
| kredyty hipoteczne i mieszkalnictwo | Mortgage Professional America | US | https://www.mpamag.com/us/rss | 60 | 0.2 |
| kredyty hipoteczne i mieszkalnictwo | The Real Deal | US | https://therealdeal.com/new-york/feed/ | 10 | 1.2 |
| kredyty hipoteczne i mieszkalnictwo | Scotsman Guide | US | https://www.scotsmanguide.com/feed/ | 10 | 22.3 |
| kredyty hipoteczne i mieszkalnictwo | Mortgage Strategy | EU | https://www.mortgagestrategy.co.uk/feed/ | 10 | 4.4 |
| kredyty hipoteczne i mieszkalnictwo | Mortgage Solutions | EU | https://www.mortgagesolutions.co.uk/feed/ | 10 | 1.9 |
| elektronika użytkowa | TWICE | US | https://www.twice.com/feed | 20 | 4.4 |
| elektronika użytkowa | CE Pro | US | https://www.cepro.com/feed/ | 10 | 2.7 |
| elektronika użytkowa | 9to5Mac | US | https://9to5mac.com/feed/ | 100 | 0.8 |
| elektronika użytkowa | MacRumors | US | https://feeds.macrumors.com/MacRumors-All | 20 | 1.8 |
| elektronika użytkowa | AppleInsider | US | https://appleinsider.com/rss/news | 50 | 2.3 |
| elektronika użytkowa | 9to5Google | US | https://9to5google.com/feed/ | 100 | 0.2 |
| elektronika użytkowa | GSMArena | EU | https://www.gsmarena.com/rss-news-reviews.php3 | 20 | 0.7 |
| elektronika użytkowa | Notebookcheck | EU | https://www.notebookcheck.net/RSS-Feed-Notebook-Reviews.8156.0.html | 20 | 25.9 |
| elektronika użytkowa | Channel Futures | US | https://www.channeldive.com/feeds/news/ | 10 | 2.9 |
| elektronika użytkowa | Channelweb UK | EU | https://www.channelweb.co.uk/rss.xml | 130 | 7.6 |
| elektronika użytkowa | IT Europa | EU | https://www.iteuropa.com/rss.xml | 10 | 0.9 |
| przyrządy naukowe i laboratoria | R&D World | US | https://www.rdworldonline.com/feed/ | 25 | 1.7 |
| przyrządy naukowe i laboratoria | Clinical Lab Products | US | https://clpmag.com/feed/ | 10 | 2.2 |
| papier i opakowania | Packaging Europe | EU | https://www.packagingeurope.com/latest/rss/ | 15 | 7.4 |
| papier i opakowania | Packaging News | EU | https://www.packagingnews.co.uk/feed | 10 | 8.7 |
| dom, meble i AGD | Home News Now | US | https://homenewsnow.com/feed/ | 10 | 5.9 |
| dom, meble i AGD | Woodworking Network | US | https://www.woodworkingnetwork.com/rss.xml | 10 | 2.9 |
| dom, meble i AGD | Hardware Retailing | US | https://hardwareretailing.com/feed/ | 10 | 2.4 |
| dom, meble i AGD | Remodeling | US | https://www.jlconline.com/feed/ | 10 | 17.9 |
| moda i tekstylia | Sourcing Journal | US | https://wwd.com/feed/rss/ | 10 | 0.0 |
| moda i tekstylia | Textile World | US | https://www.textileworld.com/feed/ | 10 | 22.1 |
| moda i tekstylia | Innovation in Textiles | EU | https://innovationintextiles.com/feed/ | 9 | 9.8 |
| moda i tekstylia | Ecotextile News | EU | https://www.ecotextile.com/feed/ | 10 | 1.0 |
| moda i tekstylia | Footwear News | US | https://wwd.com/feed/rss/ | 10 | 0.0 |
| moda i tekstylia | Glossy | US | https://www.glossy.co/feed/ | 20 | 13.4 |
| moda i tekstylia | Apparel Resources | świat | https://apparelresources.com/feed/ | 20 | 2.8 |
| rolnictwo i agrochemia | Farm Progress | US | https://www.farmprogress.com/rss.xml | 50 | -647.6 |
| rolnictwo i agrochemia | AgriBusiness Global | świat | https://www.agribusinessglobal.com/feed/ | 10 | 47.6 |
| rolnictwo i agrochemia | AgFunderNews | świat | https://agfundernews.com/feed | 50 | 21.7 |
| rolnictwo i agrochemia | Agriland | EU | https://www.agriland.ie/feed/ | 80 | 0.4 |
| rolnictwo i agrochemia | FreshPlaza | EU | https://www.freshplaza.com/rss.xml | 75 | 5.6 |
| hazard i zakłady | iGaming Business | EU | https://igamingbusiness.com/feed/ | 100 | 18.0 |
| hazard i zakłady | Gambling Insider | EU | https://www.gamblinginsider.com/feed | 10 | 6.7 |
| hazard i zakłady | Legal Sports Report | US | https://www.legalsportsreport.com/feed/ | 10 | 9.2 |
| hazard i zakłady | Yogonet | świat | https://www.yogonet.com/international/rss.xml | 20 | 1.2 |
| hazard i zakłady | Gambling News | świat | https://www.gamblingnews.com/feed/ | 10 | 5.8 |
| wyroby medyczne | MD+DI | US | https://www.mddionline.com/rss.xml | 50 | 3.0 |
| wyroby medyczne | MedCity News | US | https://medcitynews.com/feed/ | 30 | 3.7 |
| górnictwo i metale | International Mining | EU | https://im-mining.com/feed/ | 12 | 4.9 |
| górnictwo i metale | Australian Mining | świat | https://www.australianmining.com.au/feed/ | 5 | 17.5 |
| górnictwo i metale | Investing News Network – zasoby | US | https://investingnews.com/feeds/feed.rss | 30 | 3.7 |
| górnictwo i metale | MetalMiner | US | https://agmetalminer.com/feed/ | 10 | 36.4 |
| górnictwo i metale | Eurometal | EU | https://eurometal.net/feed/ | 10 | 8.0 |
| chemia i materiały | Chemical Processing | US | https://www.chemicalprocessing.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D | 25 | 7.2 |
| chemia i materiały | Chemical Industry Digest | świat | https://chemindigest.com/feed/ | 10 | 12.9 |
| chemia i materiały | European Coatings | EU | https://www.european-coatings.com/feed/ | 500 | 5.4 |
| nieruchomości (REIT) | Multi-Housing News | US | https://www.multihousingnews.com/feed/ | 100 | 3.1 |
| nieruchomości (REIT) | IPE Real Assets (z PropertyEU) | EU | https://realassets.ipe.com/7994.rss | 5 | 171.0 |
| nieruchomości (REIT) | Property Industry Eye | EU | https://propertyindustryeye.com/feed/ | 20 | 13.5 |
| banki i płatności | PYMNTS | US | https://www.pymnts.com/feed/ | 10 | 1.1 |
| banki i płatności | Bank Automation News | US | https://finainews.com/feed/ | 25 | 2.9 |
| banki i płatności | Fintech Futures | EU | https://www.fintechfutures.com/rss.xml | 50 | 7.0 |
| banki i płatności | FF News | EU | https://ffnews.com/feed | 50 | 0.2 |
| banki i płatności | Sifted – fintech | EU | https://sifted.eu/sector/fintech/feed | 24 | 53.1 |
| banki i płatności | EBA (Europejski Urząd Nadzoru Bankowego) – komunikaty | EU | https://www.eba.europa.eu/rss.xml | 10 | 50.4 |
| banki i płatności | EBC – nadzór bankowy | EU | https://www.bankingsupervision.europa.eu/rss/press.html | 15 | 35.4 |
| żywność i dobra codziennego użytku | Supermarket News | US | https://www.supermarketnews.com/rss.xml | 50 | 0.6 |
| żywność i dobra codziennego użytku | Progressive Grocer | US | https://progressivegrocer.com/rss | 50 | -1.8 |
| żywność i dobra codziennego użytku | Grocery Gazette | EU | https://www.grocerygazette.co.uk/feed/ | 10 | 7.2 |
| żywność i dobra codziennego użytku | The Grocer | EU | https://www.thegrocer.co.uk/34272.rss | 10 | 3.9 |
| żywność i dobra codziennego użytku | ESM – European Supermarket Magazine | EU | https://www.esmmagazine.com/feed | 90 | 2.4 |
| żywność i dobra codziennego użytku | Beverage Industry | US | https://www.bevindustry.com/rss/16 | 30 | 3.4 |
| żywność i dobra codziennego użytku | Tobacco Reporter | świat | https://tobaccoreporter.com/feed/ | 10 | 20.7 |
| żywność i dobra codziennego użytku | Cosmetics Business | EU | https://cosmeticsbusiness.com/rss | 19 | 5.8 |
| ubezpieczenia | Insurance Business | US | https://www.insurancebusinessmag.com/us/rss | 152 | 2.3 |
| ubezpieczenia | Carrier Management | US | https://www.carriermanagement.com/feed/ | 10 | 1.6 |
| ubezpieczenia | Coverager | świat | https://coverager.com/feed/ | 10 | 0.2 |
| zarządzanie aktywami i kryptowaluty | Funds Europe | EU | https://funds-europe.com/feed/ | 10 | 2.9 |
| zarządzanie aktywami i kryptowaluty | IPE | EU | https://www.ipe.com/8126.rss | 3 | 6.9 |
| zarządzanie aktywami i kryptowaluty | Hedgeweek | EU | https://hedgeweek.com/feed/ | 100 | 7.6 |
| zarządzanie aktywami i kryptowaluty | WealthManagement.com | US | https://www.wealthmanagement.com/rss.xml | 50 | -955.6 |
| zarządzanie aktywami i kryptowaluty | Decrypt | świat | https://decrypt.co/feed | 37 | 3.4 |
| zarządzanie aktywami i kryptowaluty | Cointelegraph | świat | https://cointelegraph.com/rss | 30 | 0.7 |
| edukacja | K-12 Dive | US | https://www.k12dive.com/feeds/news/ | 10 | 8.4 |
| edukacja | Higher Ed Dive | US | https://www.highereddive.com/feeds/news/ | 10 | 19.1 |
| edukacja | Inside Higher Ed | US | https://www.insidehighered.com/rss.xml | 10 | 10.4 |
| edukacja | eSchool News | US | https://www.eschoolnews.com/feed/ | 200 | 8.4 |
| edukacja | Campus Technology | US | https://campustechnology.com/rss | 50 | 69.2 |
| energetyka i uran | pv magazine | EU | https://www.pv-magazine.com/feed/ | 10 | 1.4 |
| energetyka i uran | Clean Energy Wire | EU | https://www.cleanenergywire.org/rss.xml | 10 | 76.8 |
| energetyka i uran | Energy Monitor | EU | https://www.energymonitor.ai/feed/ | 10 | 32.5 |
| energetyka i uran | Energy-Storage.news | świat | https://www.energy-storage.news/feed/ | 300 | 6.3 |
| energetyka i uran | Solar Power Portal | EU | https://www.solarpowerportal.co.uk/rss.xml | 50 | -1262.6 |
| energetyka i uran | reNEWS | EU | https://www.renews.biz/feed/ | 30 | 3.5 |
| energetyka i uran | Offshore Wind Biz | EU | https://www.offshorewind.biz/feed | 50 | 5.2 |
| energetyka i uran | PV Tech | świat | https://www.pv-tech.org/feed/ | 300 | 5.9 |
| energetyka i uran | Euractiv – energia | EU | https://www.rapporteur.com/sections/eet/feed/ | 100 | 4.1 |
| ropa i gaz | Oil & Gas Journal | US | https://www.ogj.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D | 25 | 1.0 |
| ropa i gaz | Offshore Magazine | US | https://www.offshore-mag.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D | 25 | 1.9 |
| ropa i gaz | LNG Prime | świat | https://lngprime.com/feed/ | 10 | 6.9 |
| motoryzacja i pojazdy elektryczne | Car Dealer Magazine | EU | https://cardealermagazine.co.uk/feed | 10 | 4.4 |
| motoryzacja i pojazdy elektryczne | AM-online | EU | https://www.am-online.com/rss.xml | 50 | 6.3 |
| motoryzacja i pojazdy elektryczne | Fleet News | EU | https://www.fleetnews.co.uk/rss.xml | 50 | 6.1 |
| motoryzacja i pojazdy elektryczne | CBT News | US | https://www.cbtnews.com/feed/ | 10 | 2.3 |
| motoryzacja i pojazdy elektryczne | The Driven | świat | https://thedriven.io/feed/ | 10 | 14.2 |
| transport i logistyka | Railway Gazette | EU | https://www.railwaygazette.com/feed/ | 12 | 2.4 |
| transport i logistyka | AeroTime | EU | https://www.aerotime.aero/feed | 100 | 4.3 |
| transport i logistyka | Leeham News | US | https://leehamnews.com/feed/ | 10 | 4.4 |
| transport i logistyka | Air Cargo News | EU | https://www.aircargonews.net/feed/ | 10 | 1.4 |
| transport i logistyka | gCaptain | US | https://gcaptain.com/feed/ | 12 | 1.2 |
| transport i logistyka | Hellenic Shipping News | EU | https://www.hellenicshippingnews.com/feed/ | 20 | 0.4 |
| transport i logistyka | Container News | EU | https://container-news.com/feed/ | 10 | 0.4 |
| transport i logistyka | Seatrade Maritime | EU | https://www.seatrade-maritime.com/rss.xml | 50 | 6.2 |
| transport i logistyka | Transport Topics | US | https://www.ttnews.com/rss.xml/ | 20 | 2.4 |
| transport i logistyka | Logistics Manager | EU | https://www.logisticsmanager.com/feed/ | 10 | 32.6 |
| lotnictwo i obronność | EDR Magazine (European Defence Review) | EU | https://www.edrmagazine.eu/feed | 10 | 7.3 |
| lotnictwo i obronność | European Security & Defence | EU | https://euro-sd.com/feed/ | 6 | 79.0 |
| lotnictwo i obronność | Defence Industry Europe | EU | https://defence-industry.eu/feed/ | 10 | 0.8 |
| lotnictwo i obronność | Naval News | EU | https://www.navalnews.com/feed/ | 10 | 7.7 |
| lotnictwo i obronność | The Defense Post | świat | https://thedefensepost.com/feed/ | 10 | 4.2 |
| lotnictwo i obronność | UK Defence Journal | EU | https://ukdefencejournal.org.uk/feed/ | 10 | 0.4 |
| lotnictwo i obronność | European Spaceflight | EU | https://europeanspaceflight.com/feed/ | 10 | 12.4 |
| lotnictwo i obronność | Aerospace Manufacturing and Design | US | https://www.aerospacemanufacturinganddesign.com/rss/ | 20 | 15.4 |
| media i telekomunikacja | Light Reading | świat | https://www.lightreading.com/rss.xml | 50 | 0.7 |
| media i telekomunikacja | TelecomTV | EU | https://www.telecomtv.com/content/news/rss.xml | 24 | 3.8 |
| media i telekomunikacja | Fierce Network | US | https://www.fierce-network.com/rss.xml | 10 | 72.5 |
| media i telekomunikacja | Total Telecom | EU | https://totaltele.com/feed/ | 10 | 30.1 |
| media i telekomunikacja | Capacity Media | EU | http://capacityglobal.com/feed/ | 10 | 26.5 |
| media i telekomunikacja | Developing Telecoms | świat | https://developingtelecoms.com/?format=feed&type=rss | 34 | 2.3 |
| media i telekomunikacja | Advanced Television | EU | https://www.advanced-television.com/feed/ | 10 | 8.5 |
| media i telekomunikacja | Variety | US | https://variety.com/feed/rss/ | 10 | 0.2 |
| media i telekomunikacja | IndieWire | US | https://www.indiewire.com/feed/rss/ | 12 | 2.3 |
| media i telekomunikacja | AdExchanger | US | https://www.adexchanger.com/feed/ | 10 | 12.8 |
| media i telekomunikacja | Radio World | US | https://www.radioworld.com/feed | 20 | 7.4 |
| gry wideo | PocketGamer.biz | EU | https://www.pocketgamer.biz/index.rss | 50 | 1.0 |
| gry wideo | Mobilegamer.biz | EU | https://mobilegamer.biz/feed/ | 10 | 3.4 |
| gry wideo | Esports Insider | EU | https://esportsinsider.com/feed | 10 | 11.1 |
| hotele, podróże i rozrywka | TTG | EU | https://www.ttgmedia.com/rss.xml | 10 | 3.6 |
| hotele, podróże i rozrywka | Hotel Management | US | https://www.hotelmanagement.net/rss.xml | 10 | 188.6 |
| hotele, podróże i rozrywka | Breaking Travel News | EU | https://feeds.feedburner.com/breakingtravelnews | 20 | 4.2 |
| hotele, podróże i rozrywka | Cruise Industry News | świat | https://cruiseindustrynews.com/feed/ | 15 | 1.5 |
| hotele, podróże i rozrywka | Seatrade Cruise News | świat | https://www.seatrade-cruise.com/rss.xml | 50 | 1.1 |
| hotele, podróże i rozrywka | Nation's Restaurant News | US | https://www.nrn.com/rss.xml | 50 | 1.6 |
| hotele, podróże i rozrywka | QSR Magazine | US | https://www.qsrmagazine.com/feed/ | 25 | 1.8 |
| hotele, podróże i rozrywka | Restaurant Business | US | https://www.restaurantbusinessonline.com/feed/ | 50 | 6.2 |
| hotele, podróże i rozrywka | Blooloop | świat | https://blooloop.com/feeds/feed.rss | 30 | 5.3 |
| hotele, podróże i rozrywka | Athletech News | US | https://athletechnews.com/feed/ | 20 | 1.4 |
| handel detaliczny i e-commerce | Retail Gazette | EU | https://www.retailgazette.co.uk/feed/ | 10 | 7.3 |
| handel detaliczny i e-commerce | Chain Store Age | US | https://chainstoreage.com/rss | 50 | -5.1 |
| handel detaliczny i e-commerce | Retail TouchPoints | US | https://www.retailtouchpoints.com/feed/ | 50 | 0.4 |
| handel detaliczny i e-commerce | Internet Retailing | EU | https://internetretailing.net/feed/ | 10 | 12.3 |
| handel detaliczny i e-commerce | Ecommerce News Europe | EU | https://ecommercenews.eu/feed/ | 10 | 3.8 |
| handel detaliczny i e-commerce | Digital Commerce 360 | US | https://www.digitalcommerce360.com/feed/ | 10 | 17.7 |
| handel detaliczny i e-commerce | Convenience Store News | US | https://csnews.com/rss | 50 | -4.9 |
| dobra luksusowe | Rapaport | świat | https://rapaport.com/feed/ | 10 | 26.2 |
| farmacja i ochrona zdrowia | Fierce Pharma | US | https://www.fiercepharma.com/rss.xml | 10 | 50.9 |
| farmacja i ochrona zdrowia | Fierce Biotech | US | https://www.fiercebiotech.com/rss.xml | 10 | 50.9 |
| farmacja i ochrona zdrowia | Labiotech.eu | EU | https://www.labiotech.eu/feed/ | 12 | 9.4 |
| farmacja i ochrona zdrowia | pharmaphorum | EU | https://pharmaphorum.com/rss.xml | 10 | 4.4 |
| farmacja i ochrona zdrowia | PharmaVoice | US | https://www.pharmavoice.com/feeds/news/ | 10 | 20.9 |
| farmacja i ochrona zdrowia | Managed Healthcare Executive | US | https://www.managedhealthcareexecutive.com/rss.xml | 30 | 0.3 |
| farmacja i ochrona zdrowia | Pharmacy Times | US | https://www.pharmacytimes.com/rss.xml | 30 | 1.4 |
| oprogramowanie, AI, chmura | Silicon Republic | EU | https://www.siliconrepublic.com/feed | 20 | 8.8 |
| oprogramowanie, AI, chmura | Techzine Europe | EU | https://www.techzine.eu/feed/ | 10 | 5.8 |
| oprogramowanie, AI, chmura | EU-Startups | EU | https://www.eu-startups.com/feed/ | 10 | 1.9 |
| oprogramowanie, AI, chmura | UKTN | EU | https://www.uktech.news/feed | 10 | 10.4 |
| oprogramowanie, AI, chmura | CIO Dive | US | https://www.ciodive.com/feeds/news/ | 10 | 6.4 |
| oprogramowanie, AI, chmura | The New Stack | US | https://thenewstack.io/blog/feed/ | 26 | 0.3 |
| oprogramowanie, AI, chmura | Social Media Today | US | https://www.socialmediatoday.com/feeds/news/ | 10 | 20.5 |
| półprzewodniki | eeNews Europe | EU | https://www.eenewseurope.com/feed/ | 10 | 5.2 |
| półprzewodniki | SemiWiki | świat | https://semiwiki.com/feed/ | 5 | 2.4 |
| przemysł i dystrybucja | Automation World | US | https://www.automationworld.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D | 25 | 24.1 |
| przemysł i dystrybucja | Engineering.com | świat | https://www.engineering.com/feed/ | 10 | 3.7 |
| przemysł i dystrybucja | The Robot Report | US | https://www.therobotreport.com/feed/ | 15 | 18.6 |
| przemysł i dystrybucja | SecurityInfoWatch | US | https://www.securityinfowatch.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D | 25 | 44.2 |
| cyberbezpieczeństwo | Infosecurity Magazine | EU | https://www.infosecurity-magazine.com/rss/news/ | 250 | 5.2 |
| cyberbezpieczeństwo | SC Media | US | https://www.scworld.com/feed/topic/latest | 10 | 1.6 |
| cyberbezpieczeństwo | Help Net Security | EU | https://www.helpnetsecurity.com/feed/ | 10 | 5.2 |

**Wnioski:**

- Wszystkie 145 branż Yahoo dostają co najmniej jedną sekcję po dodaniu 12 sekcji: budownictwo i maszyny; odpady, woda i środowisko; rynek pracy i usługi dla firm; giełdy i rynki kapitałowe; kredyty hipoteczne i mieszkalnictwo; elektronika użytkowa; przyrządy naukowe i laboratoria; papier i opakowania; dom, meble i AGD; moda i tekstylia; rolnictwo i agrochemia; hazard i zakłady (oraz Pharmaceutical Retailers do farmacji i handlu).
- Najsłabiej po pomiarze: papier i opakowania (2, bez USA – Packaging World, Packaging Insights i Pulp & Paper Canada zakazują robotom), przyrządy naukowe (2, bez Europy), wyroby medyczne (+2, MassDevice, Medical Device Network i MPO za 403), dobra luksusowe (+1), półprzewodniki (+2, sekcja i tak ma 14).
- Kanały z datami z przyszłości (Farm Progress, WealthManagement.com, Solar Power Portal; kilka godzin: Waste360, Progressive Grocer, Chain Store Age, Convenience Store News): skaner traktuje datę późniejszą niż 10 min od teraz jako brak daty (artykuł „bez daty”, na końcu listy) – działa, ale bez filtra okresu.
- Ograniczenie: tylko serwisy anglojęzyczne. Prasa branżowa po niemiecku, francusku, włosku i hiszpańsku nie była szukana; filtr nazw spółek (`dopasuj`) działa na nazwach, więc zadziałałby też dla nich.
- Portal trafia do spółki tylko wtedy, gdy tytuł albo opis wymienia jej nazwę albo temat (P16, `dopasuj`), więc portale ogólniejsze nie dodają szumu; kosztem jest czas pobierania kanałów sekcji (co 30 min, pamięć wspólna dla spółek).

## 18. P20 – Prasa branżowa po niemiecku, francusku, włosku i hiszpańsku (2026-12-11)

**Pytanie:** czy dla sekcji portali branżowych są działające serwisy w czterech dużych językach Europy (ograniczenie P19: tylko serwisy anglojęzyczne). Pomiar zaakceptowany przez użytkownika 2026-12-11.

**Metoda:** kandydaci to znane tytuły prasy branżowej: Niemcy, Austria i Szwajcaria (DE), Francja (FR), Włochy (IT), Hiszpania i Ameryka Łacińska (ES); region w tabelach to język serwisu. Do tego 4 zapytania w sieci (2026-12-11), które dały niewiele nowego. Serwisy w całości płatne pominięte; żaden kandydat nie był już w bazie źródeł. Skrypt `narzedzia/p20_portale_de_fr_it_es.py` używa `p19_portale_us_eu.main` (metoda P19: RSS z autodiscovery, potem typowe ścieżki tam, gdzie robots.txt pozwala; liczba wpisów, najnowszy wpis, robots.txt; 403 i ochrona przed robotami nie obchodzone, D35). Wynik szczegółowy: `dane/p20/wynik.json` (poza repozytorium).

**Wynik: 294 kandydatów w 37 sekcjach, 172 z działającym kanałem, wpisem z ostatnich 30 dni i zgodą robots.txt: DE 50, ES 45, FR 40, IT 37.** Odrzucone: brak kanału RSS (56), HTTP 403 (21), błędy połączenia (17), kanał stary albo bez dat (8), kanał pusty (5), robots.txt zabrania albo go brak (7), inne błędy HTTP (8).

| Sekcja | Przechodzą | DE | FR | IT | ES | Odrzucone (powód) |
|---|---|---|---|---|---|---|
| półprzewodniki | 4 z 7 | 1 | 0 | 2 | 1 | Elektroniknet (HTTP 403); L'Embarqué (brak RSS na stronie); Electronique Eco (ConnectError) |
| oprogramowanie, AI, chmura | 7 z 12 | 1 | 2 | 2 | 2 | heise online (brak RSS na stronie); Golem.de (robots.txt: brak pliku); Computerwoche (robots.txt zabrania); LeMagIT (brak RSS na stronie); L'Usine Digitale (HTTP 403) |
| cyberbezpieczeństwo | 4 z 6 | 1 | 1 | 1 | 1 | Red Hot Cyber (kanał bez wpisów); Una al día (Hispasec) (brak wpisu z 30 dni) |
| elektronika użytkowa | 6 z 6 | 2 | 2 | 1 | 1 |  |
| media i telekomunikacja | 8 z 12 | 1 | 2 | 2 | 3 | DWDL.de (brak RSS na stronie); Meedia (brak RSS na stronie); Stratégies (brak RSS na stronie); Prima Comunicazione (HTTP 403) |
| gry wideo | 3 z 4 | 1 | 0 | 1 | 1 | AFJV (ConnectError) |
| hotele, podróże i rozrywka | 7 z 11 | 3 | 3 | 0 | 1 | Travel Quotidiano (RemoteProtocolError); TTG Italia (brak RSS na stronie); Preferente (robots.txt zabrania); Tourinews (brak RSS na stronie) |
| transport i logistyka | 8 z 14 | 1 | 3 | 3 | 1 | DVZ (HTTP 403); VerkehrsRundschau (brak RSS na stronie); Eurailpress (HTTP 403); Journal de la Marine Marchande (ConnectError); Diario del Puerto (brak RSS na stronie); Vía Libre (brak RSS na stronie) |
| lotnictwo i obronność | 8 z 13 | 3 | 1 | 1 | 3 | aero.de (robots.txt: brak pliku); Air & Cosmos (brak RSS na stronie); Air Journal (kanał bez wpisów); Meta-Defense (HTTP 410); Aviation Report (HTTP 502) |
| motoryzacja i pojazdy elektryczne | 9 z 12 | 3 | 2 | 1 | 3 | Automobilwoche (HTTP 403); Autoactu (brak dat we wpisach); Interautonews (ConnectError) |
| energetyka i uran | 9 z 14 | 1 | 4 | 1 | 3 | ZfK – Zeitung für kommunale Wirtschaft (brak RSS na stronie); IWR (brak RSS na stronie); Energie & Management (brak RSS na stronie); Rinnovabili.it (HTTP 403); Energías Renovables (brak RSS na stronie) |
| ropa i gaz | 2 z 3 | 0 | 1 | 1 | 0 | Energía 16 (kanał bez wpisów) |
| centra danych i zasilanie | 3 z 3 | 1 | 1 | 0 | 1 |  |
| banki i płatności | 7 z 10 | 3 | 2 | 2 | 0 | Finanz-Szene (HTTP 500); Bancaforte (kanał bez wpisów); Banca 15 (brak RSS na stronie) |
| ubezpieczenia | 3 z 9 | 2 | 0 | 1 | 0 | AssCompact (brak wpisu z 30 dni); L'Argus de l'assurance (HTTP 403); News Assurances Pro (brak RSS na stronie); Insurance Trade (brak RSS na stronie); Seguros News (brak RSS na stronie); Inese (RemoteProtocolError) |
| zarządzanie aktywami i kryptowaluty | 7 z 13 | 1 | 2 | 2 | 2 | DAS INVESTMENT (brak RSS na stronie); Fondsprofessionell (brak RSS na stronie); private banking magazin (brak RSS na stronie); H24 Finance (brak RSS na stronie); Advisoronline (brak RSS na stronie); Funds Society (brak wpisu z 30 dni) |
| giełdy i rynki kapitałowe | 3 z 4 | 0 | 0 | 1 | 2 | Option Finance (brak RSS na stronie) |
| kredyty hipoteczne i mieszkalnictwo | 2 z 6 | 0 | 1 | 0 | 1 | Haufe Immobilien (brak RSS na stronie); idealista/news Italia (HTTP 403); Il Quotidiano Immobiliare (ConnectError); idealista/news (HTTP 403) |
| nieruchomości (REIT) | 3 z 5 | 2 | 0 | 0 | 1 | Business Immo (HTTP 403); Monitor Immobiliare (brak dat we wpisach) |
| budownictwo i maszyny | 4 z 10 | 1 | 1 | 1 | 1 | bi-medien (B_I baumagazin) (brak RSS na stronie); Baublatt (brak RSS na stronie); Le Moniteur (HTTP 403); Construction Cayola (ConnectError); Ingenio (brak RSS na stronie); Obras Urbanas (ConnectError) |
| odpady, woda i środowisko | 9 z 12 | 2 | 2 | 2 | 3 | EUWID Recycling (brak RSS na stronie); Environnement Magazine (brak RSS na stronie); Ricicla.tv (brak RSS na stronie) |
| rynek pracy i usługi dla firm | 3 z 5 | 1 | 2 | 0 | 0 | RRHH Digital (brak RSS na stronie); Equipos y Talento (brak dat we wpisach) |
| przyrządy naukowe i laboratoria | 1 z 3 | 1 | 0 | 0 | 0 | GIT Labor-Fachzeitschrift (HTTP 403); Analytik News (brak RSS na stronie) |
| papier i opakowania | 1 z 7 | 1 | 0 | 0 | 0 | neue verpackung (brak RSS na stronie); Verpackungsrundschau (brak RSS na stronie); EUWID Papier und Zellstoff (brak RSS na stronie); Emballages Magazine (ConnectTimeout); Italia Imballaggio (HTTP 403); Infopack (ConnectError) |
| dom, meble i AGD | 2 z 4 | 1 | 0 | 1 | 0 | Möbelmarkt (HTTP 401); Le Courrier du Meuble et de l'Habitat (brak RSS na stronie) |
| moda i tekstylia | 4 z 8 | 1 | 1 | 1 | 1 | FashionUnited Deutschland (brak RSS na stronie); FashionNetwork France (brak RSS na stronie); MFFashion (ConnectError); FashionUnited España (brak RSS na stronie) |
| dobra luksusowe | 1 z 4 | 1 | 0 | 0 | 0 | Journal du Luxe (HTTP 404); Luxury Tribune (brak RSS na stronie); Europa Star (brak RSS na stronie) |
| handel detaliczny i e-commerce | 9 z 11 | 3 | 2 | 2 | 2 | LSA (HTTP 403); Marketing4ecommerce (HTTP 502) |
| żywność i dobra codziennego użytku | 6 z 10 | 2 | 0 | 2 | 2 | Process Alimentaire (brak wpisu z 30 dni); Linéaires (brak RSS na stronie); Vitisphere (ConnectTimeout); WineNews (brak RSS na stronie) |
| rolnictwo i agrochemia | 5 z 8 | 1 | 2 | 1 | 1 | top agrar (brak RSS na stronie); AgroNotizie (brak RSS na stronie); Agrodigital (brak RSS na stronie) |
| hazard i zakłady | 3 z 5 | 1 | 0 | 2 | 0 | GiocoNews (HTTP 403); Azarplus (robots.txt zabrania) |
| wyroby medyczne | 3 z 3 | 2 | 1 | 0 | 0 |  |
| farmacja i ochrona zdrowia | 6 z 13 | 1 | 1 | 1 | 3 | APOTHEKE ADHOC (brak dat we wpisach); DAZ.online (brak RSS na stronie); transkript (kanał bez wpisów); Pharmaceutiques (ConnectError); AboutPharma (RemoteProtocolError); PharmaStar (HTTP 404); PMFarma (brak RSS na stronie) |
| chemia i materiały | 2 z 7 | 1 | 0 | 0 | 1 | CHEMIE TECHNIK (brak RSS na stronie); CHEManager (brak RSS na stronie); Kunststoffe (brak RSS na stronie); Info Chimie Magazine (ConnectError); Polimerica (brak RSS na stronie) |
| górnictwo i metale | 2 z 4 | 0 | 0 | 1 | 1 | Goldseiten (HTTP 403); Rumbo Minero (HTTP 403) |
| przemysł i dystrybucja | 4 z 9 | 3 | 0 | 0 | 1 | Produktion (brak RSS na stronie); L'Usine Nouvelle (HTTP 403); Industrie & Technologies (ConnectTimeout); Meccanica News (HTTP 403); Industria Italiana (HTTP 403) |
| edukacja | 4 z 7 | 0 | 1 | 1 | 2 | News4teachers (HTTP 401); Deutsches Schulportal (robots.txt: brak pliku); Orizzonte Scuola (robots.txt zabrania) |

Portale, które przechodzą (najnowszy wpis w godzinach przed pomiarem):

| Sekcja | Serwis | Język | Kanał | Wpisów | Najnowszy (h) |
|---|---|---|---|---|---|
| półprzewodniki | Elektronikpraxis | DE | https://www.elektronikpraxis.de/rss/news.xml | 40 | 4.7 |
| półprzewodniki | Elettronica News | IT | https://www.elettronicanews.it/feed/ | 30 | 7.3 |
| półprzewodniki | Elettronica Plus | IT | https://elettronica-plus.it/feed/ | 10 | 5.0 |
| półprzewodniki | Revista Española de Electrónica | ES | https://www.redeweb.com/feed/ | 10 | 6.6 |
| oprogramowanie, AI, chmura | t3n | DE | https://t3n.de/rss.xml | 20 | 1.7 |
| oprogramowanie, AI, chmura | ZDNet France | FR | https://www.zdnet.fr/feed | 10 | 5.7 |
| oprogramowanie, AI, chmura | Silicon.fr | FR | https://www.silicon.fr/feed | 50 | 6.1 |
| oprogramowanie, AI, chmura | ZeroUno | IT | https://www.zerounoweb.it/feed/ | 10 | 3.9 |
| oprogramowanie, AI, chmura | Data Manager | IT | https://www.datamanager.it/feed/ | 10 | 2.3 |
| oprogramowanie, AI, chmura | Computing España | ES | https://www.computing.es/feed/ | 12 | 7.7 |
| oprogramowanie, AI, chmura | Silicon España | ES | https://www.silicon.es/feed | 50 | 5.1 |
| cyberbezpieczeństwo | Security-Insider | DE | https://www.security-insider.de/rss/news.xml | 40 | 4.7 |
| cyberbezpieczeństwo | ZATAZ | FR | https://www.zataz.com/feed/ | 10 | 3.3 |
| cyberbezpieczeństwo | Cybersecurity360 | IT | https://www.cybersecurity360.it/feed/ | 10 | 3.3 |
| cyberbezpieczeństwo | Red Seguridad | ES | https://www.redseguridad.com/feed/ | 8 | 12.7 |
| elektronika użytkowa | ComputerBase | DE | https://www.computerbase.de/rss/news.xml | 50 | 4.1 |
| elektronika użytkowa | Caschys Blog | DE | https://stadt-bremerhaven.de/feed/ | 20 | 0.2 |
| elektronika użytkowa | Les Numériques | FR | https://www.lesnumeriques.com/rss.xml | 40 | 2.2 |
| elektronika użytkowa | Frandroid | FR | https://www.frandroid.com/feed | 15 | 1.2 |
| elektronika użytkowa | HDblog | IT | https://www.hdblog.it/feed/ | 20 | 2.2 |
| elektronika użytkowa | Xataka | ES | https://www.xataka.com/feedburner.xml | 30 | 0.4 |
| media i telekomunikacja | Teltarif | DE | https://www.teltarif.de/feed/news/20.rss2 | 20 | 2.0 |
| media i telekomunikacja | CB News | FR | https://www.cbnews.fr/rss.xml | 10 | 14.9 |
| media i telekomunikacja | DegroupNews | FR | https://www.degrouptest.com/rss.xml | 17 | 8.4 |
| media i telekomunikacja | Key4biz | IT | https://www.key4biz.it/feed/ | 40 | 4.6 |
| media i telekomunikacja | Corriere Comunicazioni | IT | https://www.corrierecomunicazioni.it/feed/ | 10 | 7.6 |
| media i telekomunikacja | Redes&Telecom | ES | https://www.redestelecom.es/feed/ | 10 | 7.0 |
| media i telekomunikacja | PR Noticias | ES | https://prnoticias.com/feed/ | 10 | 7.5 |
| media i telekomunikacja | Dircomfidencial | ES | https://dircomfidencial.com/feed/ | 10 | 5.9 |
| gry wideo | GamesWirtschaft | DE | https://www.gameswirtschaft.de/feed/ | 10 | 1.9 |
| gry wideo | Multiplayer.it | IT | https://multiplayer.it/feed/rss/homepage/ | 50 | 0.4 |
| gry wideo | 3DJuegos | ES | https://www.3djuegos.com/feedburner.xml | 27 | 0.5 |
| hotele, podróże i rozrywka | fvw | DE | https://www.fvw.de/news/feed/ | 25 | 3.7 |
| hotele, podróże i rozrywka | AHGZ | DE | https://www.ahgz.de/news/feed/ | 25 | 3.2 |
| hotele, podróże i rozrywka | Tophotel | DE | https://www.tophotel.de/feed/ | 10 | 3.9 |
| hotele, podróże i rozrywka | TourMaG | FR | https://www.tourmag.com/xml/syndication.rss | 100 | 3.4 |
| hotele, podróże i rozrywka | L'Echo Touristique | FR | https://www.lechotouristique.com/feed | 20 | 3.0 |
| hotele, podróże i rozrywka | Hospitality ON | FR | https://hospitality-on.com/fr/rss.xml | 100 | 8.5 |
| hotele, podróże i rozrywka | Hosteltur | ES | https://www.hosteltur.com/feed | 61 | 2.9 |
| transport i logistyka | Logistik heute | DE | https://logistik-heute.de/rss.xml | 20 | 6.8 |
| transport i logistyka | Voxlog | FR | https://www.voxlog.fr/rss.php | 15 | 34.7 |
| transport i logistyka | Supply Chain Magazine | FR | https://supplychainmagazine.fr/feed/ | 10 | 8.3 |
| transport i logistyka | Ville, Rail & Transports | FR | https://www.ville-rail-transports.com/feed/ | 24 | 0.7 |
| transport i logistyka | Trasporto Europa | IT | https://www.trasportoeuropa.it/feed/ | 10 | 1.7 |
| transport i logistyka | Shipping Italy | IT | https://www.shippingitaly.it/feed/ | 10 | 3.6 |
| transport i logistyka | Ferrovie.info | IT | https://www.ferrovie.info/?format=feed&type=rss | 21 | 3.0 |
| transport i logistyka | Cadena de Suministro | ES | https://www.cadenadesuministro.es/uploads/feeds/feed_cadena-de-suministro_es.xml | 15 | 6.1 |
| lotnictwo i obronność | airliners.de | DE | https://www.airliners.de/rss/nachrichten.xml | 50 | 4.1 |
| lotnictwo i obronność | Europäische Sicherheit & Technik | DE | https://esut.de/feed/ | 6 | 8.6 |
| lotnictwo i obronność | hartpunkt | DE | https://www.hartpunkt.de/feed/ | 10 | 6.6 |
| lotnictwo i obronność | Zone Militaire (Opex360) | FR | https://www.opex360.com/feed/ | 10 | 1.0 |
| lotnictwo i obronność | Analisi Difesa | IT | https://www.analisidifesa.it/feed/ | 10 | 4.2 |
| lotnictwo i obronność | Infodefensa | ES | https://www.infodefensa.com/feed/all | 40 | 5.2 |
| lotnictwo i obronność | Defensa.com | ES | https://www.defensa.com/rss/ | 20 | 3.6 |
| lotnictwo i obronność | Aviacionline | ES | https://www.aviacionline.com/atom.xml | 20 | 2.7 |
| motoryzacja i pojazdy elektryczne | Automobil Industrie | DE | https://www.automobil-industrie.vogel.de/rss/news.xml | 40 | 4.9 |
| motoryzacja i pojazdy elektryczne | electrive.net | DE | https://www.electrive.net/feed/ | 30 | 3.8 |
| motoryzacja i pojazdy elektryczne | kfz-betrieb | DE | https://www.kfz-betrieb.vogel.de/rss/news.xml | 40 | 6.6 |
| motoryzacja i pojazdy elektryczne | Journal de l'Automobile | FR | https://journalauto.com/feed/ | 10 | 3.9 |
| motoryzacja i pojazdy elektryczne | Automobile Propre | FR | https://www.bevolt.com/feed/rss/ | 20 | 3.2 |
| motoryzacja i pojazdy elektryczne | Vaielettrico | IT | https://www.vaielettrico.it/feed/ | 10 | 2.8 |
| motoryzacja i pojazdy elektryczne | Autopos | ES | https://autopos.es/feed/ | 10 | 6.6 |
| motoryzacja i pojazdy elektryczne | La Tribuna de Automoción | ES | https://www.latribunadeautomocion.es/feed/ | 6 | 26.8 |
| motoryzacja i pojazdy elektryczne | Movilidad Eléctrica | ES | https://movilidadelectrica.com/feed/ | 20 | 2.8 |
| energetyka i uran | pv magazine Deutschland | DE | https://www.pv-magazine.de/feed/ | 10 | 3.4 |
| energetyka i uran | Révolution Énergétique | FR | https://www.revolution-energetique.com/feed/ | 50 | 13.1 |
| energetyka i uran | Enerzine | FR | https://www.enerzine.com/feed | 10 | 8.6 |
| energetyka i uran | Le Monde de l'Énergie | FR | https://www.lemondedelenergie.com/feed/ | 10 | 58.1 |
| energetyka i uran | pv magazine France | FR | https://www.pv-magazine.fr/feed/ | 10 | 5.2 |
| energetyka i uran | QualEnergia | IT | https://www.qualenergia.it/feed/ | 18 | 6.0 |
| energetyka i uran | El Periódico de la Energía | ES | https://elperiodicodelaenergia.com/feed/ | 50 | 2.9 |
| energetyka i uran | pv magazine España | ES | https://www.pv-magazine.es/feed/ | 10 | 5.0 |
| energetyka i uran | Energy News | ES | https://www.energynews.es/feed/ | 10 | 3.7 |
| ropa i gaz | Connaissance des Énergies | FR | https://www.connaissancedesenergies.org/rss.xml | 30 | 19.8 |
| ropa i gaz | Staffetta Quotidiana | IT | https://www.staffettaonline.com/RSS/RSS_Home.xml | 15 | 0.4 |
| centra danych i zasilanie | DataCenter-Insider | DE | https://www.datacenter-insider.de/rss/news.xml | 40 | 8.7 |
| centra danych i zasilanie | DCmag | FR | https://dcmag.fr/feed/ | 25 | 11.2 |
| centra danych i zasilanie | Data Center Market | ES | https://www.datacentermarket.es/feed/ | 10 | 7.4 |
| banki i płatności | Der Bank-Blog | DE | https://www.der-bank-blog.de/feed/ | 50 | 20.3 |
| banki i płatności | Finance Magazin | DE | https://www.finance-magazin.de/feed/ | 10 | 4.6 |
| banki i płatności | Payment & Banking | DE | https://paymentandbanking.com/payment/rss/ | 15 | 177.8 |
| banki i płatności | Revue Banque | FR | https://www.revue-banque.fr/feed/ | 10 | 4.3 |
| banki i płatności | Finyear | FR | https://finyear.com/feed | 200 | 2.7 |
| banki i płatności | FIRSTonline | IT | https://www.firstonline.info/feed/ | 10 | 0.8 |
| banki i płatności | BeBeez | IT | https://bebeez.it/feed/ | 200 | 12.2 |
| ubezpieczenia | Versicherungsmonitor | DE | https://versicherungsmonitor.de/feed/ | 10 | 3.3 |
| ubezpieczenia | Versicherungswirtschaft heute | DE | https://versicherungswirtschaft-heute.de/feed/ | 25 | 4.4 |
| ubezpieczenia | Intermedia Channel | IT | https://www.intermediachannel.it/feed/ | 10 | 11.0 |
| zarządzanie aktywami i kryptowaluty | BTC-Echo | DE | https://www.btc-echo.de/feed/ | 25 | 1.7 |
| zarządzanie aktywami i kryptowaluty | Journal du Coin | FR | https://journalducoin.com/feed/ | 10 | 9.3 |
| zarządzanie aktywami i kryptowaluty | Cryptoast | FR | https://cryptoast.fr/feed/ | 20 | 7.1 |
| zarządzanie aktywami i kryptowaluty | Bluerating | IT | https://www.bluerating.com/feed | 30 | 4.7 |
| zarządzanie aktywami i kryptowaluty | The Cryptonomist | IT | https://cryptonomist.ch/feed/ | 10 | 1.5 |
| zarządzanie aktywami i kryptowaluty | FundsPeople | ES | https://fundspeople.com/es/feed/ | 12 | 9.7 |
| zarządzanie aktywami i kryptowaluty | CriptoNoticias | ES | https://www.criptonoticias.com/feed/ | 10 | 1.8 |
| giełdy i rynki kapitałowe | Soldionline | IT | https://www.soldionline.it/feed/ | 10 | 1.8 |
| giełdy i rynki kapitałowe | Estrategias de Inversión | ES | https://www.estrategiasdeinversion.com/rss/rssnoticias.xml | 43 | 3.3 |
| giełdy i rynki kapitałowe | Bolsamanía | ES | https://www.bolsamania.com/rss/generarRss2.php | 20 | 1.2 |
| kredyty hipoteczne i mieszkalnictwo | Journal de l'Agence | FR | https://www.journaldelagence.com/feed | 10 | 34.3 |
| kredyty hipoteczne i mieszkalnictwo | Brainsre | ES | https://brainsre.news/feed/ | 10 | 3.8 |
| nieruchomości (REIT) | Immobilien Zeitung | DE | https://www.iz.de/news/feed/ | 25 | 6.6 |
| nieruchomości (REIT) | Immobilienmanager | DE | https://www.immobilienmanager.de/rss | 1000 | 6.3 |
| nieruchomości (REIT) | EjePrime | ES | https://www.ejeprime.com/rss.xml | 20 | 2.1 |
| budownictwo i maszyny | BauNetz | DE | https://www.baunetz.de/meldungen/rss.xml | 51 | 7.2 |
| budownictwo i maszyny | Batiactu | FR | https://www.batiactu.com/accueil.rss | 34 | 0.0 |
| budownictwo i maszyny | Edilportale | IT | https://www.edilportale.com/rss.xml | 150 | 13.7 |
| budownictwo i maszyny | Construible | ES | https://www.construible.es/feed | 10 | 16.7 |
| odpady, woda i środowisko | 320° Recycling | DE | https://320grad.de/feed/ | 10 | 26.4 |
| odpady, woda i środowisko | Recyclingportal | DE | https://recyclingportal.eu/feed | 15 | 13.3 |
| odpady, woda i środowisko | Actu-Environnement | FR | https://www.actu-environnement.com/ae/news/archives/rss.php4 | 12 | 2.4 |
| odpady, woda i środowisko | Recyclage Récupération | FR | https://www.recyclage-recuperation.fr/feed/ | 10 | 5.6 |
| odpady, woda i środowisko | Greenreport | IT | https://www.greenreport.it/?format=feed&type=rss | 10 | 4.7 |
| odpady, woda i środowisko | Eco dalle Città | IT | https://www.ecodallecitta.it/feed/ | 10 | 5.5 |
| odpady, woda i środowisko | Residuos Profesional | ES | https://www.residuosprofesional.com/feed/ | 10 | 16.6 |
| odpady, woda i środowisko | iAgua | ES | https://www.iagua.es/feed.xml | 30 | 5.9 |
| odpady, woda i środowisko | Retema | ES | https://www.retema.es/rss.xml | 10 | 5.8 |
| rynek pracy i usługi dla firm | Personalwirtschaft | DE | https://www.personalwirtschaft.de/feed/ | 10 | 7.1 |
| rynek pracy i usługi dla firm | Focus RH | FR | https://www.focusrh.com/rss.xml | 10 | 4.1 |
| rynek pracy i usługi dla firm | Parlons RH | FR | https://www.parlonsrh.com/feed/ | 15 | 6.7 |
| przyrządy naukowe i laboratoria | LaborPraxis | DE | https://www.laborpraxis.vogel.de/rss/news.xml | 40 | 6.8 |
| papier i opakowania | Packaging Journal | DE | https://packaging-journal.de/feed/ | 30 | 6.5 |
| dom, meble i AGD | möbelkultur | DE | https://www.moebelkultur.de/feed/ | 300 | 7.2 |
| dom, meble i AGD | Pambianco Design | IT | https://design.pambianconews.com/feed/ | 10 | 11.6 |
| moda i tekstylia | TextilWirtschaft | DE | https://www.textilwirtschaft.de/feed | 14 | 6.9 |
| moda i tekstylia | Journal du Textile | FR | https://www.journaldutextile.com/feed | 10 | 8.7 |
| moda i tekstylia | Pambianco News | IT | https://www.pambianconews.com/feed/ | 19 | 4.6 |
| moda i tekstylia | Modaes | ES | https://www.modaes.com/rss.xml | 20 | 1.4 |
| dobra luksusowe | WatchTime.net | DE | https://www.watchtime.net/feed/rss | 50 | 4.7 |
| handel detaliczny i e-commerce | Der Handel | DE | https://www.etailment.de/feed.xml | 30 | 19.8 |
| handel detaliczny i e-commerce | Internet World Business | DE | https://www.wuv.de/feed/rss | 50 | 9.7 |
| handel detaliczny i e-commerce | etailment | DE | https://www.etailment.de/feed.xml | 30 | 19.8 |
| handel detaliczny i e-commerce | Ecommerce Mag | FR | https://www.ecommercemag.fr/feed | 50 | 10.7 |
| handel detaliczny i e-commerce | Journal du Net | FR | https://www.journaldunet.com/rss/ | 60 | 2.7 |
| handel detaliczny i e-commerce | Distribuzione Moderna | IT | https://distribuzionemoderna.info/notizia-del-giorno?format=feed&type=rss | 25 | 12.3 |
| handel detaliczny i e-commerce | Mark Up | IT | https://www.mark-up.it/feed/ | 30 | 4.5 |
| handel detaliczny i e-commerce | Distribución Actualidad | ES | https://distribucionactualidad.com/feed/ | 10 | 7.6 |
| handel detaliczny i e-commerce | Ecommerce News | ES | https://ecommerce-news.es/feed/ | 15 | 7.4 |
| żywność i dobra codziennego użytku | Lebensmittel Zeitung | DE | https://www.lebensmittelzeitung.net/news/feed/ | 25 | 5.6 |
| żywność i dobra codziennego użytku | Lebensmittelpraxis | DE | https://lebensmittelpraxis.de/?format=feed&type=rss | 10 | 6.5 |
| żywność i dobra codziennego użytku | Alimentando | IT | https://www.alimentando.info/feed/ | 6 | 4.4 |
| żywność i dobra codziennego użytku | GDOWeek | IT | https://www.gdoweek.it/feed/ | 30 | 5.9 |
| żywność i dobra codziennego użytku | Foodretail | ES | https://www.foodretail.es/rss.xml | 20 | 3.0 |
| żywność i dobra codziennego użytku | Financial Food | ES | https://financialfood.es/feed/ | 50 | 4.6 |
| rolnictwo i agrochemia | agrarheute | DE | https://www.agrarheute.com/news.xml | 10 | 0.5 |
| rolnictwo i agrochemia | Terre-net | FR | https://www.terre-net.fr/rss | 20 | 2.7 |
| rolnictwo i agrochemia | La France Agricole | FR | https://www.lafranceagricole.fr/rss | 20 | 4.8 |
| rolnictwo i agrochemia | Terra e Vita | IT | https://terraevita.edagricole.it/feed/ | 30 | 2.4 |
| rolnictwo i agrochemia | Agroinformación | ES | https://agroinformacion.com/feed/ | 10 | 8.4 |
| hazard i zakłady | ISA-Guide | DE | https://www.isa-guide.de/feed/ | 15 | 4.7 |
| hazard i zakłady | Agimeg | IT | https://www.agimeg.it/feed/ | 10 | 0.6 |
| hazard i zakłady | Jamma | IT | https://www.jamma.it/feed | 128 | 0.1 |
| wyroby medyczne | Medizin & Technik | DE | https://medizin-und-technik.industrie.de/feed/ | 5 | 60.0 |
| wyroby medyczne | Devicemed | DE | https://www.devicemed.de/rss/news.xml | 40 | 13.7 |
| wyroby medyczne | DeviceMed France | FR | https://www.devicemed.fr/feed | 10 | 82.1 |
| farmacja i ochrona zdrowia | Deutsches Ärzteblatt | DE | https://www.aerzteblatt.de/rss/news | 10 | 4.0 |
| farmacja i ochrona zdrowia | Le Quotidien du Médecin | FR | https://www.lequotidiendumedecin.fr/rss.xml | 50 | 2.6 |
| farmacja i ochrona zdrowia | Quotidiano Sanità | IT | https://www.quotidianosanita.it/feed/ | 10 | 11.6 |
| farmacja i ochrona zdrowia | Diariofarma | ES | https://diariofarma.com/feed | 35 | 5.8 |
| farmacja i ochrona zdrowia | Redacción Médica | ES | https://www.redaccionmedica.com/rss/ | 30 | 1.6 |
| farmacja i ochrona zdrowia | ConSalud | ES | https://www.consalud.es/feed/ | 25 | 4.4 |
| chemia i materiały | K-Zeitung | DE | https://k-zeitung.de/rss.xml?q=/rss.xml | 30 | 11.6 |
| chemia i materiały | Plástico | ES | https://www.plastico.com/rss | 109 | 2.0 |
| górnictwo i metale | Siderweb | IT | https://www.siderweb.com/articoli/feedRSS | 40 | 6.1 |
| górnictwo i metale | Minería Chilena | ES | https://www.mch.cl/feed/ | 10 | 4.5 |
| przemysł i dystrybucja | MM Maschinenmarkt | DE | https://www.maschinenmarkt.vogel.de/rss/news.xml | 40 | 3.9 |
| przemysł i dystrybucja | VDI nachrichten | DE | https://www.vdi-nachrichten.com/feed/ | 10 | 6.8 |
| przemysł i dystrybucja | Industrieanzeiger | DE | https://industrieanzeiger.industrie.de/feed/ | 20 | 14.0 |
| przemysł i dystrybucja | Interempresas | ES | https://www.interempresas.net/rss | 229 | 5.0 |
| edukacja | Le Café pédagogique | FR | https://www.cafepedagogique.net/feed/ | 10 | 14.7 |
| edukacja | Tecnica della Scuola | IT | https://www.tecnicadellascuola.it/feed | 30 | 1.9 |
| edukacja | Magisterio | ES | https://www.magisnet.com/feed/ | 10 | 6.8 |
| edukacja | El Diario de la Educación | ES | https://eldiariodelaeducacion.com/feed/ | 10 | 40.4 |

**Wnioski:**

- Każda z 37 zmierzonych sekcji ma co najmniej jeden działający portal w tych językach. Bez kandydatów zostały sekcje polskie, „Chiny – gospodarka” i „wyświetlacze OLED i elektronika drukowana”. Najwięcej w energetyce, motoryzacji, odpadach i handlu (po 9). Najmniej: przyrządy naukowe, papier i opakowania, dobra luksusowe (po 1). Journal du Luxe ma kanał pod błędnym adresem (HTTP 404), a FashionNetwork i Europa Star nie mają RSS. Dla spółek z dóbr luksusowych zostają portale anglojęzyczne z P19 i Pambianco News (moda).
- Filtr `dopasuj` (P16) działa na nazwach spółek i tematach z `dane/tematy_spolek.json`. Nazwy spółek i nazwy produktów (np. Blackwell, CoWoS) są w każdym języku takie same. Tematy opisowe po angielsku („advanced packaging”) w niemieckim czy włoskim tytule nie trafią. Portale w tych językach dodadzą głównie artykuły z nazwą spółki. Tytuły tłumaczy Haiku tak jak angielskie.
- Część serwisów może mieć treść za opłatą (np. Lebensmittel Zeitung, Immobilien Zeitung, Staffetta Quotidiana). Wiedza ogólna to za mało – sprawdzenie w części 2 niżej.
- Dodanie 172 kanałów zwiększa liczbę kanałów sekcji pobieranych co 30 min (pamięć wspólna dla spółek). Pobierane są tylko sekcje spółek z wyciągu i obserwowanych.

**Część 2 – czy skaner czyta treść** (`p20_portale_de_fr_it_es.py tresc`, 3 najnowsze artykuły z każdego ze 172 portali przez `zrodla.tresc`, wynik `dane/p20/tresc.json`):

- 3 z 3 przeczytane: 130 portali, m.in. Journal du Textile, Le Quotidien du Médecin, Siderweb i Finance Magazin – ocena „płatne” z wiedzy ogólnej się nie potwierdziła;
- 1–2 z 3: 16 (m.in. TextilWirtschaft, pv magazine Deutschland; HDblog – HTTP 429);
- żadnego: 26. Z tego 24 z powodem „na stronie tylko zajawka”: PR Noticias, Dircomfidencial, fvw, AHGZ, TourMaG, Autopos, Movilidad Eléctrica, Enerzine, Energy News, Staffetta Quotidiana, BeBeez, Versicherungsmonitor, Versicherungswirtschaft heute, FundsPeople, CriptoNoticias, Immobilien Zeitung, Batiactu, Edilportale, Recyclage Récupération, Pambianco Design, Lebensmittel Zeitung, Jamma, Diariofarma, Minería Chilena. Foodretail – błąd połączenia; Intermedia Channel – kanał bez wpisów w chwili sprawdzenia.
- „Tylko zajawka” (mniej niż 800 znaków tekstu) nie odróżnia płatnej blokady od strony budowanej skryptem albo o innym układzie. Część z tych 26 to serwisy bezpłatne (np. fvw, TourMaG, Batiactu).

**Decyzja D93:** 171 portali w liście startowej, bez oznaczenia „płatny” – „płatny” (D50) wyłączyłby też tytuły. Der Handel pominięty: ten sam kanał co etailment.

## 19. P21 – Agencje prasowe i serwisy ogólne (2026-12-14)

**Pytanie:** czy skaner może czytać agencje i duże serwisy ogólne (Reuters, AP, PAP, NBC News i podobne). Polecenie użytkownika z 2026-12-14: „Sprawdź możliwe serwisy i dodaj je do źródeł”.

**Metoda** (`narzedzia/p21_agencje.py`, wynik `dane/p21/wynik.json` poza repozytorium): 78 kandydatów (60 ze świata, 18 z Polski). Dla każdego: kanał RSS, liczba wpisów, wiek najnowszego, robots.txt, 3 najnowsze artykuły przez `zrodla.tresc` i liczba wpisów z nazwą jednej z dużych spółek ze stałej listy. 403, robots.txt i ochrona przed robotami nie są obchodzone (D35).

**Wynik: 48 z 78 ma działający kanał, świeże wpisy z datą i zgodę robots.txt. Dodanych 36; PAP Biznes, Interia Biznes, Forsal, Wprost i WNP były już w bazie.**

| Grupa | Serwis | Wpisy albo błąd | Najnowszy (godz.) | robots.txt | Treść czytelna | Trafienia | Dodany |
|---|---|---|---|---|---|---|---|
| świat | Reuters | HTTP 401 | – | NIE | 0 z 0 | 0 | nie |
| świat | Associated Press | HTTP 404 | – | ? | 0 z 0 | 0 | nie |
| świat | NBC News – Business | 25 | 1,2 | tak | 3 z 3 | 11 | tak |
| świat | CNBC – Top News | 30 | 0,1 | tak | 3 z 3 | 8 | tak |
| świat | CNBC – Business | 30 | 0,3 | tak | 3 z 3 | 7 | tak |
| świat | CNBC – Technology | 30 | 1,2 | tak | 3 z 3 | 14 | tak |
| świat | CNBC – Earnings | 30 | 86,6 | tak | 2 z 3 | 10 | tak |
| świat | CBS News – MoneyWatch | 30 | 0,2 | tak | 3 z 3 | 5 | tak |
| świat | ABC News – Business | 25 | 3,7 | tak | 3 z 3 | 0 | tak |
| świat | CNN Business | 1 | 71155,0 | brak pliku | 0 z 1 | 0 | nie |
| świat | Fox Business | 25 | 1,2 | NIE | 3 z 3 | 7 | nie |
| świat | NPR – Business | 10 | 27,6 | brak pliku | 3 z 3 | 2 | nie |
| świat | PBS NewsHour – Economy | 20 | 22,1 | tak | 3 z 3 | 5 | tak |
| świat | UPI – Business | 30 | 2,0 | tak | 1 z 3 | 3 | tak |
| świat | BBC – Business | 54 | 0,1 | tak | 3 z 3 | 4 | tak |
| świat | BBC – Technology | 21 | 3,0 | tak | 3 z 3 | 4 | tak |
| świat | The Guardian – Business | HTTP 403 | – | ? | 0 z 0 | 7 | nie |
| świat | The Guardian – Technology | HTTP 403 | – | ? | 0 z 0 | 16 | nie |
| świat | Sky News – Business | 10 | 3,9 | tak | 0 z 3 | 1 | nie |
| świat | The Independent – Business | 10 | 1,5 | tak | 3 z 3 | 0 | tak |
| świat | City A.M. | 30 | 0,3 | NIE | 0 z 3 | 2 | nie |
| świat | Euronews – Business | HTTP 406 | – | ? | 0 z 0 | 3 | nie |
| świat | France 24 – Business | 30 | 4,9 | tak | 0 z 3 | 14 | nie |
| świat | Deutsche Welle – Business | 20 | 101,4 | tak | 3 z 3 | 6 | tak |
| świat | Politico Europe | 10 | 0,6 | tak | 3 z 3 | 1 | tak |
| świat | Al Jazeera | 25 | 0,1 | tak | 2 z 3 | 0 | tak |
| świat | Yonhap – Economy | HTTP 404 | – | ? | 0 z 0 | 0 | nie |
| świat | Kyodo News | HTTP 404 | – | ? | 0 z 0 | 0 | nie |
| świat | Nikkei Asia | 50 | – | tak | 3 z 3 | 2 | nie |
| świat | The Japan Times – Business | 30 | 3,7 | brak pliku | 0 z 3 | 0 | nie |
| świat | Channel NewsAsia – Business | 20 | 0,4 | tak | 2 z 3 | 5 | tak |
| świat | The Straits Times – Business | 16 | 1,7 | tak | 3 z 3 | 2 | tak |
| świat | The Economic Times – Markets | 50 | 1,2 | tak | 0 z 3 | 6 | nie |
| świat | MarketWatch – Top Stories | 10 | 0,2 | brak pliku | 0 z 3 | 3 | nie |
| świat | Bloomberg – Markets | 20 | 0,1 | brak pliku | 0 z 3 | 4 | nie |
| świat | Financial Times | 12 | 0,3 | tak | 2 z 3 | 0 | nie |
| świat | The Wall Street Journal – Markets | 61 | 0,0 | brak pliku | 0 z 3 | 11 | nie |
| świat | The New York Times – Business | 48 | 0,4 | brak pliku | 0 z 3 | 8 | nie |
| świat | The Washington Post – Business | 11 | 3,1 | brak pliku | 0 z 3 | 2 | nie |
| świat | Los Angeles Times – Business | 91 | 52,9 | tak | 3 z 3 | 18 | tak |
| świat | Fortune | 10 | 1,4 | tak | 3 z 3 | 2 | tak |
| świat | Forbes – Business | 25 | 1,3 | tak | 0 z 3 | 1 | nie |
| świat | Business Insider | 20 | 0,3 | brak pliku | 0 z 3 | 3 | nie |
| świat | Axios | 100 | 4,5 | NIE | 3 z 3 | 20 | nie |
| świat | Quartz | 37 | 0,1 | tak | 2 z 3 | 8 | tak |
| świat | Investing.com – Stock Market News | 10 | 0,4 | tak | 3 z 3 | 3 | tak |
| świat | TheStreet | HTTP 403 | – | tak | 0 z 0 | 0 | nie |
| świat | Investopedia | 50 | 0,1 | brak pliku | 2 z 3 | 3 | nie |
| świat | Kiplinger | 50 | 0,4 | tak | 3 z 3 | 1 | tak |
| świat | Semafor | 223 | 1,2 | tak | 3 z 3 | 33 | tak |
| świat | RTTNews | 30 | 2,7 | tak | 0 z 3 | 1 | nie |
| świat | PR Newswire | 20 | 0,0 | tak | 3 z 3 | 2 | tak |
| świat | GlobeNewswire – spółki publiczne | HTTP 403 | – | ? | 0 z 0 | 0 | nie |
| świat | Business Wire | HTTP 403 | – | ? | 0 z 0 | 0 | nie |
| świat | ANSA – Economia | 34 | 0,3 | tak | 3 z 3 | 0 | tak |
| świat | EFE – Economía | HTTP 500 | – | ? | 0 z 0 | 0 | nie |
| świat | tagesschau – Wirtschaft | 16 | 3,1 | tak | 3 z 3 | 1 | tak |
| świat | n-tv – Wirtschaft | 30 | 4,9 | tak | 3 z 3 | 2 | tak |
| świat | franceinfo – Économie | 19 | 0,1 | tak | 3 z 3 | 0 | tak |
| świat | BFM Business | 30 | 0,1 | tak | 0 z 3 | 4 | nie |
| Polska | PAP Biznes | 25 | 20,7 | tak | 0 z 3 | 0 | była, teraz także dla spółek spoza GPW |
| Polska | PAP | brak RSS na stronie | – | tak | 0 z 0 | 0 | nie |
| Polska | ISBnews | ConnectError | – | ? | 0 z 0 | 0 | nie |
| Polska | TVN24 Biznes | 60 | 0,5 | tak | 3 z 3 | 7 | tak |
| Polska | Polsat News – Biznes | 50 | 149,8 | tak | 3 z 3 | 6 | tak |
| Polska | RMF24 – Ekonomia | 50 | 2,4 | tak | 3 z 3 | 5 | tak |
| Polska | Interia Biznes | 50 | 0,2 | tak | 3 z 3 | 3 | była |
| Polska | Rzeczpospolita – Ekonomia | HTTP 403 | – | ? | 0 z 0 | 0 | nie |
| Polska | Dziennik Gazeta Prawna | 50 | 0,3 | tak | 3 z 3 | 1 | tak |
| Polska | Forsal | 50 | 0,4 | tak | 3 z 3 | 2 | była |
| Polska | Forbes Polska | 25 | 0,9 | tak | 1 z 3 | 1 | tak |
| Polska | Wprost Biznes | 91 | 0,2 | tak | 3 z 3 | 1 | była |
| Polska | 300Gospodarka | 12 | 11,0 | tak | 3 z 3 | 3 | tak |
| Polska | WNP | 300 | – | tak | 3 z 3 | 35 | była |
| Polska | Onet Biznes | 20 | 0,1 | tak | 0 z 3 | 3 | nie |
| Polska | Next Gazeta | 15 | 0,6 | tak | 3 z 3 | 2 | tak |
| Polska | Polskie Radio 24 – Gospodarka | brak RSS na stronie | – | NIE | 0 z 0 | 0 | nie |
| Polska | Obserwator Gospodarczy | 10 | 6,4 | tak | 3 z 3 | 0 | tak |

**Wnioski:**

- **Reuters i AP nie wpuszczają robotów.** Reuters: robots.txt zabrania, strona HTTP 401. AP: robots.txt blokuje kanały RSS, strona HTTP 403. Zostają tytuły z Google News: zapytanie z `site:reuters.com OR site:apnews.com`. W 7 dni: przykładowy ticker 1: 39 artykułów, przykładowy ticker 2: 7, przykładowy ticker 3: 0. Google News odpowiada HTTP 429 na serię szybkich zapytań, więc skrypt robi przerwy 5 s.
- **Zapytanie do Google News trafia też w treść strony.** Dla Bitcoina z 55 wyników po filtrze tytułu zostało 7; reszta to artykuły nie na temat i strony notowań. Tytuł musi wymieniać spółkę lub kryptowalutę, a strony „Stock Price & Latest News” odpadają. Pary walut nie mają tego kanału.
- **PAP Biznes** ma działający kanał, ale treść artykułów chroni blokada przed robotami: skaner zna tylko tytuł i zajawkę.
- **Pominięte z treścią za opłatą albo nieczytelną:** Financial Times, Bloomberg, WSJ, New York Times, Washington Post, MarketWatch, Business Insider, Forbes, RTTNews, Economic Times, Sky News, France 24, BFM Business, Onet Biznes.
- **Bloomberg, ponowne sprawdzenie 2026-12-16:** kanały RSS działają (tytuł i zajawka, po 20 wpisów). Plik robots.txt zabrania artykułów robotom AI, w tym Claude, i klientom Pythona; zwykłej przeglądarce nie. Z 6 artykułów pełnej treści nie dał żaden: najpierw sama zajawka, potem HTTP 403 z pytaniem, czy to robot.
- **Pominięte z powodu robots.txt:** Fox Business, City A.M., Axios (zakaz); NPR, Investopedia, Japan Times (brak pliku na serwerze kanału).
- **The Guardian i Euronews** odrzucają nagłówek przeglądarki używany przez skaner (HTTP 403 i 406), a przyjmują uczciwy „SkanerGieldowy”. Dodanie wymaga zmiany nagłówka dla wszystkich kanałów, więc na razie pominięte. Nikkei Asia nie podaje dat wpisów.

**Decyzja D95.**

## 20. P22 – Portale bez RSS i podział dużych branż (2026-12-15)

Skrypt `narzedzia/p22_bez_rss.py`, wynik w `dane/p22/wynik.json`. Bez AI. Sprawdzone ponownie: 148 portali odrzuconych wcześniej z powodem „brak RSS na stronie” (P2, P16, P19, P20) i kandydaci z szukania (D55). Kontrola tym samym kodem, którego używa aplikacja: RSS pod typowym adresem (`/feed/`, `/rss`, `/rss.xml`, `/feed.xml`), potem lista artykułów ze strony z co najmniej 5 datami i wpisem młodszym niż 30 dni; robots.txt sprawdzany dla strony i dla adresu artykułu.

**Wynik: 61 ze 148 przechodzi** (2 przez RSS, 59 ze strony). Odpada 87: bez listy artykułów z datami 82, robots.txt 2, HTTP 403, 429 i 502 po 1. Pomiar obejmuje tytuły i daty, nie pełną treść artykułów.

| Branża po podziale | Serwis | Sposób | Wpisy |
|---|---|---|---|
| OZE i magazyny energii | Energías Renovables | strona | 29 |
| Polska – rynek pracy | HRpolska | strona | 29 |
| banki | Banking Exchange | strona | 30 |
| banki, płatności i fintech | The Financial Brand | strona | 29 |
| budownictwo | Baublatt | strona | 20 |
| budownictwo | ENR | strona | 30 |
| chemia i tworzywa | C&EN | strona | 25 |
| chemia i tworzywa | CHEMIE TECHNIK | strona | 18 |
| chemia i tworzywa | CHEManager | strona | 18 |
| chemia i tworzywa | Polimerica | strona | 30 |
| dobra luksusowe | Luxury Tribune | strona | 10 |
| dom, meble i AGD | DIY Week | strona | 21 |
| dom, meble i AGD | Furniture News | strona | 25 |
| dystrybucja przemysłowa | Industrial Supply Magazine | RSS | 20 |
| farmacja i biotechnologia | DAZ.online | strona | 30 |
| giełdy i rynki kapitałowe | The TRADE | strona | 23 |
| górnictwo i metale | Mining Magazine | strona | 30 |
| hazard i zakłady | Global Gaming Business | strona | 7 |
| hotele i podróże, restauracje | Big Hospitality | strona | 18 |
| hotele i podróże | Business Travel News | strona | 30 |
| hotele i podróże | Tourinews | strona | 30 |
| internet, platformy i startupy, oprogramowanie dla firm i chmura | heise online | strona | 30 |
| kredyty hipoteczne i mieszkalnictwo | Haufe Immobilien | strona | 28 |
| obuwie i sport | Sneaker Freaker | RSS | 20 |
| obuwie i sport | World Footwear | strona | 30 |
| odpady i recykling | EUWID Recycling | strona | 5 |
| odzież i marki modowe | FashionNetwork France | strona | 30 |
| oprogramowanie dla firm i chmura | ComputerWeekly | strona | 30 |
| oprogramowanie dla firm i chmura | LeMagIT | strona | 30 |
| papier i opakowania | EUWID Papier und Zellstoff | strona | 5 |
| papier i opakowania | neue verpackung | strona | 30 |
| producenci samochodów i części, transport drogowy i logistyka | Automotive Logistics | strona | 30 |
| przemysł i automatyka | Assembly Magazine | strona | 18 |
| przemysł i automatyka | Control Engineering | strona | 30 |
| przemysł i automatyka | Produktion | strona | 23 |
| przyrządy naukowe i laboratoria | Lab Manager | strona | 17 |
| reklama i wydawcy | Campaign | strona | 28 |
| reklama i wydawcy | Stratégies | strona | 28 |
| reklama i wydawcy | The Drum | strona | 12 |
| rolnictwo i agrochemia | Agri-Pulse | strona | 30 |
| rolnictwo i agrochemia | AgroNotizie | strona | 30 |
| rolnictwo i agrochemia | Agrodigital | strona | 30 |
| rolnictwo i agrochemia | Farmers Weekly | strona | 16 |
| rolnictwo i agrochemia | World Grain | strona | 28 |
| ropa i gaz | World Oil | strona | 30 |
| rynek pracy i usługi dla firm | American Laundry News | strona | 21 |
| rynek pracy i usługi dla firm | RRHH Digital | strona | 30 |
| supermarkety i handel spożywczy | Linéaires | strona | 26 |
| transport drogowy i logistyka | VerkehrsRundschau | strona | 30 |
| ubezpieczenia | PropertyCasualty360 | strona | 30 |
| ubezpieczenia, zarządzanie aktywami | ThinkAdvisor | strona | 30 |
| zarządzanie aktywami | Investment Week | strona | 30 |
| środowisko i regulacje | BusinessGreen | strona | 26 |
| środowisko i regulacje | Environnement Magazine | strona | 30 |
| żegluga i porty | Diario del Puerto | strona | 30 |
| żegluga i porty | Riviera Maritime Media | strona | 27 |
| żegluga i porty | The Maritime Executive | strona | 30 |
| żywność i napoje | Confectionery News | strona | 16 |
| żywność i napoje | Food Business News | strona | 30 |
| żywność i napoje | Food Manufacture | strona | 23 |
| żywność i napoje | WineNews | strona | 30 |

**Podział branż – artykuły z portali branżowych z 7 dni, przed i po, dla spółek z próbki.** Pierwsza wersja podziału zabierała spółkom półprzewodnikowym do 6 artykułów (Elettronica News trafiła tylko do elektrotechniki). Po poprawce przykładowy ticker 1 ma 19 (przed 19), przykładowy ticker 2: 27 (25), przykładowy ticker 3: 27 (27). Żadna spółka nie straciła więcej niż 1 artykułu. Pierwsze otwarcie po starcie: 4–6 s na portale branżowe spółki, następne odświeżenie 2–4 s.

**Decyzja D102.**

## 21. P23 – modele OpenAI i Codex CLI (2026-12-16)

**Odpowiedniki** (dokumentacja OpenAI: developers.openai.com/api/docs/models i /pricing; ceny Claude z zestawienia zewnętrznego; USD za 1 mln tokenów, wejście / wyjście). Dobór po roli i cenie, jakość niezmierzona.

| Claude | OpenAI | Cena Claude | Cena OpenAI |
|---|---|---|---|
| Haiku 5.5 | GPT-6 Luna | 0,10 / 0,50 | 0,10 / 0,50 |
| Sonnet 5.5 | GPT-6.2 Sol | 2 / 10 | 2 / 10 |
| Opus 5.5 | GPT-6.3 Astra | 4 / 20 | 8 / 40 |

Limit planu Plus według OpenAI (szacunek na 5 godzin, możliwy też limit tygodniowy): Luna 350–3000 wiadomości, Sol 17–180, Astra 18–150. Do automatyzacji OpenAI zaleca klucz API; logowanie planem działa w `codex exec`, ale jest opisane jako ścieżka dla zaawansowanych.

**Izolacja Codex CLI 0.178.0** – próba na prawdziwym programie z atrapą serwera OpenAI na tym komputerze (`narzedzia/p23_codex.py`), bez wywołań modelu:

- Domyślnie model dostaje powłokę, podgląd obrazów z dysku, podagentów, listę skilli i ścieżkę folderu roboczego. Po wyłączeniach z `ai.py` tych narzędzi i ścieżek nie ma w żądaniu.
- Atrapa udawała wrogi model: zapis pliku zablokował sandbox, a powłoka, odczyt pliku przez kod, podgląd obrazu i własne połączenie z siecią były niedostępne.
- Zostaje `apply_patch`: zapis zablokowany, ale z komunikatu błędu model może się dowiedzieć, czy podany wiersz jest w podanym pliku.
- Wyszukiwanie w sieci (`web__run`) jest dostępne tylko u wbudowanego dostawcy OpenAI, przy `web_search="live"`.

**Decyzja D105.** Do zrobienia po zalogowaniu, za zgodą użytkownika: porównanie ocen 20 tytułów Luna – Haiku i jedna analiza treści przez Sol.

## 22. P24 – zapasowe źródło branży (2026-12-16)

Skrypt `narzedzia/p24_branze.py`, bez AI: publiczne listy największych spółek z branż Yahoo (2596 spółek z USA) porównane z listą firm Damodarana (48 156 spółek, 94 branże, styczeń 2026, plik na dysku).

| Wynik | Spółki |
|---|---|
| Na liście Damodarana | 2334 z 2596 (90%) |
| Te same sekcje skanera co z Yahoo | 1714 (73%) |
| Co najmniej jedna wspólna sekcja | 169 (7%) |
| Inne sekcje | 451 (19%) |

- Różnice biorą się z szerszych branż Damodarana, np. usługi finansowe bez banków to w Yahoo pożyczki, giełdy i kredyty hipoteczne. Dlatego to zapas, a nie zamiennik Yahoo.
- Nie zmierzone: zgodność dla giełd spoza USA. Spółek z debiutem po styczniu nie ma na liście do następnego zbioru.

**Decyzja D106.**

## 23. P25 – czy portal sam mówi, o czym pisze (2026-12-16)

Pytanie: skąd wziąć branżę kandydata na portal, żeby nie dostawał branży spółki, przy której go znaleziono.

- Sprawdzono kodem 12 portali: 5 propozycji „z danych” (tokenpost.com, ad-hoc-news.de, briefs.co, tradingkey.com, stocktwits.com) i 7 portali branżowych.
- Tytuł i opis strony głównej (`meta description`) ma 11 z 12 i wystarczają do rozpoznania tematu. Bez opisu: retaildetail.eu.
- Link „About” kod znajdował gorzej: w 4 przypadkach prowadził do innej strony (np. artykułu). Dlatego kod czyta stronę główną, a „About” zostaje dla modelu z siecią.
- Trafienia nazwy spółki i tematów w kanale nie rozróżniają portali: 0 mają i serwisy ogólne, i większość dodanych portali branżowych.
- Próba na przykładowym tickerze: Haiku przypisał ad-hoc-news.de, TradingKey i Briefs Finance do „Agencje i serwisy ogólne” (jedno wywołanie, 7 s).

**Decyzja D110.**

## 24. P26 – Sonnet 5.6 i Opus 5.6 obok wersji 5.5 (2026-12-22)

Pytanie: czy zmienić modele w `ai.py` po wydaniu Sonnet 5.6 i Opus 5.6 (2026-12-21). Wersje 5.5 nie mają ogłoszonego wycofania (dokumentacja Anthropic, 2026-12-22); Haiku 5.5 to nadal najnowszy Haiku.

Metoda: `narzedzia/p26_modele_5_6.py` uruchamia zadania przez API aplikacji, a każde wywołanie Sonneta i Opusa idzie dwa razy na tym samym wejściu (prompt, schemat, wysiłek, narzędzia), kolejność na zmianę. Przykładowy ticker (spółka z USA), okres 24 godz., jedno uruchomienie na zadanie. Koszt to równowartość podana przez `claude -p` (plan Pro, bez opłat za tokeny).

| Zadanie (wysiłek) | 5.5: czas, koszt, tury | 5.6: czas, koszt, tury | Wynik |
|---|---|---|---|
| Wydarzenia z siecią (średni) | 62 s, 0,28 USD, 5 | 74 s, 0,45 USD, 13 | 25 i 27 wydarzeń |
| Streszczenie raportu (niski) | 12 s, 0,11 USD, 2 | 13 s, 0,12 USD, 2 | ta sama struktura i długość |
| Rozmowa o wynikach (niski) | 33 s, 0,85 USD, 5 | 28 s, 0,88 USD, 5 | 5.6 krótsza prognoza (276 zamiast 546 znaków) |
| Podsumowanie dnia (niski) | 6 s, 0,08 USD, 3 | 18 s, 0,12 USD, 3 | **5.5: pusty wynik** („x”, bez punktów i wniosków); 5.6: pełne |
| Analiza treści Sonnet, 3 paczki (wysoki) | 92 s śr., 2,54 USD | 100 s śr., 3,85 USD | ta sama struktura; 5.6 więcej tur (10–17 zamiast 2–11) |
| Scalanie analizy Sonnet (wysoki) | 77 s, 0,21 USD | 71 s, 0,20 USD | 10 wniosków w obu |
| Analiza treści Opus, 3 paczki (wysoki) | 105 s śr., 6,84 USD | 94 s śr., 6,85 USD | ta sama struktura, 5.6 nieco krótsze teksty |
| Scalanie analizy Opus (wysoki) | 90 s, 0,41 USD | 64 s, 0,36 USD | 10 wniosków w obu |
| Szukanie portali w sieci (niski) | 26 s, 0,09 USD, 14 | 57 s, 0,22 USD, 27 | 2 i 7 portali (5.6: 6 z kanałem RSS) |

Wnioski:

- Żadnego błędu wywołania; Claude Code 2.1.334 przyjmuje identyfikatory `claude-sonnet-5-6` i `claude-opus-5-6`.
- Opus 5.6 kosztuje i trwa tyle samo co 5.5 (scalanie szybciej).
- Sonnet 5.6 częściej szuka w sieci: więcej tur, wyższy koszt (wydarzenia +57%, analiza +52%, portale ×2,3), ale też więcej wyników (portale).
- Podsumowanie dnia Sonnet 5.5 zwrócił z wypełniaczem zamiast treści; kod przepuścił je, bo sprawdza tylko pusty tekst. Próbka to jedno wywołanie na zadanie – jakość tekstów niezmierzona poza tym przypadkiem.

**Decyzja D115** (użytkownik 2026-12-22): Sonnet i Opus na 5.6; podsumowanie bez punktów i krótsze niż 40 znaków to błąd.

## 25. P27 – Google News i Bing News w 13 krajach (2026-12-22)

Pytanie: czy wyszukiwarki w wydaniach krajowych dadzą wiadomości o spółkach w językach tych krajów, w jakim czasie i czy wytrzymają serię zapytań.

Metoda: `narzedzia/p27_wyszukiwarki_lokalne.py`, 10 dużych spółek z listy stałej, jedna po drugiej. Dla każdej nazwy z Wikidata, potem 15 zapytań do Google News i 13 do Bing News (7 dni). Liczby po deduplikacji i limicie 500.

| Miara | Bez filtra | Z filtrem D118 |
|---|---|---|
| Artykuły, 10 spółek | 2422 | 1827 |
| Na spółkę | 23–500 | 2–500 (limit osiągnięty raz) |
| Bing News z tego | 225 | 76 |
| Czas zbierania | 1,5–3,1 s | 0,6–2,2 s |

| Kraj | CN | TW | SA | JP | KR | ID | TH | IN | VN | MY | AU | AE | ZA |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Artykuły (trzecia seria) | 278 | 269 | 209 | 197 | 192 | 176 | 161 | 158 | 139 | 47 | 19 | 10 | 6 |

- **Filtr języka albo wydawcy jest potrzebny.** W wydaniach angielskich (Australia, RPA, Indie, Malezja) większość to CNBC, Yahoo, Simple Flying i podobne, które skaner zbiera kanałem głównym. Kraj artykułu pochodzi z domeny wydawcy, a gdy jej nie zdradza – z wydania wyszukiwarki.
- **Szum zostaje:** ogłoszenia używanych aut w Indiach, sprzedaż butów w Japonii, przypadkowe zbieżności nazw po tajsku. Odsiewa go ocena Haiku („nie o tej spółce”, „szum”), ale zajmuje miejsce w limicie.
- **Tempo:** dwie pierwsze serie bez HTTP 429 przy 4 zapytaniach naraz. Trzecia w ciągu kwadransa dała HTTP 429 także w kanałach głównych. Po zmianie na 2 zapytania i jedną ponowną próbę kanały główne były pełne w czwartej serii, zostały pojedyncze kraje bez danych; czas wzrósł do 4–15 s.
- **Mało wyników w RPA, ZEA i Australii:** te kraje potrzebują własnych portali (etap 5).
- **Nazwy z Wikidata:** 20 z 22 sprawdzonych dużych spółek ma nazwę w co najmniej jednym z języków.

- **Ocena Haiku** (jedno wywołanie, 40 tytułów o jednej dużej spółce, po 2–4 z 12 krajów; z RPA nie było artykułów): 64 s, ocenione wszystkie, tłumaczenia wierne w każdym języku. „Głównie o spółce” 28, „wzmianka” 12, „inny” 0; „wartościowy” 23, „zwykły” 11, „szum” 6. Przy tym tempie 500 tytułów to ok. 13 minut. Wiele tytułów z różnych krajów opisuje to samo zdarzenie.

**Decyzje D118, D119, D120.**

## 26. P28 – portale branżowe i finansowe z 13 krajów (2026-12-22)

Pytanie: które portale z krajów z D117 skaner może czytać automatycznie.

Metoda: `narzedzia/p28_portale_azja.py`, warunki jak w P19 i P20: działający kanał RSS, wpis z 30 dni, zgoda `robots.txt`, bez obchodzenia HTTP 403 (D35); potem próba treści 3 najnowszych artykułów i sprawdzenie strefy czasowej.

**Wynik: 279 kandydatów, 186 portali do dodania.** Skrót „tytuły” oznacza, że skaner odczyta tytuły, ale nie treść (zajawka, HTTP 403 na artykule albo przekroczony czas). W analizie treści takie artykuły znajduje model, jak dotąd (D86).

| Kraj | Kandydaci | Do dodania | W tym tylko tytuły |
|---|---|---|---|
| Chiny | 33 | 13 | 2 |
| Tajwan | 21 | 12 | 4 |
| Korea Płd. | 31 | 26 | 0 |
| Japonia | 33 | 25 | 2 |
| Indie | 27 | 24 | 8 |
| Tajlandia | 17 | 12 | 1 |
| Indonezja | 20 | 11 | 2 |
| Malezja | 15 | 9 | 2 |
| Wietnam | 16 | 9 | 2 |
| Arabia Saudyjska | 10 | 3 | 0 |
| ZEA | 18 | 13 | 8 |
| Australia | 21 | 18 | 6 |
| RPA | 17 | 11 | 1 |

### 26.1. Portale do dodania

**Chiny**

- Agencje i serwisy ogólne: 中新网 财经, 钛媒体
- internet, platformy i startupy: TechNode (tytuły), Pandaily
- elektronika użytkowa: IT之家, cnBeta, 爱范儿
- komputery, serwery i pamięci: 超能网 (tytuły)
- sztuczna inteligencja: 量子位, 雷峰网
- samochody elektryczne i baterie: CnEVPost, CarNewsChina
- OZE i magazyny energii: pv magazine 中国

**Tajwan**

- Agencje i serwisy ogólne: 中央社 財經, 自由財經, 經濟日報, 科技新報 財經, 鉅亨網 (tytuły)
- internet, platformy i startupy: INSIDE
- półprzewodniki: 科技新報, 電子工程專輯 (tytuły), EDN Taiwan (tytuły)
- elektronika użytkowa: mashdigi (tytuły)
- komputery, serwery i pamięci: 電腦王, XFastest

**Korea Płd.**

- Agencje i serwisy ogólne: 연합뉴스 경제, 매일경제, 조선비즈, 아시아경제
- półprzewodniki: 전자신문, 디일렉
- elektronika użytkowa: ZDNet Korea
- telekomunikacja: 디지털데일리
- sztuczna inteligencja: AI타임스, 인공지능신문
- przemysł i automatyka: 로봇신문
- producenci samochodów i części: 오토헤럴드, 오토데일리
- elektroenergetyka i sieci: 전기신문
- ropa i gaz: 투데이에너지, 에너지신문
- górnictwo i metale: 철강금속신문, 페로타임즈
- żegluga i porty: 한국해운신문, 쉬핑뉴스넷
- transport drogowy i logistyka: 물류신문
- farmacja i biotechnologia: 히트뉴스, 의학신문
- żywność i napoje: 식품음료신문
- kosmetyki i artykuły domowe: 장업신문
- ubezpieczenia: 보험매일

**Japonia**

- Agencje i serwisy ogólne: 東洋経済オンライン, ITmedia ビジネス, ダイヤモンド・オンライン
- półprzewodniki: EE Times Japan
- elektrotechnika i komponenty: EDN Japan, 電波新聞デジタル (tytuły)
- komputery, serwery i pamięci: PC Watch
- producenci samochodów i części: Car Watch, レスポンス
- żegluga i porty: 海事プレス
- lotnictwo cywilne: Aviation Wire
- farmacja i biotechnologia: 薬事日報
- gry wideo: 4Gamer
- oprogramowanie dla firm i chmura: クラウド Watch
- przemysł i automatyka: MONOist
- telekomunikacja: ケータイ Watch
- e-commerce: ネットショップ担当者フォーラム
- supermarkety i handel spożywczy: 流通ニュース
- transport drogowy i logistyka: LNEWS
- hotele i podróże: トラベルボイス
- żywność i napoje: 食品新聞
- płatności i fintech: ペイメントナビ (tytuły)
- odzież i marki modowe: WWDJAPAN, FASHIONSNAP
- ropa i gaz: gasエネルギー新聞

**Indie**

- Agencje i serwisy ogólne: The Economic Times (tytuły), Mint – Companies, Business Standard (tytuły), BusinessLine, अमर उजाला – बिज़नेस, दैनिक भास्कर – बिज़नेस
- telekomunikacja: ETTelecom (tytuły)
- producenci samochodów i części: RushLane, Autocar Professional
- elektroenergetyka i sieci: ETEnergyWorld (tytuły)
- żegluga i porty: Maritime Gateway (tytuły)
- transport drogowy i logistyka: ETInfra (tytuły)
- farmacja i biotechnologia: ETPharma (tytuły), Express Pharma
- chemia i tworzywa: Indian Chemical News
- sieci sklepów: ETRetail (tytuły)
- banki: ETBFSI
- oprogramowanie dla firm i chmura: ETCIO
- internet, platformy i startupy: Inc42, MediaNama
- OZE i magazyny energii: Mercom India, pv magazine India
- elektrotechnika i komponenty: ELE Times, Electronics For You

**Tajlandia**

- Agencje i serwisy ogólne: Bangkok Post – Business, ประชาชาติธุรกิจ, ข่าวหุ้นธุรกิจ, อินโฟเควสท์ (tytuły), THE STANDARD
- elektronika użytkowa: Blognone
- producenci samochodów i części: Autolife Thailand, Headlight Magazine
- elektroenergetyka i sieci: Energy News Center
- internet, platformy i startupy: Techsauce
- reklama i wydawcy: Marketeer, Marketing Oops!

**Indonezja**

- Agencje i serwisy ogólne: CNBC Indonesia, ANTARA – Ekonomi, CNN Indonesia – Ekonomi, Tempo – Bisnis (tytuły), Republika – Ekonomi, IDX Channel, Katadata
- ropa i gaz: Dunia Energi, Ruang Energi (tytuły)
- górnictwo i metale: Majalah TAMBANG
- rolnictwo i agrochemia: InfoSAWIT

**Malezja**

- Agencje i serwisy ogólne: Malay Mail – Money, Free Malaysia Today – Business, BusinessToday Malaysia (tytuły)
- telekomunikacja: Malaysian Wireless
- producenci samochodów i części: Paul Tan's Automotive News, DSF.my
- elektronika użytkowa: SoyaCincau (tytuły), Amanz
- internet, platformy i startupy: Digital News Asia

**Wietnam**

- Agencje i serwisy ogólne: CafeF, VnExpress – Kinh doanh, Vietstock, Thanh Niên – Kinh tế, VietnamPlus – Kinh tế (tytuły), Dân trí – Kinh doanh, Việt Nam News – Economy (tytuły)
- elektroenergetyka i sieci: Năng lượng Việt Nam
- transport drogowy i logistyka: Vietnam Logistics Review

**Arabia Saudyjska**

- Agencje i serwisy ogólne: الشرق الأوسط – اقتصاد
- ropa i gaz: الطاقة
- elektronika użytkowa: عالم التقنية

**ZEA**

- Agencje i serwisy ogólne: The National – Business, Arabian Business (tytuły), Gulf Business (tytuły), Economy Middle East
- ropa i gaz: Oil & Gas Middle East (tytuły)
- elektronika użytkowa: البوابة التقنية
- budownictwo: Construction Week (tytuły)
- woda i wodociągi: Utilities Middle East (tytuły)
- transport drogowy i logistyka: Logistics Middle East (tytuły)
- hotele i podróże: Hotelier Middle East (tytuły)
- lotnictwo cywilne: Aviation Business Middle East (tytuły)
- sieci sklepów: Images RetailME
- oprogramowanie dla firm i chmura: TahawulTech

**Australia**

- Agencje i serwisy ogólne: SMH – Business, ABC News – Business, Small Caps
- rolnictwo i agrochemia: Beef Central
- producenci samochodów i części: CarExpert
- transport drogowy i logistyka: MHD Supply Chain (tytuły), Prime Mover Magazine (tytuły)
- lotnictwo cywilne: Australian Aviation
- sieci sklepów: Inside Retail
- oprogramowanie dla firm i chmura: iTnews
- OZE i magazyny energii: RenewEconomy, pv magazine Australia
- elektroenergetyka i sieci: Energy Source & Distribution, Utility Magazine (tytuły)
- przemysł i automatyka: Manufacturers' Monthly (tytuły)
- kolej: Rail Express (tytuły)
- żywność i napoje: Food & Beverage Industry News
- odpady i recykling: Waste Management Review (tytuły)

**RPA**

- Agencje i serwisy ogólne: Moneyweb, Daily Maverick, Cape Business News
- telekomunikacja: TechCentral
- rolnictwo i agrochemia: Farmer's Weekly
- elektronika użytkowa: Gadget
- internet, platformy i startupy: Ventureburn
- transport drogowy i logistyka: Freight News (tytuły)
- oprogramowanie dla firm i chmura: ITWeb
- elektroenergetyka i sieci: ESI Africa
- obronność: defenceWeb

### 26.2. Odrzucone

- Chiny: 人民网 财经 (brak wpisu z 30 dni); China Daily – Business (HTTP 404); FT中文网 (robots.txt zabrania); 36氪 (kanał bez wpisów); 虎嗅 (ReadTimeout); 芯智讯 (HTTP 403); 电子工程专辑 (ReadTimeout); 国际电子商情 (ReadTimeout); 爱集微 (brak RSS na stronie); 半导体行业观察 (RemoteProtocolError); 电子发烧友 (HTTP 403); 驱动之家 (robots.txt: brak pliku); 机器之心 (kanał bez wpisów); 第一电动 (brak RSS na stronie); Gasgoo (HTTP 403); 北极星太阳能光伏网 (brak RSS na stronie); 国际船舶网 (brak RSS na stronie); 民航资源网 (brak RSS na stronie); 生物谷 (brak RSS na stronie); GameLook (HTTP 502)
- Tajwan: 工商時報 (brak RSS na stronie); Taipei Times – Business (HTTP 404); 數位時代 (HTTP 404); 新電子 (kanał bez wpisów); CTIMES (brak RSS na stronie); U-CAR (brak RSS na stronie); 環球生技 (kanał bez wpisów); iThome (godziny w układzie 12-godzinnym); 環境資訊中心 (HTTP 404)
- Korea Płd.: 파이낸셜뉴스 (brak wpisu z 30 dni); 한겨레 경제 (brak wpisu z 30 dni); KED Global (HTTP 403); 화학저널 (brak RSS na stronie); 게임메카 (kanał bez wpisów)
- Japonia: NHK 経済 (brak wpisu z 30 dni); The Japan Times – Business (robots.txt: brak pliku); Nikkei Asia (brak wpisu z 30 dni); 環境ビジネス (brak RSS na stronie); AnswersNews (HTTP 403); ロボスタ (HTTP 404); 化学工業日報 (HTTP 404); 鉄鋼新聞 (brak RSS na stronie)
- Indie: ज़ी बिज़नेस (HTTP 403); ETAuto (HTTP 403); Textile Excellence (brak RSS na stronie)
- Tajlandia: ฐานเศรษฐกิจ (brak RSS na stronie); กรุงเทพธุรกิจ (HTTP 403); Brand Buffet (HTTP 400); Brand Inside (robots.txt: brak pliku); TerraBKK (HTTP 403)
- Indonezja: detikFinance (ConnectError); Kontan (brak RSS na stronie); Bisnis.com (brak RSS na stronie); Nikel.co.id (robots.txt: brak pliku); Infobank (kanał bez wpisów); Selular.ID (ConnectTimeout); GridOto (brak RSS na stronie); KabarOto (HTTP 403); Indonesia Shipping Gazette (brak wpisu z 30 dni)
- Malezja: The Edge Malaysia (brak RSS na stronie); The Star – Business (HTTP 404); The Malaysian Reserve (HTTP 403); Berita Harian – Bisnes (brak RSS na stronie); 南洋商报 (HTTP 403); Lowyat.NET (robots.txt zabrania)
- Wietnam: Tuổi Trẻ – Kinh doanh (brak wpisu z 30 dni); The Saigon Times (kanał bez wpisów); VnEconomy (brak RSS na stronie); Báo Đầu tư (brak RSS na stronie); GenK (brak wpisu z 30 dni); AutoPro (brak wpisu z 30 dni); PetroTimes (brak RSS na stronie)
- Arabia Saudyjska: أرقام (brak RSS na stronie); الاقتصادية (brak RSS na stronie); مال (HTTP 404); Arab News – Business (brak RSS na stronie); Saudi Gazette (brak RSS na stronie); سعودي شفت (robots.txt: brak pliku); Saudi Projects (ConnectError)
- ZEA: Gulf News – Business (brak RSS na stronie); Khaleej Times – Business (brak RSS na stronie); البيان – اقتصاد (brak RSS na stronie); الخليج (HTTP 403); DriveArabia (HTTP 403)
- Australia: Stockhead (robots.txt zabrania); Mining.com.au (HTTP 502); Grain Central (robots.txt: brak pliku)
- RPA: Daily Investor (HTTP 403); Miningmx (HTTP 404); Mining Review Africa (HTTP 403); MyBroadband (HTTP 403); TopAuto (HTTP 403); Supermarket & Retailer (HTTP 404)

### 26.3. Czas publikacji

- 19 kanałów koreańskich podaje godzinę koreańską bez strefy. Odczytana jako UTC wypada do 9 godz. za późno, a artykuł z „przyszłości” traci datę. Potrzebna strefa kraju.
- Mercom India podpisuje czas indyjski jako GMT – ta sama poprawka.
- iThome (Tajwan) zapisuje godziny w układzie 12-godzinnym bez oznaczenia pory dnia, więc czasu nie da się ustalić.

**Decyzja D121** (użytkownik 2026-12-22): wszystkie 186 portali.

## 27. P29 – zapis rozmowy o wynikach z ROIC.ai zamiast Bigdata.com (2026-12-23)

Pytanie: czy darmowe źródło zastąpi Bigdata.com, które jest dodatkowo płatne, w „Streść rozmowę o wynikach” (D64).

Kandydaci: ROIC.ai – zapisy w planie darmowym; API Ninjas – tylko w planie płatnym; Alpha Vantage – dokumentacja nie mówi jasno, czy zapisy są darmowe; MarketBeat – zapisy na stronie, robots.txt ich nie zabrania (możliwy zapas, niezmierzony); Motley Fool – robots.txt zabrania ClaudeBot.

Metoda: `narzedzia/p29_roic.py`, próbka spółek z USA, bez modelu AI. Potem jedna rozmowa streszczona przez Sonnet i Haiku tym samym promptem (`ai.PROMPT_ROZMOWY`, wysiłek niski) i porównana ze streszczeniem tej samej rozmowy z Bigdata.com zapisanym wcześniej w bazie. Wyniki w `dane/p29/` (poza repozytorium).

- Pełny tekst, od powitania do zakończenia i z pytaniami analityków, mają prawie wszystkie spółki z próbki: 41–60 tys. znaków.
- Plan darmowy oddaje dwie ostatnie rozmowy; wersja redagowana z podziałem na mówców: HTTP 402 (plan płatny).
- Data rozmowy i data komunikatu z listy raportów skanera są te same.
- Limit 5 zapytań na minutę: jedno streszczenie to 3 zapytania, więc drugie z rzędu czeka na nową minutę (`Retry-After`).

| Wariant | Czas | Koszt (równowartość) | Jakość |
|---|---|---|---|
| Sonnet 5.6 szuka w Bigdata.com (P26) | 28 s | 0,88 USD | punkt odniesienia: streszczenie tej rozmowy przez Sonnet 5.5 |
| Sonnet 5.6, zapis z ROIC.ai | 14 s | 0,10 USD | te same liczby i prognoza; najważniejsze zdarzenie na pierwszym miejscu; krótsze punkty |
| Haiku 5.5, zapis z ROIC.ai | 15 s | 0,007 USD | te same liczby i prognoza; zmiany kwartał do kwartału wpisane w kolumnę „Zmiana r/r”, najważniejsze zdarzenie dopiero na drugim miejscu, słabsza polszczyzna |

Wniosek: ROIC.ai zastępuje Bigdata.com w tym zadaniu; zostaje Sonnet. Próbka jakości to jedna rozmowa.

**Decyzja D123** (użytkownik 2026-12-23): ROIC.ai zamiast Bigdata.com w streszczeniu rozmowy.

## 28. P30 – analiza treści bez Bigdata.com (2026-12-23)

Pytanie: ile traci analiza treści (D48, D86) po wyłączeniu Bigdata.com, które jest dodatkowo płatne.

Metoda: `narzedzia/p30_bez_bigdata.py`. Te same artykuły co w pomiarach z Bigdata.com: trzy paczki spółki z USA z P26 (wejście identyczne co do znaku, modele 5.6) i zestaw BTC z P18c. Prompt i wywołanie jak w aplikacji z Bigdata.com wyłączonym w Ustawieniach. Stan artykułu podaje model; otwarte strony widać w zapisie użycia narzędzi. Po jednym przebiegu.

| Zestaw (25 artykułów) | Przeczytane: z Bigdata.com → bez | Koszt (równowartość) | Czas |
|---|---|---|---|
| Spółka z USA, paczka 1, Sonnet | 25 → 20 | 1,45 → 0,58 USD | 107 → 163 s |
| Spółka z USA, paczka 2, Sonnet | 24 → 21 | 1,38 → 0,61 USD | 101 → 130 s |
| Spółka z USA, paczka 1, Opus | 23 → 19 | 2,41 → 0,91 USD | 118 → 108 s |
| BTC, Sonnet (przedtem wersja 5.5) | 23 → 19 | brak danych → 1,09 USD | 263 → 153 s |
| Razem | 95 → 79 ze 100 | trzy pierwsze: 5,23 → 2,10 USD (−60%) | |

- Przepadają głównie artykuły wydawców, którzy odmawiają robotom (Benzinga, TheStreet, Quartz, TechPowerUp, Reuters) – Bigdata.com ma ich treść, a skaner blokad nie obchodzi (D35). Linki Finnhuba mają w wejściu domenę `finnhub.io`, ale za nimi też stoją głównie wydawcy z HTTP 403, więc sama poprawka domeny mało by dała.
- Część artykułów model znalazł w sieci: depeszę AP u innego wydawcy, Motley Fool, większość tekstów o BTC. Raz (BTC, Yahoo) otworzył inny artykuł o tym samym zdarzeniu niż wskazany.
- Najważniejsze wnioski raportów są te same (regulacje, ład korporacyjny, wyniki, wycena; dla BTC: bezpieczeństwo kryptografii, stopy, wymuszona sprzedaż). Z utraconych artykułów jeden był jedynym źródłem osobnego punktu – pobocznego ryzyka w raporcie Opus.
- Raport cytuje mniej artykułów: 16–17 zamiast 21–23.

**Decyzja D124** (użytkownik 2026-12-23): Bigdata.com wyłączone w Ustawieniach, włączane tylko w razie potrzeby.

## 29. P31 – wiadomości z kraju giełdy, USA i Europy (2026-12-23)

Pytanie: dlaczego spółka z giełdy niemieckiej ma mało artykułów, głównie z Azji, i jak szukać najpierw w kraju jej giełdy.

Metoda: `narzedzia/p31_kraj_notowania.py`, sześć dużych spółek z giełd DE, IT, DK, CH, FI i UK, wpisy z 7 dni, bez modelu AI. Wyniki w `dane/p31/` (poza repozytorium).

Przyczyny:

- Skaner szukał pełnej nazwy z Yahoo („… AG”, „… S.p.A.”) w cudzysłowie, a prasa pisze samą nazwę. Azja trafiała, bo miała nazwy z Wikidata.
- Własne wydanie Google News miały tylko giełdy DE, FR i USA; pozostałe giełdy europejskie szukały wyłącznie po angielsku.
- Bing News na zapytanie z `OR` zwraca 0 wpisów (z jedną nazwą do 12), więc prasa lokalna z Binga (D118) nie działała dla spółek z nazwą w innym piśmie.

| Giełda spółki | Pełna nazwa + słowo giełdowe | Krótka nazwa + słowo giełdowe | Sama krótka nazwa |
|---|---|---|---|
| DE | 15 | 54 | 95 |
| IT | 2 | 11 | 97 |
| DK | 0 | 0 | 4 |
| CH | 22 | 44 | 64 |
| FI | 0 | 3 | 20 |
| UK | 16 | 29 | 91 |

- Sama krótka nazwa daje głównie szum (recenzje produktów, sport), więc Google szuka jej ze słowem giełdowym kraju („Aktie”, „azioni”, „shares”). Szersze słowa biznesowe prawie nic nie dodają. Bing z samą nazwą daje 2–11 wpisów, dość trafnych.
- Dania nie ma wydania Google News (wraca prasa norweska); zostaje Bing.
- Spółki znane pod inną nazwą niż w Yahoo (skrót zamiast pełnej nazwy) mają nazwę potoczną z angielskiej etykiety Wikidata, z tą samą kontrolą symbolu co D120.

Po zmianie, spółka z giełdy DE: 61 artykułów z Niemiec, 73 z USA i Europy, 178 z reszty świata, bez Yahoo i portali; przed zmianą razem 145, w tym 15 wpisów z wydania niemieckiego. Zbieranie 2–6 s, bez błędów 429.

Ryzyko: spółka o nazwie będącej zwykłym słowem (np. „cel” po angielsku) dostaje więcej artykułów nie na temat; odsiewa je ocena AI, a nazwy do portali można zawęzić w `dane/tematy_spolek.json`.

**Decyzja D125** (użytkownik 2026-12-23): najpierw kraj giełdy, potem USA i Europa, na końcu reszta świata.

## 30. P32 – zapytanie „nazwa + new information” we wszystkich krajach (2026-12-23)

Pytanie: po D125 lista dalej wyglądała na azjatycką. Odtworzenie widoku pokazało dwie przyczyny: kolejność według czasu (pierwszy artykuł z kraju giełdy na 20. pozycji) i różne zapytania – w Europie ze słowem giełdowym (notki o ruchu kursu, które AI chowa jako szum), w Azji sama nazwa (premiery produktów, które zostają na liście).

Metoda: dwie duże spółki (z giełdy DE i z USA), Google News i Bing News, wpisy z 7 dni z nazwą w tytule, bez modelu AI, doraźny skrypt.

- „Nazwa + new information” w języku kraju, bez cudzysłowu: w wydaniu niemieckim 3 zamiast 54 (spółka z DE) i 30 zamiast 99 (spółka z USA), ale mniej notek o kursie. Dlatego w kraju giełdy zostaje też zapytanie ze słowem giełdowym.
- Dwa osobne zapytania (nazwa lokalna, nazwa łacińska) zamiast `OR`: na ogół podobnie albo więcej (Japonia 85 zamiast 57, Tajwan 71 zamiast 42), wyjątkowo mniej (Korea Płd. 18 zamiast 46).
- Strony samej spółki: 2 z 209 różnych artykułów u jednej, 0 z 1218 u drugiej.

Po zmianie, ta sama spółka z giełdy DE, bez Yahoo i portali: 68 artykułów z Niemiec, 49 z USA i Europy, 58 z reszty świata (przedtem 182). Na spółkę 63–71 zapytań, 7–18 s; w pierwszej z czterech spółek zbieranych po kolei trzy zapytania dostały HTTP 429 (jawny stan kanału), w trzech następnych żadne.

**Decyzja D126** (użytkownik 2026-12-23).

Kraj wydawcy (D127), sprawdzony na wszystkich artykułach z archiwum skanera: 13 654 z 14 320 (95%) ma kraj. Bez kraju zostają głównie serwisy o kryptowalutach i walutach oraz blogi z domeną `.com`, których siedziby nie dało się pewnie ustalić.

## 31. P33 – historia średniego celu dla spółek z GPW (2026-12-30)

Yahoo nie podaje dat celów dla GPW, więc szukane było źródło, z którego da się wyliczyć średni cel z ostatnich 6 miesięcy (D128). Skrypt `narzedzia/p33_cele_gpw.py`: 24 duże spółki z GPW, najnowszy cel każdej instytucji z 183 dni, porównanie średniej z dzisiejszym celem Yahoo. Wychodzi tylko symbol.

| Źródło | Wynik |
|---|---|
| Bankier.pl (już w skanerze) | 0–3 instytucje na spółkę z 6 mies.; różnica od Yahoo od −57% do +34% |
| stockanalysis.com (`/quote/wse/{symbol}/ratings/`) | robots.txt pozwala; rok datowanych celów, także instytucji zagranicznych; strona istnieje dla 5 z 24 spółek (pozostałe HTTP 404), 2–6 instytucji; różnica od Yahoo od −27% do +17% |
| Oba razem | co najmniej 3 instytucje dziś: 6 z 24 spółek, różnica od −27% do +34% |
| MarketScreener (rewizje konsensusu z 18 mies.) | HTTP 403, a strona rewizji wykluczona w robots.txt – odpada (D35) |
| Investing.com, Simply Wall St | HTTP 403 – odpada (D35) |
| TradingView | tylko bieżący średni cel, bez historii |
| Archiwum internetu (kopie stron Yahoo i stockanalysis.com) | 0–3 kopie na spółkę z 190 dni (sprawdzone 5 spółek, dalej serwis odmawiał połączeń) |

Dla porównania 8 dużych spółek z USA z datowanymi celami z Yahoo: 12–33 instytucji, różnica 0–5%.

**Wniosek:** średnia z tak małej liczby celów nie jest średnim celem analityków, więc skaner jej dla GPW nie pokazuje. Cel spółek z GPW zbiera się z dni otwarcia spółki.
