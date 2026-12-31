# Skaner giełdowy

Lokalna aplikacja na Windows 11, która po otwarciu pokazuje aktualne dane o spółkach z wyciągu brokera: kursy, wiadomości z różnych serwisów i blogów finansowych oraz raporty z relacji inwestorskich. Listę spółek bierze z wyciągu XTB (arkusz Open Positions).

Stan (2026-12-23): wszystkie etapy planu (0–7) ukończone; etap 6 (AI) w trzech częściach: Wydarzenia (D63), streszczenia raportów wynikowych (D64), podsumowania i Wnioski (D65). Potem rozwój według decyzji D66–D127. Ostatnie zmiany: wiadomości szukane w 29 krajach w ich językach, od kraju giełdy spółki, z krajem wydawcy przy artykule (D117–D122, D125–D127), rozmowy o wynikach z ROIC.ai (D123) i analiza treści bez Bigdata.com (D124). Plan, decyzje i dziennik: [docs/PLAN.md](docs/PLAN.md).

## Co pokazuje

Każda wartość ma źródło i czas pobrania. Gdy danych brakuje, aplikacja pisze to wprost („brak danych z X”), a nieaktualne dane oznacza. Każdy wskaźnik ma objaśnienie w dymku.

**Panel spółek.** Spółki z najnowszego wyciągu XTB ze wszystkich giełd akcji obsługiwanych przez XTB (D61), alfabetycznie w grupach, ze zmianą dzienną i stanem sesji. Lista „Obserwowane” ze spółkami dodanymi z wyszukiwarki (Ctrl+K; także spółki z GPW, kryptowaluty i pary walut – D83, D84). U góry zegary giełd i przycisk „Odśwież kursy”.

**Strona spółki.** Nagłówek z kursem w walucie natywnej i kartami wskaźników, a pod nim zakładki:

| Zakładka | Co zawiera |
|---|---|
| Przegląd | wykres (Heikin Ashi, kropki reakcji kursu na wyniki, raporty i dni ex-dywidendy – D107), statystyki, najważniejsze wydarzenia, podsumowanie dnia, konsensus analityków, niespodzianki EPS, „Na radarze” |
| Wiadomości | artykuły z wielu kanałów: serwisy finansowe, agencje, portale branżowe oraz Google News i Bing News w USA, 15 krajach Europy i 13 krajach Azji, Bliskiego Wschodu, Australii i Afryki, w językach tych krajów (D126). Lista zaczyna się od kraju giełdy spółki, potem USA i Europa, na końcu reszta świata; przy artykule kraj wydawcy, jeśli da się go ustalić (D127). Tytuły po polsku z oceną AI, wątki, osobno szum informacyjny i rekomendacje. Widoki: Wydarzenia, Artykuły, Podsumowania (dzień, tydzień, miesiąc) z Wnioskami. „Pogłęb analizę treści” daje raport z przypisami, oparty tylko na przeczytanych artykułach (D96–D99). Domyślny okres: 24 godz. |
| Relacje inwestorskie | raporty z SEC EDGAR (USA) i ESPI/EBI (GPW) z linkiem do oryginału; streszczenie raportu wynikowego i rozmowy o wynikach (D64) |
| Kalendarz, Dywidendy | najbliższe wydarzenia spółki, historia i stopa dywidendy |
| Fundamenty | sprawozdania z 5 lat i kwartałów, zmiany względem okresu obok w kolorze (D76) |
| Kontrola jakości | pasek ocen, 15 kryteriów, czerwone flagi, Piotroski F, Altman Z, ROIC, wartość godziwa (DCF z FMP, własny DCF skanera, mnożniki branży – D72, D77) |
| Właściciele | struktura akcjonariatu, najwięksi akcjonariusze, transakcje insiderów, zgłoszenia 13D/13G; dla GPW komunikaty o progach 5% |
| Konkurencja | spółki z tej samej branży ze wskaźnikami (D73, D74) |
| Projekcje | cena docelowa i potencjał w walucie natywnej, historia celu z potencjałem (D128), trend rekomendacji, dla GPW rekomendacje biur maklerskich (D80) |

Kryptowaluty i pary walut mają tylko Przegląd i Wiadomości.

**Pozostałe strony w menu.** Mapa portfela – kafelki spółek według sektora ze zmianą z wybranego okresu (D78, D79). Kalendarz portfela – nadchodzące wydarzenia wszystkich spółek (D70). Baza źródeł – serwisy i portale branżowe z kontrolą działania, pokrycie branż, szukanie nowych portali przez AI (D47, D55, D110). Ustawienia – folder wyciągów, klucze API, adres dla SEC, włączanie źródeł danych i wybór modeli AI.

**AI.** Claude przez `claude -p` na subskrypcji Claude Pro, bez klucza API: Haiku tłumaczy i ocenia tytuły, Sonnet układa wydarzenia, podsumowania, Wnioski i streszczenia raportów, Sonnet albo Opus robią analizę treści. Opcjonalnie modele GPT przez Codex CLI (D105). Każdy wynik AI ma datę i model. Bez AI aplikacja działa dalej, z tytułami w oryginale.

