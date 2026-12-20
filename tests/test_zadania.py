"""Zadania w tle (D111): jedno naraz na klucz, błąd z czasem, „w toku” czyszczone także po wyjątku."""
import threading
import time

from zadania import Zadania


def _czekaj(warunek):
    for _ in range(200):
        if warunek():
            return
        time.sleep(0.01)
    raise AssertionError("zadanie nie skończyło się")


def test_jedno_zadanie_na_klucz():
    z, puszczaj, wywolania = Zadania("test"), threading.Event(), []

    def praca(x):
        wywolania.append(x)
        puszczaj.wait(2)
    assert z.start("A", praca, 1, wartosc="siec")
    assert not z.start("A", praca, 2)  # ten sam klucz w toku
    assert z.start("B", praca, 3)
    assert z.w_toku() == {"A": "siec", "B": True}
    puszczaj.set()
    _czekaj(lambda: not z.w_toku())
    assert sorted(wywolania) == [1, 3]


def test_blad_zapisany_wygasa_i_znika_po_sukcesie():
    z = Zadania("test", opis_bledu=lambda e: f"opis: {e}")

    def zle():
        raise RuntimeError("limit")
    z.start("A", zle)
    _czekaj(lambda: not z.w_toku())  # „w toku” czyszczone także po wyjątku
    assert z.blad("A") == "opis: limit" and z.blad("A", przerwa=60) == "opis: limit"
    assert z.bledy()["A"][0] == "opis: limit"
    z._bledy["A"] = ("opis: limit", time.time() - 120)
    assert z.blad("A", przerwa=60) is None and z.blad("A") == "opis: limit"
    z.start("A", lambda: None)
    _czekaj(lambda: not z.w_toku())
    assert z.blad("A") is None


def test_zapomnij_blad():
    z = Zadania("test")
    z._bledy["A"] = ("x", time.time())
    z.zapomnij_blad("A")
    z.zapomnij_blad("B")  # brak błędu – bez wyjątku
    assert z.blad("A") is None
