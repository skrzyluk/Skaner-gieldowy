"""SQLite w dane/: ostatnie notowania (po starcie aplikacja pokazuje je od razu, z czasem pobrania)."""
import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from zrodla.branzowe import TRENDFORCE as TRENDFORCE_HTML
from zrodla.yahoo import Notowanie

SCHEMAT = """
CREATE TABLE IF NOT EXISTS notowania (
    ticker TEXT PRIMARY KEY,      -- symbol XTB
    zrodlo TEXT NOT NULL,
    cena REAL, zmiana_proc REAL, waluta TEXT, czas INTEGER, stan_rynku TEXT,
    pobrano INTEGER NOT NULL,     -- kiedy ostatnio próbowaliśmy (sekundy UTC)
    blad TEXT                     -- opis ostatniej nieudanej próby; dane powyżej zostają z udanej
);
CREATE TABLE IF NOT EXISTS tlumaczenia (
    oryginal TEXT PRIMARY KEY,    -- tytuł z kanału wiadomości
    pl TEXT NOT NULL,             -- tytuł po polsku (AI)
    model TEXT NOT NULL,
    czas INTEGER NOT NULL         -- kiedy przetłumaczono (sekundy UTC)
);
CREATE TABLE IF NOT EXISTS oceny (
    ticker TEXT NOT NULL,         -- symbol XTB
    oryginal TEXT NOT NULL,       -- tytuł z kanału wiadomości
    dotyczy TEXT NOT NULL,        -- glowny / wzmianka / inny (AI, D43)
    model TEXT NOT NULL,
    czas INTEGER NOT NULL,
    zdarzenie TEXT,               -- nazwa zdarzenia lub źródła pierwotnego (AI, D37); NULL = ocena sprzed D37, do powtórzenia
    rekomendacja INTEGER,         -- 1 = tytuł podaje lub powtarza rekomendację analityka (AI, D37)
    waga TEXT,                    -- szum / zwykly / wartosciowy (AI, D46); NULL = ocena sprzed D46, do powtórzenia
    powod TEXT,                   -- krótki powód wagi szum / wartosciowy (AI, D46)
    PRIMARY KEY (ticker, oryginal)
);
CREATE TABLE IF NOT EXISTS watki (
    ticker TEXT NOT NULL,         -- symbol XTB
    zdarzenie TEXT NOT NULL,      -- nazwa zdarzenia z tabeli oceny (D37)
    watek TEXT NOT NULL,          -- szerszy temat, w którym AI umieściło zdarzenie (D44)
    model TEXT NOT NULL,
    czas INTEGER NOT NULL,
    PRIMARY KEY (ticker, zdarzenie)
);
CREATE TABLE IF NOT EXISTS serwisy (  -- baza wartościowych źródeł (D50): serwisy, nie artykuły
    id INTEGER PRIMARY KEY,
    nazwa TEXT NOT NULL,
    adres TEXT NOT NULL UNIQUE,   -- kanał RSS albo strona z listą artykułów
    html INTEGER NOT NULL DEFAULT 0,  -- 1 = strona bez kanału RSS
    branze TEXT NOT NULL,         -- JSON: sekcje branżowe
    skad TEXT NOT NULL,           -- pomiar P1, odkryty w danych, propozycja AI, ręcznie
    dodano INTEGER NOT NULL,
    platny INTEGER NOT NULL DEFAULT 0,  -- treść płatna: pomijany całkowicie (D50)
    stan TEXT NOT NULL DEFAULT 'aktywny',  -- aktywny / archiwum
    powod TEXT,                   -- dlaczego płatny albo w archiwum
    stan_od INTEGER,
    kontrola INTEGER,             -- ostatnia kontrola (sekundy UTC)
    blad TEXT,                    -- wynik ostatniej kontroli; NULL = udana
    nieudane INTEGER NOT NULL DEFAULT 0,  -- nieudane kontrole z rzędu
    ostatni_wpis INTEGER          -- najnowszy wpis w serwisie według ostatniej udanej kontroli
);
CREATE TABLE IF NOT EXISTS kandydaci (  -- kandydaci na portale branżowe (D55), do zatwierdzenia przez użytkownika
    id INTEGER PRIMARY KEY,
    branza TEXT NOT NULL,         -- sekcja, do której trafi serwis po dodaniu
    host TEXT NOT NULL,           -- domena bez www: ten sam serwis w branży raz; odrzucony nie wraca
    ticker TEXT NOT NULL,         -- spółka, dla której szukano
    nazwa TEXT NOT NULL,
    strona TEXT NOT NULL,
    kanal TEXT,                   -- RSS; równy stronie = lista artykułów czytana z HTML (D102)
    skad TEXT NOT NULL,           -- „w danych: …” albo „<model> z sieci: opis”
    czas INTEGER NOT NULL,        -- szukanie i kontrola
    ile INTEGER, najnowszy INTEGER, robots TEXT, trafienia INTEGER,
    blad TEXT,                    -- wynik kontroli; NULL = przeszedł
    stan TEXT NOT NULL DEFAULT 'nowy',  -- nowy / dodany / odrzucony
    UNIQUE (branza, host)
);
CREATE TABLE IF NOT EXISTS szukania (  -- ostatnie szukanie portali dla spółki (D55)
    ticker TEXT NOT NULL, sposob TEXT NOT NULL, czas INTEGER NOT NULL, ile INTEGER NOT NULL, blad TEXT,
    PRIMARY KEY (ticker, sposob)
);
CREATE TABLE IF NOT EXISTS analizy (  -- pogłębiona analiza treści na żądanie (D48); ostatnia dla zakresu i modelu
    ticker TEXT NOT NULL, klucz TEXT NOT NULL,  -- klucz: „watek:<nazwa>” albo „wartosciowe”
    model TEXT NOT NULL, czas INTEGER NOT NULL, plik TEXT, ile INTEGER NOT NULL, blad TEXT,
    PRIMARY KEY (ticker, klucz, model)
);
CREATE TABLE IF NOT EXISTS wydarzenia (  -- ostatnie ułożenie wydarzeń spółki (D63)
    ticker TEXT PRIMARY KEY, czas INTEGER NOT NULL, model TEXT NOT NULL,
    siec INTEGER NOT NULL,        -- 1: wydarzenia o wysokim wpływie sprawdzone w sieci („Sprawdź w sieci”)
    zdarzenia TEXT NOT NULL,      -- JSON: nazwy zdarzeń na wejściu – nowe zdarzenia wartościowe uruchamiają ponowne ułożenie
    wynik TEXT NOT NULL           -- JSON: lista wydarzeń
);
CREATE TABLE IF NOT EXISTS streszczenia (  -- streszczenie raportu wynikowego i rozmowy o wynikach (D64)
    ticker TEXT NOT NULL, url TEXT NOT NULL,  -- url: adres raportu z listy Relacji inwestorskich
    rodzaj TEXT NOT NULL,         -- „raport” albo „rozmowa”
    czas INTEGER NOT NULL, model TEXT NOT NULL, wynik TEXT NOT NULL,  -- wynik: JSON streszczenia
    PRIMARY KEY (ticker, url, rodzaj)
);
CREATE TABLE IF NOT EXISTS archiwum (  -- artykuły spółki z kanałów (D65): kanały dają ok. 7 dni wstecz, miesiąc potrzebuje 30
    ticker TEXT NOT NULL, url TEXT NOT NULL,
    czas INTEGER NOT NULL,        -- publikacja (sekundy UTC)
    zapisano INTEGER NOT NULL,
    artykul TEXT NOT NULL,        -- JSON artykułu z kanału (tytuł, wydawca, typ…); ocena AI jest w tabeli oceny
    PRIMARY KEY (ticker, url)
);
CREATE TABLE IF NOT EXISTS podsumowania (  -- ostatnie podsumowanie spółki za okres z Wnioskami (D65)
    ticker TEXT NOT NULL, okres TEXT NOT NULL,  -- okres: d / t / m
    czas INTEGER NOT NULL, model TEXT NOT NULL,
    zdarzenia TEXT NOT NULL,      -- JSON: nazwy zdarzeń na wejściu – nowe zdarzenia = znacznik NIEAKTUALNE
    info TEXT NOT NULL,           -- JSON: wielkość wejścia i zmiana kursu (liczy skaner)
    wynik TEXT NOT NULL,          -- JSON: podsumowanie, najważniejsze punkty, Wnioski
    PRIMARY KEY (ticker, okres)
);
CREATE TABLE IF NOT EXISTS cele (  -- historia celu analityków (D128): jeden punkt na dzień otwarcia spółki
    ticker TEXT NOT NULL, dzien TEXT NOT NULL,  -- dzien: RRRR-MM-DD
    kurs REAL NOT NULL, cel REAL NOT NULL, cel_min REAL, cel_max REAL, liczba INTEGER, waluta TEXT,
    PRIMARY KEY (ticker, dzien)
);
"""


