import pytest

import tickery


@pytest.mark.parametrize("xtb, yahoo, usa", [
    ("AMD.US", "AMD", "AMD"),
    ("F.US", "F", "F"),
    ("PKO.PL", "PKO.WA", None),
    ("KER.FR", "KER.PA", None),
    ("BRK.B.US", "BRK-B", "BRK-B"),
])
def test_mapowanie(xtb, yahoo, usa, monkeypatch):
    monkeypatch.setattr(tickery, "_wyjatki", lambda: {})
    assert (tickery.yahoo(xtb), tickery.usa(xtb)) == (yahoo, usa)


def test_wyjatek_ma_pierwszenstwo(monkeypatch):
    monkeypatch.setattr(tickery, "_wyjatki", lambda: {"ABC.US": {"yahoo": "XYZ"}})
    assert tickery.yahoo("ABC.US") == "XYZ"
    assert tickery.usa("ABC.US") == "ABC"


def test_nieznana_gielda():
    with pytest.raises(ValueError):
        tickery.yahoo("ABC.XX")


def test_z_yahoo_na_format_xtb():
    assert tickery.z_yahoo("CDR.WA") == "CDR.PL"
    assert tickery.z_yahoo("PHIA.AS") == "PHIA.NL"
    assert tickery.z_yahoo("BRK-B", "NYQ") == "BRK.B.US"
    assert tickery.z_yahoo("AMD.TO") is None
    assert tickery.z_yahoo("XYZ", "LSE") is None  # bez przyrostka tylko giełdy USA


@pytest.mark.parametrize("xtb, yahoo", [
    ("SAN1.ES", "SAN.MC"),      # końcowa cyfra XTB na giełdzie w Madrycie
    ("ITX.ES", "ITX.MC"),
    ("1CNHI.IT", "1CNHI.MI"),
    ("NESN.CH", "NESN.SW"),
    ("NOVOB.DK", "NOVO-B.CO"),  # klasa akcji
    ("VOLVB.SE", "VOLV-B.ST"),
    ("EVO.SE", "EVO.ST"),
    ("EQNR.NO", "EQNR.OL"),
    ("WRT1V.FI", "WRT1V.HE"),
    ("ABI.BE", "ABI.BR"),
    ("EDP.PT", "EDP.LS"),
    ("CEZ.CZ", "CEZ.PR"),
])
def test_nowe_gieldy_d61(xtb, yahoo, monkeypatch):
    monkeypatch.setattr(tickery, "_wyjatki", lambda: {})
    assert tickery.yahoo(xtb) == yahoo
    assert tickery.usa(xtb) is None


def test_wyjatki_z_pomiaru_p5():
    # mapowanie.json z repozytorium: symbole, których reguły nie trafiają; Roche bez prawa głosu nie ma notowań w Yahoo
    assert tickery.yahoo("ALFA.SE") == "ALFA.ST"
    assert tickery.yahoo("HMB.SE") == "HM-B.ST"
    assert tickery.yahoo("ROG.CH") is None


@pytest.mark.parametrize("symbol", ["BAVA.CO", "ALSYDB.CO", "LIAB.ST", "NOBA.ST", "R4.MC", "VOLV-B.ST", "NOVO-B.CO"])
def test_symbol_yahoo_wraca_bez_zmian(symbol):
    """D100: spółka z wyszukiwarki; końcowe A, B i cyfra bywają częścią symbolu, nie klasą akcji (wyjątki w mapowanie.json)."""
    assert tickery.yahoo(tickery.z_yahoo(symbol)) == symbol


def test_z_yahoo_nowe_gieldy():
    assert tickery.z_yahoo("VOLV-B.ST") == "VOLVB.SE"
    assert tickery.z_yahoo("NESN.SW") == "NESN.CH"
    assert tickery.z_yahoo("EDP.LS") == "EDP.PT"
    assert tickery.z_yahoo("VOD.L") == "VOD.UK"


def test_rynki_kryptowaluty_i_waluty(monkeypatch):
    """D84: instrumenty z listy mapowane na Yahoo, bez serwisów USA; spoza listy – nieznana giełda."""
    monkeypatch.setattr(tickery, "_wyjatki", lambda: {})
    assert (tickery.yahoo("BTC.KR"), tickery.usa("BTC.KR")) == ("BTC-USD", None)
    assert tickery.yahoo("EURPLN.FX") == "EURPLN=X" and tickery.rynek("EURPLN.FX") == "FX" and tickery.rynek("PKO.PL") is None
    with pytest.raises(ValueError):
        tickery.rozbij("XYZ.KR")
    assert "KR" not in tickery.GIELDY and "FX" not in tickery.GIELDY  # Konkurencja liczy tylko giełdy
