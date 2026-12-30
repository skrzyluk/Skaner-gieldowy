"""Serwer: straż hosta, /api/stan na syntetycznym wyciągu i podstawionym źródle kursów (bez sieci)."""
import json
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app as aplikacja
from tests.test_portfel import POZYCJE, _wyciag
from zrodla.yahoo import Notowanie, z_info

PORT = 8010
HOST = {"host": f"127.0.0.1:{PORT}"}


@pytest.fixture
def klient(tmp_path):
    folder = tmp_path / "wyciagi"
    folder.mkdir()
    _wyciag(folder / "w.xlsx", POZYCJE)
    dane = tmp_path / "dane"
    dane.mkdir()
    (dane / "ustawienia.json").write_text(json.dumps({"folder_wyciagow": str(folder)}), encoding="utf-8")
    teraz = int(time.time())

    def pobierz(symbole):
        # AAA: świeży kurs; BBB.WA: błąd sieci; CCC.L: kurs sprzed godziny w trakcie sesji
        wynik = {"AAA": Notowanie(10.5, 1.25, "USD", teraz - 60, "REGULAR"),
                 "BBB.WA": ConnectionError("brak sieci"),
                 "CCC.L": Notowanie(1812.4, -0.5, "GBp", teraz - 3600, "REGULAR")}
        return {s: wynik.get(s) for s in symbole}

    app = aplikacja.utworz(dane, PORT, pobierz)
    app.state.odswiezacz.odswiez()
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        yield k


def test_straz_hosta(klient):
    assert klient.get("/api/stan", headers={"host": "zly.example:8010"}).status_code == 400
    assert klient.get("/api/stan", headers={**HOST, "origin": "http://zly.example"}).status_code == 403
    assert klient.post("/api/odswiez", headers=HOST).status_code == 403
    assert klient.post("/api/odswiez", headers={**HOST, "x-skaner": "1"}).status_code == 200
    # GET z obcej strony (obrazek, fetch bez CORS) - bez Origin, ale z Sec-Fetch-Site
    assert klient.get("/api/stan", headers={**HOST, "sec-fetch-site": "cross-site"}).status_code == 403
    assert klient.get("/api/stan", headers={**HOST, "sec-fetch-site": "same-origin"}).status_code == 200
    assert klient.get("/api/wiadomosci", params={"ticker": "../x"}, headers=HOST).status_code == 400


def test_stan_portfela_i_kursow(klient):
    s = klient.get("/api/stan", headers=HOST).json()
    assert s["blad_portfela"] is None
    assert s["portfel"]["plik"] == "w.xlsx"  # tylko nazwa, bez ścieżki
    assert set(s["modele"]) == {"ocena", "portale", "wydarzenia", "raporty", "podsumowania", "analiza_sonnet", "analiza_opus",
                                "analiza_sol", "analiza_astra"}  # nazwy modeli AI do dymków
    poz = {p["ticker"]: p for p in s["portfel"]["pozycje"]}
    assert set(poz) == {"AAA.US", "BBB.PL", "CCC.UK"}
    assert poz["AAA.US"]["kurs"]["cena"] == 10.5 and poz["AAA.US"]["kurs"]["stary"] is False
    assert poz["AAA.US"]["zrodlo"] == "Yahoo Finance" and poz["AAA.US"]["pobrano"]
    assert poz["BBB.PL"]["kurs"] is None and "ConnectionError" in poz["BBB.PL"]["blad"]
    assert poz["CCC.UK"]["kurs"]["stary"] is True
    assert [z["id"] for z in s["zegary"]] == ["ny", "wa", "hk", "lo"]


def test_blad_nie_kasuje_ostatniego_kursu(tmp_path):
    from baza import Baza
    b = Baza(tmp_path / "s.db")
    b.zapisz("AAA.US", "Yahoo Finance", Notowanie(10.0, 1.0, "USD", 100, "CLOSED"))
    b.zapisz("AAA.US", "Yahoo Finance", None, "błąd: Timeout")
    n = b.notowania()["AAA.US"]
    assert n["cena"] == 10.0 and n["czas"] == 100 and n["blad"] == "błąd: Timeout"
    # D100: „CLOSED” sprzed błędu nie ukrywa, że w czasie sesji kurs jest wczorajszy (wtorek, 10:30 w Nowym Jorku)
    w_sesji = datetime(2026, 12, 15, 15, 30, tzinfo=timezone.utc).timestamp()
    assert n["stan_rynku"] is None and aplikacja.stary_kurs(n, w_sesji) is True


def test_brak_folderu_wyciagow(tmp_path):
    app = aplikacja.utworz(tmp_path, PORT, lambda s: {})
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        s = k.get("/api/stan", headers=HOST).json()
    assert s["portfel"] is None and "folder_wyciagow" in s["blad_portfela"]


def test_stary_tylko_w_sesji():
    teraz = time.time()
    assert aplikacja.stary_kurs({"ticker": "A.US", "czas": teraz - 3600, "stan_rynku": "CLOSED"}, teraz) is False
    assert aplikacja.stary_kurs({"ticker": "A.US", "czas": teraz - 3600, "stan_rynku": "REGULAR"}, teraz) is True
    assert aplikacja.stary_kurs({"ticker": "A.US", "czas": teraz - 600, "stan_rynku": "REGULAR"}, teraz) is False
    # „REGULAR” z 15:55 w Nowym Jorku nie obowiązuje o 16:15: sesja według godzin już zamknięta (środa)
    po_zamknieciu = datetime(2026, 12, 16, 21, 15, tzinfo=timezone.utc).timestamp()
    n = {"ticker": "A.US", "czas": po_zamknieciu - 1260, "stan_rynku": "REGULAR", "pobrano": po_zamknieciu - 1260}
    assert aplikacja.stary_kurs(n, po_zamknieciu) is False
    assert aplikacja.stary_kurs({**n, "pobrano": po_zamknieciu - 60}, po_zamknieciu) is True  # świeży stan od Yahoo wygrywa


def test_z_info_bez_ceny_lub_czasu():
    assert z_info({"regularMarketPrice": 1.0}) is None
    assert z_info({"regularMarketTime": 1}) is None
    n = z_info({"regularMarketPrice": 2, "regularMarketTime": 5, "currency": "PLN", "marketState": "REGULAR"})
    assert n == Notowanie(2.0, None, "PLN", 5, "REGULAR")


def test_wykres_limity_i_pamiec(tmp_path):
    wywolania = []

    def historia(symbol, interwal, zakres):
        wywolania.append((symbol, interwal, zakres))
        return [{"t": 1, "o": 1.0, "h": 2.0, "l": 0.5, "c": 1.5, "v": 10.0}]

    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, historia)
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        d = k.get("/api/wykres", params={"ticker": "PKO.PL", "interwal": "1h", "zakres": "5d"}, headers=HOST).json()
        assert d["symbol"] == "PKO.WA" and d["zrodlo"] == "Yahoo Finance" and len(d["swiece"]) == 1
        k.get("/api/wykres", params={"ticker": "PKO.PL", "interwal": "1h", "zakres": "5d"}, headers=HOST)
        assert wywolania == [("PKO.WA", "1h", "5d")]  # drugie żądanie z pamięci
        # świece 1 min Yahoo daje tylko z 7 dni
        assert k.get("/api/wykres", params={"ticker": "PKO.PL", "interwal": "1m", "zakres": "1mo"}, headers=HOST).status_code == 400
        assert k.get("/api/wykres", params={"ticker": "abc"}, headers=HOST).status_code == 400  # zły symbol: 400, nie 500
        assert k.get("/api/spolka", params={"ticker": "abc"}, headers=HOST).status_code == 400


def test_wykres_blad_zrodla(tmp_path):
    def historia(*_):
        raise TimeoutError

    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, historia)
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        r = k.get("/api/wykres", params={"ticker": "AMD.US"}, headers=HOST)
    assert r.status_code == 502 and r.json()["detail"] == "Brak danych z Yahoo Finance: TimeoutError"


def test_wylaczone_yahoo_jawny_powod(tmp_path):
    """D30, D100: zakładki z Yahoo podają „wyłączone w Ustawieniach”, nie nazwę wyjątku."""
    (tmp_path / "ustawienia.json").write_text(json.dumps({"wylaczone_zrodla": ["yahoo"]}), encoding="utf-8")
    with TestClient(aplikacja.utworz(tmp_path, PORT, lambda s: {}), base_url=f"http://127.0.0.1:{PORT}") as k:
        for trasa in ("wykres", "spolka", "kalendarz", "projekcje", "jakosc", "fundamenty"):
            r = k.get(f"/api/{trasa}", params={"ticker": "AMD.US"}, headers=HOST)
            assert r.json()["detail"] == "Brak danych z Yahoo Finance: wyłączone w Ustawieniach", trasa


def test_wiadomosci_bez_sieci_nie_zostaja_w_pamieci(tmp_path):
    """D100: gdy zawiodły wszystkie kanały, następne otwarcie próbuje ponownie; udane pobranie zostaje na 30 min."""
    wyniki = [([], [{"kanal": "Yahoo Finance", "ile": 0, "blad": "ConnectError"}]), ([], [{"kanal": "Yahoo Finance", "ile": 0, "blad": None}])]
    wywolania = []

    def zbierz(*a):
        wywolania.append(a)
        return wyniki[min(len(wywolania), 2) - 1]

    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, None, None, None, zbierz,
                           pobierz_klasyfikacje=lambda s: {"typ": "EQUITY", "branza": "Semiconductors"})
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        bledy = [k.get("/api/wiadomosci", params={"ticker": "INTC.US"}, headers=HOST).json()["kanaly"][0]["blad"] for _ in range(3)]
    assert bledy == ["ConnectError", None, None] and len(wywolania) == 2


def test_zakoncz_przerywa_claude(tmp_path, monkeypatch):
    """D100: zamknięcie aplikacji kończy działające claude.exe i nie pozwala uruchomić następnego (np. kolejnej paczki)."""
    import ai
    monkeypatch.setattr(ai, "_zamykanie", threading.Event())
    polecenie = [sys.executable, "-c", "import time; time.sleep(60)"]  # atrapa: bez modelu
    wynik = []
    w = threading.Thread(target=lambda: wynik.append(ai._uruchom(polecenie, "", tmp_path, 60)), daemon=True)
    w.start()
    while not ai._procesy:
        time.sleep(0.01)
    ai.zakoncz()
    w.join(10)
    assert wynik and wynik[0][0] != 0 and not ai._procesy
    with pytest.raises(LookupError, match="zamykanie"):
        ai._uruchom(polecenie, "", tmp_path, 60)


def test_uruchom_wynik_i_limit_czasu(tmp_path):
    import ai
    echo = [sys.executable, "-X", "utf8", "-c", "import sys; print(sys.stdin.read())"]
    assert ai._uruchom(echo, "zażółć", tmp_path, 30) == (0, "zażółć\n")
    with pytest.raises(subprocess.TimeoutExpired):
        ai._uruchom([sys.executable, "-c", "import time; time.sleep(60)"], "", tmp_path, 1)
    assert not ai._procesy


def test_spolka_nan_i_eps_tylko_usa(tmp_path):
    def profil(symbol):
        return {"karty": {"cz_ttm": float("nan")}, "eps": [], "konsensus": {}}

    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, None, profil, lambda s: {"epsGrowth5Y": 12.5})
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        pl = k.get("/api/spolka", params={"ticker": "PKO.PL"}, headers=HOST).json()
        us = k.get("/api/spolka", params={"ticker": "AMD.US"}, headers=HOST).json()
    assert pl["karty"]["cz_ttm"] is None  # NaN z pandas jako jawny brak
    assert pl["karty"]["eps_wzrost_5l"]["wartosc_proc"] is None and "tylko spółki z USA" in pl["karty"]["eps_wzrost_5l"]["blad"]
    assert us["karty"]["eps_wzrost_5l"] == {"wartosc_proc": 12.5, "zrodlo": "Finnhub", "blad": None}


def test_szukaj_obserwowane_i_przegladane(tmp_path):
    def szukaj(fraza):
        return [{"symbol": "CDR.WA", "nazwa": "CD Projekt", "gielda": "Warsaw", "gielda_yahoo": "WSE", "kategoria": "STOCK"},
                {"symbol": "AMD.TO", "nazwa": "AMD CDR", "gielda": "Toronto", "gielda_yahoo": "TOR", "kategoria": "STOCK"}]

    def pobierz(symbole):
        return {s: Notowanie(100.0, 1.0, "PLN", int(time.time()), "REGULAR") for s in symbole}

    app = aplikacja.utworz(tmp_path, PORT, pobierz, None, None, None, None, szukaj, pobierz_spolki_gpw=lambda: [])
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        w = k.get("/api/szukaj", params={"q": "CD Projekt"}, headers=HOST).json()["wyniki"]
        assert [x["ticker"] for x in w] == ["CDR.PL", None]  # Toronto nieobsługiwane
        zapis = {**HOST, "x-skaner": "1"}
        assert k.post("/api/otworz", json={"ticker": "CDR.PL", "nazwa": "CD Projekt"}, headers=zapis).status_code == 200
        s = k.get("/api/stan", headers=HOST).json()
        assert [x["ticker"] for x in s["przegladane"]] == ["CDR.PL"] and s["przegladane"][0]["kurs"]["cena"] == 100.0
        k.post("/api/obserwowane", json={"ticker": "CDR.PL", "nazwa": "CD Projekt"}, headers=zapis)
        s = k.get("/api/stan", headers=HOST).json()
        assert s["przegladane"] == [] and [x["ticker"] for x in s["obserwowane"]] == ["CDR.PL"]
        k.post("/api/obserwowane", json={"ticker": "CDR.PL", "usun": True}, headers=zapis)
        assert k.get("/api/stan", headers=HOST).json()["obserwowane"] == []
        # granica zaufania: zły symbol
        assert k.post("/api/otworz", json={"ticker": "../x", "nazwa": "x"}, headers=zapis).status_code == 400
        assert k.post("/api/otworz", json={"ticker": "ABC.XX", "nazwa": "x"}, headers=zapis).status_code == 400


def test_przegladane_zapamietane(tmp_path):
    """D97: 10 ostatnio otwartych spółek z wyszukiwarki przetrwa ponowne uruchomienie; ponowne otwarcie odnawia miejsce."""
    zapis = {**HOST, "x-skaner": "1"}

    def klient_():
        return TestClient(aplikacja.utworz(tmp_path, PORT, lambda s: {}), base_url=f"http://127.0.0.1:{PORT}")

    with klient_() as k:
        for t in [*(f"A{i}.US" for i in range(10)), "A0.US", "B.US"]:  # A0 otwarta ponownie, więc wypada A1
            k.post("/api/otworz", json={"ticker": t, "nazwa": f"Firma {t}"}, headers=zapis)
    with klient_() as k:
        s = k.get("/api/stan", headers=HOST).json()["przegladane"]
        assert [x["ticker"] for x in s] == [*(f"A{i}.US" for i in range(2, 10)), "A0.US", "B.US"] and s[-1]["nazwa"] == "Firma B.US"
        k.post("/api/obserwowane", json={"ticker": "B.US", "nazwa": "x"}, headers=zapis)
    with klient_() as k:
        s = k.get("/api/stan", headers=HOST).json()
        assert "B.US" not in [x["ticker"] for x in s["przegladane"]] and [x["nazwa"] for x in s["obserwowane"]] == ["Firma B.US"]


def test_uszkodzone_przegladane_nie_blokuja_startu(tmp_path):
    """D97: pusty, uszkodzony albo obcy plik listy z wyszukiwarki – start z pustą listą, a nowa spółka się zapisuje."""
    plik = tmp_path / "przegladane.json"
    for tresc in (b"", b"\x00" * 40, b"\xff\xfe", b'[{"nazwa": "bez symbolu"}]', b"5"):
        plik.write_bytes(tresc)
        with TestClient(aplikacja.utworz(tmp_path, PORT, lambda s: {}), base_url=f"http://127.0.0.1:{PORT}") as k:
            assert k.get("/api/stan", headers=HOST).json()["przegladane"] == []
            k.post("/api/otworz", json={"ticker": "A.US", "nazwa": "A"}, headers={**HOST, "x-skaner": "1"}).raise_for_status()
        assert json.loads(plik.read_text(encoding="utf-8"))[0]["ticker"] == "A.US"


