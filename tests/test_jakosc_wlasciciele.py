"""Etap 5b (D60, D62): Kontrola jakości i Właściciele – obliczenia, parsery i trasy API na danych syntetycznych (bez sieci)."""
import json
import os
import time
from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

import app as aplikacja
from zrodla import damodaran, jakosc, wlasciciele

PORT = 8010
HOST = {"host": f"127.0.0.1:{PORT}"}


def _rok(okres, **pola):
    baza = {"Net Income": 100.0, "Total Revenue": 1000.0, "Gross Profit": 400.0, "EBIT": 150.0, "Total Assets": 2000.0,
            "Current Assets": 800.0, "Current Liabilities": 400.0, "Long Term Debt": 300.0, "Ordinary Shares Number": 50.0,
            "Retained Earnings": 600.0, "Total Liabilities Net Minority Interest": 900.0, "Operating Cash Flow": 150.0}
    return {"okres": okres, **baza, **pola}


# ---------- Piotroski F, Altman Z ----------

def test_piotroski_wszystkie_kryteria():
    lata = [_rok("2025-12-31", **{"Net Income": 150.0, "Long Term Debt": 200.0, "Gross Profit": 450.0, "Total Revenue": 1100.0}),
            _rok("2024-12-31"), _rok("2023-12-31")]
    p = jakosc.piotroski(lata, fin=False)
    assert p["mozliwe"] == 9 and p["okresy"] == ["2025-12-31", "2024-12-31"]
    punkty = {k["nazwa"]: k["punkt"] for k in p["kryteria"]}
    assert punkty["Przepływy operacyjne wyższe niż zysk netto"] == 0  # 150 nie jest wyższe niż 150
    assert punkty["Dług długoterminowy do aktywów niższy"] == 1 and punkty["Płynność bieżąca wyższa"] == 0
    assert p["wynik"] == 7 and p["ocena"]["poziom"] == "dobry"
    cfo = next(k for k in p["kryteria"] if k["nazwa"].startswith("Przepływy operacyjne wyższe"))
    assert cfo["teraz"] == 150.0 and cfo["obok"] == 150.0 and cfo["wczesniej"] is None  # oba z ostatniego roku


def test_piotroski_brak_pola_nie_jest_zerem_a_finanse_nie_dotycza():
    lata = [_rok("2025-12-31", **{"Long Term Debt": None}), _rok("2024-12-31"), _rok("2023-12-31")]
    p = jakosc.piotroski(lata, fin=False)
    dlug = next(k for k in p["kryteria"] if k["nazwa"].startswith("Dług"))
    assert dlug["stan"] == "brak danych" and dlug["punkt"] is None and dlug["brak"] == ["długu długoterminowego"]
    assert p["mozliwe"] == 8
    f = jakosc.piotroski(lata[1:] + [_rok("2022-12-31")], fin=True)
    assert [k["nazwa"] for k in f["kryteria"] if k["stan"] == "nie dotyczy"] == ["Płynność bieżąca wyższa", "Marża brutto wyższa"]
    assert f["mozliwe"] == 7
    assert jakosc.piotroski(lata[:1], fin=False) == {"blad": "za mało sprawozdań rocznych (potrzebne 2 lata)"}


@pytest.mark.parametrize("wynik, mozliwe, poziom", [(7, 9, "dobry"), (6, 9, "sredni"), (4, 9, "sredni"), (3, 9, "slaby"),
                                                    (7, 8, "dobry"), (6, 8, "sredni"), (5, 7, "sredni"), (4, 4, None)])
def test_ocena_piotroski_proporcjonalnie(wynik, mozliwe, poziom):
    assert jakosc.ocena_piotroski(wynik, mozliwe)["poziom"] == poziom


def test_altman_strefy_i_braki():
    rok = _rok("2025-12-31")
    a = jakosc.altman(rok, 3000.0, fin=False)
    # 1,2·0,2 + 1,4·0,3 + 3,3·0,075 + 0,6·3,333 + 1,0·0,5 = 3,4075
    assert a["wynik"] == pytest.approx(3.4075) and a["ocena"]["poziom"] == "dobry" and len(a["skladniki"]) == 5
    assert jakosc.altman(rok, 1000.0, fin=False)["ocena"]["poziom"] == "sredni"  # 1,4075 + 0,6·1000/900 = 2,07
    assert jakosc.altman(rok, 1.0, fin=False)["ocena"]["poziom"] == "slaby"
    assert "nie_dotyczy" in jakosc.altman(rok, 3000.0, fin=True)
    assert jakosc.altman({**rok, "Retained Earnings": None}, None, fin=False)["blad"] == \
        "Yahoo nie podaje zysków zatrzymanych, kapitalizacji"


