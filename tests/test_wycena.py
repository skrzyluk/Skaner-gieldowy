"""Wartość godziwa skanera (D72): DCF i mnożniki branży na danych syntetycznych, wczytywanie wyceny branży Damodarana."""
import pytest

from zrodla import damodaran, wycena

INFO = {"currentPrice": 100.0, "currency": "USD", "marketCap": 1000.0, "totalRevenue": 500.0, "totalDebt": 150.0,
        "totalCash": 50.0, "netIncomeToCommon": 50.0, "ebitda": 100.0, "bookValue": 4.0, "sharesOutstanding": 10.0}
LATA = [{"okres": f"{r}-12-31", "fcf": 100.0, "przychody": 500.0} for r in (2025, 2024, 2023, 2022)]
Y = {"lata": LATA, "wzrost_przychodow": 0.10, "fx": {"fin": 1.0, "kurs": 1.0}}
WART = {"cz": 25.0, "wzrost5": 0.08, "ev_ebitda": 12.0, "cwk": 2.0, "wacc": 0.09, "rf": 0.04}


def _branza(nazwa="Software (System & Application)", **wart):
    return {"zrodlo": damodaran.ZRODLO, "blad": None,
            "dane": {"branza": nazwa, "region": "USA", "data": "2026-01-05", "zrodlo": damodaran.ZRODLO, "wartosci": {**WART, **wart}}}


def _dcf(info=INFO, y=Y, **branza):
    return wycena.policz(info, y, _branza(**branza))["dcf"]


def test_dcf_przedzial_i_zalozenia():
    d = _dcf()
    # kapitał = wartość firmy − dług netto 100; akcja = kurs × kapitał / kapitalizacja
    oczekiwana = 100.0 * (wycena.wartosc_firmy(100.0, 0.10, 0.04, 0.09) - 100.0) / 1000.0
    assert d["wartosc"] == pytest.approx(oczekiwana)
    assert d["nizej"] < d["wartosc"] < d["wyzej"]  # wyższa stopa – niższa wartość
    assert d["zalozenia"]["marza"] == pytest.approx(0.2) and d["zalozenia"]["lat"] == 4 and d["zalozenia"]["stopa"] == 0.09
    assert d["roznica"] == pytest.approx((100.0 / oczekiwana - 1) * 100) and d["ocena"]["poziom"] in wycena.POZIOMY


def test_dcf_wzrost_ograniczony_i_zapas_z_branzy():
    assert _dcf(y={**Y, "wzrost_przychodow": 0.71})["zalozenia"]["wzrost"] == 0.20
    assert _dcf(y={**Y, "wzrost_przychodow": -0.3})["zalozenia"]["wzrost"] == 0.0
    z = _dcf(y={**Y, "wzrost_przychodow": None})["zalozenia"]
    assert z["wzrost"] == 0.08 and "branży" in z["wzrost_zrodlo"]


@pytest.mark.parametrize("zmiana, powod", [
    ({"nazwa": "Insurance (General)"}, "banków i ubezpieczycieli"),
    ({"nazwa": "Retail (REITs)"}, "REIT"),
    ({"nazwa": "Power"}, "energetyki"),
    ({"y": {**Y, "lata": LATA[:2]}}, "z 2 lat (potrzebne 3)"),
    ({"y": {**Y, "lata": [{**r, "fcf": -100.0} for r in LATA]}}, "średnia marża FCF z 4 lat ujemna (−20,0%)"),
    ({"y": {**Y, "lata": [{**LATA[0], "fcf": 220.0}, {**LATA[1], "fcf": -20.0}, *LATA[2:]]}}, "zbyt zmienne"),
    ({"y": {**Y, "lata": [{**LATA[0], "fcf": 200.0}, {**LATA[1], "fcf": 50.0}, *LATA[2:]]}}, "zbyt zmienne"),  # 40% / 10% > 3×
    ({"wacc": 0.065}, "zbyt wrażliwy"),  # stopa −1 pkt bliżej niż 2 pkt od wzrostu końcowego
    ({"wacc": None}, "brak kosztu kapitału"),
    ({"info": {**INFO, "totalDebt": None, "totalCash": None}}, "długu ani gotówki"),
    ({"info": {**INFO, "totalDebt": 1e6}}, "dług netto przewyższa"),
])
def test_dcf_jawne_stany(zmiana, powod):
    assert powod in _dcf(**zmiana)["blad"]