def test_uszkodzone_obserwowane_jawny_blad_bez_zapisu(tmp_path):
    """D23: nieczytelna lista obserwowanych – reszta aplikacji działa, błąd jest jawny, a pliku nic nie nadpisuje."""
    plik = tmp_path / "obserwowane.json"
    with TestClient(aplikacja.utworz(tmp_path, PORT, lambda s: {}), base_url=f"http://127.0.0.1:{PORT}") as k:
        for tresc in (b"", b"\x00" * 40, b'[{"nazwa": "bez symbolu"}]'):
            plik.write_bytes(tresc)
            s = k.get("/api/stan", headers=HOST).json()
            assert "obserwowane.json" in s["blad_obserwowanych"] and s["obserwowane"] == [] and s["rynki"]
            for usun in (False, True):
                r = k.post("/api/obserwowane", json={"ticker": "A.US", "nazwa": "A", "usun": usun}, headers={**HOST, "x-skaner": "1"})
                assert r.status_code == 409 and plik.read_bytes() == tresc
        plik.unlink()
        assert k.get("/api/stan", headers=HOST).json()["blad_obserwowanych"] is None


def test_raporty_i_kalendarz(tmp_path):
    wywolania = []

    def raporty(gielda, symbol, usa, ua):
        wywolania.append((gielda, symbol, usa, ua))
        if symbol == "ZLY":
            raise TimeoutError
        return {"zrodlo": "Bankier.pl", "raporty": [{"tytul": "Wyniki finansowe QSr 3/2026"}], "blad": None}

    def kal(symbol):
        return {"waluta": "PLN", "wyniki": [], "dywidendy": [{"czas": 0, "data": "2025-09-24", "kwota": float("nan")}],
                "nastepne_wyniki": {"daty": [], "szacowana": None, "eps_sr": None, "eps_min": None, "eps_max": None, "przychody_sr": None},
                "dywidenda": {"ex": None, "wyplata": None, "stopa_proc": None, "wyplata_z_zysku_proc": None}}

    (tmp_path / "ustawienia.json").write_text(json.dumps({"sec_user_agent": "Test test@example.com"}), encoding="utf-8")
    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, None, None, None, None, None, raporty, kal)
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        r = k.get("/api/raporty", params={"ticker": "PKO.PL"}, headers=HOST).json()
        assert r["raporty"][0]["tytul"].startswith("Wyniki") and r["pobrano"]
        k.get("/api/raporty", params={"ticker": "PKO.PL"}, headers=HOST)
        k.get("/api/raporty", params={"ticker": "AMD.US"}, headers=HOST)
        assert wywolania == [("PL", "PKO", None, "Test test@example.com"), ("US", "AMD", "AMD", "Test test@example.com")]
        z = k.get("/api/raporty", params={"ticker": "ZLY.PL"}, headers=HOST).json()
        assert z["raporty"] == [] and z["blad"] == "błąd: TimeoutError" and z["zrodlo"] == "Bankier.pl"
        assert k.get("/api/raporty", params={"ticker": "../x"}, headers=HOST).status_code == 400
        c = k.get("/api/kalendarz", params={"ticker": "PKO.PL"}, headers=HOST).json()
        assert c["dywidendy"][0]["kwota"] is None and c["nadchodzace"] == [] and c["zrodlo"] == "Yahoo Finance"


def test_projekcje_fundamenty_konkurencja(tmp_path):
    wywolania = []

    def proj(symbol):
        wywolania.append(("proj", symbol))
        return {"waluta": "USD", "cel": {"sredni": float("nan")}, "rozklad": [], "zmiany": [], "prognozy": []}

    def trend(symbol):
        raise LookupError("brak klucza Finnhub")

    def porown(symbole):
        wywolania.append(("por", tuple(symbole)))
        return [{"symbol": s, "cz": 1.0} for s in symbole]

    def peers(folder, symbol, gielda):
        if symbol == "PKO.WA":
            raise LookupError("wyszukiwarka Yahoo nie znalazła innych spółek")
        # analizowana spółka spoza wyników wyszukiwarki: ticker None, uzupełnia go API
        return {"branza": "Luxury Goods", "spolki": [{"symbol": "MC.PA", "gielda": "Paryż", "ticker": "MC.FR"},
                                                     {"symbol": "KER.PA", "gielda": "Paryż", "ticker": None},
                                                     {"symbol": "TPR", "gielda": "USA", "ticker": "TPR.US"}]}

    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, pobierz_historie=lambda s, i, z: [], pobierz_projekcje=proj, pobierz_trend=trend,
                           pobierz_cel_fmp=lambda s: {"sredni": 2.0}, pobierz_fundamenty=lambda s: 1 / 0,
                           pobierz_konkurencje=peers, pobierz_porownanie=porown)
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        us = k.get("/api/projekcje", params={"ticker": "AMD.US"}, headers=HOST).json()
        assert us["cel"]["sredni"] is None and us["zrodlo"] == "Yahoo Finance" and us["pobrano"]
        assert us["finnhub"]["blad"] == "brak klucza Finnhub" and us["fmp"]["dane"] == {"sredni": 2.0}
        k.get("/api/projekcje", params={"ticker": "AMD.US"}, headers=HOST)
        pl = k.get("/api/projekcje", params={"ticker": "PKO.PL"}, headers=HOST).json()
        assert pl["fmp"]["dane"] is None and "tylko spółki z USA" in pl["fmp"]["blad"]
        assert wywolania == [("proj", "AMD"), ("proj", "PKO.WA")]  # drugie zapytanie z pamięci
        f = k.get("/api/fundamenty", params={"ticker": "AMD.US"}, headers=HOST)
        assert f.status_code == 502 and f.json()["detail"] == "Brak danych z Yahoo Finance: ZeroDivisionError"
        r = k.get("/api/konkurencja", params={"ticker": "KER.FR"}, headers=HOST).json()  # jedna lista USA i Europa (D73, D74)
        assert [(x["ticker"], x["gielda"]) for x in r["spolki"]] == [("MC.FR", "Paryż"), ("KER.FR", "Paryż"), ("TPR.US", "USA")]
        assert ("por", ("MC.PA", "KER.PA", "TPR")) in wywolania
        assert r["branza"] == "Luxury Goods" and r["blad"] is None and r["zrodlo"].startswith("Yahoo Finance (wyszukiwarka")
        pl = k.get("/api/konkurencja", params={"ticker": "PKO.PL"}, headers=HOST).json()
        assert pl["spolki"] == [] and pl["blad"] == "wyszukiwarka Yahoo nie znalazła innych spółek"
        assert k.get("/api/konkurencja", params={"ticker": "../x"}, headers=HOST).status_code == 400


def test_szukaj_szerzej_linki_do_recznego_sprawdzenia(tmp_path):
    info = {"AMD": {"typ": "EQUITY", "sektor": "Technology", "branza": "Semiconductors", "kraj": "United States"},
            "PKO.WA": {"typ": "EQUITY", "sektor": "Financial Services", "branza": "Insurance - Diversified", "kraj": "Poland"},
            "ISF.L": {"typ": "ETF"}, "XOM": {"typ": "EQUITY", "sektor": "Industrials", "branza": "Space Mining", "kraj": "Canada"}}
    wywolania = []

    def klasyf(symbol):
        wywolania.append(symbol)
        if symbol == "ZLY":
            raise TimeoutError
        return info[symbol]

    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, pobierz_klasyfikacje=klasyf, branza_zapasowa=lambda *a: None)
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        g = lambda t: k.get("/api/szukaj_szerzej", params={"ticker": t}, headers=HOST).json()
        d = g("AMD.US")  # pierwszy skan: branża z Yahoo, zapis do pliku
        assert d["branze"] == ["półprzewodniki", "komputery, serwery i pamięci"] and d["auto"] == "Yahoo: Technology / Semiconductors" and d["blad"] is None
        assert [r["serwis"] for r in d["reczne"]] == ["The Next Platform", "Blocks & Files", "The Register", "HPCwire"]
        g("AMD.US")
        assert wywolania == ["AMD"]  # drugi raz z pliku
        assert g("PKO.PL")["branze"] == ["ubezpieczenia", "Polska – ubezpieczenia", "Polska – rynek"]
        assert "ETF" in g("ISF.UK")["blad"]
        assert "brak pasującej sekcji" in g("XOM.US")["blad"]
        assert "nie udało się ustalić branży" in g("ZLY.US")["blad"]
        plik = json.loads((tmp_path / "branze_spolek.json").read_text(encoding="utf-8"))
        assert "ZLY.US" not in plik and plik["AMD.US"]["data"]  # nieudany skan nie trafia do pliku
        plik["AMD.US"] = ["farmacja i biotechnologia"]  # ręczna poprawka użytkownika wygrywa
        (tmp_path / "branze_spolek.json").write_text(json.dumps(plik), encoding="utf-8")
        r = g("AMD.US")
        assert r["auto"] is None and [x["serwis"] for x in r["reczne"]] == ["Fierce Pharma", "Fierce Biotech"]
        assert k.get("/api/szukaj_szerzej", params={"ticker": "../x"}, headers=HOST).status_code == 400


def test_branza_zapasowa_z_listy_damodarana(tmp_path):
    """D106: Yahoo bez odpowiedzi albo bez branży - branża z listy Damodarana; bez obu źródeł jawny komunikat zamiast HTTP 500."""
    from zrodla import branzowe
    yahoo_dziala, zapas = [], {"AAA": "Semiconductor", "BBB": "Banks (Regional)"}

    def klasyf(symbol):
        if not yahoo_dziala:
            raise LookupError("źródło wyłączone")
        return {"typ": "EQUITY", "branza": "Semiconductors" if symbol == "AAA" else None}

    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, pobierz_klasyfikacje=klasyf,
                           branza_zapasowa=lambda folder, gielda, symbol, nazwa: zapas.get(symbol))
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        g = lambda t: k.get("/api/portale", params={"ticker": t}, headers=HOST)
        assert g("AAA.US").json()["auto"] == "Damodaran: Semiconductor" and g("AAA.US").json()["branza"] == "półprzewodniki"
        assert branzowe.wczytaj_mape(tmp_path) == {}  # bez zapisu: Yahoo jest dokładniejsze, gdy wróci
        r = g("CCC.US")
        assert r.status_code == 502 and "nie udało się ustalić branży" in r.json()["detail"]
        yahoo_dziala.append(1)
        assert g("AAA.US").json()["auto"] == "Yahoo: ? / Semiconductors"
        branzowe.zapisz_mape(tmp_path, {"BBB.US": {"branze": [], "auto": branzowe.BEZ_BRANZY}})
        assert g("BBB.US").json()["auto"] == "Damodaran: Banks (Regional)"  # zapis „? / ?” ustalany ponownie
        assert branzowe.wczytaj_mape(tmp_path)["BBB.US"]["branze"] == ["banki", "płatności i fintech"]
    assert all(branzowe.klasyfikuj({"branza": b}, "US") for b in branzowe.BRANZE_DAMODARANA.values())  # każda ma sekcję


def test_wiadomosci_dostaja_branze_i_tematy(tmp_path):
    from ustawienia import AGENCJE
    argumenty = []

    def wiad(*a):
        argumenty.append(a)
        return [], [{"kanal": "Branżowe: półprzewodniki", "ile": 0, "blad": None}]

    (tmp_path / "tematy_spolek.json").write_text(json.dumps({"INTC.US": {"nazwy": ["Intel"], "tematy": ["HBM"]}}), encoding="utf-8")
    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, None, None, None, wiad,
                           pobierz_klasyfikacje=lambda s: {"typ": "EQUITY", "branza": "Semiconductors"})
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        d = k.get("/api/wiadomosci", params={"ticker": "INTC.US"}, headers=HOST).json()
        assert d["kanaly"][0]["kanal"] == "Branżowe: półprzewodniki"
        for t in ("BTC.KR", "EURUSD.FX", "PKO.PL"):
            k.get("/api/wiadomosci", params={"ticker": t}, headers=HOST)
    serwisy = argumenty[0][5]  # D50: z bazy źródeł, bez serwisów płatnych
    # D95: agencje dla spółek spoza GPW i kryptowalut, bez par walut i GPW (D13)
    agencje = [{x[1] for x in a[5] if x[0] == AGENCJE} for a in argumenty]
    assert "NBC News Business" in agencje[1] and agencje[1] < agencje[0] and agencje[2] == agencje[3] == set()  # D121: kryptowaluty bez prasy lokalnej
    assert serwisy and {x[0] for x in serwisy} == {"półprzewodniki", "komputery, serwery i pamięci", AGENCJE} and "TrendForce" in {x[1] for x in serwisy}
    assert "DigiTimes Asia" not in {x[1] for x in serwisy}
    assert argumenty[0][6:] == (("Intel",), ("HBM",), {})
    from zrodla.branzowe import KRAJ_KANALU
    assert [bool({s[2] for s in a[5]} & set(KRAJ_KANALU)) for a in argumenty] == [True, False, False, False]
    assert [len(a) for a in argumenty] == [9, 8, 8, 9]  # D117, D126: bez prasy lokalnej dla kryptowalut i walut


def test_wiadomosci_z_prasy_lokalnej(tmp_path):
    """D117, D119, D120: nazwy lokalne trafiają do szukania, filtra portali i oceny; prasa lokalna oceniana na końcu;
    niedostępna Wikidata to jawny stan, a nie brak wiadomości; ETF bez prasy lokalnej."""
    from zrodla import branzowe
    argumenty, oceniane, wikidata = [], [], []
    art = [{"tytul": t, "url": f"https://x/{t}", "wydawca": "W", "kanal": "K", "czas": int(time.time()), "typ": "wiadomość", "takze": [],
            "temat": None, "tylko_data": False, "rekomendacja": False, "strona": None, "kraj": kraj, "grupa": 2 if kraj else 0} for t, kraj in (("lokalny", "KR"), ("główny", None))]

    def nazwy(ticker, nazwa):
        wikidata.append(ticker)
        if ticker == "BBB.US":
            raise ConnectionError
        return {"ko": ["가나다"]}

    def ocen(tytuly, spolka, *a):
        oceniane.append((tytuly, spolka))
        return {}
    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, None, None, None, lambda *a: (argumenty.append(a), (art, []))[1], ocen=ocen,
                           pobierz_nazwy_lokalne=nazwy, branza_zapasowa=lambda *a: None, uloz_wydarzenia=lambda *a: [],
                           pobierz_klasyfikacje=lambda s: {"typ": "ETF" if s == "CCC" else "EQUITY", "branza": "Semiconductors"})
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        a, b, _ = [k.get("/api/wiadomosci", params={"ticker": t}, headers=HOST).json() for t in ("AAA.US", "BBB.US", "CCC.US")]
        k.get("/api/wiadomosci", params={"ticker": "AAA.US", "odswiez": True}, headers=HOST)
        for _ in range(100):
            if oceniane:
                break
            time.sleep(0.02)
    assert argumenty[0][6] == ("AAA", "가나다") and argumenty[0][8] == {"ko": ["가나다"]} and a["spolka"]["nazwy_lokalne"] == ["가나다"]
    assert oceniane[0] == (["główny", "lokalny"], a["spolka"])
    assert b["kanaly"] == [{"kanal": "Wikidata – nazwy lokalne", "ile": 0, "blad": "ConnectionError"}] and argumenty[1][8] == {}
    assert [x["kraj"] for x in a["artykuly"]] == ["Korea Płd.", None]
    lokalne_kanaly = [{s[2] for s in arg[5]} & set(branzowe.KRAJ_KANALU) for arg in argumenty]
    assert lokalne_kanaly[0] and not lokalne_kanaly[2]  # D121: portale z 13 krajów bez ETF-ów
    assert len(argumenty[2]) == 8 and wikidata == ["AAA.US", "BBB.US"]  # druga prośba o AAA z pliku


