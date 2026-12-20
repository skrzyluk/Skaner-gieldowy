"""Nowe oceny Kontroli jakości (D77) na danych syntetycznych: progi, brak danych jawny, banki „nie dotyczy”."""
import pytest

from zrodla import jakosc_zysku as jz

ROK = {"Accounts Receivable": 100.0, "Total Revenue": 1000.0, "Cost Of Revenue": 600.0, "Current Assets": 400.0,
       "Net PPE": 300.0, "Total Assets": 1000.0, "Depreciation And Amortization": 50.0,
       "Selling General And Administration": 100.0, "Current Liabilities": 200.0, "Long Term Debt": 100.0,
       "Net Income": 100.0, "Operating Cash Flow": 100.0}


def _ocena(lista, klucz):
    return next(x for x in lista if x["klucz"] == klucz)


def test_beneish_bez_zmian_rok_do_roku():
    # wszystkie wskaźniki = 1, rozliczenia memoriałowe = 0 → suma stałej i wag
    assert jz.beneish(ROK, dict(ROK)) == pytest.approx(-4.84 + 0.92 + 0.528 + 0.404 + 0.892 + 0.115 - 0.172 - 0.327)
    assert jz.beneish(ROK, None) is None
    assert jz.beneish(ROK, {**ROK, "Net PPE": None}) is None


def test_roic_wobec_kosztu_kapitalu():
    t = {"EBIT": 200.0, "Tax Rate For Calcs": 0.25, "Invested Capital": 1000.0}
    w = jz.roic(t, {"Invested Capital": 1000.0}, False, 0.08)
    assert _ocena(w, "roic")["wartosc"] == pytest.approx(15.0) and _ocena(w, "roic")["poziom"] == "dobry"
    assert _ocena(w, "nadwyzka")["wartosc"] == pytest.approx(7.0)
    assert jz.roic(t, None, False, 0.14)[0]["poziom"] == "sredni"  # 15% ≥ 14%, ale nie o 2 pkt proc.
    assert jz.roic(t, None, False, 0.20)[0]["poziom"] == "slaby"
    assert jz.roic(t, None, False, None)[0]["tekst"] == "bez kosztu kapitału branży – bez oceny"
    assert jz.roic({}, None, False, 0.08)[0]["tekst"] == "brak danych"
    assert jz.roic(t, None, True, 0.08)[0]["poziom"] == "nd"


def test_jakosc_zysku_progi_i_strata():
    t = {"Net Income": 100.0, "Free Cash Flow": 50.0, "Operating Cash Flow": 80.0, "Total Assets": 1000.0,
         "Ordinary Shares Number": 103.0, "Stock Based Compensation": 20.0, "Total Revenue": 1000.0}
    w = jz.jakosc_zysku(t, {"Ordinary Shares Number": 100.0}, False)
    assert _ocena(w, "fcf_zysk")["poziom"] == "slaby"  # 0,5 < 0,6
    assert _ocena(w, "sloan")["wartosc"] == pytest.approx(2.0) and _ocena(w, "sloan")["poziom"] == "dobry"
    assert _ocena(w, "akcje")["wartosc"] == pytest.approx(3.0) and _ocena(w, "akcje")["poziom"] == "slaby"
    assert _ocena(w, "sbc")["wartosc"] == pytest.approx(2.0) and _ocena(w, "sbc")["poziom"] == "dobry"
    strata = jz.jakosc_zysku({**t, "Net Income": -5.0}, None, False)
    assert _ocena(strata, "fcf_zysk")["tekst"] == "strata – bez oceny"
    assert _ocena(strata, "akcje")["tekst"] == "brak danych"  # brak poprzedniego roku – nie zero
    assert _ocena(jz.jakosc_zysku(t, None, True), "fcf_zysk")["poziom"] == "nd"


def test_bezpieczenstwo_odsetki_i_dywidenda():
    t = {**ROK, "EBIT": 100.0, "Interest Expense": 10.0, "Free Cash Flow": 100.0, "Cash Dividends Paid": -80.0}
    w = jz.bezpieczenstwo(t, dict(t), False, False)
    assert _ocena(w, "odsetki")["wartosc"] == 10.0 and _ocena(w, "odsetki")["poziom"] == "dobry"
    assert _ocena(w, "dywidenda")["wartosc"] == pytest.approx(80.0) and _ocena(w, "dywidenda")["poziom"] == "sredni"
    assert _ocena(w, "beneish")["poziom"] == "dobry"  # −2,48 ≤ −2,22
    netto = jz.bezpieczenstwo({"EBIT": 100.0, "Net Interest Income": 5.0}, None, False, True)
    assert _ocena(netto, "odsetki")["tekst"] == "odsetki netto dodatnie"
    assert _ocena(netto, "dywidenda")["tekst"] == "nie wypłaca"
    assert _ocena(jz.bezpieczenstwo({**t, "Free Cash Flow": -1.0}, None, False, False), "dywidenda")["poziom"] == "slaby"
    assert all(x["poziom"] == "nd" for x in jz.bezpieczenstwo(t, None, True, False))


def test_krotka_sprzedaz_i_licznik():
    assert "tylko dla spółek z USA" in jz.krotka_sprzedaz({"shortPercentOfFloat": 0.05}, False)["blad"]
    k = jz.krotka_sprzedaz({"shortPercentOfFloat": 0.12, "shortRatio": 2.0, "dateShortInterest": 1764547200}, True)
    assert k["data"] == "2025-12-01"
    assert [x["poziom"] for x in k["pozycje"]] == ["slaby", "dobry"]
    w = jz.policz([{**ROK, "okres": "2025-12-31"}], {}, True, False, None)
    assert w["okres"] == "2025-12-31" and w["licznik"]["nd"] >= 6
    assert jz.policz([], {}, False, True, None) == {"blad": "brak sprawozdań rocznych w Yahoo"}
