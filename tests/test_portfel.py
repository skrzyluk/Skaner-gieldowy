"""Parser wyciągu XTB na syntetycznym pliku o układzie arkusza Open Positions (bez prawdziwych danych)."""
import os
import time
from datetime import datetime

import openpyxl
import pytest

import portfel

NAGLOWEK = ["Product", "Instrument/Position", "Ticker", "Category", "Type", "Volume", "Value",
            "Current price", "Open price", "Open time (UTC)"]


def _wyciag(sciezka, wiersze_pozycji, arkusz="Open Positions", naglowek=True):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Closed Positions"
    ws = wb.create_sheet(arkusz)
    ws.append(["Account number", "1"])
    ws.append([arkusz, ""])
    ws.append(["Data as of report generated", datetime(2026, 1, 2, 3, 4, 5)])
    ws.append(["Product", "Metric", "Amount", "Currency"])
    ws.append(["My Trades", "Open position value", 100.0, "USD"])
    ws.append([])
    if naglowek:
        ws.append(NAGLOWEK)
    for w in wiersze_pozycji:
        ws.append(w)
    wb.save(sciezka)
    return sciezka


POZYCJE = [
    ["My Trades", "Firma A", "AAA.US", "STOCK", "", 2, 20.0, "", 9.0],
    ["My Trades", "111", "AAA.US", "", "BUY", 1, 10.0, 10.0, 9.0, datetime(2025, 1, 1)],
    ["My Trades", "112", "AAA.US", "", "BUY", 1, 10.0, 10.0, 9.0, datetime(2025, 2, 1)],
    ["My Trades", "Firma B", "BBB.PL", "STOCK", "", 5, 50.0, "", 9.0],
    ["My Trades", "113", "BBB.PL", "", "BUY", 5, 50.0, 10.0, 9.0, datetime(2025, 3, 1)],
    ["Investment Plans", "Firma A", "AAA.US", "STOCK", "", 1, 10.0, "", 9.0],
    ["My Trades", "Fundusz C", "CCC.UK", "ETF", "", 3, 30.0, "", 9.0],
]


def test_pozycje_z_wierszy_zbiorczych(tmp_path):
    p = portfel.wczytaj(_wyciag(tmp_path / "w.xlsx", POZYCJE))
    assert [(x.ticker, x.nazwa, x.kategoria, x.akcje) for x in p.pozycje] == [
        ("AAA.US", "Firma A", "STOCK", 3),  # 2 z My Trades + 1 z Investment Plans
        ("BBB.PL", "Firma B", "STOCK", 5),
        ("CCC.UK", "Fundusz C", "ETF", 3),
    ]
    assert p.stan_na == datetime(2026, 1, 2, 3, 4, 5)


def test_brak_arkusza(tmp_path):
    with pytest.raises(ValueError, match="Open Positions"):
        portfel.wczytaj(_wyciag(tmp_path / "w.xlsx", POZYCJE, arkusz="Inny"))


def test_brak_naglowka(tmp_path):
    with pytest.raises(ValueError, match="nagłówka"):
        portfel.wczytaj(_wyciag(tmp_path / "w.xlsx", [], naglowek=False))


def test_najnowszy_wyciag_pomija_blokady(tmp_path):
    stary = _wyciag(tmp_path / "a.xlsx", POZYCJE)
    nowy = _wyciag(tmp_path / "b.xlsx", POZYCJE)
    blokada = tmp_path / ".~lock.c.xlsx"
    blokada.write_text("x")
    teraz = time.time()
    os.utime(stary, (teraz - 100, teraz - 100))
    os.utime(nowy, (teraz - 50, teraz - 50))
    assert portfel.najnowszy_wyciag(tmp_path) == nowy


def test_pusty_folder(tmp_path):
    with pytest.raises(FileNotFoundError):
        portfel.najnowszy_wyciag(tmp_path)