def test_mnozniki_branzy():
    w = wycena.policz(INFO, Y, _branza())
    cz, ev = w["mnozniki"]
    assert cz["klucz"] == "C/Z" and cz["spolka"] == pytest.approx(20.0) and cz["cena"] == pytest.approx(125.0)  # 50 × 25 / 1000 × 100
    assert ev["klucz"] == "EV/EBITDA" and ev["spolka"] == pytest.approx(11.0) and ev["cena"] == pytest.approx(110.0)  # (1200 − 100) / 1000
    assert cz["roznica"] == pytest.approx(-20.0) and cz["ocena"]["poziom"] == "sredni"
    assert w["mnozniki_razem"]["cena"] == pytest.approx(117.5) and w["mnozniki_razem"]["roznica"] == pytest.approx((100 / 117.5 - 1) * 100)
    fin = wycena.policz(INFO, Y, _branza("Bank (Money Center)"))
    assert [m["klucz"] for m in fin["mnozniki"]] == ["C/Z", "C/WK"] and fin["mnozniki"][1]["cena"] == pytest.approx(8.0)
    strata = wycena.policz({**INFO, "netIncomeToCommon": -5.0, "ebitda": -1.0}, Y, _branza())
    assert strata["mnozniki"] == [] and "mnożniki nie dają wyceny" in strata["blad_mnoznikow"]


def test_waluty_liczone_w_usd():
    """Sprawozdania w TWD, notowania w USD (ADR): przepływy przeliczone kursem, wynik w walucie notowań."""
    y = {**Y, "fx": {"fin": 0.5, "kurs": 1.0}}
    info = {**INFO, "totalRevenue": 1000.0, "totalDebt": 300.0, "totalCash": 100.0, "netIncomeToCommon": 100.0}
    lata = [{**r, "fcf": 200.0, "przychody": 1000.0} for r in LATA]
    assert wycena.policz(info, {**y, "lata": lata}, _branza())["dcf"]["wartosc"] == pytest.approx(_dcf()["wartosc"])


def test_braki_wejscia():
    w = wycena.policz(INFO, None, _branza())
    assert w["dcf"]["blad"] == w["blad_mnoznikow"] == "brak danych z Yahoo Finance"
    w = wycena.policz(INFO, Y, {"zrodlo": damodaran.ZRODLO, "dane": None, "blad": "spółki nie ma w zbiorze branżowym"})
    assert w["branza"] is None and "nie ma w zbiorze" in w["dcf"]["blad"] and w["mnozniki"] == []
    w = wycena.policz(INFO, {"blad": "błąd: ConnectError"}, _branza())
    assert w["dcf"]["blad"] == "brak danych z Yahoo Finance (błąd: ConnectError)"
    w = wycena.policz(INFO, Y, {"zrodlo": damodaran.ZRODLO, "dane": None, "blad": "wyłączone w Ustawieniach"})
    assert w["blad_mnoznikow"] == "źródło Damodaran wyłączone w Ustawieniach"


def test_damodaran_wycena_pliki_regionu(tmp_path, monkeypatch):
    firmy = [["Spółka Europejska SA", "ENXTPA", "ABC", "Apparel", "Developed Europe"]]
    monkeypatch.setattr(damodaran, "_firmy", lambda folder: firmy)
    pliki = []

    def pobierz(folder, nazwa, klient=None):
        pliki.append(nazwa)
        sciezka = tmp_path / nazwa
        sciezka.touch()
        return sciezka
    monkeypatch.setattr(damodaran, "pobierz_plik", pobierz)
    monkeypatch.setattr(damodaran, "srednie_z_xls", lambda sciezka, kolumny: ("2026-01-05", {"Apparel": {k: 1.5 for k in kolumny.values()} | {"firm": 3.0}}))
    monkeypatch.setattr(damodaran, "stopa_wolna", lambda sciezka: 0.0395)
    w = damodaran.wycena(tmp_path, "FR", "ABC", None)
    assert {"peEurope.xls", "vebitdaEurope.xls", "pbvEurope.xls", "waccEurope.xls", "wacc.xls"} <= set(pliki)
    assert w["region"] == "Europa" and w["wartosci"]["rf"] == 0.0395 and w["wartosci"]["cz"] == 1.5 and "firm" not in w["wartosci"]
    firmy[0][4] = "United States"
    damodaran._pamiec.clear()
    damodaran.wycena(tmp_path, "FR", "ABC", "Spółka Europejska SA")
    assert {"pedata.xls", "pbvdata.xls", "vebitda.xls"} <= set(pliki)  # USA: nazwy nieregularne


def test_przychody_z_operating_revenue():
    """Yahoo od 2026-12-08 bez Total Revenue (P13): wiersz uzupełniony z Operating Revenue, oryginał bez zmian."""
    import pandas as pd
    from zrodla.yahoo import rzis
    df = pd.DataFrame({"2025": [10.0, 5.0]}, index=["Operating Revenue", "Net Income"])
    assert rzis(df).loc["Total Revenue", "2025"] == 10.0 and "Total Revenue" not in df.index
    pelny = pd.DataFrame({"2025": [12.0, 10.0]}, index=["Total Revenue", "Operating Revenue"])
    assert rzis(pelny).loc["Total Revenue", "2025"] == 12.0
