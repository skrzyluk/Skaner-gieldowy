"""Streszczenie raportów wynikowych i rozmów o wynikach (D64): które raporty, jakie dokumenty, odczyt odpowiedzi AI,
najnowszy sam, starsze i rozmowa na żądanie, tylko adresy z listy skanera, jawne błędy."""
import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient

import ai
import app as aplikacja
from zrodla import raporty, roic

PORT = 8010
HOST = {"host": f"127.0.0.1:{PORT}"}
POST = {**HOST, "X-Skaner": "1"}
Z = [{"typ": "EX-99.1", "opis": "q3pr.htm", "url": "https://www.sec.gov/Archives/edgar/data/1/2/q3pr.htm"},
     {"typ": "EX-99.2", "opis": "cfo.htm", "url": "https://www.sec.gov/Archives/edgar/data/1/2/cfo.htm"},
     {"typ": "EX-99.3", "opis": "dane.htm", "url": "https://www.sec.gov/Archives/edgar/data/1/2/dane.htm"}]


def _r(url, typ="8-K", wyniki=True, zrodlo=raporty.SEC, zalaczniki=Z, czas=1_795_000_000):
    return {"tytul": "Raport bieżący: wyniki finansowe", "url": url, "czas": czas, "typ": typ, "zrodlo": zrodlo, "wyniki": wyniki,
            "waga": None, "zalaczniki": zalaczniki}


def test_ktore_raporty_i_dokumenty():
    assert raporty.streszczalny(_r("a")) and raporty.streszczalny(_r("a", "6-K")) and raporty.streszczalny(_r("a", "8-K/A"))
    assert not raporty.streszczalny(_r("a", "10-Q")) and not raporty.streszczalny(_r("a", wyniki=False))
    assert raporty.streszczalny(_r("a", "ESPI", zrodlo=raporty.BANKIER))
    assert raporty.dokumenty_raportu(_r("a")) == [Z[0]["url"], Z[1]["url"]]  # dwa pierwsze EX-99 w HTML
    pdf = [{"typ": "EX-99.1", "opis": "x.pdf", "url": "https://www.sec.gov/x.pdf"}]
    with pytest.raises(LookupError, match="EX-99"):
        raporty.dokumenty_raportu(_r("a", zalaczniki=pdf))
    with pytest.raises(LookupError, match="brak danych z SEC"):
        raporty.dokumenty_raportu(_r("a", zalaczniki=None))
    assert raporty.tekst_html("<p>A<script>x()</script>\n  <b>B</b></p>") == "A B"


def test_6k_z_wynikami_kwartalnymi():
    ostatnie = {"form": ["6-K", "6-K"], "accessionNumber": ["0000000001-26-000001", "0000000001-26-000002"],
                "acceptanceDateTime": ["2026-10-14T05:00:00.000Z", "2026-04-23T05:00:00.000Z"], "filingDate": ["2026-10-14", "2026-04-23"],
                "primaryDocument": ["form6-kquarterlyfilings.htm", "form6-kagmdisclosure.htm"], "items": ["", ""], "reportDate": ["", ""]}
    assert [p[0].wyniki for p in raporty.z_edgar(ostatnie, 937966)] == [True, False]