def test_altman_kapitalizacja_w_walucie_sprawozdan():
    """D100: ADR w USD, sprawozdania w TWD – bez przeliczenia spółka wpadała w strefę zagrożenia."""
    rok, info = _rok("2025-12-31"), {"marketCap": 100.0, "currency": "USD", "financialCurrency": "TWD"}
    fx = {"kurs": 1.0, "fin": 1 / 30}
    assert jakosc.altman_spolki(info, rok, fx, False)["wynik"] == pytest.approx(jakosc.altman(rok, 3000.0, False)["wynik"])
    assert jakosc.altman_spolki(info, rok, None, False)["blad"] == "brak kursu do przeliczenia kapitalizacji z USD na TWD"
    assert "nie_dotyczy" in jakosc.altman_spolki(info, rok, None, True)
    assert jakosc.altman_spolki({**info, "financialCurrency": "USD"}, rok, None, False)["wynik"] == jakosc.altman(rok, 100.0, False)["wynik"]


# ---------- wskaźniki z oceną (D62) ----------

def _wsk(lista, klucz):
    return next(w for w in lista if w["klucz"] == klucz)


def test_wskazniki_wzgledem_branzy_i_progi_ogolne():
    info = {"returnOnEquity": 0.30, "returnOnAssets": 0.05, "grossMargins": 0.30, "operatingMargins": 0.20, "profitMargins": None,
            "debtToEquity": 20.0, "currentRatio": 0.9, "freeCashflow": -5.0, "revenueGrowth": 0.12, "earningsGrowth": -0.1}
    branza = {"wartosci": {"roe": 20.0, "brutto": 50.0, "operacyjna": 18.0, "netto": 10.0, "dlug": 40.0}}
    lista = jakosc.wskazniki(info, branza, fin=False)
    assert _wsk(lista, "roe")["tekst"] == "lepszy od branży" and _wsk(lista, "roe")["branza"] == 20.0
    assert _wsk(lista, "marza_brutto")["tekst"] == "gorsza od branży" and _wsk(lista, "marza_brutto")["poziom"] == "slaby"
    assert _wsk(lista, "marza_operacyjna")["tekst"] == "na poziomie branży"
    assert _wsk(lista, "marza_netto")["poziom"] is None and _wsk(lista, "marza_netto")["tekst"] == "brak danych"
    assert _wsk(lista, "dlug")["tekst"] == "niższy niż w branży" and _wsk(lista, "dlug")["poziom"] == "dobry"  # niżej lepiej
    assert _wsk(lista, "roa")["poziom"] == "sredni" and _wsk(lista, "roa")["prog"] == "próg ogólny ≥ 8%"
    assert _wsk(lista, "plynnosc")["poziom"] == "slaby" and _wsk(lista, "fcf")["tekst"] == "ujemne"
    assert _wsk(lista, "wzrost_przychodow")["tekst"] == "szybki" and _wsk(lista, "wzrost_zysku")["tekst"] == "spadek"
    # bez branży: progi ogólne; ujemny kapitał (D/E < 0) bez oceny
    bez = jakosc.wskazniki({**info, "debtToEquity": -50.0}, None, fin=False)
    assert _wsk(bez, "roe")["prog"] == "próg ogólny ≥ 15%" and _wsk(bez, "roe")["poziom"] == "dobry"
    assert _wsk(bez, "dlug")["poziom"] is None and "ujemny kapitał" in _wsk(bez, "dlug")["tekst"]


def test_wskazniki_banku():
    lista = jakosc.wskazniki({"returnOnAssets": 0.012, "grossMargins": 0.5, "debtToEquity": 300.0, "currentRatio": 2.0}, None, fin=True)
    assert _wsk(lista, "roa")["poziom"] == "dobry" and _wsk(lista, "roa")["prog"] == "próg dla finansów ≥ 1%"
    assert {w["klucz"] for w in lista if w["poziom"] == "nd"} == {"marza_brutto", "marza_operacyjna", "dlug", "plynnosc"}
    assert jakosc.finansowa({"industry": "Insurance - Property & Casualty"}) and jakosc.finansowa({"industry": "Banks - Regional"})
    assert not jakosc.finansowa({"industry": "Semiconductors"})