def test_baza_zrodel_lista_startowa(tmp_path):
    """D50, D51: lista startowa trafia do bazy raz, potem uzupełnia brakujące serwisy i branże bez ruszania archiwum;
    serwis z kilku branż to jeden wpis; płatny pominięty w wiadomościach."""
    from baza import Baza
    from zrodla import branzowe
    baza = Baza(tmp_path / "s.db")
    start = branzowe.startowe()
    assert baza.uzupelnij_serwisy(start) == len(start) and baza.uzupelnij_serwisy(start) == 0
    assert {s["skad"] for s in baza.serwisy()} == {branzowe.SKAD_STARTOWE, branzowe.SKAD_P2, branzowe.SKAD_HTML_P2,
                                               branzowe.SKAD_P16, branzowe.SKAD_P19, branzowe.SKAD_P20, branzowe.SKAD_P21, branzowe.SKAD_P22,
                                               branzowe.SKAD_D109, branzowe.SKAD_P28}
    # starsza baza: serwis bez nowej branży i w archiwum - dostaje branżę, archiwum zostaje
    b2 = Baza(tmp_path / "s2.db")
    b2.uzupelnij_serwisy([{"nazwa": "X", "adres": "https://x/rss", "html": False, "branze": ["a"], "platny": False}], "stara")
    b2.zapisz_kontrole(b2.serwisy()[0]["id"], 1, "HTTP 404", 3, None, "3 nieudane kontrole")
    assert b2.uzupelnij_serwisy([{"nazwa": "X", "adres": "https://x/rss", "html": False, "branze": ["b"], "platny": False},
                                 {"nazwa": "Y", "adres": "https://y/rss", "html": False, "branze": ["b"], "platny": False}]) == 1
    x = next(s for s in b2.serwisy() if s["nazwa"] == "X")
    assert x["branze"] == ["a", "b"] and x["stan"] == "archiwum" and x["skad"] == "stara"
    adresy = [s["adres"] for s in baza.serwisy()]
    assert len(adresy) == len(set(adresy))
    dt = next(s for s in baza.serwisy() if s["nazwa"] == "DigiTimes Asia")
    assert dt["platny"] and dt["powod"]
    assert all(x[1] != "DigiTimes Asia" for x in baza.serwisy_dla(["półprzewodniki"]))
    nvt = baza.serwisy_dla(["elektrotechnika i komponenty", "centra danych i zasilanie"])
    assert {x[0] for x in nvt} == {"elektrotechnika i komponenty", "centra danych i zasilanie"}
    assert "American Laundry News" not in {x[1] for x in nvt}


def test_kontrola_zrodel_archiwum_i_przywrocenie(tmp_path):
    """D50: 3 nieudane kontrole z rzędu albo 60 dni bez wpisów - archiwum z powodem; udana kontrola zeruje licznik;
    kontrola raz w tygodniu; przywrócenie z archiwum przez API."""
    import httpx
    from baza import Baza
    from odswiezanie import KontrolaZrodel
    baza = Baza(tmp_path / "skaner.db")
    baza.uzupelnij_serwisy([{"nazwa": n, "adres": f"https://{n}/rss", "html": False, "branze": ["b"], "platny": False}
                         for n in ("zly", "cichy", "dobry")], "test")
    dzien, t0 = 86400, 1_800_000_000

    def czasy(adres, html):
        if "zly" in adres:
            raise httpx.HTTPStatusError("x", request=httpx.Request("GET", adres), response=httpx.Response(404))
        return [t0 - 70 * dzien] if "cichy" in adres else [t0 - dzien, None]

    k = KontrolaZrodel(baza, czasy)
    assert k.kontroluj(t0) == 3
    assert k.kontroluj(t0 + dzien) == 0  # tydzień jeszcze nie minął
    stan = {s["nazwa"]: s for s in baza.serwisy()}
    assert (stan["zly"]["stan"], stan["zly"]["nieudane"], stan["zly"]["blad"]) == ("aktywny", 1, "HTTP 404")
    assert stan["cichy"]["stan"] == "archiwum" and stan["cichy"]["powod"] == "brak nowych wpisów od 70 dni"
    assert stan["dobry"]["ostatni_wpis"] == t0 - dzien and stan["dobry"]["blad"] is None
    k.kontroluj(t0 + 7 * dzien)
    k.kontroluj(t0 + 14 * dzien)
    zly = next(s for s in baza.serwisy() if s["nazwa"] == "zly")
    assert zly["stan"] == "archiwum" and zly["powod"] == "3 nieudane kontrole z rzędu (HTTP 404)"
    app = aplikacja.utworz(tmp_path, PORT, lambda s: {})
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as kl:
        assert kl.post("/api/zrodla/przywroc", json={"id": zly["id"]}, headers=HOST).status_code == 403  # bez X-Skaner
        assert kl.post("/api/zrodla/przywroc", json={"id": zly["id"]}, headers={**HOST, "X-Skaner": "1"}).status_code == 200
        assert kl.post("/api/zrodla/przywroc", json={"id": zly["id"]}, headers={**HOST, "X-Skaner": "1"}).status_code == 404
        d = kl.get("/api/zrodla", headers=HOST).json()
    zly = next(s for s in d["serwisy"] if s["nazwa"] == "zly")
    assert (zly["stan"], zly["nieudane"], zly["kontrola"]) == ("aktywny", 0, None)
    assert d["kontrola"]["co_ile_dni"] == 7



def test_wiadomosci_tlumaczenie_i_ocena_ai(tmp_path):
    """D42, D43: tytuły idą do AI w tle (spółka, branże, tematy w wejściu), wynik wraca z bazy jako tytul_pl i dotyczy;
    polski tytuł bez tytul_pl, każdy tytuł raz."""
    gotowe = threading.Event()
    wywolania = []

    def ocen(tytuly, spolka, folder, zdarzenia, wydawcy=()):
        wywolania.append((list(tytuly), spolka))
        gotowe.set()
        return {t: {"pl": f"PL: {t}", "dotyczy": "inny" if "AMD" in t else "glowny", "zdarzenie": "Z",
                    "rekomendacja": "beats" in t} for t in tytuly}

    art = [{"tytul": "Intel beats estimates", "url": "https://a", "wydawca": "X", "kanal": "X", "czas": 3, "typ": "wiadomość", "takze": [], "rekomendacja": False},
           {"tytul": "AMD falls before hearing", "url": "https://c", "wydawca": "X", "kanal": "X", "czas": 2, "typ": "wiadomość", "takze": [], "rekomendacja": False},
           {"tytul": "Spółka wypłaci dywidendę", "url": "https://b", "wydawca": "Y", "kanal": "Y", "czas": 1, "typ": "wiadomość", "takze": [], "rekomendacja": False}]
    (tmp_path / "tematy_spolek.json").write_text(json.dumps({"INTC.US": {"nazwy": ["Intel"], "tematy": ["HBM"]}}), encoding="utf-8")
    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, None, None, None, lambda *a: (art, []),
                           pobierz_klasyfikacje=lambda s: {"typ": "EQUITY", "branza": "Semiconductors"}, ocen=ocen,
                           uloz_watki=lambda zd, s, f, ist: {z: "Wyniki Intel" for z, _ in zd})
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        d = k.get("/api/wiadomosci", params={"ticker": "INTC.US"}, headers=HOST).json()
        assert [a["dotyczy"] for a in d["artykuly"]] == [None, None, None]
        assert gotowe.wait(5)
        for _ in range(50):  # zapis do bazy po zwróceniu wyniku
            d = k.get("/api/wiadomosci", params={"ticker": "INTC.US"}, headers=HOST).json()
            if d["ai"]["czeka"] == 0 and d["ai"]["gotowe"] == 3 and not d["ai"]["watki"]:
                break
            time.sleep(0.05)
        assert [a["tytul_pl"] for a in d["artykuly"]] == ["PL: Intel beats estimates", "PL: AMD falls before hearing", None]
        assert [a["dotyczy"] for a in d["artykuly"]] == ["glowny", "inny", "glowny"]
        assert d["ai"]["blad"] is None
        assert [a["rekomendacja"] for a in d["artykuly"]] == [True, False, False]  # AI uzupełnia reguły (D37)
        assert {a["zdarzenie"] for a in d["artykuly"]} == {"Z"}
        assert {a["watek"] for a in d["artykuly"]} == {"Wyniki Intel"}  # D44
        # D96: liczba do analizy z serwera – bez rekomendacji i artykułu nie o spółce; daty sprzed lat tylko we „wszystkich”
        assert d["do_analizy"] == {"1": 0, "3": 0, "7": 0, "365": 1}
    assert len(wywolania) == 1 and wywolania[0][0] == [a["tytul"] for a in art]  # najnowsze pierwsze, każdy raz
    assert (wywolania[0][1]["symbol"], wywolania[0][1]["branze"], wywolania[0][1]["tematy"]) == ("INTC", ["półprzewodniki", "komputery, serwery i pamięci"], ["HBM"])


def test_ocena_blad_to_jawny_stan(tmp_path):
    import ai
    from baza import Baza

    def zly(tytuly, spolka, folder, zdarzenia, wydawcy=()):
        raise LookupError("brak Claude Code (claude.exe) – zob. D7")

    k = ai.KolejkaOceny(Baza(tmp_path / "s.db"), tmp_path, zly)
    k.zglos("INTC.US", {}, ["A title", "Other title"])
    k.watek.join(5)
    assert k.blad.startswith("brak Claude Code") and k.czeka("INTC.US") == 0


def test_ocena_po_bledzie_wraca_po_przerwie(tmp_path):
    """Paczka z nieudanego wywołania nie przepada do restartu: wraca po PRZERWA_PO_BLEDZIE, wcześniej bez ponowień."""
    import ai
    from baza import Baza
    wywolania = []

    def raz_zly(tytuly, spolka, folder, zdarzenia, wydawcy=()):
        wywolania.append(list(tytuly))
        if len(wywolania) == 1:
            raise TimeoutError
        return {}

    k = ai.KolejkaOceny(Baza(tmp_path / "s.db"), tmp_path, raz_zly, lambda zd, s, f, ist: {})
    k.zglos("INTC.US", {}, ["A", "B"])
    k.watek.join(5)
    k.zglos("INTC.US", {}, ["A", "B"])  # w przerwie po błędzie - bez wywołania
    assert len(wywolania) == 1 and k.blad == "błąd: TimeoutError"
    k.blad_czas -= ai.PRZERWA_PO_BLEDZIE
    k.zglos("INTC.US", {}, ["A", "B"])
    k.watek.join(5)
    assert wywolania == [["A", "B"], ["A", "B"]] and k.blad is None


def test_kolejka_pomija_tytuly_juz_wyslane(tmp_path):
    """Tytuł pominięty przez model nie wraca w pętli przy każdym odświeżeniu listy."""
    import ai
    from baza import Baza
    wyslane = []
    k = ai.KolejkaOceny(Baza(tmp_path / "s.db"), tmp_path, lambda t, s, f, z, w: wyslane.append(list(t)) or {})
    k.zglos("INTC.US", {}, ["A", "B"])
    k.watek.join(5)
    k.zglos("INTC.US", {}, ["A", "B", "C"])
    k.watek.join(5)
    assert wyslane == [["A", "B"], ["C"]]


def test_zdarzenia_wracaja_do_modelu(tmp_path):
    """D37: druga paczka dostaje nazwy zdarzeń nadane w pierwszej, żeby przedruki trafiły do tej samej grupy."""
    import ai
    from baza import Baza
    widziane = []

    def ocen(tytuly, spolka, folder, zdarzenia, wydawcy=()):
        widziane.append(list(zdarzenia))
        return {t: {"pl": t, "dotyczy": "glowny", "zdarzenie": "Goldman podnosi INTC", "rekomendacja": True} for t in tytuly}

    baza = Baza(tmp_path / "s.db")
    k = ai.KolejkaOceny(baza, tmp_path, ocen, lambda zd, s, f, ist: {})
    k.zglos("INTC.US", {}, ["Goldman upgrades Intel"])
    k.watek.join(5)
    k.zglos("INTC.US", {}, ["Intel gets Goldman upgrade"])
    k.watek.join(5)
    assert widziane == [[], ["Goldman podnosi INTC"]]
    assert baza.oceny("INTC.US", ["Intel gets Goldman upgrade"])["Intel gets Goldman upgrade"]["zdarzenie"] == "Goldman podnosi INTC"


def test_watki_po_ocenie_i_przyrostowo(tmp_path):
    """D44: po ocenie tytułów spółki jej nowe zdarzenia idą do wątków (bez zdarzeń tylko „nie o tej spółce”);
    kolejne zdarzenia dostają nazwy wątków nadanych wcześniej, a zdarzenie pominięte przez model nie wraca."""
    import ai
    from baza import Baza
    zdarzenie = {"Intel beats": ("Wyniki Q1", "glowny"), "AMD falls": ("Spadek AMD", "inny"),
                 "Intel guides up": ("Prognoza Q2", "glowny"), "Intel CEO interview": ("Wywiad z prezesem", "glowny")}
    widziane = []

    def ocen(tytuly, spolka, folder, zdarzenia, wydawcy=()):
        return {t: {"pl": t, "dotyczy": zdarzenie[t][1], "zdarzenie": zdarzenie[t][0], "rekomendacja": False} for t in tytuly}

    def uloz(zdarzenia, spolka, folder, istniejace):
        widziane.append(([z for z, _ in zdarzenia], list(istniejace)))
        return {z: "Wyniki kwartalne" for z, _ in zdarzenia if z != "Wywiad z prezesem"}

    baza = Baza(tmp_path / "s.db")
    k = ai.KolejkaOceny(baza, tmp_path, ocen, uloz)
    k.zglos("INTC.US", {"nazwa": "Intel"}, ["Intel beats", "AMD falls"])
    k.watek.join(5)
    k.zglos("INTC.US", {"nazwa": "Intel"}, ["Intel guides up", "Intel CEO interview"])
    k.watek.join(5)
    k.zglos("INTC.US", {"nazwa": "Intel"}, [])
    assert not (k.watek.is_alive() or k.zadania)
    assert [(sorted(z), i) for z, i in widziane] == [(["Wyniki Q1"], []), (["Prognoza Q2", "Wywiad z prezesem"], ["Wyniki kwartalne"])]
    assert baza.watki("INTC.US", ["Wyniki Q1", "Prognoza Q2", "Spadek AMD"]) == {"Wyniki Q1": "Wyniki kwartalne", "Prognoza Q2": "Wyniki kwartalne"}
    assert not k.uklada_watki("INTC.US") and k.blad is None


def test_baza_sprzed_d37_dostaje_kolumny(tmp_path):
    from baza import Baza
    with sqlite3.connect(tmp_path / "s.db") as p:
        p.execute("CREATE TABLE oceny (ticker TEXT NOT NULL, oryginal TEXT NOT NULL, dotyczy TEXT NOT NULL, model TEXT NOT NULL, "
                  "czas INTEGER NOT NULL, PRIMARY KEY (ticker, oryginal))")
        p.execute("INSERT INTO oceny VALUES ('INTC.US', 'A', 'glowny', 'm', 1)")
    b = Baza(tmp_path / "s.db")
    assert b.oceny("INTC.US", ["A"]) == {}  # stara ocena bez zdarzenia - do powtórzenia


def test_klasyfikacja_nowych_branz():
    """D51: branże Yahoo trafiają do nowych sekcji; ropa i gaz osobno od energetyki; GPW dostaje sekcje polskie."""
    from zrodla.branzowe import REGULY, REGULY_PL, klasyfikuj, startowe
    assert klasyfikuj({"branza": "Oil & Gas E&P"}, "US") == ["ropa i gaz"]
    assert klasyfikuj({"branza": "Aerospace & Defense"}, "US") == ["obronność", "lotnictwo cywilne", "kosmos"]
    assert klasyfikuj({"branza": "Medical Devices"}, "US") == ["wyroby medyczne", "szpitale i opieka zdrowotna"]
    assert klasyfikuj({"branza": "Banks - Regional"}, "PL") == ["banki", "płatności i fintech",
                                                                 "Polska – banki i finanse", "Polska – rynek"]
    assert klasyfikuj({"branza": "Aerospace & Defense"}, "PL") == ["obronność", "lotnictwo cywilne", "kosmos",
                                                                   "Polska – obronność i cyberbezpieczeństwo", "Polska – rynek"]
    # każda sekcja z reguł ma serwisy (poza sekcją rynku GPW i Chin)
    sekcje = {s for x in startowe() for s in x["branze"]}
    assert {s for _, lista in REGULY + REGULY_PL for s in lista} <= sekcje
    assert klasyfikuj({"branza": "Electrical Equipment & Parts"}, "US") == ["elektrotechnika i komponenty", "przemysł i automatyka"]
    assert klasyfikuj({"branza": "Industrial Distribution"}, "US") == ["dystrybucja przemysłowa"]


