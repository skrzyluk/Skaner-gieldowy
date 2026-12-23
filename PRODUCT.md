# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Ustalone w rejestrze decyzji (docs/PLAN.md, D1): Python 3.12 + FastAPI na 127.0.0.1, interfejs w czystym HTML/CSS/JS bez frameworka i bez CDN, SQLite, okno aplikacji przez pywebview (WebView2) z zapasem w przeglądarce. Biblioteki JS tylko lokalnie w `static/lib/` (wykres: TradingView Lightweight Charts, Apache 2.0).

## Users

Jeden użytkownik: inwestor indywidualny, który eksportuje wyciąg z XTB (akcje i ETF z kilku giełd). Aplikacja jest na jego własny użytek, nie jest udostępniana innym. Otwiera ją w czterech sytuacjach:

- rano przed sesją: co się wydarzyło w nocy z moimi spółkami;
- w trakcie sesji: okno otwarte obok, zerkanie na kursy i nowe wiadomości;
- wieczorem i w weekend: spokojna analiza jednej spółki (raporty, fundamenty, projekcje);
- przed decyzją kupna lub sprzedaży: sprawdzenie spółki, także spoza portfela.

## Product Purpose

W jednym oknie pokazuje aktualne i prawdziwe informacje o spółkach z wyciągu brokera (i dowolnej wpisanej spółce): kursy, wiadomości z wielu serwisów i blogów, raporty z relacji inwestorskich (SEC, ESPI/EBI, newsroomy), kalendarz, dywidendy, projekcje analityków, fundamenty, konkurencję, właścicieli, kontrolę jakości oraz streszczenia i ocenę wiadomości przez AI. Sukces: po otwarciu użytkownik w kilka sekund wie, co się zmieniło i czy któraś spółka wymaga uwagi, a każdej liczbie może zaufać, bo widzi jej źródło i czas.

## Positioning

Skaner łączy w jednym oknie to, czego darmowe serwisy nie dają razem: lista spółek czytana automatycznie z wyciągu brokera (nie wpisywana ręcznie), wszystkie spółki z wyciągu z analizą AI, fundamenty, projekcje, kalendarz, dywidendy, konkurencję, właścicieli, kontrolę jakości i podsumowania AI oraz polskie źródła i komunikaty ESPI dla spółek z GPW. Działa lokalnie, bez abonamentu.

## Operating Context

- Główny ekran: monitor 2560 × 1440 (najczęściej). Drugi: laptop 1920 × 1080. Układ ma wykorzystać szeroki monitor i mieścić się bez poziomego przewijania na laptopie.
- Źródło listy spółek: najnowszy wyciąg XTB (XLSX, arkusz Open Positions) z folderu wskazanego w ustawieniach; stan ma datę wyciągu.
- Giełdy w różnych strefach czasowych (USA, Europa, Azja); stan sesji każdej z nich ma znaczenie dla świeżości kursów.
- Sesja z oknem otwartym przez wiele godzin: dane odświeżają się w tle (kursy co 5 min w sesji, wiadomości co 30 min).

## Capabilities and Constraints

- Zakładki strony spółki (D6, D17): Przegląd, Wiadomości (widoki Wydarzenia, Artykuły, Podsumowania, Wnioski; kolumna „Na radarze”), Relacje inwestorskie, Kalendarz, Dywidendy, Projekcje, Fundamenty, Konkurencja, Właściciele, Kontrola jakości, Społeczność (StockTwits, oznaczone jako opinie inwestorów).
- Panel portfela z listą pozycji, zmianą dzienną i stanem rynku; zegary giełd; wyszukiwarka (Ctrl+K) spółek spoza portfela i lista „Obserwowane” (D23).
- Przyciski „Sprawdź na X” otwierające X w przeglądarce użytkownika; aplikacja nie czyta X automatycznie (D19).
- AI przez `claude -p` na subskrypcji Claude Pro: Haiku do klasyfikacji nagłówków, Sonnet do streszczeń i wniosków, Bigdata.com tylko w analizie treści na żądanie (D49, D123). Wyniki AI mają datę i model.
- Ceny w walucie natywnej (USD, PLN, EUR, GBp dla instrumentów z Londynu – D15).
- Wartości pozycji z wyciągu nie opuszczają komputera.

## Brand Commitments

- Nazwa: „Skaner giełdowy”.
- Własne logo i kolorystyka; bez marki, logo i grafiki innych serwisów.
- Interfejs w całości po polsku.
- Wygląd przypięty przez użytkownika (D24): świat „Papiery wartościowe” z aplikacji CzatAI, tylko motyw ciemny, akcent zielony, złote ozdobniki.

## Accessibility & Inclusion

WCAG 2.1 AA (D26). Jeden układ: jedna kolumna, „Na radarze” pod treścią (D52).

## Evidence on Hand

- Prawdziwe dane do makiet i testów ręcznych: wyciąg XTB (tylko lokalnie), wyniki pomiaru źródeł w `dane/p0/` i docs/ANALIZA.md. Makiety z prawdziwymi danymi leżą w `dane/makiety/` (poza repozytorium, D112).
- Brak: logo, ilustracji, zrzutów ekranu z produkcji. Nie wolno wymyślać liczb rynkowych w makietach przedstawianych jako prawdziwe.

## Product Principles

1. Prawda przed kompletnością: każda wartość ma źródło i czas pobrania; brak danych to jawny stan „brak danych z X”, nigdy wartość podstawiona.
2. Świeżość widoczna od razu: nieaktualne dane mają znacznik (kurs > 20 min w sesji, wiadomości > 1 h, rekomendacje > 6 mies.).
3. Najpierw to, co się zmieniło: ekran ma szybko pokazać nowe wydarzenia i ruchy, szczegóły są o krok dalej.
4. Opinia oddzielona od faktu: komunikaty spółek, wiadomości, opinie analityków, wpisy społeczności i oceny AI są wyraźnie rozróżnione.
5. Prywatność danych z wyciągu: wartości pozycji zostają na komputerze; na zewnątrz idą tylko tickery i nazwy.