def test_dcf_i_ocena_zbiorcza():
    assert jakosc.ocena_dcf({"dcf": 200.0, "kurs": 140.0})["ocena"]["poziom"] == "dobry"  # −30%
    assert jakosc.ocena_dcf({"dcf": 200.0, "kurs": 210.0})["ocena"]["poziom"] == "sredni"
    assert jakosc.ocena_dcf({"dcf": 100.0, "kurs": 130.0})["roznica"] == pytest.approx(30.0)
    assert jakosc.ocena_dcf({"dcf": -5.0, "kurs": 10.0})["ocena"]["poziom"] is None
    assert jakosc.ocena_zbiorcza({"dobry": 6, "sredni": 2, "slaby": 2})["tekst"] == "dobre"
    assert jakosc.ocena_zbiorcza({"dobry": 2, "sredni": 2, "slaby": 2})["tekst"] == "mieszane"
    assert jakosc.ocena_zbiorcza({"dobry": 0, "sredni": 0, "slaby": 0})["poziom"] is None


# ---------- Właściciele: parsery i podsumowania ----------

def test_insiderzy_jedno_zgloszenie_jeden_wiersz():
    teraz = datetime(2026, 12, 6, tzinfo=timezone.utc)
    wiersz = lambda **k: {"name": "Jan Nowak", "transactionCode": "S", "filingDate": "2026-11-20", "transactionDate": "2026-11-19",  # noqa: E731
                          "change": -100, "transactionPrice": 10.0, "share": 900, "isDerivative": False, **k}
    dane = [wiersz(), wiersz(transactionDate="2026-11-18", change=-50, transactionPrice=12.0, share=1000),
            wiersz(transactionCode="P", change=10, filingDate="2026-10-01", transactionDate="2026-10-01", share=1010),
            wiersz(isDerivative=True), wiersz(transactionDate="2025-01-01", filingDate="2025-01-02")]
    lista = wlasciciele.agreguj_finnhub(dane, teraz)
    assert len(lista) == 2
    s = lista[0]
    assert s["data"] == "2026-11-19" and s["akcje"] == -150 and (s["cena_od"], s["cena_do"]) == (10.0, 12.0)
    assert s["wartosc"] == pytest.approx(-1600.0) and s["po_transakcji"] == 900 and s["rodzaj"] == "sprzedaż"
    p = wlasciciele.podsumuj_insiderow(lista)
    assert (p["zakupy"], p["sprzedaze"]) == (1, 1) and p["ocena"]["poziom"] == "sredni"
    assert wlasciciele.podsumuj_insiderow(lista[1:])["ocena"] == {"poziom": "dobry", "tekst": "przewaga zakupów"}
    assert wlasciciele.podsumuj_insiderow([])["ocena"]["poziom"] == "nd"


def test_zmiana_instytucji():
    lista = [{"akcje": 110.0, "zmiana": 10.0}, {"akcje": 100.0, "zmiana": 0.0}]
    z = wlasciciele.zmiana_lacznie(lista)
    assert z["zmiana"] == pytest.approx(5.0) and z["tekst"] == "kupują" and z["poziom"] == "nd"  # bez oceny dobra/zła
    assert wlasciciele.zmiana_lacznie([{"akcje": 100.0, "zmiana": 1.0}])["tekst"] == "bez wyraźnej zmiany"
    assert wlasciciele.zmiana_lacznie([{"akcje": None, "zmiana": None}])["zmiana"] is None


def test_zgloszenie_13g_z_xml():
    xml = """<edgarSubmission xmlns="http://www.sec.gov/edgar/schedule13g"><formData><coverPageHeader>
      <issuerInfo><issuerCik>0000002488</issuerCik><issuerName>Advanced Micro Devices Inc</issuerName></issuerInfo></coverPageHeader>
      <coverPageHeaderReportingPersonDetails><reportingPersonName>Vanguard Capital Management</reportingPersonName>
      <classPercent>7.31</classPercent></coverPageHeaderReportingPersonDetails></formData></edgarSubmission>"""
    assert wlasciciele.z_13_xml(xml) == {"emitent_cik": 2488, "emitent": "Advanced Micro Devices Inc",
                                         "inwestor": "Vanguard Capital Management", "udzial": 7.31}
    assert wlasciciele.forma_13("SCHEDULE 13G/A") == "13G/A – zmiana" and wlasciciele.forma_13("SC 13D") == "13D"


