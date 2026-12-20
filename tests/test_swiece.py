"""D69: zamrożone świece dzienne Yahoo zastąpione świecami złożonymi z godzinowych (dane syntetyczne)."""
import pandas as pd

from zrodla.yahoo import napraw_zamrozone

TZ = "Europe/Warsaw"


def _swiece(wiersze, czasy):
    return pd.DataFrame(wiersze, columns=["Open", "High", "Low", "Close", "Volume"], index=pd.DatetimeIndex(czasy, tz=TZ))


def test_zamrozona_z_godzinowych_reszta_bez_zmian():
    dzienne = _swiece([[10, 11, 9, 10.5, 1000],   # zdrowa
                       [10.5, 10.5, 10.5, 10.5, 0],  # zamrożona, są godzinowe
                       [10.5, 10.5, 10.5, 10.5, 0]],  # zamrożona, brak transakcji
                      ["2026-10-13", "2026-10-14", "2026-10-15"])
    godzinowe = _swiece([[10.6, 10.9, 10.4, 10.8, 300], [10.8, 11.2, 10.7, 11.0, 200],
                         [11.0, 11.0, 11.0, 11.0, 0],  # godzina bez obrotu się nie liczy
                         [12.0, 12.0, 12.0, 12.0, 0]],
                        ["2026-10-14 09:00", "2026-10-14 10:00", "2026-10-14 11:00", "2026-10-15 09:00"])
    wynik, ile = napraw_zamrozone(dzienne, godzinowe)
    assert ile == 1
    assert wynik.iloc[0].tolist() == [10, 11, 9, 10.5, 1000]
    assert wynik.iloc[1].tolist() == [10.6, 11.2, 10.4, 11.0, 500]
    assert wynik.iloc[2].tolist() == [10.5, 10.5, 10.5, 10.5, 0]


def test_bez_zamrozonych_bez_zmian():
    dzienne = _swiece([[10, 11, 9, 10.5, 1000]], ["2026-10-13"])
    wynik, ile = napraw_zamrozone(dzienne, _swiece([], []))
    assert ile == 0 and wynik is dzienne
