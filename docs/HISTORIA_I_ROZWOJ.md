# Skaner giełdowy – historia powstania i kolejne kroki rozwoju

Stan na: 2026-12-23 · Pozostałe dokumenty: [plan i rejestr decyzji](PLAN.md) · [dokumentacja techniczna](DOKUMENTACJA_TECHNICZNA.md)

## 1. W skrócie

| Data | Co powstało |
|---|---|
| 2026-12-02 | Analiza wyciągu XTB i założeń interfejsu, decyzje D1–D10, plan z etapami 0, P0, 1–7. **Etap 0** (środowisko). **P0**: pomiar źródeł bez kluczy, Finnhub, FMP i AI przez `claude -p`; decyzje D11–D23 |
| 2026-12-03 | **Etapy 1–5a**: makieta i wygląd, portfel z kursami, strona spółki (wykres Heikin Ashi, wskaźniki, wiadomości, wyszukiwarka), relacje inwestorskie, kalendarz, dywidendy, projekcje, fundamenty, konkurencja. Zwrot ku agregatorowi wiadomości (D34): źródła branżowe, tytuły po polsku i ocena AI (D35–D43) |
| 2026-12-04 | Wątki w wiadomościach (D44), szum informacyjny (D46), baza wartościowych źródeł z kontrolą i archiwum (D50, D51), szukanie portali branżowych (D47, D55), modele AI z siecią (D56), pogłębiona analiza treści z raportem HTML (D48); jeden układ strony (D52) |
| 2026-12-05 | Analiza metodą skilla Bigdata.com (D49 pomiar, D58, D59), nowe źródła HTML (TrendForce, 6 portali z P2), **Ustawienia** (klucze w DPAPI, adres SEC, folder wyciągów, wybór źródeł – D8, D10, D30), przegląd przejrzystości interfejsu, **etap 7**: przegląd kodu, dokumentacja |
| 2026-12-06 | Wszystkie giełdy akcji z XTB (D61). **Etap 5b**: Kontrola jakości i Właściciele (D60, D62). **Etap 6**: Wydarzenia (D63) i streszczenia raportów wynikowych (D64) |
| 2026-12-07 | **Etap 6**: podsumowania dnia, tygodnia i miesiąca z Wnioskami (D65). Zwijane wątki, zakładki i wiersz artykułu (D66–D68), naprawa zamrożonych świec Yahoo (D69), Kalendarz portfela (D70), DCF skanera i mnożniki branży (D72), konkurencja poza USA (D73) |
| 2026-12-08 | Konkurencja z jednego źródła (D74), przychody z Operating Revenue (D75), kolory zmian (D76), nowe oceny jakości (D77), **Mapa portfela** z okresami (D78, D79) |
| 2026-12-09 | Rekomendacje biur maklerskich dla GPW (D80, D81), polskie portale branżowe (D82), spółki z GPW w wyszukiwarce, kryptowaluty i pary walut (D83, D84), zbiorcza analiza treści i „Odśwież artykuły” (D85, D87) |
| 2026-12-11 | Portale branżowe dla wszystkich branż Yahoo (D88) i prasa DE, FR, IT, ES (D93); analiza treści czyta artykuły z Google News (D86, D91), Sonnet z wysiłkiem wysokim (D92); widoki na całą szerokość (D89, D90); przegląd kodu |
| 2026-12-14 | Przypisy jako linki (D94), agencje i serwisy ogólne (D95), jedna analiza treści z całego okresu (D96), panel alfabetycznie (D97), analiza tylko z przeczytanej treści (D98, D99) |
| 2026-12-15 | Poprawki po audycie całego kodu (D100), węższe branże i portale bez RSS (D101, D102) |
| 2026-12-16 | Plik exe i ikona (D103), domyślny okres 24 godz. (D104), modele OpenAI jako alternatywa (D105), zapasowe źródło branży (D106), reakcja kursu na wydarzenia (D107), portale dla kryptowalut i branża portalu według jego strony (D109, D110) |
| 2026-12-17 | Przebudowa architektury bez zmian w działaniu (D111) |
| 2026-12-19–20 | Dane z wyciągu poza repozytorium, „przykładowy ticker”, dokumenty bez danych prywatnych (D112–D114); repozytorium publiczne; poprawki po przeglądzie kodu |
| 2026-12-22 | Sonnet 5.6 i Opus 5.6 po pomiarze P26 (D115); README z opisem aktualnego stanu; start bez wybranej spółki (D116); prasa i portale z 13 krajów z plakietką kraju (D117–D122) |
| 2026-12-23 | Rozmowy o wynikach z ROIC.ai (D123), analiza treści bez Bigdata.com (D124); wiadomości szukane jednakowo w 29 krajach, lista od kraju giełdy, kraj wydawcy przy artykułach z każdego kraju (D125–D127) |