def test_d102_podzial_duzych_sekcji():
    """D102: żaden serwis nie zostaje w sekcji, którą podzielono; sekcje bez podziału i serwisy o tej samej nazwie bez zmian."""
    from zrodla.branzowe import DZIELONE, PODZIAL, podziel, startowe
    stare = set(DZIELONE) - set(PODZIAL)
    assert [s["nazwa"] for s in startowe() if stare & set(s["branze"])] == []
    assert podziel(["górnictwo i metale", "energetyka i uran"], "Mining.com") == ["górnictwo i metale", "energetyka jądrowa i uran"]
    assert podziel(["Polska – budownictwo i infrastruktura"], "Builder") == ["Polska – budownictwo i infrastruktura"]
    assert podziel(["przemysł i dystrybucja"], "ISSA") == ["rynek pracy i usługi dla firm"]
    assert podziel(["przemysł i dystrybucja"], "Spoza listy") == ["przemysł i dystrybucja"]


BRANZE_YAHOO = (  # 145 branż Yahoo Finance (yf.Sector(...).industries, 11 sektorów, stan 2026-12-11)
    "Advertising Agencies;Aerospace & Defense;Agricultural Inputs;Airlines;Airports & Air Services;Aluminum;Apparel"
    " Manufacturing;Apparel Retail;Asset Management;Auto & Truck Dealerships;Auto Manufacturers;Auto Parts;Banks - "
    "Diversified;Banks - Regional;Beverages - Brewers;Beverages - Non-Alcoholic;Beverages - Wineries & "
    "Distilleries;Biotechnology;Broadcasting;Building Materials;Building Products & Equipment;Business Equipment & "
    "Supplies;Capital Markets;Chemicals;Coking Coal;Communication Equipment;Computer "
    "Hardware;Confectioners;Conglomerates;Consulting Services;Consumer Electronics;Copper;Credit "
    "Services;Department Stores;Diagnostics & Research;Discount Stores;Drug Manufacturers - General;Drug "
    "Manufacturers - Specialty & Generic;Education & Training Services;Electrical Equipment & Parts;Electronic "
    "Components;Electronic Gaming & Multimedia;Electronics & Computer Distribution;Engineering & "
    "Construction;Entertainment;Farm & Heavy Construction Machinery;Farm Products;Financial Conglomerates;Financial"
    " Data & Stock Exchanges;Food Distribution;Footwear & Accessories;Furnishings, Fixtures & "
    "Appliances;Gambling;Gold;Grocery Stores;Health Information Services;Healthcare Plans;Home Improvement "
    "Retail;Household & Personal Products;Industrial Distribution;Information Technology Services;Infrastructure "
    "Operations;Insurance - Diversified;Insurance - Life;Insurance - Property & Casualty;Insurance - "
    "Reinsurance;Insurance - Specialty;Insurance Brokers;Integrated Freight & Logistics;Internet Content & "
    "Information;Internet Retail;Leisure;Lodging;Lumber & Wood Production;Luxury Goods;Marine Shipping;Medical Care"
    " Facilities;Medical Devices;Medical Distribution;Medical Instruments & Supplies;Metal Fabrication;Mortgage "
    "Finance;Oil & Gas Drilling;Oil & Gas E&P;Oil & Gas Equipment & Services;Oil & Gas Integrated;Oil & Gas "
    "Midstream;Oil & Gas Refining & Marketing;Other Industrial Metals & Mining;Other Precious Metals & "
    "Mining;Packaged Foods;Packaging & Containers;Paper & Paper Products;Personal Services;Pharmaceutical "
    "Retailers;Pollution & Treatment Controls;Publishing;REIT - Diversified;REIT - Healthcare Facilities;REIT - "
    "Hotel & Motel;REIT - Industrial;REIT - Mortgage;REIT - Office;REIT - Residential;REIT - Retail;REIT - "
    "Specialty;Railroads;Real Estate - Development;Real Estate - Diversified;Real Estate Services;Recreational "
    "Vehicles;Rental & Leasing Services;Residential Construction;Resorts & Casinos;Restaurants;Scientific & "
    "Technical Instruments;Security & Protection Services;Semiconductor Equipment & Materials;Semiconductors;Shell "
    "Companies;Silver;Software - Application;Software - Infrastructure;Solar;Specialty Business Services;Specialty "
    "Chemicals;Specialty Industrial Machinery;Specialty Retail;Staffing & Employment Services;Steel;Telecom "
    "Services;Textile Manufacturing;Thermal Coal;Tobacco;Tools & Accessories;Travel "
    "Services;Trucking;Uranium;Utilities - Diversified;Utilities - Independent Power Producers;Utilities - "
    "Regulated Electric;Utilities - Regulated Gas;Utilities - Regulated Water;Utilities - Renewable;Waste "
    "Management"
)


def test_d88_kazda_branza_yahoo_ma_sekcje():
    """D88: każda ze 145 branż Yahoo trafia do co najmniej jednej sekcji."""
    from zrodla.branzowe import klasyfikuj
    nazwy = BRANZE_YAHOO.split(";")
    assert len(nazwy) == 145 and [n for n in nazwy if not klasyfikuj({"branza": n}, "US")] == []
    assert klasyfikuj({"branza": "Footwear & Accessories"}, "US") == ["obuwie i sport", "odzież i marki modowe"]


def test_d88_polaczenie_sekcji(tmp_path):
    """D88: „Footwear & Accessories” -> „obuwie i sport” w bazie i w pliku spółek, bez powtórek i za drugim razem bez zmian."""
    from baza import Baza
    from zrodla import branzowe
    b = Baza(tmp_path / "s.db")
    b.uzupelnij_serwisy([{"nazwa": "A", "adres": "https://a.example/rss", "html": False, "platny": False,
                          "branze": ["Footwear & Accessories", "obuwie i sport"]},
                         {"nazwa": "B", "adres": "https://b.example/rss", "html": False, "platny": False,
                          "branze": ["Footwear & Accessories"]}], "test")
    assert b.polacz_branze(branzowe.POLACZONE) == 2 and b.polacz_branze(branzowe.POLACZONE) == 0
    assert [s["branze"] for s in b.serwisy()] == [["obuwie i sport"], ["obuwie i sport"]]
    plik = tmp_path / branzowe.PLIK_BRANZ
    plik.write_text(json.dumps({
        "NKE.US": {"branze": ["Footwear & Accessories"], "auto": "Yahoo: Consumer Cyclical / Footwear & Accessories", "data": "d"},
        "WM.US": {"branze": [], "auto": "Yahoo: Industrials / Waste Management", "data": "d"},
        "INTC.US": ["półprzewodniki", "Footwear & Accessories"], "PKO.PL": ["ubezpieczenia"], "ISF.UK": ["x"], "ZLY.US": ["y"]}),
        encoding="utf-8")
    assert branzowe.polacz_sekcje(tmp_path) == ["NKE.US", "INTC.US"] and branzowe.polacz_sekcje(tmp_path) == []
    mapa = json.loads(plik.read_text(encoding="utf-8"))
    assert mapa["NKE.US"]["branze"] == ["obuwie i sport"] and mapa["INTC.US"] == ["półprzewodniki", "obuwie i sport"]


def test_szukanie_portali(tmp_path):
    """D55: kandydaci z danych (bez portali ogólnych, bez pojedynczych artykułów), propozycje Sonnetu bez powtórek,
    kontrola w kodzie, dodanie tylko po kontroli, nowa branża z Yahoo przypisana spółce, odrzucony nie wraca."""
    teraz = int(time.time())

    def art(wydawca, url, strona=None):
        return {"tytul": f"Waste Management {url}", "url": url, "wydawca": wydawca, "kanal": "Google News EN", "czas": teraz,
                "typ": "wiadomość", "takze": [], "temat": None, "tylko_data": False, "rekomendacja": False, "strona": strona}

    artykuly = ([art("Trash Daily", f"https://news.google.com/x{i}", "https://www.trashdaily.example") for i in range(3)]
                + [art("Reuters", f"https://www.reuters.com/{i}") for i in range(5)] + [art("Jednorazowy", "https://jeden.example/a")])
    sonnet = []

    def szukaj_portali(spolka, branze, znane, folder):
        sonnet.append((spolka["nazwa"], branze, znane))
        return [{"nazwa": "Scrap Weekly", "strona": "https://www.scrapweekly.example/", "kanal": None, "branza": branze[-1], "skad": "Sonnet z sieci: recykling"},
                {"nazwa": "Trash Daily", "strona": "https://trashdaily.example/", "kanal": None, "branza": branze[-1], "skad": "Sonnet z sieci: powtórka"}]

    def kontrola(lista, nazwy, tematy):
        return [{**k, "kanal": k["strona"] + "feed", "ile": 10, "najnowszy": teraz, "robots": "tak", "trafienia": 2,
                 **({"kanal": k["strona"]} if k["host"] == "trashdaily.example" else {}),  # D102: bez RSS, lista ze strony
                 "blad": None if k["host"] == "trashdaily.example" else "HTTP 403 – blokada robotów (D35)"} for k in lista]

    przypisania = []

    def przypisz(serwisy, sekcje, folder):
        assert "Waste Recycling" in sekcje and "kryptowaluty" in sekcje  # pełna lista i nowa branża spółki
        przypisania.append(serwisy)
        ogolny = len(przypisania) == 1
        return {a: ("Agencje i serwisy ogólne" if ogolny else "Waste Recycling", "o odpadach") for _, a, _o in serwisy}

    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, None, None, None, lambda *a: (artykuly, []),
                           opisy_portali=lambda strony: ["o sobie"] * len(strony), przypisz_portale=przypisz,
                           pobierz_klasyfikacje=lambda s: {"typ": "EQUITY", "sektor": "Industrials", "branza": "Waste Recycling"},
                           ocen=lambda *a, **k: {}, uloz_watki=lambda *a, **k: {}, szukaj_portali=szukaj_portali,
                           kontroluj_portale=kontrola, opisz_serwisy=lambda lista, folder: {a: "opis testowy" for _, a, _b in lista})
    post = {**HOST, "X-Skaner": "1"}

    def szukaj(kl, sposob):
        assert kl.post("/api/portale/szukaj", json={"ticker": "WM.US", "sposob": sposob}, headers=post).json()["w_toku"] == sposob
        for _ in range(100):
            p = kl.get("/api/portale", params={"ticker": "WM.US"}, headers=HOST).json()
            if not p["w_toku"]:
                return p
            time.sleep(0.05)
        raise AssertionError("szukanie nie skończyło się")

    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as kl:
        p = kl.get("/api/portale", params={"ticker": "WM.US"}, headers=HOST).json()
        assert p["branza"] == "Waste Recycling" and p["nowa"] and p["kandydaci"] == [] and p["szukania"] == {}
        p = szukaj(kl, "dane")
        assert przypisania == [[("Trash Daily", "https://www.trashdaily.example", "o sobie")]]
        assert [k["branza"] for k in p["kandydaci"]] == ["Agencje i serwisy ogólne"]  # D110: ogólny zostaje do decyzji
        p = szukaj(kl, "dane")  # D110: czekający dostaje nowo ustaloną branżę, bez drugiego wpisu
        assert [(k["nazwa"], k["strona"], k["skad"], k["branza"]) for k in p["kandydaci"]] == [
            ("Trash Daily", "https://www.trashdaily.example", "w danych: 3 artykuły o spółce – o odpadach", "Waste Recycling")]
        assert p["szukania"]["dane"]["ile"] == 1 and p["szukania"]["dane"]["blad"] is None
        p = szukaj(kl, "siec")
        assert sonnet == [("WM", ["Waste Recycling"], ["Trash Daily"])]  # znani kandydaci nie wracają do modelu
        assert {k["nazwa"] for k in p["kandydaci"]} == {"Trash Daily", "Scrap Weekly"}  # bez powtórki Trash Daily
        inna = kl.get("/api/portale", params={"ticker": "RSG.US"}, headers=HOST).json()
        assert inna["branza"] == "Waste Recycling" and inna["kandydaci"] == []  # D101: ta sama branża, szukano dla innej spółki
        rt = next(k for k in p["kandydaci"] if k["nazwa"] == "Scrap Weekly")
        wd = next(k for k in p["kandydaci"] if k["nazwa"] == "Trash Daily")
        d = lambda id_, dodaj: kl.post("/api/portale/decyzja", json={"id": id_, "dodaj": dodaj}, headers=post)
        assert d(rt["id"], True).status_code == 400  # nie przeszedł kontroli
        assert d(wd["id"], True).status_code == 200 and d(wd["id"], True).status_code == 404
        assert d(rt["id"], False).status_code == 200
        serwis = next(s for s in kl.get("/api/zrodla", headers=HOST).json()["serwisy"] if s["nazwa"] == "Trash Daily")
        assert serwis["html"] and serwis["adres"] == "https://www.trashdaily.example"
        assert serwis["branze"] == ["Waste Recycling"] and serwis["skad"].startswith("odkryty w danych (WM.US)")
        assert json.loads((tmp_path / "branze_spolek.json").read_text(encoding="utf-8"))["WM.US"]["branze"] == ["Waste Recycling"]
        p = kl.get("/api/portale", params={"ticker": "WM.US"}, headers=HOST).json()
        assert not p["nowa"] and p["kandydaci"] == []
        sonnet.clear()
        p = szukaj(kl, "siec")  # odrzucony i dodany nie wracają
        assert p["kandydaci"] == [] and p["szukania"]["siec"]["ile"] == 0


def test_portale_z_danych_i_strona():
    from zrodla import portale
    assert portale.strona_glowna("https://news.google.com/rss/x") is None
    assert portale.strona_glowna("https://www.tomshardware.com/news/x") == "https://www.tomshardware.com/"
    assert portale.host("https://www.EETimes.com/feed") == "eetimes.com"
    assert portale.ogolny("The Motley Fool") and not portale.ogolny("TrendForce")


def test_opisy_serwisow(tmp_path):
    """Krótkie opisy serwisów: tylko brakujące, paczkami; pominięty przez model czeka na następny przebieg."""
    from baza import Baza
    from odswiezanie import KontrolaZrodel
    baza = Baza(tmp_path / "s.db")
    baza.uzupelnij_serwisy([{"nazwa": n, "adres": f"https://{n}/rss", "html": False, "branze": ["b"], "platny": False}
                            for n in ("a", "b", "c")], "test")
    wywolania = []

    def opisz(lista):
        assert all(b == ["b"] for _, _, b in lista)  # model dostaje branże, żeby ich nie powtarzał w opisie
        wywolania.append([n for n, _, _ in lista])
        return {a: f"opis {n}" for n, a, _ in lista if n != "c"}

    k = KontrolaZrodel(baza, opisz=opisz)
    assert k.uzupelnij_opisy(paczka=2) == 3 - 1 and wywolania == [["a", "b"], ["c"]]
    assert {s["nazwa"]: s["opis"] for s in baza.serwisy()} == {"a": "opis a", "b": "opis b", "c": None}
    assert KontrolaZrodel(baza).uzupelnij_opisy() == 0  # bez funkcji AI nic się nie dzieje


def test_nazwa_modelu():
    import ai
    assert ai.nazwa_modelu("claude-haiku-5-5") == "Claude Haiku"
    assert ai.nazwa_modelu("claude-sonnet-6") == "Claude Sonnet"
    assert ai.nazwa_modelu("gpt-6-luna") == "GPT Luna" and ai.nazwa_modelu("gpt-6.2-sol") == "GPT Sol"
    assert ai.nazwa_modelu("inny") == "inny"