def test_odczyt_streszczenia(monkeypatch):
    def wywolaj(folder, model, prompt, schemat, wejscie, czas_max=300, *, mcp=(), wysilek="low"):
        wywolania.append((model, prompt, mcp, json.loads(wejscie)))
        return {"okres": " III kw. ", "wyniki": [{"nazwa": "Przychody", "wartosc": "1 mld USD", "zmiana_rr": "+10%"},
                                                {"nazwa": "Marża", "wartosc": "50%", "zmiana_rr": "brak danych r/r w zapisie"},
                                                {"nazwa": "", "wartosc": "x", "zmiana_rr": ""}],
                "prognoza": "P", "nastroj": "euforyczny", "nastroj_powod": "N", "najwazniejsze": [f"p{i}" for i in range(9)],
                "ryzyka": ["r1", " ", "r2", "r3", "r4"]} if not pusto else {}

    wywolania, pusto = [], False
    monkeypatch.setattr(ai, "_wywolaj", wywolaj)
    s = ai.streszczenie_raportu({"nazwa": "AMD", "symbol": "AMD", "branze": ["x"]}, _r("u"), [{"dokument": "q3pr.htm", "tekst": "T"}], None)
    assert s["okres"] == "III kw." and s["nastroj"] == "brak" and s["dokumenty"] == ["q3pr.htm"]
    assert [w["zmiana_rr"] for w in s["wyniki"]] == ["+10%", ""]  # „brak danych” = puste pole; pozycja bez nazwy odpada
    assert len(s["najwazniejsze"]) == 5 and s["ryzyka"] == ["r1", "r2", "r3"]  # limity z makiety (P8: model dał 9 punktów)
    model, prompt, mcp, we = wywolania[0]
    assert model == ai.MODEL_RAPORTOW and mcp == () and we["spolka"] == {"nazwa": "AMD", "symbol": "AMD"}
    assert we["raport"]["data"] == "2026-11-18" and we["dokumenty"][0]["dokument"] == "q3pr.htm"
    zapis = {"tytul": "Q3 2027, 2026-11-17", "tekst": "Good afternoon"}
    r = ai.rozmowa_o_wynikach({"nazwa": "AMD", "symbol": "AMD"}, _r("u"), zapis, None)
    assert (r["znaleziono"], r["zrodlo"], r["serwis"]) == (True, "Q3 2027, 2026-11-17", "ROIC.ai")
    assert wywolania[1][2] == () and wywolania[1][3]["zapis"] == zapis  # bez Bigdata.com (D123)
    pusto = True
    with pytest.raises(RuntimeError, match="puste"):
        ai.rozmowa_o_wynikach({"nazwa": "AMD"}, _r("u"), zapis, None)


def test_zapis_rozmowy_z_roic(monkeypatch):
    """D123: symbol tylko z giełd USA, rozmowa z datą komunikatu, wersja surowa, jawne błędy bez klucza w treści."""
    adresy, stan = [], {"kod": 200, "rozmowy": True}
    zdarzenia = [{"release_date": d, "fiscal_year": 2027, "fiscal_quarter": q, "transcripts": [
        {"id": f"tredit_{q}", "type": "edited"}, {"id": f"trraw_{q}", "type": "raw"}]} for d, q in (("2026-11-18", 3), ("2026-08-26", 2))]

    def odpowiedz(zadanie):
        adresy.append(str(zadanie.url))
        assert zadanie.headers["Authorization"] == "Bearer tajny" and "tajny" not in str(zadanie.url)
        if stan["kod"] != 200:
            return httpx.Response(stan["kod"], json={}, headers={"Retry-After": "7"})
        if "search" in zadanie.url.path:
            return httpx.Response(200, json={"data": [{"symbol": "TSX:BRK.B"}, {"symbol": "NYSE:BRK.B"}]})
        if "company-events" in zadanie.url.path:
            return httpx.Response(200, json={"data": zdarzenia if stan["rozmowy"] else []})
        return httpx.Response(200, json={"text": f" tekst {zadanie.url.path.split('/')[-2]} "})

    klient = httpx.Client
    monkeypatch.setattr(roic.httpx, "Client", lambda **k: klient(transport=httpx.MockTransport(odpowiedz), **k))
    monkeypatch.setattr(roic.ustawienia, "klucz", lambda n: ("tajny", "ustawienia"))
    assert roic.rozmowa("BRK-B", "2026-11-17") == {"tytul": "Q3 2027, 2026-11-18", "tekst": "tekst trraw_3"}
    assert "NYSE" in adresy[1]
    assert roic.rozmowa("BRK-B", "2026-05-20") is None  # starsza niż dwie ostatnie
    assert roic.rozmowa("NIEMA", "2026-11-17") is None
    stan["rozmowy"] = False
    assert roic.rozmowa("BRK-B", "2026-11-17") is None
    czekania = []
    monkeypatch.setattr(roic.time, "sleep", czekania.append)
    for kod, opis in ((401, "odrzucił klucz"), (429, "limit zapytań")):
        stan["kod"] = kod
        with pytest.raises(LookupError, match=opis):
            roic.rozmowa("BRK-B", "2026-11-17")
    assert czekania == [8]  # Retry-After + 1 s, tylko raz i tylko przy limicie
    monkeypatch.setattr(roic.ustawienia, "klucz", lambda n: (None, None))
    with pytest.raises(LookupError, match="brak klucza"):
        roic.rozmowa("BRK-B", "2026-11-17")


