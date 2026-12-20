"""Konkurencja (D73, D74): notowania główne, kolejność po kapitalizacji w USD, jawne stany braku."""
import pytest

from zrodla import damodaran, konkurencja

FX = {"EUR": 1.1, "GBP": 1.3, "PLN": 0.25, "CHF": 1.2, "USD": 1.0}
# lista firm Damodarana: [nazwa, giełda Capital IQ, symbol, branża, region]
FIRMY = [["LVMH", "ENXTPA", "MC", "Apparel", "Europe"], ["Kering", "ENXTPA", "KER", "Apparel", "Europe"],
         ["Burberry", "LSE", "BRBY", "Apparel", "Europe"], ["Richemont", "SWX", "CFR", "Apparel", "Europe"],
         ["LPP", "WSE", "LPP", "Apparel", "Europe"], ["Volvo", "OM", "VOLV B", "Auto", "Europe"],
         ["Nike", "NYSE", "NKE", "Shoe", "United States"], ["Brown-Forman", "NYSE", "BF.B", "Beverage", "United States"],
         ["Mała spółka", "OTCPK", "MALA", "Shoe", "United States"]]


def q(symbol, kap, waluta, gielda=None):
    return {"symbol": symbol, "marketCap": kap, "currency": waluta, "exchange": gielda}


def test_symbole_i_notowania_glowne():
    glowne = konkurencja.notowania_glowne(FIRMY)
    assert {"MC.PA", "KER.PA", "BRBY.L", "CFR.SW", "LPP.WA", "VOLV-B.ST", "NKE", "BF-B"} <= glowne
    assert "MALA" not in glowne  # rynek OTC pominięty
    assert konkurencja.branza_yahoo({"industry": "Software - Application"}) == "Software—Application"
    with pytest.raises(LookupError, match="branży"):
        konkurencja.branza_yahoo({})


def test_wybierz_kolejnosc_usd_i_tylko_glowne():
    wyniki = {"FR": [q("MC.PA", 300e9, "EUR"), q("KER.PA", 200e9, "EUR")],
              "UK": [q("BRBY.L", 4e9, "GBp")],  # kapitalizacja w funtach mimo kursu w pensach
              "PL": [q("LPP.WA", 30e9, "PLN"), q("MC.WA", 300e9, "EUR")],  # obca akcja na GPW – odrzucona
              "DE": [q("MOH.F", 300e9, "EUR")],  # kopia na innej giełdzie – odrzucona
              "US": [q("NKE", 50e9, "USD", "NYQ"), q("ADDYY", 31e9, "USD", "PNK")]}  # ADR z OTC – odrzucony
    glowne = konkurencja.notowania_glowne(FIRMY)
    wynik = konkurencja.wybierz("KER.PA", "FR", wyniki, glowne, FX.get)
    assert [x["symbol"] for x in wynik] == ["MC.PA", "KER.PA", "NKE", "LPP.WA", "BRBY.L"]  # 330, 220, 50, 7,5, 5,2 mld USD
    assert [x["gielda"] for x in wynik] == ["Paryż", "Paryż", "USA", "GPW", "Londyn"]
    assert [x["ticker"] for x in wynik] == ["MC.FR", "KER.FR", "NKE.US", "LPP.PL", "BRBY.UK"]


def test_spolka_zawsze_na_liscie(monkeypatch):
    monkeypatch.setattr(konkurencja, "NAJWYZEJ", 2)
    wyniki = {"FR": [q("MC.PA", 300e9, "EUR"), q("KER.PA", 200e9, "EUR")], "CH": [q("CFR.SW", 100e9, "CHF")]}
    glowne = konkurencja.notowania_glowne(FIRMY)
    assert [x["symbol"] for x in konkurencja.wybierz("CFR.SW", "CH", wyniki, glowne, FX.get)] == ["MC.PA", "CFR.SW"]
    # spółki nie ma w wynikach wyszukiwarki – na końcu, giełda od wywołującego, ticker zna wywołujący
    assert konkurencja.wybierz("LPP.WA", "PL", wyniki, glowne, FX.get)[-1] == {"symbol": "LPP.WA", "gielda": "GPW", "ticker": None}


def test_europa_bledy_krajow_i_stany(monkeypatch, tmp_path):
    monkeypatch.setattr(damodaran, "_firmy", lambda folder: FIRMY)
    zapytania = []

    def szukaj(branza, kraj):
        zapytania.append((branza, kraj))
        if kraj == "gb":
            raise TimeoutError  # błąd jednego kraju nie przerywa listy
        return {"fr": [q("MC.PA", 300e9, "EUR"), q("KER.PA", 200e9, "EUR")]}.get(kraj, [])
    w = konkurencja.konkurenci(tmp_path, "KER.PA", "FR", szukaj, {"industry": "Luxury Goods"}, FX.get)
    assert w["branza"] == "Luxury Goods" and [x["symbol"] for x in w["spolki"]] == ["MC.PA", "KER.PA"]
    assert ("Luxury Goods", "fr") in zapytania and len(zapytania) == len(konkurencja.KRAJE)

    with pytest.raises(LookupError, match="nie znalazła innych spółek"):
        konkurencja.konkurenci(tmp_path, "LPP.WA", "PL", lambda b, k: [], {"industry": "Apparel Retail"}, FX.get)

    def awaria(b, k):
        raise ConnectionError
    with pytest.raises(LookupError, match="brak danych z wyszukiwarki"):
        konkurencja.konkurenci(tmp_path, "KER.PA", "FR", awaria, {"industry": "Luxury Goods"}, FX.get)