## 2. Sposób pracy

Przejęty z projektu CzatAI i z wiki użytkownika:

- pytaj zamiast zgadywać; każda decyzja trafia do rejestru w [PLAN.md](PLAN.md);
- etapy z kryterium ukończenia i wpisem „Wynik”;
- pomiar przed ryzykowną decyzją (P0: które źródła danych działają dla której giełdy);
- makieta wyglądu do akceptacji przed budową interfejsu (impeccable: `PRODUCT.md`, `DESIGN.md`);
- uczciwe stany zamiast cichych braków: każda wartość ma źródło i czas pobrania.

## 3. Przebieg prac

### 3.1. 2026-12-02 – planowanie i środowisko

- **Wyciąg XTB.** Arkusz Open Positions ma wiersze zbiorcze pozycji (wypełniona kolumna `Category`: STOCK albo ETF) i pod nimi pojedyncze transakcje. Biblioteka openpyxl w trybie `read_only` zwraca dla tego pliku tylko pierwszy wiersz (przyczyna niezbadana); w trybie zwykłym arkusz czyta się w całości.
- **Tickery XTB** mają przyrostki giełd (`.US`, `.PL`, `.FR`, `.UK`), które trzeba przełożyć na symbole Yahoo (`.WA`, `.PA`, `.L`) i Stooq. Nietypowe symbole sprawdzono w P0: reguły działają bez wyjątków.
- **Założenia interfejsu:** strona spółki z nagłówkiem i zakładkami (Przegląd, Wiadomości, Relacje inwestorskie i kolejne), analiza AI dla wszystkich spółek z wyciągu, fundamenty, kalendarz, dywidendy, projekcje i konkurencja bez abonamentu, lista spółek czytana z wyciągu zamiast wpisywanej ręcznie. Szczegóły w [PLAN.md](PLAN.md#układ-strony-spółki).
- **AI bez klucza API.** Streszczenia i sentyment wiadomości będą liczone przez `claude -p` (Claude Code w trybie nieinteraktywnym) na subskrypcji Claude Pro, razem z konektorem Bigdata.com (D4, D5).
- **Etap 0:** Python 3.12.13 przez `uv`, przypięte wersje bibliotek, testy środowiska, git.
- **P0, część 1.** Pomiar źródeł bez kluczy na próbce spółek z kilku giełd i trzech sposobów wywołania AI. Najważniejsze: Yahoo pokrywa całą próbkę, Stooq blokuje automaty, ESPI jest na Bankier.pl, a klasyfikacja własnych nagłówków przez `claude -p` bez narzędzi jest 15–25 razy tańsza od wywołań z Bigdata.com. Pomiar ujawnił też, że ustawienia użytkownika (`defaultMode: auto`) przepuszczały narzędzia bez listy dozwolonych – stąd propozycja D14. Szczegóły: [ANALIZA.md](ANALIZA.md).

### 3.2. 2026-12-03 – aplikacja w jeden dzień: etapy 1–5a

- **Wygląd (etap 1):** `PRODUCT.md`, makieta strony spółki zaakceptowana przed budową; własna nazwa i kolory.
- **Etapy 2–5a:** portfel z wyciągu i kursy z Yahoo z czasem i źródłem, zegary giełd, okno WebView2 ze strażą hosta; wykres Heikin Ashi z cieniem godzin poza sesją; wiadomości z wielu kanałów; raporty SEC EDGAR i ESPI; kalendarz, dywidendy, projekcje (cel w walucie natywnej), fundamenty, konkurencja. Każdy etap zakończony kryterium sprawdzonym na żywo na spółkach z kilku giełd.
- **Zwrot (D34):** najważniejsza rola aplikacji to agregacja wiadomości, także z portali branżowych. Pomiar P1 źródeł branżowych, kanały i tematy spółek (D35, D40), serwisy zablokowane dla robotów do sprawdzenia ręcznie (D38), przedruki i rekomendacje zwinięte (D36, D37, D41).
- **AI w tle (D42, D43):** Haiku tłumaczy tytuły na polski, ocenia trafność dla spółki i grupuje artykuły o tym samym zdarzeniu – jedno wywołanie na 40 tytułów, wynik w bazie.

### 3.3. 2026-12-04 – porządek w wiadomościach i baza źródeł

- **Wątki (D44)** łączą zdarzenia w tematy; **waga (D46)** oddziela szum (clickbait, listy „akcji do kupienia”) od artykułów wartościowych.
- **Baza źródeł (D50, D51):** 150+ serwisów w 30+ branżach, kontrola co 7 dni, archiwum po 3 nieudanych kontrolach albo 60 dniach ciszy, serwisy płatne pominięte. Pokrycie branżowe portfela (D47) pokazuje spółki bez artykułów branżowych.
- **Szukanie portali (D55):** w danych albo przez Sonneta z siecią; każdy kandydat przechodzi kontrolę w kodzie (RSS, robots.txt, świeżość) i czeka na decyzję użytkownika.
- **Pogłębiona analiza (D48):** Sonnet albo Opus czyta treść artykułów wątku i składa raport HTML otwierany w przeglądarce.

### 3.4. 2026-12-05 – Ustawienia, przejrzystość i etap 7

- **Pomiar skilli Bigdata.com (D49):** pełny skill „company brief” dał ranking, kierunek wpływu i ocenę netto przy ok. 15% wyższym koszcie – wybrany (D58), skopiowany do repozytorium (D59; użytek prywatny, ryzyko licencyjne po stronie użytkownika).
- **Źródła:** TrendForce z martwego RSS na strony HTML, lepszy odczyt treści (TheElec), 6 portali bez RSS z pomiaru P2.
- **Ustawienia:** folder wyciągów z oknem wyboru, klucze Finnhub i FMP sprawdzane zapytaniem przed zapisem i szyfrowane DPAPI, adres dla SEC, włączanie i wyłączanie 12 źródeł (wyłączone nie jest odpytywane, interfejs mówi „wyłączone w Ustawieniach”).
- **Przejrzystość:** przegląd 10 widoków i 4 grupy zmian z zaakceptowanej makiety (mniej powtórzeń, dopisków i plakietek).
- **Etap 7:** przegląd kodu – 7 poprawek, m.in. straż odrzuca żądania GET z obcych stron, nieudana paczka AI wraca po przerwie; dokumentacja techniczna; wpis do wiki.

## 4. Kolejne kroki rozwoju

- **Czeka na użytkownika:** testy ręczne w oknie aplikacji – etapy 5b i 6, zmiany opisane w [PLAN.md](PLAN.md) (lista zadań), przebudowa D111 i modele D115 (D29, D33 i D41 zaakceptowane 2026-12-05 i 2026-12-06).
- **D61 (2026-12-06):** wszystkie giełdy akcji z oferty XTB – 10 nowych giełd, symbol z nieznanej giełdy zostaje na liście z jawnym brakiem danych.
- **Etap 5b (2026-12-06, zrobiony):** zakładki Kontrola jakości i Właściciele (D60). Wyniki mają ocenę słowem i kolorem. Marże, ROE i dług są oceniane względem średniej branży Damodarana (D62, pomiar P6). Jest pasek pasm DCF i zgłoszenia 13D/13G z nazwą inwestora. Czeka test ręczny.
- **Etap 6, Wydarzenia (2026-12-06, zrobione):** Sonnet łączy artykuły z 7 dni w wydarzenia z kategorią, streszczeniem, „wpływem na biznes”, siłą i kierunkiem wpływu (D63, pomiar P7). Układa się samo przy otwarciu spółki, gdy doszły nowe zdarzenia wartościowe, najwyżej raz na 2 godz.; „Sprawdź w sieci” weryfikuje wydarzenia o wysokim wpływie. W Wiadomościach przełącznik „Wydarzenia / Artykuły”, w Przeglądzie 3 najważniejsze. Czeka test ręczny. Reszta etapu 6 (podsumowania, Wnioski, raporty) do wyboru.
- **Etap 6, podsumowanie raportów (2026-12-06, zrobione):** Sonnet streszcza po polsku komunikat o wynikach (USA: załączniki EX-99 do 8-K i 6-K z SEC EDGAR; GPW: komunikat ESPI z Bankier.pl): liczby ze zmianą r/r, prognoza, nastrój zarządu, najważniejsze punkty, ryzyka (D64, pomiar P8). Najnowszy raport sam przy otwarciu zakładki, starsze przyciskiem „Streść”; spółki spoza GPW mają „Streść rozmowę o wynikach” (transkrypcja z Bigdata.com). Czeka test ręczny.
- **Etap 6, podsumowania i Wnioski (2026-12-07, zrobione):** Sonnet podsumowuje, co działo się ze spółką w dniu, tygodniu albo miesiącu, i w tym samym wywołaniu daje Wnioski: argumenty za, przeciw i co obserwować (D65, pomiar P9). Wejście tylko z danych skanera; kurs liczy skaner. Dzień sam przy otwarciu spółki, tydzień i miesiąc przyciskiem. Kanały dają ok. 7 dni wiadomości, więc skaner zapisuje artykuły w archiwum (90 dni) – miesiąc pełny po 30 dniach od wdrożenia. Widok „Podsumowania” w Wiadomościach, „Podsumowanie dnia” w Przeglądzie. Przy okazji wyszło, że Yahoo ma zamrożone świece dzienne jednej spółki z GPW od października – do naprawy na wykresie. Czeka test ręczny.
- **Zwijane wątki i zakładki (2026-12-07, zrobione, D66, D67):** wątki w „Pozostałych wiadomościach” domyślnie zwinięte do najnowszej pozycji, reszta pod „Jeszcze N artykułów w tym wątku”; zakładki spółki jako pasek segmentów z aktywną zakładką wypełnioną złotem zamiast zielonego podkreślenia.
- **Sam serwis w wierszu artykułu (2026-12-07, zrobione, D68):** bez „przez <kanał>” i „także: …”; jeden serwis pod jedną nazwą (np. „Yahoo Finance” i „Yahoo” → „Yahoo”).
- **Zamrożone świece Yahoo (2026-12-07, zrobione, D69):** świece dzienne bez obrotu z jedną ceną (jedna spółka z GPW 14.10–04.12.2026, cała GPW 05–06.10) składane ze świec godzinowych tego samego dnia; tydzień i miesiąc z naprawionych dziennych. Wykres, statystyki i podsumowania pokazują prawdziwe kursy.
- **Kalendarz portfela (2026-12-07, zrobione, D70):** nowa strona w menu bocznym – wyniki i dywidendy wszystkich spółek w jednej tabeli tygodniami; dywidenda przeliczona na liczbę akcji z wyciągu XTB.
- **Pełna szerokość (2026-12-07, zrobione, D71):** Wydarzenia i Podsumowania w Wiadomościach wypełniają panel do prawej krawędzi.
- **Wartość godziwa bez FMP (2026-12-07, zrobione, D72):** własny DCF skanera (Yahoo + koszt kapitału branży Damodarana) z przedziałem i założeniami oraz ceny przy średnich mnożnikach branży – wycena dla większości spółek zamiast części spółek z USA (FMP); wszystkie metody na jednej osi cen z kursem. Pomiar P11 pokazał, że prosty DCF zawodzi przy spółkach cyklicznych i szybko rosnących, więc model ma jawne stany zamiast liczby.
- **Konkurencja poza USA (2026-12-07, zrobione, D73):** dla spółek z giełd europejskich lista do 12 największych spółek z tej samej branży z wyszukiwarki spółek Yahoo, tylko notowania główne (lista Damodarana), z kolumną „Giełda”; nazwa spółki jako główna etykieta, ticker w dymku; kapitalizacja z Londynu w GBP. Pomiar P12 (ANALIZA 10).
- **Konkurencja z jednego źródła (2026-12-08, zrobione, D74):** także dla spółek z USA lista z wyszukiwarki Yahoo – USA i Europa razem, więc przy Nike są Adidas i Puma (Finnhub podawał tylko spółki z USA). Pomiar P13.
- **Przychody z Operating Revenue (2026-12-08, zrobione, D75):** Yahoo przestał podawać Total Revenue; bez poprawki Fundamenty, Piotroski, Altman i DCF skanera nie miały przychodów.
- **Kolory zmian w Fundamentach i Projekcjach (2026-12-08, zrobione, D76):** tło komórki pokazuje, czy wartość poprawiła się wobec poprzedniego okresu; oceny rekomendacji po polsku, z kolorem.
- **Nowe oceny w Kontroli jakości (2026-12-08, zrobione, D77):** ROIC wobec kosztu kapitału, jakość zysku i rozwodnienie, bezpieczeństwo (z Beneish M-Score), krótka sprzedaż w USA.
- **Mapa portfela (2026-12-08, zrobione, D78):** nowa strona w menu – wszystkie pozycje wyciągu jako kafelki według sektora, wielkość według wartości pozycji, kolor według zmiany w dniu.
- **Mapa portfela – inne okresy (2026-12-08, zrobione, D79):** kolor kafelka według zmiany z dnia, tygodnia, miesiąca, 3 miesięcy, od początku roku albo roku; skala koloru rośnie z okresem.
- **Rekomendacje biur maklerskich dla GPW (2026-12-09, zrobione, D80, D81):** w Projekcjach spółek z GPW pojedyncze rekomendacje z Bankier.pl – data, biuro, zalecenie, cel, potencjał – z linkiem do pliku PDF raportu ze Strefy Inwestorów. Przy okazji naprawiony błąd z etapu 5a: Projekcje spółek bez datowanych zmian rekomendacji w Yahoo (cała GPW, Paryż) zatrzymywały się na „Wczytywanie”.
- **Polskie portale branżowe (2026-12-09, zrobione, D82):** 22 nowe kanały – m.in. Forsal, Interia Biznes, Kurier Kolejowy, PropertyNews, Wirtualnemedia, Telepolis, Evertiq, Energetyka24 – i nowa sekcja obronności i cyberbezpieczeństwa (Defence24, CyberDefence24, Zbiam, Sekurak); pomiar P16 sprawdził 50 serwisów.
- **Spółki z GPW w wyszukiwarce, kryptowaluty i waluty (2026-12-09, zrobione, D83, D84):** wyszukiwarka zna wszystkie spółki z GPW (lista Yahoo, szukanie bez polskich znaków); w panelu 7 kryptowalut i 8 par walut z wykresem, statystykami i wiadomościami.
- **Zbiorcza analiza treści i „Odśwież artykuły” (2026-12-09, zrobione, D85, D87):** zamiast analizy każdego wątku dwa paski „Pogłęb analizę treści” – dla portali branżowych i dla pozostałych wiadomości – z okresem z filtra; Sonnet z wysiłkiem medium, Opus z high. Złoty przycisk pobiera artykuły od razu, bez czekania 30 minut. Pomiar P18: model czyta treść 19–24 z 25 artykułów o dużej spółce z USA, ale tylko 8–12 z 25 o Bitcoinie, bo to linki Google News (D86 czeka na decyzję).
- **Portale branżowe dla wszystkich branż (2026-12-11, zrobione, D88):** 204 portale z USA i Europy z pomiaru P19 i 12 nowych sekcji (m.in. budownictwo i maszyny, odpady i woda, rynek pracy, elektronika użytkowa, moda i tekstylia, hazard) – każda ze 145 branż Yahoo ma swoje portale. Spółki już zapisane dostały nowe sekcje. Prasa niemiecka, francuska, włoska i hiszpańska – w kolejnym pomiarze (P20).
- **Przegląd kodu po D85–D88 (2026-12-11, zrobione):** 8 poprawek. Najważniejsze: link z obcego kanału nie otworzy już adresu tego komputera ani sieci domowej; artykuł bez daty nie trafia do analizy „z 24 godz.”; plik sekcji spółek zapisywany bezpiecznie (awaria nie utnie ręcznych wpisów).
- **Streszczenia raportów na całą szerokość (2026-12-11, zrobione, D89):** „Streszczenie raportu” i „Rozmowa o wynikach” w Relacjach inwestorskich wypełniają panel do prawej krawędzi, jak ramka portali branżowych; tabela liczb zostaje węższa.
- **Pozostałe widoki na całą szerokość (2026-12-11, zrobione, D90):** skróty w Przeglądzie, oś wartości godziwej w Kontroli jakości, Baza źródeł, Ustawienia i Kalendarz portfela wypełniają panel; w Bazie źródeł widać pełne opisy serwisów.
- **Analiza treści czyta artykuły z Google News (2026-12-11, zrobione, D86, D91):** model dostaje domenę wydawcy i szuka artykułu u niego (WebSearch z `site:`); wydawców, którzy odmawiają robotom, nie otwiera. Pomiar P18b na Bitcoinie: Opus czyta 21 z 25 artykułów (wcześniej 12). Analiza z 3 dni, 7 dni i „wszystkich” bierze najpierw zdarzenia opisane przez najwięcej wydawców. Sonnet z wysiłkiem średnim czytał mało (7 z 25), z wysokim – 23 z 25, więc pracuje teraz z wysokim (D92).
- **Prasa branżowa po niemiecku, francusku, włosku i hiszpańsku (2026-12-11, zrobione, P20, D93):** 171 nowych portali w bazie źródeł (z 294 sprawdzonych), każda z 37 sekcji spoza Polski i Chin ma co najmniej jeden. Artykuł trafia do spółki, gdy tytuł albo opis wymienia jej nazwę – np. duża spółka z USA dostała 19 artykułów z prasy włoskiej i niemieckiej. Skaner czyta treść 130 z nich w całości; 26 daje tylko zajawkę.
- **Przypisy jako linki (2026-12-14, zrobione, D94):** numer w nawiasie w raporcie analizy otwiera swój artykuł w przeglądarce. Przy okazji naprawiony błąd: przypisy wskazywały sąsiedni artykuł na liście.
- **Agencje i serwisy ogólne (2026-12-14, zrobione, P21, D95):** 28 nowych serwisów (NBC News, CNBC, BBC, CBS, Semafor i in.) dla spółek spoza GPW i kryptowalut, 8 nowych polskich dla GPW. Reuters i AP nie wpuszczają robotów – skaner pokazuje ich tytuły z Google News.
- **Jedna analiza treści (2026-12-14, zrobione, D96):** jeden pasek obok przełącznika widoku zamiast dwóch; model czyta wszystkie artykuły z okresu, nie najwyżej 25. Przy większej liczbie pracuje w częściach i scala je w jeden raport.
- **Panel (2026-12-14, zrobione, D97):** spółki w grupach alfabetycznie według symbolu; 10 ostatnich spółek z wyszukiwarki zostaje na liście po ponownym uruchomieniu.
- **Analiza tylko z przeczytanej treści (2026-12-14, zrobione, D98):** artykuły, których nie da się otworzyć, nie trafiają do raportu – ani do wniosków, ani do źródeł.
- **Poprawki analizy treści (2026-12-14, zrobione, D99):** fragmenty bez przeczytanego źródła znikają z raportu, ze zdarzenia wybierany jest artykuł, który da się otworzyć, a po błędzie zostaje link do ostatniego udanego raportu.
- **Poprawki po audycie kodu (2026-12-15, zrobione, D100):** Altman Z spółek zagranicznych notowanych w USA liczony w jednej walucie, znacznik „nieaktualne” także po nieudanym pobraniu kursu, wyjątki symboli dla 79 spółek ze Szwecji, Danii i Hiszpanii, a zamknięcie okna kończy pracę Claude.
- **Węższe branże i portale bez RSS (2026-12-15, zrobione, P22, D101, D102):** 20 dużych branż podzielonych (np. przemysł osobno od dystrybucji), 61 nowych portali czytanych głównie wprost ze strony, kandydaci widoczni tylko przy spółce, dla której ich szukano.
- **Plik exe i ikona (2026-12-16, zrobione, D103):** aplikację uruchamia `Skaner giełdowy.exe`, bez okna konsoli; ikona z logo panelu w pliku, oknie i karcie przeglądarki.
- **Domyślny okres 24 godz. (2026-12-16, zrobione, D104):** Artykuły i analiza treści otwierają się z ostatniej doby zamiast z 7 dni.
- **Modele OpenAI jako alternatywa (2026-12-16, zrobione, D105):** analiza treści także przez GPT Sol i GPT Astra, a tłumaczenia i oceny po wyborze w Ustawieniach przez GPT Luna; wszystko z planu ChatGPT przez Codex CLI. Domyślnie pracuje Claude.
- **Zapasowe źródło branży (2026-12-16, zrobione, P24, D106):** gdy Yahoo nie poda branży spółki, skaner bierze ją z listy firm Damodarana, którą ma na dysku; bez obu źródeł pokazuje jawny komunikat.
- **Reakcja kursu na wydarzenia (2026-12-16, zrobione, D107):** kolorowe kropki na wykresie przy wynikach, ważnych raportach i dniach ex-dywidendy – zielona wzrost, czerwona spadek, niebieska brak wpływu; w dymku i w Kalendarzu zmiana kursu po 1 i 5 sesjach. Daty wyników spółek spoza USA w czasie ich giełdy.
- **Propozycja – powiadomienia i praca w tle (odłożone przez użytkownika 2026-12-16, D108):** zamknięcie okna chowa aplikację do zasobnika, koniec z menu ikony; co godzinę sprawdzenie raportów i terminów spółek z listy, bez AI (pomiar: ok. 20 s); kliknięcie powiadomienia otwiera spółkę.
  - Warte wysyłania: spółka opublikowała wyniki; jutro wyniki spółki; ważny raport 8-K; ważny komunikat GPW według Bankier.pl.
  - Raczej zbędne: pełny raport 10-Q/10-K (zwykle krótko po wynikach), pozostałe raporty i komunikaty (formalności), jutro dzień ex-dywidendy. Ruchy kursu użytkownik sprawdza u brokera.
  - Ograniczenia: część spółek nie ma dat wyników w Yahoo, a giełdy poza USA i GPW nie mają źródła raportów.
- **Portale branżowe dla kryptowalut (D109, 2026-12-16):** TokenPost i 10 innych serwisów o kryptowalutach widać przy kryptowalutach, nie tylko przy spółkach z tej branży.
- **Branża portalu według jego strony (D110, 2026-12-16):** proponowany portal dostaje branżę według opisu na swojej stronie, a serwisy ogólne trafiają do osobnej sekcji zamiast do branży spółki.
- **Przebudowa architektury (2026-12-17, zrobione, D111):** to samo działanie w mniejszych częściach kodu: zadania AI w tle w jednej klasie, tabela źródeł dla bramki Ustawień z testem kompletności, wspólna pamięć wyników, trasy API w pakiecie `trasy/`, interfejs podzielony na 10 plików w `static/js/`.
- **Dane z wyciągu poza repozytorium (2026-12-19–20, zrobione, D112–D114):** w kodzie, testach i dokumentach nie ma tickerów, nazw spółek ani liczb z wyciągu – spółki z pomiarów to „przykładowy ticker”, testy używają spółek publicznych spoza wyciągu. Repozytorium jest publiczne od 2026-12-20.
- **Poprawki po przeglądzie kodu (2026-12-20, zrobione):** znacznik „nieaktualne” przy kursie nie pojawia się już błędnie przez kilkanaście minut po zamknięciu sesji, kanały portali branżowych pobierane ze strażą adresów lokalnych, liczbę artykułów do analizy liczy serwer.
- **Sonnet 5.6 i Opus 5.6 (2026-12-22, zrobione, P26, D115):** pomiar na tym samym wejściu dla wersji 5.5 i 5.6: Opus 5.6 tak samo szybki i drogi, Sonnet 5.6 częściej szuka w sieci (więcej limitu, więcej znalezionych portali). Wszystkie zadania Sonneta i Opusa na 5.6; Haiku zostaje na 5.5. Podsumowanie z samym wypełniaczem zamiast treści jest teraz błędem.
- **Start bez wybranej spółki (2026-12-22, zrobione, D116):** po uruchomieniu skaner czeka na wybór spółki z listy; dopiero wtedy pobiera jej dane i uruchamia AI.
- **Prasa z 13 krajów Azji, Bliskiego Wschodu, Australii i RPA (2026-12-22, P27, P28, D117–D122):** Google News i Bing News w językach tych krajów, nazwy spółek z Wikidata, 186 portali, tytuły tłumaczone przez Haiku, plakietka kraju przy artykule. Zostały: Naver i Baidu przez API (potrzebne konta). Czeka test ręczny.
- **Rozmowy o wynikach z ROIC.ai (2026-12-23, zrobione, P29, D123):** zapis rozmowy pobiera skaner z darmowego planu ROIC.ai zamiast Sonneta szukającego w płatnym Bigdata.com; ok. 9 razy mniejsze zużycie limitu Claude. Test ręczny zaliczony.
- **Analiza treści bez Bigdata.com (2026-12-23, P30, D124):** te same główne wnioski, mniej przeczytanych artykułów, ok. 60% mniejsze zużycie limitu Claude; płatne źródło wyłączone w Ustawieniach.
- **Wiadomości najpierw z kraju giełdy (2026-12-23, zrobione, P31, D125):** nazwa bez formy prawnej, wydania Google News i Bing News kraju giełdy, potem USA i Europy, na końcu 13 krajów; naprawiona prasa lokalna z Bing News. Test ręczny: lista dalej pokazywała głównie Azję – poprawka w D126.
- **Jednakowe zapytania we wszystkich krajach (2026-12-23, zrobione, P32, D126):** nazwa i „new information” w języku kraju dla każdej spółki, także z GPW; lista w kolejności krajów. Test ręczny zaliczony.
- **Kraj przy artykułach z każdego kraju (2026-12-23, zrobione, D127):** plakietka także dla USA, Europy i kanałów głównych. Test ręczny zaliczony.
- **Historia celu analityków (2026-12-30, D128):** w Projekcjach wykres kursu, średniego celu i potencjału; punkt zapisuje się w dniu otwarcia spółki. Czeka test ręczny.
- **Limity artykułów na spółkę: 500 z 13 krajów (D119) i 200 z USA i Europy poza krajem giełdy (D125):** zwiększyć albo zmniejszyć zależnie od wydajności (czas oceny, zużycie limitu planu, udział artykułów trafnych).
- **Czas zbierania wiadomości:** po D126 trwa 7–18 s na spółkę zamiast 2–6 s, a przy kilku spółkach z rzędu Google News odrzuca czasem część zapytań (HTTP 429, jawny stan kanału). Gdyby to przeszkadzało: mniej krajów albo dłuższa pamięć wyników.
- **Lista znanych wydawców (D127):** serwis bez kraju dopisać do `lokalne._SIEDZIBY`, gdy jego siedziba jest pewna.
- **Odłożone:** The Guardian i Euronews (wymagają uczciwego nagłówka zamiast przeglądarkowego, P21); Santander Bank Polska – brak notowań w Yahoo (potrzebne inne źródło kursu); szukanie po nazwie handlowej (Pekao); raporty IR dla giełd europejskich poza GPW.
- **Techniczne:** interfejs (`static/js/`, 10 plików, D111) nie ma testów automatycznych – sprawdzany składnią (`node --check`) i w przeglądarce na serwerze testowym.