def _aplikacja(tmp_path, lista, tresc, streszcz, rozmowa, wylaczone=(), zapis=lambda *a: None):
    tmp_path.mkdir(exist_ok=True)
    (tmp_path / "ustawienia.json").write_text(json.dumps({"sec_user_agent": "SkanerGieldowy test@example.com",
                                                          "wylaczone_zrodla": list(wylaczone)}), encoding="utf-8")
    return aplikacja.utworz(tmp_path, PORT, lambda s: {}, pobierz_raporty=lambda *a: {"zrodlo": raporty.SEC, "raporty": lista, "blad": None},
                            pobierz_tresc_raportu=tresc, streszcz_raport=streszcz, streszcz_rozmowe=rozmowa, pobierz_rozmowe=zapis)


def _czekaj(k, ticker, warunek):
    for _ in range(200):
        d = k.get("/api/streszczenia", params={"ticker": ticker}, headers=HOST).json()
        if warunek(d):
            return d
        time.sleep(0.05)
    raise AssertionError(d)


def test_najnowszy_sam_reszta_na_zadanie(tmp_path):
    lista = [_r("https://www.sec.gov/n.htm"), _r("https://www.sec.gov/10q.htm", "10-Q"), _r("https://www.sec.gov/s.htm")]
    wywolania = []

    def tresc(r, ua):
        wywolania.append(("tresc", r["url"], ua))
        return [{"dokument": "q3pr.htm", "tekst": "T"}]

    def streszcz(spolka, r, dok, folder):
        wywolania.append(("raport", r["url"], spolka["symbol"]))
        return {"okres": "Q3", "wyniki": [], "najwazniejsze": ["x"], "dokumenty": [d["dokument"] for d in dok]}

    def zapis(symbol, dzien):
        zapytania.append((symbol, dzien))
        return zapisy.get("rozmowa")

    def rozmowa(spolka, r, z, folder):
        wywolania.append(("rozmowa", z["tytul"]))
        return {"znaleziono": True, "zrodlo": z["tytul"], "serwis": "ROIC.ai"}

    zapytania, zapisy = [], {}
    with TestClient(_aplikacja(tmp_path, lista, tresc, streszcz, rozmowa, zapis=zapis), base_url=f"http://127.0.0.1:{PORT}") as k:
        d = _czekaj(k, "AMD.US", lambda d: "https://www.sec.gov/n.htm" in d["streszczenia"] and not d["w_toku"])
        assert d["streszczalne"] == ["https://www.sec.gov/n.htm", "https://www.sec.gov/s.htm"]  # bez 10-Q
        assert d["rozmowa"] is True and d["model"] == "Claude Sonnet" and d["blad"] is None
        assert wywolania == [("tresc", "https://www.sec.gov/n.htm", "SkanerGieldowy test@example.com"),
                             ("raport", "https://www.sec.gov/n.htm", "AMD")]
        k.get("/api/streszczenia", params={"ticker": "AMD.US"}, headers=HOST)
        assert len(wywolania) == 2  # raz na raport
        # na żądanie: tylko z X-Skaner, tylko komunikat o wynikach z listy skanera
        dane = {"ticker": "AMD.US", "url": "https://www.sec.gov/s.htm", "rodzaj": "raport"}
        assert k.post("/api/streszczenia", json=dane, headers=HOST).status_code == 403
        for zle in ({**dane, "url": "https://zly.example/x"}, {**dane, "url": "https://www.sec.gov/10q.htm"}, {**dane, "rodzaj": "x"}):
            assert k.post("/api/streszczenia", json=zle, headers=POST).status_code == 400
        k.post("/api/streszczenia", json=dane, headers=POST)
        k.post("/api/streszczenia", json={**dane, "rodzaj": "rozmowa"}, headers=POST)
        d = _czekaj(k, "AMD.US", lambda d: not d["w_toku"] and len(d["streszczenia"]) == 2)
        assert d["streszczenia"]["https://www.sec.gov/s.htm"]["raport"]["wynik"]["dokumenty"] == ["q3pr.htm"]
        assert d["streszczenia"]["https://www.sec.gov/s.htm"]["rozmowa"]["wynik"] == {
            "znaleziono": False, "zrodlo": "", "serwis": "ROIC.ai"}
        assert zapytania == [("AMD", "2026-11-18")] and "rozmowa" not in [w[0] for w in wywolania]  # brak zapisu = bez AI
        zapisy["rozmowa"] = {"tytul": "Q3", "tekst": "T"}
        k.post("/api/streszczenia", json={**dane, "rodzaj": "rozmowa"}, headers=POST)
        d = _czekaj(k, "AMD.US", lambda d: not d["w_toku"])
        assert d["streszczenia"]["https://www.sec.gov/s.htm"]["rozmowa"]["wynik"]["znaleziono"] is True and wywolania[-1] == ("rozmowa", "Q3")
    with TestClient(_aplikacja(tmp_path / "pl", [_r("https://www.bankier.pl/w.html", "ESPI", zrodlo=raporty.BANKIER)], tresc, streszcz,
                               rozmowa), base_url=f"http://127.0.0.1:{PORT}") as k:
        assert k.post("/api/streszczenia", json={"ticker": "PKO.PL", "url": "https://www.bankier.pl/w.html", "rodzaj": "rozmowa"},
                      headers=POST).status_code == 400  # rozmowy tylko spoza GPW
        assert k.get("/api/streszczenia", params={"ticker": "PKO.PL"}, headers=HOST).json()["rozmowa"] is False