class Baza:
    def __init__(self, plik: Path):
        self.plik = Path(plik)
        self.plik.parent.mkdir(parents=True, exist_ok=True)
        with self._polacz() as p:
            p.executescript(SCHEMAT)
            kolumny = {r["name"] for r in p.execute("PRAGMA table_info(oceny)")}
            for k, typ in (("zdarzenie", "TEXT"), ("rekomendacja", "INTEGER"), ("waga", "TEXT"), ("powod", "TEXT")):  # sprzed D37, D46
                if k not in kolumny:
                    p.execute(f"ALTER TABLE oceny ADD COLUMN {k} {typ}")
            if "opis" not in {r["name"] for r in p.execute("PRAGMA table_info(serwisy)")}:  # krótki opis serwisu (AI)
                p.execute("ALTER TABLE serwisy ADD COLUMN opis TEXT")
            # branża bez numeru decyzji w nazwie (2026-12-04): „Polska – rynek (D21)” -> „Polska – rynek”
            p.execute("UPDATE serwisy SET branze = REPLACE(branze, '\"Polska – rynek (D21)\"', '\"Polska – rynek\"') "
                      "WHERE branze LIKE '%(D21)%'")
            p.execute("UPDATE kandydaci SET branza = 'Polska – rynek' WHERE branza = 'Polska – rynek (D21)'")
            # TrendForce (2026-12-05): martwy kanał RSS -> strona z listą artykułów; opis zostaje, kontrola od nowa
            if not p.execute("SELECT 1 FROM serwisy WHERE adres = ?", (TRENDFORCE_HTML,)).fetchone():
                p.execute("UPDATE serwisy SET adres = ?, html = 1, stan = 'aktywny', powod = NULL, nieudane = 0, blad = NULL, "
                          "kontrola = NULL, ostatni_wpis = NULL, stan_od = ? WHERE adres = ?",
                          (TRENDFORCE_HTML, int(time.time()), "https://www.trendforce.com/news/rss"))

    @contextmanager
    def _polacz(self):
        """Zatwierdza i zamyka (samo `with sqlite3.connect()` nie zamyka, a Windows trzyma wtedy plik)."""
        p = sqlite3.connect(self.plik, timeout=10)
        p.row_factory = sqlite3.Row
        try:
            with p:
                yield p
        finally:
            p.close()

    def zapisz(self, ticker: str, zrodlo: str, wynik: Notowanie | None, blad: str | None = None) -> None:
        teraz = int(time.time())
        with self._polacz() as p:
            if wynik is None:
                # nieudana próba nie kasuje ostatniego dobrego kursu - ten ma swój czas i znacznik wieku; stan rynku sprzed
                # błędu już nie obowiązuje: bez niego znacznik i zegar liczą się z godzin sesji (D100)
                p.execute("INSERT INTO notowania (ticker, zrodlo, pobrano, blad) VALUES (?, ?, ?, ?) "
                          "ON CONFLICT(ticker) DO UPDATE SET pobrano=excluded.pobrano, blad=excluded.blad, stan_rynku=NULL",
                          (ticker, zrodlo, teraz, blad or "brak danych"))
            else:
                p.execute("INSERT OR REPLACE INTO notowania VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)",
                          (ticker, zrodlo, wynik.cena, wynik.zmiana_proc, wynik.waluta, wynik.czas,
                           wynik.stan_rynku, teraz))

    def notowania(self) -> dict[str, dict]:
        with self._polacz() as p:
            return {r["ticker"]: dict(r) for r in p.execute("SELECT * FROM notowania")}

    def tlumaczenia(self, tytuly: list[str]) -> dict[str, dict]:
        """Tytuł -> {pl, model, czas} dla tytułów już przetłumaczonych."""
        wynik, tytuly = {}, list(dict.fromkeys(tytuly))
        with self._polacz() as p:
            for i in range(0, len(tytuly), 500):  # limit parametrów SQLite
                czesc = tytuly[i:i + 500]
                for r in p.execute(f"SELECT * FROM tlumaczenia WHERE oryginal IN ({','.join('?' * len(czesc))})", czesc):
                    wynik[r["oryginal"]] = {"pl": r["pl"], "model": r["model"], "czas": r["czas"]}
        return wynik

    def zapisz_tlumaczenia(self, pary: dict[str, str], model: str) -> None:
        teraz = int(time.time())
        with self._polacz() as p:
            p.executemany("INSERT OR REPLACE INTO tlumaczenia VALUES (?, ?, ?, ?)", [(o, t, model, teraz) for o, t in pary.items()])

    def oceny(self, ticker: str, tytuly: list[str]) -> dict[str, dict]:
        """Tytuł -> {dotyczy, zdarzenie, rekomendacja, waga, powod} dla spółki; oceny sprzed D37 (bez zdarzenia) pomija;
        waga None = ocena sprzed D46 - do powtórzenia, ale do tego czasu reszta oceny działa."""
        wynik, tytuly = {}, list(dict.fromkeys(tytuly))
        with self._polacz() as p:
            for i in range(0, len(tytuly), 500):
                czesc = tytuly[i:i + 500]
                for r in p.execute("SELECT oryginal, dotyczy, zdarzenie, rekomendacja, waga, powod FROM oceny WHERE ticker = ? "
                                   f"AND zdarzenie IS NOT NULL AND oryginal IN ({','.join('?' * len(czesc))})", [ticker, *czesc]):
                    wynik[r["oryginal"]] = {"dotyczy": r["dotyczy"], "zdarzenie": r["zdarzenie"], "rekomendacja": bool(r["rekomendacja"]),
                                            "waga": r["waga"], "powod": r["powod"]}
        return wynik

    def zdarzenia(self, ticker: str, od: int, limit: int = 200) -> list[str]:
        """Nazwy zdarzeń spółki z ocen od chwili `od`, najnowsze pierwsze - AI dopisuje do nich nowe artykuły (D37)."""
        with self._polacz() as p:
            return [r[0] for r in p.execute("SELECT zdarzenie FROM oceny WHERE ticker = ? AND czas >= ? AND zdarzenie IS NOT NULL "
                                            "GROUP BY zdarzenie ORDER BY MAX(czas) DESC LIMIT ?", (ticker, od, limit))]

    def zapisz_oceny(self, ticker: str, wyniki: dict[str, dict], model: str) -> None:
        teraz = int(time.time())
        with self._polacz() as p:
            p.executemany("INSERT OR REPLACE INTO oceny (ticker, oryginal, dotyczy, model, czas, zdarzenie, rekomendacja, waga, powod) "
                          "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                          [(ticker, o, w["dotyczy"], model, teraz, w["zdarzenie"], int(w["rekomendacja"]), w.get("waga"), w.get("powod"))
                           for o, w in wyniki.items()])

    def watki(self, ticker: str, zdarzenia: list[str]) -> dict[str, str]:
        """Zdarzenie -> wątek dla spółki (D44)."""
        wynik, zdarzenia = {}, list(dict.fromkeys(zdarzenia))
        with self._polacz() as p:
            for i in range(0, len(zdarzenia), 500):
                czesc = zdarzenia[i:i + 500]
                for r in p.execute(f"SELECT zdarzenie, watek FROM watki WHERE ticker = ? AND zdarzenie IN ({','.join('?' * len(czesc))})",
                                   [ticker, *czesc]):
                    wynik[r["zdarzenie"]] = r["watek"]
        return wynik

    def zdarzenia_bez_watku(self, ticker: str, od: int) -> list[tuple[str, int]]:
        """(zdarzenie, liczba artykułów) ocenione od chwili `od`, jeszcze bez wątku, najnowsze pierwsze; bez zdarzeń,
        których wszystkie artykuły są według AI nie o tej spółce (D44)."""
        with self._polacz() as p:
            return [(r[0], r[1]) for r in p.execute(
                "SELECT o.zdarzenie, COUNT(*) FROM oceny o LEFT JOIN watki w ON w.ticker = o.ticker AND w.zdarzenie = o.zdarzenie "
                "WHERE o.ticker = ? AND o.czas >= ? AND o.zdarzenie IS NOT NULL AND w.watek IS NULL "
                "GROUP BY o.zdarzenie HAVING SUM(o.dotyczy != 'inny') > 0 ORDER BY MAX(o.czas) DESC", (ticker, od))]

    def nazwy_watkow(self, ticker: str, od: int, limit: int = 100) -> list[str]:
        """Wątki spółki przypisane od chwili `od`, najnowsze pierwsze - AI dopisuje do nich nowe zdarzenia (D44)."""
        with self._polacz() as p:
            return [r[0] for r in p.execute("SELECT watek FROM watki WHERE ticker = ? AND czas >= ? GROUP BY watek "
                                            "ORDER BY MAX(czas) DESC LIMIT ?", (ticker, od, limit))]

    def zapisz_watki(self, ticker: str, pary: dict[str, str], model: str) -> None:
        teraz = int(time.time())
        with self._polacz() as p:
            p.executemany("INSERT OR REPLACE INTO watki VALUES (?, ?, ?, ?, ?)", [(ticker, z, w, model, teraz) for z, w in pary.items()])

    def uzupelnij_serwisy(self, serwisy: list[dict], skad: str = "") -> int:
        """Lista startowa bazy źródeł (D50, D51) przy każdym starcie: dodaje brakujące adresy i dopisuje brakujące branże
        do istniejących; stanu, archiwum i wyników kontroli nie rusza. Zwraca liczbę dodanych serwisów."""
        teraz, dodane = int(time.time()), 0
        with self._polacz() as p:
            branze = {r[0]: (r[1], json.loads(r[2])) for r in p.execute("SELECT adres, id, branze FROM serwisy")}
            for s in serwisy:
                if s["adres"] not in branze:
                    p.execute("INSERT INTO serwisy (nazwa, adres, html, branze, skad, dodano, platny, powod, stan_od) "
                              "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                              (s["nazwa"], s["adres"], int(s["html"]), json.dumps(s["branze"], ensure_ascii=False),
                               s.get("skad") or skad, teraz, int(s["platny"]), s.get("powod"), teraz))
                    dodane += 1
                    continue
                id_, stare = branze[s["adres"]]
                if nowe := [x for x in s["branze"] if x not in stare]:
                    p.execute("UPDATE serwisy SET branze = ? WHERE id = ?", (json.dumps(stare + nowe, ensure_ascii=False), id_))
        return dodane

    def polacz_branze(self, polaczone: dict[str, str]) -> int:
        """D88: sekcje z `polaczone` zamienione na nowe w serwisach i kandydatach, bez powtórek; po pierwszym razie
        nie zmienia nic. Zwraca liczbę zmienionych serwisów."""
        zmienione = 0
        with self._polacz() as p:
            for id_, branze in p.execute("SELECT id, branze FROM serwisy").fetchall():
                stare = json.loads(branze)
                if any(x in polaczone for x in stare):
                    nowe = list(dict.fromkeys(polaczone.get(x, x) for x in stare))
                    p.execute("UPDATE serwisy SET branze = ? WHERE id = ?", (json.dumps(nowe, ensure_ascii=False), id_))
                    zmienione += 1
            for stara, nowa in polaczone.items():  # OR IGNORE: ten sam host już czeka w nowej sekcji
                p.execute("UPDATE OR IGNORE kandydaci SET branza = ? WHERE branza = ?", (nowa, stara))
        return zmienione

    def serwisy(self) -> list[dict]:
        with self._polacz() as p:
            return [{**dict(r), "branze": json.loads(r["branze"]), "html": bool(r["html"]), "platny": bool(r["platny"])}
                    for r in p.execute("SELECT * FROM serwisy ORDER BY nazwa COLLATE NOCASE")]

    def serwisy_dla(self, sekcje: list[str]) -> list[tuple[str, str, str, bool]]:
        """(sekcja, nazwa, adres, html) aktywnych, bezpłatnych serwisów z branż spółki; sekcja = pierwsza wspólna."""
        return [(next(b for b in sekcje if b in s["branze"]), s["nazwa"], s["adres"], s["html"]) for s in self.serwisy()
                if s["stan"] == "aktywny" and not s["platny"] and set(sekcje) & set(s["branze"])]

    def zapisz_kontrole(self, id_: int, teraz: int, blad: str | None, nieudane: int, ostatni_wpis: int | None,
                        archiwum: str | None) -> None:
        """Wynik kontroli (D50); archiwum = powód przeniesienia do archiwum albo None."""
        with self._polacz() as p:
            p.execute("UPDATE serwisy SET kontrola = ?, blad = ?, nieudane = ?, ostatni_wpis = ? WHERE id = ?",
                      (teraz, blad, nieudane, ostatni_wpis, id_))
            if archiwum:
                p.execute("UPDATE serwisy SET stan = 'archiwum', powod = ?, stan_od = ? WHERE id = ?", (archiwum, teraz, id_))

    def zapisz_kandydatow(self, ticker: str, lista: list[dict], teraz: int) -> None:
        """Nowi kandydaci (D55), w branży kandydata (D102); ponowne szukanie odświeża tylko tych, którzy czekają na decyzję,
        i przenosi ich do nowo ustalonej branży (D110)."""
        with self._polacz() as p:
            p.executemany("DELETE FROM kandydaci WHERE host = ? AND ticker = ? AND branza <> ? AND stan = 'nowy'",
                          [(k["host"], ticker, k["branza"]) for k in lista])
            p.executemany(
                "INSERT INTO kandydaci (branza, host, ticker, nazwa, strona, kanal, skad, czas, ile, najnowszy, robots, trafienia, blad) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (branza, host) DO UPDATE SET kanal = excluded.kanal, "
                "skad = excluded.skad, czas = excluded.czas, ile = excluded.ile, najnowszy = excluded.najnowszy, robots = excluded.robots, "
                "trafienia = excluded.trafienia, blad = excluded.blad WHERE kandydaci.stan = 'nowy'",
                [(k["branza"], k["host"], ticker, k["nazwa"], k["strona"], k.get("kanal"), k["skad"], teraz, k.get("ile"),
                  k.get("najnowszy"), k.get("robots"), k.get("trafienia"), k.get("blad")) for k in lista])

    def kandydaci(self, stan: str | None = "nowy") -> list[dict]:
        with self._polacz() as p:
            return [dict(r) for r in p.execute("SELECT * FROM kandydaci WHERE ? IS NULL OR stan = ? ORDER BY czas DESC, id",
                                               (stan, stan))]

    def zamknij_kandydatow(self, hosty: set[str]) -> None:
        """Kandydat z serwisu, który wszedł do listy startowej, nie czeka już na decyzję (D109)."""
        with self._polacz() as p:
            p.executemany("UPDATE kandydaci SET stan = 'dodany' WHERE host = ? AND stan = 'nowy'", [(h,) for h in hosty])

    def zdecyduj_kandydat(self, id_: int, stan: str) -> dict | None:
        """nowy -> dodany / odrzucony; zwraca kandydata albo None, gdy nie czekał na decyzję."""
        with self._polacz() as p:
            if p.execute("UPDATE kandydaci SET stan = ? WHERE id = ? AND stan = 'nowy'", (stan, id_)).rowcount != 1:
                return None
            return dict(p.execute("SELECT * FROM kandydaci WHERE id = ?", (id_,)).fetchone())

    def zapisz_szukanie(self, ticker: str, sposob: str, czas: int, ile: int, blad: str | None) -> None:
        with self._polacz() as p:
            p.execute("INSERT OR REPLACE INTO szukania VALUES (?, ?, ?, ?, ?)", (ticker, sposob, czas, ile, blad))

    def szukania(self, ticker: str) -> dict[str, dict]:
        with self._polacz() as p:
            return {r["sposob"]: dict(r) for r in p.execute("SELECT * FROM szukania WHERE ticker = ?", (ticker,))}

    def zapisz_analize(self, ticker: str, klucz: str, model: str, czas: int, plik: str | None, ile: int, blad: str | None) -> None:
        """Nieudana analiza (plik None) zostawia plik poprzedniego raportu (D99)."""
        with self._polacz() as p:
            p.execute("INSERT INTO analizy VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (ticker, klucz, model) DO UPDATE SET "
                      "czas = excluded.czas, plik = COALESCE(excluded.plik, plik), ile = excluded.ile, blad = excluded.blad", (ticker, klucz, model, czas, plik, ile, blad))

    def analizy(self, ticker: str) -> list[dict]:
        """Ostatnie analizy spółki, najnowsze pierwsze."""
        with self._polacz() as p:
            return [dict(r) for r in p.execute("SELECT * FROM analizy WHERE ticker = ? ORDER BY czas DESC", (ticker,))]

    def zapisz_wydarzenia(self, ticker: str, czas: int, model: str, siec: bool, zdarzenia: list[str], wynik: list[dict]) -> None:
        with self._polacz() as p:
            p.execute("INSERT OR REPLACE INTO wydarzenia VALUES (?, ?, ?, ?, ?, ?)", (ticker, czas, model, int(siec),
                      json.dumps(zdarzenia, ensure_ascii=False), json.dumps(wynik, ensure_ascii=False)))

    def wydarzenia(self, ticker: str) -> dict | None:
        """Ostatnie ułożenie wydarzeń spółki albo None."""
        with self._polacz() as p:
            r = p.execute("SELECT * FROM wydarzenia WHERE ticker = ?", (ticker,)).fetchone()
        return r and {**dict(r), "siec": bool(r["siec"]), "zdarzenia": json.loads(r["zdarzenia"]), "wynik": json.loads(r["wynik"])}

    def zapisz_streszczenie(self, ticker: str, url: str, rodzaj: str, czas: int, model: str, wynik: dict) -> None:
        with self._polacz() as p:
            p.execute("INSERT OR REPLACE INTO streszczenia VALUES (?, ?, ?, ?, ?, ?)",
                      (ticker, url, rodzaj, czas, model, json.dumps(wynik, ensure_ascii=False)))

    def streszczenia(self, ticker: str) -> dict[str, dict[str, dict]]:
        """url -> rodzaj -> {czas, model, wynik}."""
        wynik: dict[str, dict[str, dict]] = {}
        with self._polacz() as p:
            for r in p.execute("SELECT * FROM streszczenia WHERE ticker = ?", (ticker,)):
                wynik.setdefault(r["url"], {})[r["rodzaj"]] = {"czas": r["czas"], "model": r["model"], "wynik": json.loads(r["wynik"])}
        return wynik

    def archiwizuj(self, ticker: str, artykuly: list[dict], teraz: int, przechowywanie: int) -> None:
        """Nowe artykuły z datą do archiwum (istniejące bez zmian); starsze niż przechowywanie – usuwane."""
        with self._polacz() as p:
            p.executemany("INSERT OR IGNORE INTO archiwum VALUES (?, ?, ?, ?, ?)",
                          [(ticker, a["url"], a["czas"], teraz, json.dumps(a, ensure_ascii=False)) for a in artykuly
                           if a.get("url") and a.get("czas") and teraz - a["czas"] <= przechowywanie])
            p.execute("DELETE FROM archiwum WHERE czas < ?", (teraz - przechowywanie,))

    def archiwum(self, ticker: str, od: int) -> tuple[list[dict], int | None]:
        """(artykuły opublikowane od `od`, czas pierwszego zapisu w archiwum spółki albo None)."""
        with self._polacz() as p:
            lista = [json.loads(r["artykul"]) for r in p.execute(
                "SELECT artykul FROM archiwum WHERE ticker = ? AND czas >= ? ORDER BY czas DESC", (ticker, od))]
            pierwszy = p.execute("SELECT MIN(zapisano) FROM archiwum WHERE ticker = ?", (ticker,)).fetchone()[0]
        return lista, pierwszy

    def zapisz_cel(self, ticker: str, dzien: str, kurs: float, cel: float, cel_min: float | None, cel_max: float | None,
                   liczba: int | None, waluta: str | None) -> None:
        with self._polacz() as p:
            p.execute("INSERT OR REPLACE INTO cele VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                      (ticker, dzien, kurs, cel, cel_min, cel_max, liczba, waluta))

    def historia_celu(self, ticker: str, waluta: str | None) -> list[dict]:
        with self._polacz() as p:
            return [dict(r) for r in p.execute("SELECT dzien, kurs, cel, cel_min, cel_max, liczba FROM cele "
                                               "WHERE ticker = ? AND waluta IS ? ORDER BY dzien", (ticker, waluta))]

    def zapisz_podsumowanie(self, ticker: str, okres: str, czas: int, model: str, zdarzenia: list[str], info: dict,
                            wynik: dict) -> None:
        with self._polacz() as p:
            p.execute("INSERT OR REPLACE INTO podsumowania VALUES (?, ?, ?, ?, ?, ?, ?)",
                      (ticker, okres, czas, model, json.dumps(zdarzenia, ensure_ascii=False), json.dumps(info, ensure_ascii=False),
                       json.dumps(wynik, ensure_ascii=False)))

    def podsumowanie(self, ticker: str, okres: str) -> dict | None:
        with self._polacz() as p:
            r = p.execute("SELECT * FROM podsumowania WHERE ticker = ? AND okres = ?", (ticker, okres)).fetchone()
        return r and {**dict(r), **{k: json.loads(r[k]) for k in ("zdarzenia", "info", "wynik")}}

    def zapisz_opisy(self, opisy: dict[str, str]) -> None:
        """adres serwisu -> krótki opis (Haiku z siecią)."""
        with self._polacz() as p:
            p.executemany("UPDATE serwisy SET opis = ? WHERE adres = ?", [(o, a) for a, o in opisy.items()])

    def przywroc_serwis(self, id_: int) -> bool:
        """Z archiwum do aktywnych; kontrola od zera przy najbliższym przebiegu."""
        with self._polacz() as p:
            return p.execute("UPDATE serwisy SET stan = 'aktywny', powod = NULL, stan_od = ?, nieudane = 0, blad = NULL, "
                             "kontrola = NULL WHERE id = ? AND stan = 'archiwum'", (int(time.time()), id_)).rowcount == 1