def test_openai_przez_codex(tmp_path, monkeypatch):
    """D105: model GPT idzie przez Codex CLI: bez powłoki i zapisu, schemat ścisły, wynik i błąd z JSONL; bez logowania – jawny powód."""
    import ai
    import ustawienia
    monkeypatch.setattr(ustawienia, "FOLDER", tmp_path)
    monkeypatch.setattr(ai, "sciezka_codex", lambda: "codex.exe")
    monkeypatch.setattr(ai, "stan_openai", lambda: None)
    zapis, wyjscie = {}, []

    def uruchom(polecenie, wejscie, folder, czas_max):
        plik = Path(polecenie[polecenie.index("--output-schema") + 1])
        zapis.update(polecenie=polecenie, wejscie=wejscie, czas=czas_max, schemat=json.loads(plik.read_text(encoding="utf-8")),
                     prompt=(plik.parent / "prompt.md").read_text(encoding="utf-8"), plik=plik)
        return wyjscie[0]

    monkeypatch.setattr(ai, "_uruchom", uruchom)
    wynik = {"wnioski": ["w [1]"], "co_nowego": "", "wplyw": "", "ryzyka": [], "rozbieznosci": "", "zrodla": []}
    ok = [{"type": "turn.started"}, {"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(wynik)}}]
    wyjscie.append((0, "ostrzeżenie\n" + "\n".join(map(json.dumps, ok))))
    art = {"tytul": "Ceny", "url": "https://a.example/1", "wydawca": "A", "czas": None, "stan": "strona", "tekst": "treść"}
    assert ai.analiza({"nazwa": "F"}, "z", [art], "astra", tmp_path)["wnioski"] == ["w [1]"]
    p = zapis["polecenie"]
    assert p[p.index("--model") + 1] == "gpt-6.3-astra" and p[p.index("--sandbox") + 1] == "read-only" and zapis["czas"] == 1800
    assert {p[i + 1] for i, x in enumerate(p) if x == "--disable"} >= {"shell_tool", "unified_exec", "apps", "plugins"}
    assert 'approval_policy="never"' in p and "--ignore-user-config" in p and "Ceny" in zapis["wejscie"] and not any("Ceny" in x for x in p)
    assert zapis["schemat"]["additionalProperties"] is False
    assert zapis["schemat"]["properties"]["zrodla"]["items"]["additionalProperties"] is False
    assert "Bigdata.com jest wyłączone" in zapis["prompt"] and not zapis["plik"].exists()

    wyjscie[0] = (1, json.dumps({"type": "turn.failed", "error": {"message": "limit planu"}}))
    with pytest.raises(RuntimeError, match="limit planu"):
        ai.analiza({"nazwa": "F"}, "z", [art], "sol", tmp_path)
    wyjscie[0] = (0, "")
    with pytest.raises(RuntimeError, match="brak odpowiedzi"):
        ai.analiza({"nazwa": "F"}, "z", [art], "sol", tmp_path)
    monkeypatch.setattr(ai, "stan_openai", lambda: ai.BRAK_LOGOWANIA)
    with pytest.raises(LookupError, match="codex login"):
        ai.analiza({"nazwa": "F"}, "z", [art], "sol", tmp_path)


@pytest.mark.parametrize("tekst, dziala", [("Logged in using ChatGPT", True), ("Not logged in", False),
                                           ("Logged in using an API key - sk-***", False)])
def test_stan_openai(monkeypatch, tekst, dziala):
    """D105: tylko logowanie planem ChatGPT; klucz API naliczałby opłaty za tokeny."""
    import ai
    monkeypatch.setattr(ai, "sciezka_codex", lambda: "codex.exe")
    monkeypatch.setattr(ai.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "", tekst))
    assert (ai.stan_openai() is None) is dziala
    monkeypatch.setattr(ai, "sciezka_codex", lambda: None)
    assert "brak Codex CLI" in ai.stan_openai()


def test_piaskownica_claude(tmp_path, monkeypatch):
    """D14, D56: claude -p tylko z siecią do odczytu, bez hooków, sesji i serwerów MCP; tytuły z sieci na wejściu, nie w argumentach."""
    import ai
    import ustawienia
    monkeypatch.setattr(ustawienia, "FOLDER", tmp_path)
    monkeypatch.setattr(ai, "sciezka_claude", lambda: "claude.exe")
    zapis = []
    odpowiedz = {"structured_output": {"tytuly": [{"i": 0, "pl": "Ceny", "dotyczy": "glowny", "zdarzenie": "z",
                                                   "rekomendacja": False, "waga": "zwykly", "powod": ""}]}}
    monkeypatch.setattr(ai, "_uruchom", lambda polecenie, wejscie, folder, czas: zapis.append((polecenie, wejscie, folder))
                        or (0, json.dumps(odpowiedz)))
    assert ai.ocen(["Prices"], {"nazwa": "F"}, tmp_path / "claude")["Prices"]["pl"] == "Ceny"
    p, wejscie, folder = zapis[0]
    wartosc = lambda flaga: p[p.index(flaga) + 1]  # noqa: E731
    assert wartosc("--tools") == "WebSearch,WebFetch" and wartosc("--allowedTools") == "WebSearch,WebFetch"
    assert "--strict-mcp-config" in p and "--no-session-persistence" in p and wartosc("--setting-sources") == "project"
    assert json.loads(wartosc("--settings")) == {"disableAllHooks": True} and wartosc("--permission-prompts") == "none"
    assert folder == tmp_path / "claude" and "Prices" in wejscie and not any("Prices" in x for x in p)
    # D48: konektor Bigdata.com tylko z nazwanymi narzędziami; bez nich serwery MCP wyłączone
    ai._wywolaj(tmp_path, ai.MODEL_OCENY, "p", {}, "{}", mcp=("mcp__bigdata__szukaj",))
    p = zapis[1][0]
    assert "--strict-mcp-config" not in p and p[p.index("--allowedTools") + 1] == "WebSearch,WebFetch,mcp__bigdata__szukaj"
    assert p[p.index("--tools") + 1] == "WebSearch,WebFetch"


def test_wybor_modelu_oceny(tmp_path, monkeypatch):
    """D105: domyślnie Haiku; po wyborze GPT Luna zmienia się model wywołania, zapis w bazie, nazwa w interfejsie i źródło,
    którego wyłączenie wstrzymuje ocenę; zmiana kończy przerwę po błędzie."""
    import ai
    import ustawienia
    from baza import Baza
    modele = []
    monkeypatch.setattr(ai, "stan_openai", lambda: None)
    monkeypatch.setattr(ai, "_wywolaj", lambda folder, model, *a, **k: modele.append(model) or {"tytuly": [
        {"i": 0, "pl": "A", "dotyczy": "glowny", "zdarzenie": "Z", "rekomendacja": False, "waga": "zwykly", "powod": ""}], "przypisania": []})
    app = aplikacja.utworz(tmp_path, PORT, lambda s: {})
    P = {**HOST, "X-Skaner": "1"}
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        s = k.get("/api/ustawienia", headers=HOST).json()
        assert s["model_oceny"] == "haiku" and s["modele_oceny"] == {"haiku": "Claude Haiku", "luna": "GPT Luna"}
        assert k.post("/api/ustawienia/model_oceny", json={"model": "opus"}, headers=P).status_code == 400
        assert k.post("/api/ustawienia/model_oceny", json={"model": "luna"}, headers=P).json()["model_oceny"] == "luna"
        assert k.get("/api/stan", headers=HOST).json()["modele"]["ocena"] == "GPT Luna"
        ai.ocen(["a"], {}, tmp_path)
        assert modele == ["gpt-6-luna"]
    kolejka = ai.KolejkaOceny(Baza(tmp_path / "k.db"), tmp_path)
    kolejka.blad, kolejka.blad_czas = "limit", time.time()
    kolejka.zglos("INTC.US", {}, ["a"])
    assert kolejka.watek is None  # przerwa po błędzie
    kolejka.wznow()
    kolejka.zglos("INTC.US", {}, ["a"])
    kolejka.watek.join(10)
    assert kolejka.baza.tlumaczenia(["a"])["a"]["model"] == "gpt-6-luna" and kolejka.blad is None
    ustawienia.zmien(tmp_path, model_oceny="nieznany")
    assert ai.model_oceny() == ai.MODEL_OCENY


def test_openai_wylaczone(tmp_path):
    """D105, D30: wyłączone OpenAI zatrzymuje analizę GPT, a nie Claude; wyłączone Claude – odwrotnie."""
    import ustawienia
    teraz, wywolania = int(time.time()), []
    artykuly = [{"tytul": "Intel A", "url": "https://a.example/1", "wydawca": "W", "kanal": "Yahoo", "czas": teraz, "typ": "wiadomość",
                 "takze": [], "temat": None, "tylko_data": False, "rekomendacja": False, "strona": None}]

    def analizuj(spolka, zakres, arts, model, folder):
        wywolania.append(model)
        return {"wnioski": ["w [1]"], "co_nowego": "", "wplyw": "", "ryzyka": [], "rozbieznosci": "", "zrodla": []}

    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, None, None, None, lambda *a: (artykuly, []), ocen=lambda *a: {},
                           pobierz_klasyfikacje=lambda s: {"typ": "EQUITY", "branza": "Semiconductors"},
                           pobierz_tresci=lambda arts, platne: [{**a, "stan": "strona", "powod": None, "tekst": "x"} for a in arts],
                           analizuj=analizuj)
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        def analiza(model):
            k.post("/api/analiza", json={"ticker": "INTC.US", "okres": 7, "model": model}, headers={**HOST, "X-Skaner": "1"}).raise_for_status()
            for _ in range(200):
                s = k.get("/api/analiza", params={"ticker": "INTC.US"}, headers=HOST).json()
                if not s["w_toku"]:
                    return s["ostatnie"]["7"]
                time.sleep(0.05)
            raise AssertionError("analiza została w toku")

        ustawienia.zmien(tmp_path, wylaczone_zrodla=["openai"])
        assert analiza("sol")["blad"] == ustawienia.WYLACZONE and wywolania == []
        ustawienia.zmien(tmp_path, wylaczone_zrodla=["claude"])
        r = analiza("astra")
        assert wywolania == ["astra"] and r["raport"]["model"] == "astra"
        assert "GPT Astra" in k.get(r["raport"]["url"], headers=HOST).text


def test_krotki_opis():
    import ai
    assert ai.krotki_opis("serwery i sprzęt centrów danych.") == "serwery i sprzęt centrów danych"
    assert ai.krotki_opis("wiadomości z przemysłu lotniczego i kosmicznego", 40) == "wiadomości z przemysłu lotniczego"
    assert ai.krotki_opis("handel, e-commerce, marketing oraz logistyka sklepów", 40) == "handel, e-commerce, marketing"


def test_pokrycie_spolek(tmp_path):
    """D47: pokrycie liczone w tle dla akcji z portfela (bez ETF): 7 dni, bez powtórzeń rekomendacji;
    artykuł z kilku serwisów liczy się każdemu z nich."""
    from ustawienia import AGENCJE
    from zrodla.wiadomosci import Artykul
    folder = tmp_path / "wyciagi"
    folder.mkdir()
    _wyciag(folder / "w.xlsx", POZYCJE)
    dane = tmp_path / "dane"
    dane.mkdir()
    (dane / "ustawienia.json").write_text(json.dumps({"folder_wyciagow": str(folder)}), encoding="utf-8")
    teraz = int(time.time())
    zapytane = []

    def branzowe(spolki):
        zapytane.extend(x["ticker"] for x in spolki)
        return {x["ticker"]: {"artykuly": [
            Artykul("Nowy", "https://a.example/1", "Serwis A", "Branżowe: b", teraz - 3600, takze=["Serwis B"]),
            Artykul("Z agencji", "https://a.example/4", "Agencja", AGENCJE, teraz),
            Artykul("O temacie", "https://a.example/5", "Serwis C", "Branżowe: b", teraz, temat="HBM"),
            Artykul("O innej", "https://a.example/6", "Serwis C", "Branżowe: b", teraz),
            Artykul("Stary", "https://a.example/2", "Serwis A", "Branżowe: b", teraz - 8 * 86400),
            Artykul("Cel podniesiony", "https://a.example/3", "Serwis A", "Branżowe: b", teraz, rekomendacja=True)],
            "bledy": []} for x in spolki}

    from baza import Baza
    inny = {"dotyczy": "inny", "zdarzenie": "z", "rekomendacja": False}
    for t in ("AAA.US", "BBB.PL"):  # D102: artykuł o temacie z założenia nie wymienia spółki - liczy się mimo oceny „inny”
        Baza(dane / "skaner.db").zapisz_oceny(t, {"O temacie": inny, "O innej": inny}, "m")
    app = aplikacja.utworz(dane, PORT, lambda s: {}, pobierz_klasyfikacje=lambda s: {"typ": "EQUITY", "branza": "Semiconductors"},
                           pobierz_branzowe=branzowe)
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        d = k.get("/api/pokrycie", headers=HOST).json()
        for _ in range(400):  # liczenie w wątku w tle; zapas na obciążony komputer
            if not d["w_toku"]:
                break
            time.sleep(0.05)
            d = k.get("/api/pokrycie", headers=HOST).json()
    assert d["blad"] is None and sorted(zapytane) == ["AAA.US", "BBB.PL"]  # ETF CCC.UK pominięty
    assert {x["ticker"]: x["artykuly"] for x in d["spolki"]} == {"AAA.US": 2, "BBB.PL": 2}  # bez agencji (D95)
    assert d["serwisy"] == {"Serwis A": 1, "Serwis B": 1, "Serwis C": 1, "Agencja": 1} and d["szukane"] == {}


def test_branza_bez_numeru_decyzji(tmp_path):
    """Stara nazwa „Polska – rynek (D21)” w bazie zmienia się przy otwarciu na „Polska – rynek”."""
    from baza import Baza
    Baza(tmp_path / "s.db").uzupelnij_serwisy([{"nazwa": "PB", "adres": "https://pb.example/", "html": True,
                                                "branze": ["Polska – rynek (D21)", "x"], "platny": False}], "test")
    assert Baza(tmp_path / "s.db").serwisy()[0]["branze"] == ["Polska – rynek", "x"]


def test_waga_artykulu(tmp_path, monkeypatch):
    """D46: Haiku dostaje wydawcę, zwraca wagę z powodem; zła waga = brak; ocena bez wagi wraca do kolejki, reszta działa."""
    import ai
    from baza import Baza
    wejscia = []

    def wywolaj(folder, model, prompt, schemat, wejscie, czas_max=300):
        wejscia.append(json.loads(wejscie))
        return {"tytuly": [
            {"i": 0, "pl": "A", "dotyczy": "glowny", "zdarzenie": "Z1", "rekomendacja": False, "waga": "szum", "powod": "clickbait."},
            {"i": 1, "pl": "B", "dotyczy": "glowny", "zdarzenie": "Z2", "rekomendacja": False, "waga": "inna", "powod": ""}]}

    monkeypatch.setattr(ai, "_wywolaj", wywolaj)
    w = ai.ocen(["a", "b"], {}, tmp_path, [], ["Yahoo", ""])
    assert wejscia[0]["tytuly"] == [{"i": 0, "t": "a", "w": "Yahoo"}, {"i": 1, "t": "b"}]
    assert (w["a"]["waga"], w["a"]["powod"]) == ("szum", "clickbait") and w["b"]["waga"] is None
    b = Baza(tmp_path / "s.db")
    b.zapisz_oceny("INTC.US", w, "m")
    o = b.oceny("INTC.US", ["a", "b"])
    assert o["a"]["waga"] == "szum" and o["b"]["waga"] is None and o["b"]["zdarzenie"] == "Z2"