def test_akcjonariat_z_bankiera():
    wiersz = lambda nazwa, akcje, glosy, proc, data: (  # noqa: E731
        f'<tr class="js-data-table-row-toggle-trigger-row"><td><span class="a-span">{nazwa}</span></td>'
        f'<td><span class="a-quote-item -value">{akcje}</span></td>'
        f'<td><span class="a-quote-item -value">{glosy}</span><span class="a-span -hint">({proc})</span></td><td>{data}</td></tr>')
    html = ('<table class="m-quotes-data-table"><tr><th>Akcjonariusz</th></tr>'
            + wiersz("Skarb Państwa", "295 217 300", "295 217 300", "34,18%", "2016-06-30")
            + '<tr class="js-data-table-row-toggle-hidden"><td colspan="4">Udziały w innych spółkach</td></tr>'
            + wiersz("Pozostali", "525 099 182", "525 099 182", "60,82%", "-")
            + wiersz("Suma", "863 523 000", "863 523 000", "100%", "-") + "</table>")
    assert wlasciciele.z_akcjonariatu(html) == [
        {"nazwa": "Skarb Państwa", "akcje": 295217300, "glosy": 295217300, "udzial_glosow": 34.18, "data": "2016-06-30"},
        {"nazwa": "Pozostali", "akcje": 525099182, "glosy": 525099182, "udzial_glosow": 60.82, "data": None}]


# ---------- Damodaran (D62) ----------

FIRMY = [["Advanced Micro Devices, Inc.", "NasdaqGS", "AMD", "Semiconductor", "United States"],
         ["Koninklijke Philips N.V.", "ENXTAM", "PHG", "Semiconductor Equip", "Developed Europe"],
         ["Koninklijke Philips N.V.", "DB", "PHI1", "Semiconductor Equip", "Developed Europe"],
         ["Alpha Beta Gamma Inc.", "NYSE", "ABG", "Software", "United States"],
         ["Alpha Beta Gamma Ltd", "LSE", "ABG", "Retail", "Developed Europe"]]


def test_damodaran_dopasowanie_symbolem_i_nazwa():
    assert damodaran.znajdz(FIRMY, "US", "AMD", None)["dopasowanie"] == "symbol"
    phg = damodaran.znajdz(FIRMY, "US", "PHG", "Koninklijke Philips N.V.")  # emitent zagraniczny w USA: po nazwie, dwie giełdy = jedno trafienie
    assert phg["dopasowanie"] == "nazwa" and phg["region"] == "Developed Europe"
    assert damodaran.znajdz(FIRMY, "US", "XYZ", "Alpha Beta Gamma Holdings") is None  # dwie różne spółki – brak zgadywania
    assert damodaran.znajdz(FIRMY, "PL", "AMD", None) is None  # symbol z innej giełdy się nie liczy
    assert damodaran.klucz_nazwy("Texas Pacific Land Corporation (NYSE:TPL)") == "texas pacific land"


def test_damodaran_benchmark_przelicza_dlug(tmp_path, monkeypatch):
    monkeypatch.setattr(damodaran, "_firmy", lambda folder: FIRMY)
    srednie = {"margin": {"brutto": 0.59, "operacyjna": 0.35, "netto": 0.30}, "roe": {"roe": 0.31}, "dbtfund": {"dlug_do_kapitalu": 0.2}}
    monkeypatch.setattr(damodaran, "_srednie", lambda folder, plik, region: ("2026-01-05", {"Semiconductor": {**srednie[plik], "firm": 66.0}}))
    b = damodaran.benchmark(tmp_path, "US", "AMD", None)
    assert b["region"] == "USA" and b["firm"] == 66 and b["data"] == "2026-01-05"
    assert b["wartosci"]["roe"] == pytest.approx(31.0) and b["wartosci"]["dlug"] == pytest.approx(25.0)  # D/E = 0,2 / 0,8
    with pytest.raises(LookupError, match="nie ma w zbiorze"):
        damodaran.benchmark(tmp_path, "US", "QQQQ", None)