def test_bledy_i_wylaczony_claude(tmp_path):
    lista = [_r("https://www.sec.gov/n.htm")]
    proby = []

    def tresc(r, ua):
        proby.append(r["url"])
        raise httpx.ConnectError("https://www.sec.gov/... z adresem")

    with TestClient(_aplikacja(tmp_path, lista, tresc, None, None), base_url=f"http://127.0.0.1:{PORT}") as k:
        d = _czekaj(k, "AMD.US", lambda d: d["bledy"])
        assert d["bledy"] == [{"url": "https://www.sec.gov/n.htm", "rodzaj": "raport",
                               "blad": "nie udało się pobrać raportu z SEC EDGAR (ConnectError)"}]  # bez adresu z treści błędu
        k.get("/api/streszczenia", params={"ticker": "AMD.US"}, headers=HOST)
        assert proby == ["https://www.sec.gov/n.htm"]  # po błędzie bez ponowień w pętli
    (tmp_path / "w").mkdir()
    with TestClient(_aplikacja(tmp_path / "w", lista, tresc, None, None, wylaczone=["claude"]), base_url=f"http://127.0.0.1:{PORT}") as k:
        d = k.get("/api/streszczenia", params={"ticker": "AMD.US"}, headers=HOST).json()
        assert d["blad"] == d["blad_rozmowy"] == "wyłączone w Ustawieniach" and not d["w_toku"]
    assert len(proby) == 1
    (tmp_path / "r").mkdir()
    with TestClient(_aplikacja(tmp_path / "r", lista, tresc, None, None, wylaczone=["roic"]), base_url=f"http://127.0.0.1:{PORT}") as k:
        d = k.get("/api/streszczenia", params={"ticker": "AMD.US"}, headers=HOST).json()
        assert d["blad"] is None and d["blad_rozmowy"] == "wyłączone w Ustawieniach"