def test_analiza_zbiorcza(tmp_path):
    """D48, D85, D96: analiza zbiorcza w tle – wszystkie wiadomości z okresu, także z portali branżowych, bez szumu i starszych
    artykułów, jedno na zdarzenie, od najnowszych; treść od pobieracza, raport HTML z tekstem od modelu jako tekstem (bez wstrzykiwania HTML),
    plik tylko z dozwoloną nazwą."""
    teraz = int(time.time())

    def art(t, kanal="Google News EN", czas=teraz, wydawca="W"):
        return {"tytul": t, "url": f"https://a.example/{t}", "wydawca": wydawca, "kanal": kanal, "czas": czas, "typ": "wiadomość",
                "takze": [], "temat": None, "tylko_data": False, "rekomendacja": False, "strona": None}

    artykuly = [art("Intel A"), art("Intel B"), art("Intel A2"), art("Intel szum"), art("Intel stary", czas=teraz - 9 * 86400),
                art("Intel portal", "Branżowe: półprzewodniki"), art("Intel bez daty", czas=None), art("Intel B2", wydawca="X")]
    zdarzenia = {"Intel A": "ZA", "Intel B": "ZB", "Intel A2": "ZA", "Intel szum": "ZS", "Intel stary": "ZT", "Intel portal": "ZP",
                 "Intel bez daty": "ZN", "Intel B2": "ZB"}
    pobrane, wywolania = [], []

    def ocen(tytuly, spolka, folder, zd, wydawcy=()):
        return {t: {"pl": t, "dotyczy": "glowny", "zdarzenie": zdarzenia[t], "rekomendacja": False,
                    "waga": "szum" if "szum" in t else "zwykly", "powod": "x"} for t in tytuly}

    def uloz(zd, spolka, folder, istniejace):
        return {z: "Pamięć" for z, _ in zd}

    def tresci(arts, platne):
        pobrane.append([a["tytul"] for a in arts])
        return [{**a, "stan": "strona", "powod": None, "tekst": "treść"} for a in arts]

    def analizuj(spolka, zakres, arts, model, folder):
        wywolania.append((zakres, model))
        return {"wnioski": ["<script>alert(1)</script>"], "co_nowego": "nowe", "wplyw": "w", "ryzyka": [], "rozbieznosci": "",
                "zrodla": [{"i": 1, "stan": "strona"}, {"i": 2, "stan": "tytul"}]}

    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, None, None, None, lambda *a: (artykuly, []),
                           pobierz_klasyfikacje=lambda s: {"typ": "EQUITY", "branza": "Semiconductors"}, ocen=ocen, uloz_watki=uloz,
                           pobierz_tresci=tresci, analizuj=analizuj)
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        for _ in range(200):  # ocena i wątki w tle
            if all(a["watek"] for a in k.get("/api/wiadomosci", params={"ticker": "INTC.US"}, headers=HOST).json()["artykuly"]):
                break
            time.sleep(0.05)
        for zle in ({"okres": 7, "model": "gpt"}, {"okres": "7", "model": "opus"}, {"okres": 5, "model": "opus"}, {"okres": True, "model": "opus"}):
            assert k.post("/api/analiza", json={"ticker": "INTC.US", **zle}, headers={**HOST, "X-Skaner": "1"}).status_code == 400
        assert k.post("/api/analiza", json={"ticker": "INTC.US", "okres": 7, "model": "opus"},
                      headers={**HOST, "X-Skaner": "1"}).json() == {"w_toku": "opus"}
        for _ in range(200):
            s = k.get("/api/analiza", params={"ticker": "INTC.US"}, headers=HOST).json()
            if not s["w_toku"]:
                break
            time.sleep(0.05)
        r = s["ostatnie"]["7"]
        assert r["blad"] is None and r["model"] == "opus" and r["ile"] == 3
        odp = k.get(r["raport"]["url"], headers=HOST)
        html_ = odp.text
        assert odp.headers["content-security-policy"].startswith("default-src 'none'")
        assert k.get("/raporty/..%2Fskaner.db", headers=HOST).status_code == 404
        for okres in (365, 1):
            assert k.post("/api/analiza", json={"ticker": "INTC.US", "okres": okres, "model": "sonnet"},
                          headers={**HOST, "X-Skaner": "1"}).json() == {"w_toku": "sonnet"}
            for _ in range(200):
                if not k.get("/api/analiza", params={"ticker": "INTC.US"}, headers=HOST).json()["w_toku"]:
                    break
                time.sleep(0.05)
    # artykuł bez daty (np. kanał z datami z przyszłości) tylko we „wszystkich”, nigdy w okresie z datą
    assert pobrane == [["Intel A", "Intel B", "Intel portal"], ["Intel A", "Intel B", "Intel stary", "Intel portal", "Intel bez daty"],
                       ["Intel A", "Intel B", "Intel portal"]]
    assert wywolania == [("Analiza treści: wiadomości z 7 dni", "opus"), ("Analiza treści: wiadomości ze wszystkich pobranych", "sonnet"),
                         ("Analiza treści: wiadomości z 24 godz.", "sonnet")]
    assert "&lt;script&gt;" in html_ and "<script>" not in html_ and "Intel A" in html_ and "Intel B" not in html_  # D98: bez nieprzeczytanego
    assert "model: Claude Opus, wysiłek: wysoki" in html_


def test_analiza_w_paczkach(tmp_path, monkeypatch):
    """D96: bez limitu artykułów – paczki po 25 ze wspólną numeracją, scalenie w jeden raport; nieudana paczka jest jawna,
    nieudane scalenie nie kasuje wyników paczek, a błąd wszystkich paczek to błąd analizy."""
    import ai
    import pytest
    arts = [{"tytul": f"T{i}", "wydawca": "W", "czas": None, "url": f"https://a.example/{i}", "stan": "strona", "powod": None,
             "tekst": "x"} for i in range(1, 61)]
    zle = set()  # pierwsze numery paczek z błędem; "scalanie" = błąd scalenia

    def wywolaj(folder, model, prompt, schemat, wejscie, czas_max=300, mcp=(), wysilek=None):
        we = json.loads(wejscie)
        if "czesci" in we:
            if "scalanie" in zle:
                raise RuntimeError("limit")
            assert "zrodla" not in schemat["properties"] and mcp == () and all("zrodla" not in c for c in we["czesci"])
            return {"wnioski": [f"razem {len(we['czesci'])}"], "co_nowego": "", "wplyw": "", "ryzyka": [], "rozbieznosci": ""}
        nr = [a["i"] for a in we["artykuly"]]
        if nr[0] in zle:
            raise RuntimeError("limit")
        return {"wnioski": [f"od {nr[0]} [{nr[0]}]"], "co_nowego": f"n{nr[0]}", "wplyw": "", "ryzyka": [], "rozbieznosci": "",
                "zrodla": [{"i": i, "stan": "strona"} for i in (*nr, 999)]}

    monkeypatch.setattr(ai, "_wywolaj", wywolaj)
    licz = lambda: ai.analiza({"nazwa": "F", "symbol": "F"}, "z", arts, "sonnet", tmp_path)
    w = licz()
    assert w["wnioski"] == ["razem 3"] and [z["i"] for z in w["zrodla"]] == list(range(1, 61)) and w["metoda"].endswith("w 3 częściach")
    zle.add(26)
    w = licz()
    assert w["wnioski"] == ["razem 2"] and "nieudane: 1" in w["metoda"]
    assert [z["i"] for z in w["zrodla"] if z["stan"] == "tytul"] == list(range(26, 51))
    zle.add("scalanie")
    w = licz()
    assert w["wnioski"] == ["od 1 [1]", "od 51 [51]"] and w["co_nowego"] == "n1\nn51" and "scalanie nieudane" in w["metoda"]
    zle.update((1, 51))
    with pytest.raises(RuntimeError):
        licz()


def test_analiza_domena_i_powod(tmp_path, monkeypatch):
    """D86: model dostaje domenę wydawcy (do szukania z site:) i powód braku treści; Google News nie jest domeną wydawcy."""
    import ai
    wejscia = []

    def wywolaj(folder, model, prompt, schemat, wejscie, czas_max=300, mcp=(), wysilek=None):
        wejscia.append((prompt, json.loads(wejscie)))
        return {"wnioski": [], "co_nowego": "", "wplyw": "", "ryzyka": [], "rozbieznosci": "", "zrodla": []}

    monkeypatch.setattr(ai, "_wywolaj", wywolaj)
    arts = [{"tytul": "A", "wydawca": "Reuters", "czas": None, "url": "https://news.google.com/rss/articles/x",
             "strona": "https://www.reuters.com", "stan": "niepobrany", "powod": "Google News: robots.txt zabrania", "tekst": ""},
            {"tytul": "B", "wydawca": "W", "czas": None, "url": "https://www.w.example/b", "stan": "strona", "powod": None,
             "tekst": "treść"},
            {"tytul": "C", "wydawca": "G", "czas": None, "url": "https://news.google.com/rss/articles/y", "stan": "niepobrany",
             "powod": "Google News: robots.txt zabrania", "tekst": ""}]
    ai.analiza({"nazwa": "Intel", "symbol": "INTC"}, "z 7 dni", arts, "sonnet", tmp_path)
    prompt, we = wejscia[0]
    assert [a["i"] for a in we["artykuly"]] == [1, 2, 3]  # D94: numer przypisu = pozycja na liście źródeł
    assert [(a["domena"], a.get("powod"), a.get("tekst")) for a in we["artykuly"]] == [
        ("reuters.com", "Google News: robots.txt zabrania", None), ("w.example", None, "treść"), (None, "Google News: robots.txt zabrania", None)]
    assert "site:" in prompt and "news.google.com nie otwieraj" in prompt


def test_raport_przypisy():
    """D94, D98: [n] w treści to link do artykułu, w nowej karcie, z numerem z listy źródeł; artykuł nieprzeczytany znika
    z przypisów, źródeł i liczb; numer spoza wejścia i adres inny niż http(s) zostają tekstem, a tytuł z sieci nie wstrzykuje HTML."""
    import pytest
    import raport
    arts = [{"tytul": 'A "><script>', "wydawca": "Reuters", "czas": None, "url": "https://a.example/1?x=1&y=2", "stan": "strona", "powod": None},
            {"tytul": "B", "wydawca": "W", "czas": None, "url": "javascript:alert(1)", "stan": "strona", "powod": None},
            {"tytul": "Nieczytany", "wydawca": "X", "czas": None, "url": "https://x.example/", "stan": "niepobrany", "powod": "HTTP 403"},
            {"tytul": "C", "wydawca": "AP", "czas": None, "url": "https://c.example/", "stan": "niepobrany", "powod": "HTTP 403"}]
    wynik = {"wnioski": ["Wzrost [1].", "Spadek [1, 3, 4] i [2], rok [2026], [0]", "Bez źródła [3]."], "co_nowego": "- punkt [4][1]", "wplyw": "", "ryzyka": [],
             "rozbieznosci": "", "zrodla": [{"i": 1, "stan": "strona"}, {"i": 3, "stan": "tytul"}, {"i": 4, "stan": "siec"}]}
    h, ile = raport.zloz("T", "S", "M", 0, arts, wynik)
    tresc, zrodla = h.split("<h2>Źródła</h2>")
    jeden = ('<a href="https://a.example/1?x=1&amp;y=2" target="_blank" rel="noopener noreferrer" '
             'title="Reuters: A &quot;&gt;&lt;script&gt;">[1]</a>')
    trzy = '<a href="https://c.example/" target="_blank" rel="noopener noreferrer" title="AP: C">[3]</a>'
    assert f"<li>Wzrost {jeden}.</li>" in tresc and f"Spadek {jeden} {trzy} i [2], rok [2026], [0]" in tresc and f"<li>punkt {trzy}{jeden}</li>" in tresc
    assert "<script>" not in h and "javascript:" not in h and 'target="_blank"' in zrodla
    assert "Bez źródła" not in h and "Nieczytany" not in h and "x.example" not in h and "· artykuły: 3 (ze stron: 2, z sieci przez model: 1)." in h
    assert ile == {"strona": 2, "bigdata": 0, "siec": 1}  # stan od modelu trafia do właściwego artykułu
    with pytest.raises(LookupError):
        raport.zloz("T", "S", "M", 0, arts[2:3], {**wynik, "zrodla": []})


def test_raport_bez_zdan_z_nieprzeczytanych():
    """D99: fragment do przypisu, którego wszystkie numery to artykuły nieprzeczytane, znika w całości; reszta tekstu bez zmian."""
    from raport import _tylko_przeczytane
    for tekst, oczekiwany in (
            ("Popyt rośnie [1]. Siedmiu nie przeczytano [8][9]. Koniec.", "Popyt rośnie [1]. Koniec."),
            ("Popyt rośnie. [1] Spadek. [9] Koniec.", "Popyt rośnie. [1] Koniec."),  # przypis po kropce
            ("Oba źródła [1][9]. Bez przypisu, rok [2026].", "Oba źródła [1][9]. Bez przypisu, rok [2026]."),
            ("Ledger potwierdził błąd. Dotyczy starych adresów. Klienci czekają [9].", ""),  # jeden przypis do kilku zdań
            ("Popyt rośnie [1]. Błąd w aplikacji. Dotyczy adresów [9]. Koniec [2].", "Popyt rośnie [1]. Koniec [2]."),
            ("Zysk w 2027 r. [9] 12 tys. USD [8, 9]. 12 firm kupuje [1].", "12 firm kupuje [1]."),
            ("Popyt rośnie [1], cena spada [9]. Dalej.", "Popyt rośnie [1], cena spada [9]. Dalej."),
            ("Plotka [9]. Kierunek: pozytywny.", ""),
            ("Wstęp:\n- Spadek [9]. Wzrost [1].\n- Plotka [8].\nKoniec", "Wstęp:\n- Wzrost [1].\nKoniec"),
            ("Plotka [9].", ""), ("[9]", ""), (None, "")):
        assert _tylko_przeczytane(tekst, {8, 9}) == oczekiwany


def test_raport_naglowek():
    """D99: jeden artykuł i jeden dzień bez „1 artykułów” i bez zakresu „14.12–14.12”."""
    import raport
    dzien = int(time.mktime((2026, 12, 14, 9, 0, 0, 0, 0, -1)))
    arts = [{"tytul": f"T{i}", "wydawca": "W", "czas": dzien + i * 86400, "url": "https://a.example/", "stan": "strona", "powod": None} for i in (0, 0, 1)]
    pusty = {"wnioski": [], "co_nowego": "", "wplyw": "", "ryzyka": [], "rozbieznosci": ""}
    assert "· artykuły z 14.12: 1 (ze stron: 1)." in raport.zloz("T", "S", "M", 0, arts[:1], pusty)[0]
    assert "· artykuły z 14.12: 2 (" in raport.zloz("T", "S", "M", 0, arts[:2], pusty)[0]
    assert "· artykuły z 14.12–15.12: 3 (" in raport.zloz("T", "S", "M", 0, arts, pusty)[0]


def test_do_analizy_bierze_artykul_ktory_da_sie_otworzyc():
    """D99: z jednego zdarzenia najnowszy artykuł spoza Google News i serwisów płatnych; gdy takiego nie ma – najnowszy."""
    teraz = int(time.time())

    def art(url, zdarzenie, minut, strona=None):
        return {"url": url, "strona": strona, "zdarzenie": zdarzenie, "czas": teraz - minut * 60, "dotyczy": "glowny", "temat": None,
                "rekomendacja": False, "waga": "zwykly"}

    google = "https://news.google.com/rss/articles/"
    arts = [art(google + "a", "Z1", 1), art(google + "b", "Z2", 2), art("https://www.platny.example/1", "Z3", 3),
            art("https://a.example/1", "Z1", 4), art("https://a.example/2", "Z1", 5), art(google + "c", "Z2", 6),
            art("https://b.example/3", "Z3", 7), art("https://c.example/stary", "Z2", 2 * 24 * 60)]
    wybrane = [a["url"] for a in aplikacja.do_analizy(arts, 1, {"platny.example"})]
    assert wybrane == ["https://a.example/1", google + "b", "https://b.example/3"]


def test_analiza_platne_i_blad_po_udanej(tmp_path, monkeypatch):
    """D98: serwis płatny nie trafia do modelu, a gdy nie zostaje nic – jawny błąd bez wywołania modelu.
    D99: po błędzie zostaje link do ostatniego udanego raportu."""
    teraz, stany, wywolania = int(time.time()), {}, []
    artykuly = [{"tytul": t, "url": f"https://{h}/{t}", "wydawca": "W", "kanal": "Yahoo", "czas": teraz, "typ": "wiadomość", "takze": [],
                 "temat": None, "tylko_data": False, "rekomendacja": False, "strona": None}
                for t, h in (("Intel A", "a.example"), ("Intel B", "seekingalpha.com"))]

    def tresci(arts, platne):
        assert platne == {"digitimes.com"}
        return [{**a, "stan": stany.get(a["tytul"], "strona"), "powod": None, "tekst": "x"} for a in arts]

    def analizuj(spolka, zakres, arts, model, folder):
        wywolania.append([a["tytul"] for a in arts])
        return {"wnioski": ["w [1]"], "co_nowego": "", "wplyw": "", "ryzyka": [], "rozbieznosci": "", "zrodla": []}

    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, None, None, None, lambda *a: (artykuly, []),
                           pobierz_klasyfikacje=lambda s: {"typ": "EQUITY", "branza": "Semiconductors"},
                           pobierz_tresci=tresci, analizuj=analizuj)
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        def analiza(model):
            k.post("/api/analiza", json={"ticker": "INTC.US", "okres": 7, "model": model}, headers={**HOST, "X-Skaner": "1"}).raise_for_status()
            for _ in range(200):
                s = k.get("/api/analiza", params={"ticker": "INTC.US"}, headers=HOST).json()
                if not s["w_toku"]:
                    return s["ostatnie"]["7"]
                time.sleep(0.05)
            raise AssertionError("analiza została w toku")

        stany["Intel B"] = "pominiety"
        udana = analiza("sonnet")
        assert udana["blad"] is None and wywolania == [["Intel A"]]
        stany["Intel A"] = "pominiety"
        for model in ("sonnet", "opus"):  # błąd tego samego i drugiego modelu
            r = analiza(model)
            assert "nie udało się przeczytać" in r["blad"] and r["raport"] == udana["raport"] and r["raport"]["model"] == "sonnet"
        assert len(wywolania) == 1 and k.get(r["raport"]["url"], headers=HOST).status_code == 200

        def zablokowana(*a):
            raise sqlite3.OperationalError("database is locked")
        monkeypatch.setattr("baza.Baza.zapisz_analize", zablokowana)
        monkeypatch.setattr(threading, "excepthook", lambda a: None)
        analiza("sonnet")  # D100: nieudany zapis wyniku nie zostawia analizy „w toku” do restartu