class _Klient:
    def __init__(self, odp):
        self.odp, self.naglowki = odp, None

    def get(self, url, headers, **_):
        self.naglowki = headers
        if isinstance(self.odp, Exception):
            raise self.odp
        return self.odp


def test_damodaran_plik_z_pamieci_i_po_bledzie(tmp_path):
    with pytest.raises(LookupError, match="brak danych z Damodaran"):
        damodaran.pobierz_plik(tmp_path, "roe.xls", _Klient(httpx.ConnectError("x")))
    with pytest.raises(LookupError, match="brak danych z Damodaran"):  # strona 404 z kodem 200 (P11) to nie plik
        damodaran.pobierz_plik(tmp_path, "roe.xls", _Klient(httpx.Response(200, content=b"<!DOCTYPE html>", request=httpx.Request("GET", "https://x"))))
    plik = damodaran.XLS + b"plik"
    k = _Klient(httpx.Response(200, content=plik, request=httpx.Request("GET", "https://x")))
    sciezka = damodaran.pobierz_plik(tmp_path, "roe.xls", k)
    assert sciezka.read_bytes() == plik and k.naglowki["User-Agent"] == "SkanerGieldowy"
    stary = time.time() - 8 * 86400
    os.utime(sciezka, (stary, stary))
    k = _Klient(httpx.Response(304, request=httpx.Request("GET", "https://x")))
    damodaran.pobierz_plik(tmp_path, "roe.xls", k)
    assert "If-Modified-Since" in k.naglowki and sciezka.stat().st_mtime > stary + 86400 and sciezka.read_bytes() == plik
    os.utime(sciezka, (stary, stary))
    assert damodaran.pobierz_plik(tmp_path, "roe.xls", _Klient(httpx.ConnectError("x"))).read_bytes() == plik


def test_damodaran_przerwany_zapis_listy_firm(tmp_path, monkeypatch):
    """D100: zapis przerwany w połowie nie zostawia uciętego firmy.json – następne otwarcie czyta listę od nowa."""
    from pathlib import Path
    (tmp_path / "damodaran").mkdir()
    (tmp_path / "damodaran" / "indname.xls").write_bytes(damodaran.XLS)
    firmy = [["Testowa", "WSE", "TST", "Retail", "Emerging Markets"]]
    monkeypatch.setattr(damodaran, "firmy_z_xls", lambda p: firmy)
    zapis = Path.write_text

    def przerwany(self, tekst, **k):
        zapis(self, tekst[:10], **k)
        raise OSError("zanik prądu")
    with monkeypatch.context() as m:
        m.setattr(Path, "write_text", przerwany)
        with pytest.raises(OSError):
            damodaran._firmy(tmp_path)
    assert damodaran._firmy(tmp_path) == firmy


# ---------- trasy API ----------

DANE_YAHOO = {"info": {"returnOnEquity": 0.2, "currency": "USD", "financialCurrency": "USD", "marketCap": 3000.0, "industry": "Semiconductors",
                       "longName": "Spółka Testowa"},
              "lata": [_rok("2025-12-31"), _rok("2024-12-31"), _rok("2023-12-31")]}


def test_api_jakosc(tmp_path):
    wywolania = []

    def branze(folder, gielda, symbol, nazwa):
        wywolania.append((gielda, symbol, nazwa))
        raise httpx.ConnectError("x")  # przejściowy błąd: wynik nie zostaje w pamięci

    def branze_wyceny(*a):
        raise httpx.ConnectError("x")

    def yahoo(symbol):
        wywolania.append(symbol)
        return {**DANE_YAHOO, "info": {**DANE_YAHOO["info"], "quoteType": "ETF" if symbol == "SPY" else "EQUITY"}}

    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, pobierz_jakosc=yahoo, pobierz_branze=branze,
                           pobierz_wycene_branzy=branze_wyceny,
                           pobierz_dcf=lambda s: {"dcf": 200.0, "kurs": 140.0, "data": "2026-12-06"})
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        d = k.get("/api/jakosc", params={"ticker": "AMD.US"}, headers=HOST).json()
        assert d["piotroski"]["mozliwe"] == 9 and d["altman"]["ocena"]["poziom"] == "dobry" and d["zrodlo"] == "Yahoo Finance"
        assert d["blad_branzy"] == "błąd: ConnectError" and d["branza"] is None
        assert d["dcf"]["dane"]["ocena"]["poziom"] == "dobry" and d["pobrano"]
        assert d["wycena"]["dcf"]["blad"] == "brak danych z Yahoo Finance" and d["wycena"]["mnozniki"] == []
        assert ("US", "AMD", "Spółka Testowa") in wywolania
        k.get("/api/jakosc", params={"ticker": "AMD.US"}, headers=HOST)
        assert wywolania.count("AMD") == 2  # błąd branży nie trafił do pamięci
        pl = k.get("/api/jakosc", params={"ticker": "PKO.PL"}, headers=HOST).json()
        assert pl["dcf"]["dane"] is None and "tylko spółki z USA" in pl["dcf"]["blad"]
        assert k.get("/api/jakosc", params={"ticker": "SPY.US"}, headers=HOST).json()["etf"] is True


