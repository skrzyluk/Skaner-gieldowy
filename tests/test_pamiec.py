"""Pamięć wyników (D111): ważność, odrzucone wyniki i wyjątki poza pamięcią, sprzątanie przeterminowanych."""
import time

import pytest

from pamiec import Pamiec


def test_waznosc_i_ponowne_pobranie():
    p, wywolania = Pamiec(), []

    def zrodlo():
        wywolania.append(1)
        return len(wywolania)
    czas, w = p.pobierz("A", 60, zrodlo)
    assert w == 1 and abs(czas - time.time()) < 5
    assert p.pobierz("A", 60, zrodlo) == (czas, 1)  # z pamięci, ten sam czas pobrania
    assert p.pobierz("A", -1, zrodlo)[1] == 2  # ujemna ważność: zawsze od nowa
    p._zapisy["A"] = (time.time() - 120, 2)
    assert p.pobierz("A", 60, zrodlo)[1] == 3  # przeterminowany


def test_odrzucony_wynik_i_wyjatek_nie_zostaja():
    p = Pamiec()
    assert p.pobierz("A", 60, lambda: {"blad": "x"}, trzymaj=lambda w: not w["blad"])[1] == {"blad": "x"}
    assert "A" not in p._zapisy
    with pytest.raises(LookupError):
        p.pobierz("B", 60, lambda: (_ for _ in ()).throw(LookupError("brak")))
    assert "B" not in p._zapisy
    p.pobierz("C", 60, lambda: 1)
    assert p.pobierz("C", -1, lambda: {"blad": "x"}, trzymaj=lambda w: False)[1] == {"blad": "x"}
    assert p._zapisy["C"][1] == 1  # nieudane odświeżenie zostawia wcześniejszy zapis


def test_przeterminowane_znikaja_przy_zapisie_i_zapomnij():
    p = Pamiec()
    p.pobierz("stary", 60, lambda: 1)
    p._zapisy["stary"] = (time.time() - 120, 1)
    p.pobierz("nowy", 60, lambda: 2)
    assert set(p._zapisy) == {"nowy"}
    p.pobierz("drugi", 60, lambda: 3)
    p.zapomnij("nowy")
    assert set(p._zapisy) == {"drugi"}
    p.zapomnij()
    assert not p._zapisy