def test_raport_akapity_i_listy():
    """D48: punkty „- ” od modelu jako lista, reszta jako akapity, tekst zawsze z ucieczką HTML."""
    import raport
    h = raport._akapity("Wstęp:\n- jeden <b>\n- dwa\n\nKoniec")
    assert h == "<p>Wstęp:</p><ul><li>jeden &lt;b&gt;</li><li>dwa</li></ul><p>Koniec</p>"
    assert raport._akapity("") == "<p>–</p>"


def test_tekst_skilla():
    """D59: metoda analizy z kopii skilla w repozytorium – SKILL.md i szablon raportu."""
    import ai
    tekst = ai.tekst_skilla()
    assert "Bigdata Company Brief" in tekst and len(tekst) > 5000


def test_trendforce_na_strone_html(tmp_path):
    """2026-12-05: zarchiwizowany martwy kanał RSS TrendForce przechodzi na stronę HTML, aktywny, z zachowanym opisem."""
    from baza import Baza
    b = Baza(tmp_path / "s.db")
    b.uzupelnij_serwisy([{"nazwa": "TrendForce", "adres": "https://www.trendforce.com/news/rss", "html": False,
                          "branze": ["półprzewodniki"], "platny": False}], "P1")
    id_ = b.serwisy()[0]["id"]
    b.zapisz_kontrole(id_, 1, None, 0, 1, "brak nowych wpisów od 156 dni")
    b.zapisz_opisy({"https://www.trendforce.com/news/rss": "ceny DRAM"})
    s = Baza(tmp_path / "s.db").serwisy()[0]
    assert (s["adres"], s["html"], s["stan"], s["powod"], s["opis"]) == ("https://www.trendforce.com/news/", True, "aktywny", None, "ceny DRAM")


def test_tekst_strony_najdluzszy_article():
    """TheElec: pierwszy element article to menu – treść z elementu z największą ilością tekstu."""
    from zrodla.tresc import tekst_strony
    menu = "<article class='gnb'><p>" + "Menu serwisu z długą listą działów i odnośników " * 2 + "</p></article>"
    tresc = "<article id='tresc'>" + "".join(f"<p>Akapit numer {i} z treścią artykułu o pamięciach HBM i cenach DRAM.</p>" for i in range(3)) + "</article>"
    assert tekst_strony(f"<html><body>{menu}{tresc}</body></html>").startswith("Akapit numer 0")
    assert tekst_strony("<html><body><p>" + "Tekst bez elementu article, ale z akapitem. " * 2 + "</p></body></html>")


def test_ustawienia(tmp_path, monkeypatch):
    """Ustawienia: folder wyciągów sprawdzany przed zapisem, klucz w DPAPI (nigdy nie wraca w API), klucz odrzucony
    przez serwis niezapisany, klucz z Ustawień przed zmienną środowiskową, adres dla SEC."""
    import ustawienia
    monkeypatch.delenv("FINNHUB_KEY", raising=False)
    monkeypatch.setenv("FMP_KEY", "zmienna-fmp")
    folder = tmp_path / "wyciagi"
    folder.mkdir()
    _wyciag(folder / "w.xlsx", POZYCJE)
    dane, sprawdzone = tmp_path / "dane", []

    def sprawdz(nazwa, k):
        sprawdzone.append((nazwa, k))
        return (False, True, "serwis odrzucił klucz (HTTP 401)") if k == "zly-klucz" else (True, False, "działa")

    app = aplikacja.utworz(dane, PORT, lambda s: {}, None, None, None, None, sprawdz_klucz=sprawdz)
    P = {**HOST, "X-Skaner": "1"}
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        s = k.get("/api/ustawienia", headers=HOST).json()
        assert "blad" in s["wyciag"] and s["klucze"]["finnhub"]["skad"] is None and s["klucze"]["fmp"]["skad"] == "zmienna"
        assert k.post("/api/ustawienia/wyciag", json={"folder": str(tmp_path / "nie-ma")}, headers=P).status_code == 400
        s = k.post("/api/ustawienia/wyciag", json={"folder": str(folder)}, headers=P).json()
        assert s["wyciag"]["plik"] == "w.xlsx" and s["wyciag"]["pozycji"] == 3  # wiersze z kategorią STOCK/ETF
        assert k.post("/api/ustawienia/klucz", json={"nazwa": "finnhub", "klucz": "zly-klucz"}, headers=P).status_code == 400
        assert ustawienia.klucz("finnhub", dane) == (None, None)
        s = k.post("/api/ustawienia/klucz", json={"nazwa": "finnhub", "klucz": "dobry-klucz"}, headers=P).json()
        assert s["klucze"]["finnhub"]["skad"] == "ustawienia" and s["klucze"]["finnhub"]["kontrola"]["dziala"]
        assert "dobry-klucz" not in json.dumps(s) and "dobry-klucz" not in (dane / "ustawienia.json").read_text(encoding="utf-8")
        assert ustawienia.klucz("finnhub", dane) == ("dobry-klucz", "ustawienia")
        k.post("/api/ustawienia/klucz", json={"nazwa": "fmp", "klucz": ""}, headers=P)  # sprawdź klucz ze zmiennej
        assert sprawdzone[-1] == ("fmp", "zmienna-fmp")
        s = k.post("/api/ustawienia/klucz/usun", json={"nazwa": "finnhub"}, headers=P).json()
        assert s["klucze"]["finnhub"]["skad"] is None and s["klucze"]["finnhub"]["kontrola"] is None
        assert k.post("/api/ustawienia/sec", json={"adres": "to nie adres"}, headers=P).status_code == 400
        assert k.post("/api/ustawienia/sec", json={"adres": "a+sec@example.com"}, headers=P).json()["sec"] == "a+sec@example.com"
    assert ustawienia.wczytaj(dane)["sec_user_agent"] == "SkanerGieldowy a+sec@example.com"


def test_wszystkie_trasy(tmp_path):
    """D111: moduły z trasy/ rejestrują ten sam zestaw tras co dawna jedna funkcja utworz."""
    oczekiwane = """/api/analiza GET;/api/analiza POST;/api/fundamenty GET;/api/jakosc GET;/api/kalendarz GET;/api/konkurencja GET;
        /api/mapa GET;/api/obserwowane POST;/api/odswiez POST;/api/otworz POST;/api/podsumowania GET;/api/podsumowania POST;
        /api/pokrycie GET;/api/portale GET;/api/portale/decyzja POST;/api/portale/szukaj POST;/api/projekcje GET;/api/raporty GET;
        /api/rekomendacje_gpw GET;/api/spolka GET;/api/stan GET;/api/streszczenia GET;/api/streszczenia POST;/api/szukaj GET;
        /api/szukaj_szerzej GET;/api/ustawienia GET;/api/ustawienia/klucz POST;/api/ustawienia/klucz/usun POST;
        /api/ustawienia/model_oceny POST;/api/ustawienia/sec POST;/api/ustawienia/wyciag POST;/api/ustawienia/zrodlo POST;
        /api/wiadomosci GET;/api/wlasciciele GET;/api/wydarzenia GET;/api/wydarzenia POST;/api/wykres GET;/api/zdarzenia GET;
        /api/zrodla GET;/api/zrodla/przywroc POST;/raporty/{plik} GET"""
    app = aplikacja.utworz(tmp_path, PORT)
    trasy = {f"{r.path} {m}" for r in app.routes for m in (getattr(r, "methods", None) or ())}
    assert trasy == {t.strip() for t in oczekiwane.split(";")}


def test_kazda_funkcja_ma_bramke():
    """D30, D111: każda funkcja pobierająca z utworz ma bramkę źródła albo zapisany powód, że jej nie potrzebuje."""
    import inspect

    import ustawienia
    parametry = set(inspect.signature(aplikacja.utworz).parameters) - {"folder_danych", "port"}
    assert parametry == set(aplikacja.ZRODLA_FUNKCJI) | set(aplikacja.BEZ_BRAMKI)
    assert not set(aplikacja.ZRODLA_FUNKCJI) & set(aplikacja.BEZ_BRAMKI)
    nazwy = {z for v in aplikacja.ZRODLA_FUNKCJI.values() for z in (v if isinstance(v, list) else [v]) if isinstance(z, str)}
    assert nazwy <= ustawienia.ID_ZRODEL, nazwy - ustawienia.ID_ZRODEL


def test_wylaczone_zrodla(tmp_path):
    """D30: źródło wyłączone w Ustawieniach nie jest odpytywane; odpowiedź niesie „wyłączone w Ustawieniach”."""
    import ustawienia
    wywolania = []

    def raporty(gielda, symbol, usa, ua):
        wywolania.append(symbol)
        return {"zrodlo": "x", "raporty": [], "blad": None}

    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, None, None, None, None, None, raporty)
    P = {**HOST, "X-Skaner": "1"}
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        assert all(z["wlaczone"] for z in k.get("/api/ustawienia", headers=HOST).json()["zrodla"])
        assert k.post("/api/ustawienia/zrodlo", json={"id": "nie-ma", "wlaczone": False}, headers=P).status_code == 400
        s = k.post("/api/ustawienia/zrodlo", json={"id": "espi", "wlaczone": False}, headers=P).json()
        assert [z["id"] for z in s["zrodla"] if not z["wlaczone"]] == ["espi"]
        r = k.get("/api/raporty", params={"ticker": "PKO.PL"}, headers=HOST).json()
        assert r["blad"] == ustawienia.WYLACZONE and wywolania == []
        k.get("/api/raporty", params={"ticker": "AMD.US"}, headers=HOST)
        assert wywolania == ["AMD"]  # SEC włączony
        k.post("/api/ustawienia/zrodlo", json={"id": "espi", "wlaczone": True}, headers=P)
    assert "wylaczone_zrodla" not in ustawienia.wczytaj(tmp_path)
    assert ustawienia.zrodlo_kanalu("Google News (PL)") == "google" and ustawienia.zrodlo_kanalu("Branżowe: X") == "portale"
    assert ustawienia.zrodlo_kanalu("Strefa Inwestorów") == "bankier" and ustawienia.zrodlo_kanalu(ustawienia.AGENCJE) == "agencje"


def test_reczne_z_opisem():
    """Serwisy do ręcznego sprawdzenia: każdy z opisem, jeden link na serwis także przy kilku branżach spółki."""
    from zrodla import branzowe
    r = branzowe.do_sprawdzenia("AMD", ["półprzewodniki", "oprogramowanie dla firm i chmura"])
    assert [x["serwis"] for x in r] == ["The Next Platform", "Blocks & Files", "The Register", "HPCwire"]
    assert all(x["opis"] and "powod" not in x and "AMD" in x["url"] for x in r)
    assert {s for lista in branzowe.RECZNE.values() for s, _ in lista} == set(branzowe.OPISY_RECZNYCH)


def test_nieobslugiwana_gielda_nie_przerywa_portfela(tmp_path):
    """D61: symbol z nieznanym przyrostkiem zostaje na liście z jawnym brakiem; reszta portfela ma kursy."""
    folder = tmp_path / "wyciagi"
    folder.mkdir()
    _wyciag(folder / "w.xlsx", POZYCJE + [["My Trades", "Firma D", "DDD.XX", "STOCK", "", 1, 10.0, "", 9.0],
                                          ["My Trades", "Firma E", "VOLVB.SE", "STOCK", "", 1, 10.0, "", 9.0]])
    dane = tmp_path / "dane"
    dane.mkdir()
    (dane / "ustawienia.json").write_text(json.dumps({"folder_wyciagow": str(folder)}), encoding="utf-8")
    teraz = int(time.time())
    app = aplikacja.utworz(dane, PORT, lambda symbole: {s: Notowanie(1.0, 0.0, "SEK", teraz, "REGULAR") for s in symbole})
    app.state.odswiezacz.odswiez()
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        poz = {p["ticker"]: p for p in k.get("/api/stan", headers=HOST).json()["portfel"]["pozycje"]}
    assert poz["DDD.XX"]["kurs"] is None and poz["DDD.XX"]["gielda"] is None
    assert poz["DDD.XX"]["blad"] == "giełda XX nieobsługiwana" and poz["DDD.XX"]["symbol"] == "DDD"
    assert poz["AAA.US"]["kurs"]["cena"] == 1.0
    assert poz["VOLVB.SE"]["gielda"] == "st" and poz["VOLVB.SE"]["kurs"]["cena"] == 1.0
    assert app.state.odswiezacz._odstep() > 0


def test_mapa_portfela_wszystkie_pozycje(tmp_path):
    """D78: każda pozycja wyciągu na liście; wartość w USD (pensy / 100), brak kursu i ETF bez kapitalizacji jawnie."""
    folder = tmp_path / "wyciagi"
    folder.mkdir()
    _wyciag(folder / "w.xlsx", POZYCJE)
    dane = tmp_path / "dane"
    dane.mkdir()
    (dane / "ustawienia.json").write_text(json.dumps({"folder_wyciagow": str(folder)}), encoding="utf-8")
    teraz = int(time.time())

    def pobierz(symbole):
        wynik = {"AAA": Notowanie(10.0, 1.5, "USD", teraz - 60, "REGULAR"), "BBB.WA": ConnectionError("brak sieci"),
                 "CCC.L": Notowanie(200.0, -0.5, "GBp", teraz - 60, "REGULAR")}
        return {s: wynik.get(s) for s in symbole}
    klasyf = {"AAA": {"typ": "EQUITY", "sektor": "Technology", "kapitalizacja": 1e9, "waluta": "USD"},
              "BBB.WA": {"typ": "EQUITY", "sektor": "Financial Services", "kapitalizacja": 4e9, "waluta": "PLN"},
              "CCC.L": {"typ": "ETF", "sektor": None, "kapitalizacja": None, "waluta": "GBp"}}
    app = aplikacja.utworz(dane, PORT, pobierz, pobierz_klasyfikacje=lambda s: klasyf[s],
                           pobierz_kurs_waluty=lambda w: {"USD": 1.0, "PLN": 0.25, "GBP": 1.3}[w])
    app.state.odswiezacz.odswiez()
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        d = k.get("/api/mapa", headers=HOST).json()
    poz = {p["ticker"]: p for p in d["pozycje"]}
    assert list(poz) == ["AAA.US", "BBB.PL", "CCC.UK"]
    assert poz["AAA.US"]["wartosc_usd"] == 30.0 and poz["AAA.US"]["kapitalizacja_usd"] == 1e9
    assert poz["AAA.US"]["sektor"] == "Technology" and poz["AAA.US"]["zmiana_proc"] == 1.5
    assert poz["BBB.PL"]["wartosc_usd"] is None and poz["BBB.PL"]["blad"].startswith("brak kursu z Yahoo Finance")
    assert poz["BBB.PL"]["kapitalizacja_usd"] == 1e9  # 4 mld PLN × 0,25
    assert poz["CCC.UK"]["wartosc_usd"] == pytest.approx(200.0 * 3 * 1.3 / 100)
    assert poz["CCC.UK"]["kapitalizacja_usd"] is None and poz["CCC.UK"]["blad_kap"] == "ETF bez kapitalizacji"
    assert poz["AAA.US"]["okres"] is None and poz["AAA.US"]["blad_okresu"] is None  # dzień: bez świec