def test_api_jakosc_zrodlo_branzowe_wylaczone(tmp_path):
    (tmp_path / "ustawienia.json").write_text(json.dumps({"wylaczone_zrodla": ["damodaran"]}), encoding="utf-8")
    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, pobierz_jakosc=lambda s: DANE_YAHOO,
                           pobierz_branze=lambda *a: pytest.fail("źródło wyłączone nie jest odpytywane"))
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        d = k.get("/api/jakosc", params={"ticker": "AMD.US"}, headers=HOST).json()
        assert d["blad_branzy"] == "wyłączone w Ustawieniach" and _wsk(d["wskazniki"], "roe")["prog"] == "próg ogólny ≥ 15%"


def test_api_wlasciciele(tmp_path):
    (tmp_path / "ustawienia.json").write_text(json.dumps({"sec_user_agent": "SkanerGieldowy test@example.com"}), encoding="utf-8")
    yahoo = lambda s: {"struktura": {}, "instytucje": [], "fundusze": []}  # noqa: E731

    def sec(symbol, ua):
        return {"o_spolce": [], "przez_spolke": [], "zagraniczny": symbol == "PHG", "zrodlo": "SEC EDGAR"}

    def finnhub(symbol):
        raise LookupError("brak klucza Finnhub – wpisz go w Ustawieniach")

    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, pobierz_wlascicieli=yahoo, pobierz_zgloszenia=sec, pobierz_insiderow=finnhub,
                           pobierz_insiderow_yahoo=lambda s: {"transakcje": [], "zrodlo": "Yahoo Finance (zapas)"},
                           pobierz_akcjonariat=lambda s: {"akcjonariusze": [{"nazwa": "Skarb Państwa"}], "komunikaty": []})
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        us = k.get("/api/wlasciciele", params={"ticker": "AMD.US"}, headers=HOST).json()
        assert us["insiderzy"]["dane"]["zrodlo"] == "Yahoo Finance (zapas)" and us["gpw"] is None  # Finnhub bez klucza – zapas
        phg = k.get("/api/wlasciciele", params={"ticker": "PHG.US"}, headers=HOST).json()
        assert phg["insiderzy"]["blad"] == "emitent zagraniczny nie składa Form 4 w SEC"
        pl = k.get("/api/wlasciciele", params={"ticker": "PKO.PL"}, headers=HOST).json()
        assert pl["gpw"]["dane"]["akcjonariusze"][0]["nazwa"] == "Skarb Państwa" and pl["insiderzy"] is None
        fr = k.get("/api/wlasciciele", params={"ticker": "KER.FR"}, headers=HOST).json()
        assert fr["insiderzy"]["blad"] == fr["zgloszenia"]["blad"] == "brak źródła dla tej giełdy" and fr["yahoo"]["blad"] is None


def test_api_wlasciciele_bez_adresu_sec(tmp_path):
    app = aplikacja.utworz(tmp_path, PORT, lambda s: {}, pobierz_wlascicieli=lambda s: {},
                           pobierz_zgloszenia=lambda *a: pytest.fail("bez adresu SEC nie pytamy"),
                           pobierz_insiderow=lambda s: {"transakcje": [], "podsumowanie": {}, "zrodlo": "Finnhub"})
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        d = k.get("/api/wlasciciele", params={"ticker": "AMD.US"}, headers=HOST).json()
        assert "brak adresu kontaktowego dla SEC" in d["zgloszenia"]["blad"] and d["insiderzy"]["blad"] is None
