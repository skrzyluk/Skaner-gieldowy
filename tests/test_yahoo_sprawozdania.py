"""Sprawozdania Yahoo na syntetycznym DataFrame: wybór wierszy, dług netto, marże, pomijanie pustych okresów."""
import pandas as pd
import pytest

from zrodla.yahoo import BILANS, RZIS, tabela_sprawozdania


def test_rzis_marze_i_pusty_okres():
    kol = pd.to_datetime(["2026-01-31", "2025-01-31", "2024-01-31"])
    df = pd.DataFrame({kol[0]: [200.0, 120.0, 50.0], kol[1]: [100.0, 60.0, float("nan")], kol[2]: [float("nan")] * 3},
                      index=["Total Revenue", "Gross Profit", "Net Income"])
    t = tabela_sprawozdania(df, RZIS)
    assert t["okresy"] == ["2026-01-31", "2025-01-31"]  # rok bez żadnej wartości pominięty
    w = {r["nazwa"]: r["wartosci"] for r in t["wiersze"]}
    assert w["Marża brutto"] == [60.0, 60.0] and w["Marża netto"] == [25.0, None]
    assert w["EBITDA"] == [None, None]  # brak wiersza u Yahoo = jawna kreska, nie zero


def test_bilans_dlug_netto_liczony_gdy_brak():
    df = pd.DataFrame({pd.Timestamp("2026-06-30"): [80.0, 30.0]}, index=["Total Debt", "Cash And Cash Equivalents"])
    w = {r["nazwa"]: r["wartosci"] for r in tabela_sprawozdania(df, BILANS)["wiersze"]}
    assert w["Dług netto"] == [pytest.approx(50.0)]


def test_puste_sprawozdanie():
    assert tabela_sprawozdania(pd.DataFrame(), RZIS) == {"okresy": [], "wiersze": []}
    assert tabela_sprawozdania(None, RZIS) == {"okresy": [], "wiersze": []}