def test_mapa_portfela_okres(tmp_path):
    """D79: zmiana z okresu ze świec dziennych; brak świec jawnie; nieznany okres odrzucony."""
    folder = tmp_path / "wyciagi"
    folder.mkdir()
    _wyciag(folder / "w.xlsx", POZYCJE)
    dane = tmp_path / "dane"
    dane.mkdir()
    (dane / "ustawienia.json").write_text(json.dumps({"folder_wyciagow": str(folder)}), encoding="utf-8")
    teraz = int(time.time())

    def pobierz(symbole):
        return {s: Notowanie(12.0, 1.0, "USD", teraz - 60, "REGULAR") for s in symbole}

    od = aplikacja.poczatek_okresu("m", date.today()).isoformat()
    przed = (date.fromisoformat(od) - timedelta(days=3)).isoformat()
    swiece = {"AAA": [{"t": przed, "c": 10.0}, {"t": "2999-01-01", "c": 11.0}], "BBB.WA": [], "CCC.L": ConnectionError("brak sieci")}
    zakresy = []

    def historia(symbol, interwal, zakres):
        zakresy.append((interwal, zakres))
        if isinstance(swiece[symbol], Exception):
            raise swiece[symbol]
        return swiece[symbol]
    app = aplikacja.utworz(dane, PORT, pobierz, historia, pobierz_klasyfikacje=lambda s: {},
                           pobierz_kurs_waluty=lambda w: 1.0)
    app.state.odswiezacz.odswiez()
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        assert k.get("/api/mapa?okres=x", headers=HOST).status_code == 400
        d = k.get("/api/mapa?okres=m", headers=HOST).json()
    poz = {p["ticker"]: p for p in d["pozycje"]}
    assert d["od"] == od and set(zakresy) == {("1d", "2y")}
    assert poz["AAA.US"]["okres"] == {"z": pytest.approx(20.0), "od": przed, "przed": 10.0, "teraz": 12.0, "krotko": False}
    assert poz["BBB.PL"]["okres"] is None and poz["BBB.PL"]["blad_okresu"] == "brak świec z Yahoo Finance"
    assert poz["CCC.UK"]["blad_okresu"] == "brak świec z Yahoo Finance (ConnectionError)"


def test_poczatek_i_zmiana_okresu():
    """D79: miesiąc kalendarzowy z obciętym dniem; spółka notowana krócej – od pierwszej sesji."""
    assert aplikacja.poczatek_okresu("m", date(2026, 3, 31)) == date(2026, 2, 28)
    assert aplikacja.poczatek_okresu("k", date(2026, 1, 15)) == date(2025, 10, 15)
    assert aplikacja.poczatek_okresu("r", date(2028, 2, 29)) == date(2027, 2, 28)
    assert aplikacja.poczatek_okresu("r0", date(2026, 12, 8)) == date(2025, 12, 31)
    assert aplikacja.poczatek_okresu("t", date(2026, 1, 3)) == date(2025, 12, 27)
    z = aplikacja.zmiana_okresu([{"t": "2026-05-04", "c": 8.0}, {"t": "2026-05-05", "c": None}, {"t": "2026-05-06", "c": 9.0}], "2026-01-01", None)
    assert z == {"z": pytest.approx(12.5), "od": "2026-05-04", "przed": 8.0, "teraz": 9.0, "krotko": True}
    assert aplikacja.zmiana_okresu([], "2026-01-01", 5.0) is None


def test_szukaj_gpw_i_rynki(tmp_path):
    """D83: spółki z GPW z listy skanera bez polskich znaków, przed Yahoo Search i bez powtórzeń; lista w pamięci;
    błąd listy – jawny dopisek; D84: kryptowaluty i waluty ze stałej listy."""
    wywolania = []

    def lista():
        wywolania.append(1)
        return [{"symbol": "ZAB.WA", "nazwa": "Zabka Group S.A."}, {"symbol": "KTY.WA", "nazwa": "Grupa Kety S.A."},
                {"symbol": "PEO.WA", "nazwa": "Bank Polska Kasa Opieki S.A."}]

    def szukaj(fraza):
        return [{"symbol": "ZAB.WA", "nazwa": "Zabka", "gielda": "Warsaw", "gielda_yahoo": "WSE", "kategoria": "STOCK"},
                {"symbol": "ZABK", "nazwa": "Inna", "gielda": "NYSE", "gielda_yahoo": "NYQ", "kategoria": "STOCK"}]

    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, pobierz_szukaj=szukaj, pobierz_spolki_gpw=lista)
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        d = k.get("/api/szukaj", params={"q": "Żabka"}, headers=HOST).json()
        assert [x["ticker"] for x in d["wyniki"]] == ["ZAB.PL", "ZABK.US"] and d["wyniki"][0]["gielda"] == "GPW"
        assert [x["ticker"] for x in k.get("/api/szukaj", params={"q": "kęty"}, headers=HOST).json()["wyniki"]][0] == "KTY.PL"
        # nazwa handlowa inna niż prawna (Pekao) – tylko po symbolu albo nazwie z Yahoo
        assert [x["ticker"] for x in k.get("/api/szukaj", params={"q": "kasa opieki"}, headers=HOST).json()["wyniki"]][0] == "PEO.PL"
        assert [x["ticker"] for x in k.get("/api/szukaj", params={"q": "PEO"}, headers=HOST).json()["wyniki"]][0] == "PEO.PL"
        w = k.get("/api/szukaj", params={"q": "złoty"}, headers=HOST).json()["wyniki"]
        assert {x["ticker"] for x in w if x["kategoria"] == "WALUTA"} == {"EURPLN.FX", "USDPLN.FX", "CHFPLN.FX", "GBPPLN.FX"}
        w = k.get("/api/szukaj", params={"q": "btc"}, headers=HOST).json()["wyniki"]
        assert w[0] == {"symbol": "BTC", "nazwa": "Bitcoin", "gielda": "kryptowaluty", "kategoria": "KRYPTO", "ticker": "BTC.KR"}
    assert len(wywolania) == 1  # lista GPW z pamięci 24 godz.

    def zla_lista():
        raise TimeoutError
    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, pobierz_szukaj=szukaj, pobierz_spolki_gpw=zla_lista)
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        d = k.get("/api/szukaj", params={"q": "zabka"}, headers=HOST).json()
    assert d["blad_gpw"] == "lista spółek z GPW niedostępna: TimeoutError" and d["wyniki"][0]["ticker"] == "ZAB.PL"


def test_trafienie_i_bez_ogonkow():
    f = aplikacja.bez_ogonkow
    assert f("Żabka Łódź Kęty") == "zabka lodz kety"
    assert aplikacja.trafienie("pko", "pko", "powszechna") == 0
    assert aplikacja.trafienie("pk", "pko", "x") == 1
    assert aplikacja.trafienie("kety", "kty", "grupa kety s.a.") == 2
    assert aplikacja.trafienie("ety", "kty", "grupa kety s.a.") == 3
    assert aplikacja.trafienie("et", "kty", "grupa kety s.a.") is None  # krótki fragment w środku słowa


def test_rynki_w_panelu_statystyki_i_wiadomosci(tmp_path):
    """D84: kryptowaluty i waluty w /api/stan, statystyki ze świec zamiast profilu; portale branżowe tylko dla kryptowalut (D109)."""
    teraz = int(time.time())
    wiad = []

    def wiadomosci(gielda, nazwa, symbol, symbol_yahoo, symbol_usa, serwisy, nazwy, tematy):
        wiad.append((gielda, nazwa, symbol, symbol_yahoo, symbol_usa, serwisy))
        return [], []
    swiece = [{"t": f"2026-01-{d:02d}", "h": 11.0, "l": 9.0, "c": 10.0 + d / 10} for d in range(1, 31)]
    app = aplikacja.utworz(tmp_path, PORT, lambda s: {x: Notowanie(5.0, 1.0, "USD", teraz, "REGULAR") for x in s},
                           lambda s, i, z: swiece, pobierz_profil=lambda s: pytest.fail("profil spółki dla instrumentu"),
                           pobierz_wiadomosci=wiadomosci, pobierz_klasyfikacje=lambda s: pytest.fail("branże dla instrumentu"))
    app.state.odswiezacz.odswiez()
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        s = k.get("/api/stan", headers=HOST).json()
        r = {x["ticker"]: x for x in s["rynki"]}
        assert len(r) == 15 and r["BTC.KR"]["gielda"] == "kr" and r["EURPLN.FX"]["kategoria"] == "WALUTA"
        assert r["BTC.KR"]["kurs"]["cena"] == 5.0 and r["BTC.KR"]["blad"] is None and isinstance(s["sesja_walut"], bool)
        st = k.get("/api/spolka", params={"ticker": "BTC.KR"}, headers=HOST).json()
        assert st["rynek"] and st["statystyki"]["max_52t"] == 11.0 and st["statystyki"]["zmiennosc_30d_proc"] is not None
        assert k.get("/api/wiadomosci", params={"ticker": "EURPLN.FX"}, headers=HOST).status_code == 200
        assert k.get("/api/wiadomosci", params={"ticker": "BTC.KR"}, headers=HOST).json()["spolka"]["branze"] == ["kryptowaluty"]
    assert wiad[0] == ("FX", "euro / złoty", "EURPLN", "EURPLN=X", None, ())
    krypto = {s[1] for s in wiad[1][5] if s[0] == "kryptowaluty"}  # D109
    assert {"TokenPost", "Cointelegraph"} <= krypto


def test_kandydat_z_listy_startowej_nie_czeka(tmp_path):
    """D109: TokenPost znaleziony przy PHG wchodzi do kryptowalut i znika z propozycji; inni kandydaci czekają dalej."""
    from baza import Baza
    b = Baza(tmp_path / "skaner.db")
    b.zapisz_kandydatow("PHG.US", [
        {"branza": "półprzewodniki", "host": h, "nazwa": h, "strona": f"https://www.{h}", "skad": "w danych: 2 artykuły o spółce"}
        for h in ("tokenpost.com", "nowy-portal.com")], 1)
    aplikacja.utworz(tmp_path, PORT, lambda s: {}, lambda s, i, z: [])
    assert [k["host"] for k in b.kandydaci()] == ["nowy-portal.com"]
    assert [s["branze"] for s in b.serwisy() if s["nazwa"] == "TokenPost"] == [["kryptowaluty"]]


def test_odswiezanie_tylko_w_sesji(monkeypatch):
    """D84: co 5 min tylko instrumenty w sesji (kryptowaluty zawsze), pełne odświeżenie – wszystkie."""
    from baza import Baza
    import gieldy
    from odswiezanie import Odswiezacz
    pobrane = []

    def pobierz(symbole):
        pobrane.append(sorted(symbole))
        return {}
    monkeypatch.setattr(gieldy, "w_sesji_xtb", lambda p, t: p == "KR")
    o = Odswiezacz(Baza(":memory:"), lambda: ["AAA.US", "BTC.KR", "EURPLN.FX"], pobierz)
    o.odswiez(tylko_w_sesji=True)
    assert pobrane[-1] == ["BTC-USD"] and o.ostatnie_pelne is None
    o.odswiez()
    assert pobrane[-1] == ["AAA", "BTC-USD", "EURPLN=X"] and o.ostatnie_pelne is not None
    assert o._odstep() == 5 * 60


def test_odswiez_artykuly(tmp_path):
    """D87: „Odśwież artykuły” pobiera wiadomości od razu (bez 30-minutowej pamięci) i kanały branżowe od nowa."""
    from zrodla import wiadomosci as wiadomosci_
    wywolania = []

    def zbierz(*a):
        wywolania.append(a)
        return [], []

    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, None, None, None, zbierz,
                           pobierz_klasyfikacje=lambda s: {"typ": "EQUITY", "branza": "Semiconductors"})
    wiadomosci_._rss_pamiec["https://portal.example/rss"] = (time.time(), [])
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        k.get("/api/wiadomosci", params={"ticker": "INTC.US"}, headers=HOST)
        k.get("/api/wiadomosci", params={"ticker": "INTC.US"}, headers=HOST)
        assert len(wywolania) == 1
        k.get("/api/wiadomosci", params={"ticker": "INTC.US", "odswiez": "true"}, headers=HOST)
        assert len(wywolania) == 2
    wiadomosci_.zapomnij(["https://portal.example/rss"])
    assert "https://portal.example/rss" not in wiadomosci_._rss_pamiec


@pytest.mark.parametrize("wyjscie, powod", [
    ((1, json.dumps({"is_error": True, "subtype": "success", "result": "You've hit your limit"})), "claude -p: You've hit your limit"),
    ((0, json.dumps({"is_error": False, "subtype": "success", "result": "tekst"})), "claude -p: odpowiedź poza schematem"),
    ((1, "Error: unknown option"), "claude -p: kod 1, Error: unknown option"), ((1, ""), "claude -p: kod 1, brak odpowiedzi")])
def test_blad_claude_z_powodem(tmp_path, monkeypatch, wyjscie, powod):
    """Powód od Claude Code dociera do interfejsu zamiast samego „RuntimeError”."""
    import ai
    from baza import Baza
    monkeypatch.setattr(ai, "sciezka_claude", lambda: "claude.exe")
    monkeypatch.setattr(ai, "_uruchom", lambda *a: wyjscie)
    kolejka = ai.KolejkaOceny(Baza(tmp_path / "k.db"), tmp_path)
    kolejka.zglos("INTC.US", {}, ["a"])
    kolejka.watek.join(10)
    assert kolejka.blad == powod


def test_historia_celu(tmp_path):
    """D128: otwarcie spółki zapisuje punkt; wcześniej średnia z ważnych celów instytucji; podział akcji przeliczony; bez celu – bez punktu."""
    from baza import Baza

    def dzien(ile):
        return (date.today() - timedelta(days=ile)).isoformat()

    def profil(s):
        return {"cena": 100.0, "waluta": "USD", "karty": {},
                "konsensus": {"cel_sredni": 120.0 if s == "AMD" else None, "cel_min": 90.0, "cel_max": None, "liczba": 7}}

    # A: nowszy cel zastępuje starszy; D: starszy niż 183 dni; podział 4:1 40 dni temu
    cele = [[dzien(300), "D", 9999.0], [dzien(100), "A", 1.0], [dzien(90), "A", 400.0], [dzien(80), "B", 440.0], [dzien(30), "C", 120.0]]
    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, pobierz_profil=profil, pobierz_metryki=lambda s: {},
                           pobierz_historie=lambda s, i, z: [{"t": dzien(x), "c": 100.0} for x in (60, 20, 10, 0)],
                           pobierz_trend=lambda s: [], pobierz_cel_fmp=lambda s: None,
                           pobierz_projekcje=lambda s: {"waluta": "USD", "podzialy": [[dzien(40), 4.0]] if s == "AMD" else None,
                                                        "cele_instytucji": cele})
    b = Baza(tmp_path / "skaner.db")
    b.zapisz_cel("AMD.US", dzien(400), 400.0, 480.0, None, None, 5, "USD")  # poza półroczem
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        for t in ("AMD.US", "NKE.US"):
            assert k.get("/api/spolka", params={"ticker": t}, headers=HOST).status_code == 200
        d = k.get("/api/projekcje", params={"ticker": "AMD.US"}, headers=HOST).json()
        assert [(x["dzien"], x["kurs"], x["cel"]) for x in d["historia"]] == [(dzien(0), 100.0, 120.0)]
        assert [(x["dzien"], x["cel"]) for x in d["historia_wyliczona"]] == [(dzien(20), 110.0), (dzien(10), 110.0)]
        assert len(d["historia_kursu"]["dane"]) == 4 and "cele_instytucji" not in d
        b.zapisz_cel("AMD.US", dzien(50), 400.0, 480.0, 360.0, None, 5, "USD")  # sprzed podziału
        d = k.get("/api/projekcje", params={"ticker": "AMD.US"}, headers=HOST).json()
        assert [(x["kurs"], x["cel"], x["cel_max"]) for x in d["historia"]] == [(100.0, 120.0, None)] * 2 and d["historia_wyliczona"] == []
        d = k.get("/api/projekcje", params={"ticker": "NKE.US"}, headers=HOST).json()
        assert d["historia"] == [] and d["historia_wyliczona"] == []  # nieznane podziały: bez wyliczeń
