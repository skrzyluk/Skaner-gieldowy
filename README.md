# Skaner giełdowy

Lokalna aplikacja na Windows 11, która po otwarciu pokazuje aktualne dane o spółkach z wyciągu brokera: kursy, wiadomości z różnych serwisów i blogów finansowych oraz raporty z relacji inwestorskich. Listę spółek bierze z wyciągu XTB (arkusz Open Positions).

Stan (2026-12-06): etapy 0–5 i 7 ukończone, w tym 5b (Kontrola jakości, Właściciele); z etapu 6 – Wydarzenia (D63), podsumowanie raportów wynikowych (D64) oraz podsumowania i Wnioski (D65). Plan i postęp: [docs/PLAN.md](docs/PLAN.md).

## Instalacja

Wymagania: Windows 11, [uv](https://docs.astral.sh/uv/).

```
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
.venv\Scripts\python.exe -m pytest -m "not siec"
```

## Konta i klucze na nowym komputerze

Klucze i adresy są przypisane do osoby i komputera: nie ma ich w repozytorium (folder `dane\` jest poza gitem). Na nowym komputerze każdy użytkownik zakłada własne konta. Wszystkie są darmowe, poza Claude Pro.

| Serwis | Do czego | Skąd | Gdzie wpisać | Bez tego |
|---|---|---|---|---|
| Claude Pro + Claude Code CLI | AI: tłumaczenie i ocena tytułów, wątki, wydarzenia, streszczenia raportów wynikowych, podsumowania z Wnioskami, opisy serwisów, szukanie portali branżowych | subskrypcja na [claude.ai](https://claude.ai); instalacja w PowerShell: `irm https://claude.ai/install.ps1 \| iex`, potem raz `claude` i logowanie kontem Pro | nic – aplikacja sama znajduje `claude.exe` w `%USERPROFILE%\.local\bin` | tytuły po angielsku, bez ocen AI, wątków, wydarzeń, streszczeń raportów, podsumowań i szukania w sieci |
| Plan ChatGPT + Codex CLI (opcjonalnie, D105) | modele GPT obok Claude: analiza treści (GPT Sol, GPT Astra), tłumaczenie i ocena tytułów po wyborze GPT Luna w Ustawieniach | plan ChatGPT Plus lub wyższy; w terminalu `npm install -g @openai/codex` | w terminalu `codex login`, konto ChatGPT | modele GPT pokazują powód braku; Claude działa bez zmian |
| Bigdata.com (konektor claude.ai) | pogłębiona analiza treści (D48): artykuły niepobrane ze stron; streszczenie rozmowy o wynikach (D64) | konto Bigdata.com połączone w ustawieniach konektorów claude.ai | nic – metoda raportu (skill `bigdata-company-brief`, D59) jest w `skille/` | analiza tylko z treści ze stron i z sieci; bez streszczeń rozmów o wynikach |
| [Finnhub](https://finnhub.io/register) | wiadomości o spółkach z USA, wzrost EPS, trend rekomendacji, lista konkurentów, transakcje insiderów | darmowy klucz API po rejestracji | Ustawienia → Klucze API (albo zmienna środowiskowa `FINNHUB_KEY`) | „brak danych z Finnhub” w tych miejscach |
| [Financial Modeling Prep](https://financialmodelingprep.com) | cena docelowa analityków (drugie źródło obok Yahoo), wartość z modelu DCF | darmowy klucz API po rejestracji | Ustawienia → Klucze API (albo zmienna środowiskowa `FMP_KEY`) | brak drugiego źródła ceny docelowej i wartości DCF |
| SEC EDGAR | raporty spółek z USA (8-K, 10-Q, 10-K i inne), zgłoszenia 5% akcji (13D/13G) | bez rejestracji i klucza; SEC wymaga tylko adresu kontaktowego | Ustawienia → SEC EDGAR: adres e-mail | brak raportów i zgłoszeń 13D/13G spółek z USA |
| Wyciąg XTB | lista spółek | xStation → historia konta → eksport do XLSX | Ustawienia → Wyciąg XTB: folder | aplikacja nie pokaże spółek z wyciągu |

Klucze nie trafiają do czatu, kodu ani repozytorium. W Ustawieniach są szyfrowane kluczem konta Windows (DPAPI, D8) i mają pierwszeństwo przed zmiennymi środowiskowymi.

## Uruchomienie

1. Uruchom `Skaner giełdowy.exe`. Otworzy się okno aplikacji (WebView2). Plik musi zostać w tym folderze; na pulpit zrób skrót. `start.bat` działa tak samo, z oknem konsoli, a `start.bat --przegladarka` otwiera przeglądarkę.
2. W menu „Ustawienia” wskaż folder z wyciągami XTB, wpisz klucze API i adres dla SEC.

Serwer działa tylko na `http://127.0.0.1:8010/`.

## Dokumentacja

- [Plan, rejestr decyzji i dziennik etapów](docs/PLAN.md)
- [Historia i rozwój](docs/HISTORIA_I_ROZWOJ.md)
- [Dokumentacja techniczna](docs/DOKUMENTACJA_TECHNICZNA.md)
- [Pomiary źródeł](docs/ANALIZA.md)