## Instalacja

Wymagania: Windows 11, [uv](https://docs.astral.sh/uv/).

```
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
```

## Konta i klucze na nowym komputerze

Klucze i adresy są przypisane do osoby i komputera: nie ma ich w repozytorium (folder `dane\` jest poza gitem). Na nowym komputerze każdy użytkownik zakłada własne konta. Wszystkie są darmowe, poza Claude Pro.

| Serwis | Do czego | Skąd | Gdzie wpisać | Bez tego |
|---|---|---|---|---|
| Claude Pro + Claude Code CLI | AI: tłumaczenie i ocena tytułów, wątki, wydarzenia, streszczenia raportów wynikowych, podsumowania z Wnioskami, opisy serwisów, szukanie portali branżowych | subskrypcja na [claude.ai](https://claude.ai); instalacja w PowerShell: `irm https://claude.ai/install.ps1 \| iex`, potem raz `claude` i logowanie kontem Pro | nic – aplikacja sama znajduje `claude.exe` w `%USERPROFILE%\.local\bin` | tytuły po angielsku, bez ocen AI, wątków, wydarzeń, streszczeń raportów, podsumowań i szukania w sieci |
| Plan ChatGPT + Codex CLI (opcjonalnie, D105) | modele GPT obok Claude: analiza treści (GPT Sol, GPT Astra), tłumaczenie i ocena tytułów po wyborze GPT Luna w Ustawieniach | plan ChatGPT Plus lub wyższy; w terminalu `npm install -g @openai/codex` | w terminalu `codex login`, konto ChatGPT | modele GPT pokazują powód braku; Claude działa bez zmian |
| Bigdata.com (konektor claude.ai) | pogłębiona analiza treści (D48): artykuły niepobrane ze stron | konto Bigdata.com połączone w ustawieniach konektorów claude.ai | nic – metoda raportu (skill `bigdata-company-brief`, D59) jest w `skille/` | analiza tylko z treści ze stron i z sieci |
| [Finnhub](https://finnhub.io/register) | wiadomości o spółkach z USA, wzrost EPS, trend rekomendacji, lista konkurentów, transakcje insiderów | darmowy klucz API po rejestracji | Ustawienia → Klucze API (albo zmienna środowiskowa `FINNHUB_KEY`) | „brak danych z Finnhub” w tych miejscach |
| [Financial Modeling Prep](https://financialmodelingprep.com) | cena docelowa analityków (drugie źródło obok Yahoo), wartość z modelu DCF | darmowy klucz API po rejestracji | Ustawienia → Klucze API (albo zmienna środowiskowa `FMP_KEY`) | brak drugiego źródła ceny docelowej i wartości DCF |
| [ROIC.ai](https://www.roic.ai) | zapis rozmowy o wynikach spółek z USA, dwie ostatnie rozmowy (D123) | darmowy klucz API po rejestracji | Ustawienia → Klucze API (albo zmienna środowiskowa `ROIC_KEY`) | bez streszczeń rozmów o wynikach |
| SEC EDGAR | raporty spółek z USA (8-K, 10-Q, 10-K i inne), zgłoszenia 5% akcji (13D/13G) | bez rejestracji i klucza; SEC wymaga tylko adresu kontaktowego | Ustawienia → SEC EDGAR: adres e-mail | brak raportów i zgłoszeń 13D/13G spółek z USA |
| Wyciąg XTB | lista spółek | xStation → historia konta → eksport do XLSX | Ustawienia → Wyciąg XTB: folder | aplikacja nie pokaże spółek z wyciągu |

Klucze nie trafiają do czatu, kodu ani repozytorium. W Ustawieniach są szyfrowane kluczem konta Windows (DPAPI, D8) i mają pierwszeństwo przed zmiennymi środowiskowymi.

## Uruchomienie

1. Uruchom `Skaner giełdowy.exe`. Otworzy się okno aplikacji (WebView2). Plik musi zostać w tym folderze; na pulpit zrób skrót. `start.bat` działa tak samo, z oknem konsoli, a `start.bat --przegladarka` otwiera przeglądarkę.
2. W menu „Ustawienia” wskaż folder z wyciągami XTB, wpisz klucze API i adres dla SEC.

Serwer działa tylko na `http://127.0.0.1:8010/`.

Numer wersji jest na dole panelu bocznego. Razem z aplikacją otwiera się okno terminala z monitoringiem jej pracy; można je zamknąć, aplikacja działa dalej. Praca i błędy zapisują się w `dane/dziennik.log`; podgląd: Ustawienia → „Pokaż logi”. Zamknięty monitoring otwiera ponownie przycisk „Otwórz monitoring” obok.

## Dokumentacja

- [Plan, rejestr decyzji i dziennik etapów](docs/PLAN.md)
- [Historia i rozwój](docs/HISTORIA_I_ROZWOJ.md)
- [Dokumentacja techniczna](docs/DOKUMENTACJA_TECHNICZNA.md)
- [Pomiary źródeł](docs/ANALIZA.md)
