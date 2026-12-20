"""Godziny sesji i stan zegarów (bez sieci)."""
from datetime import datetime, timezone

import gieldy

NY, WA, LO = gieldy.GIELDY["ny"], gieldy.GIELDY["wa"], gieldy.GIELDY["lo"]


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


def test_sesja_nowy_jork_w_czasie_zimowym():
    # 03.12.2026 (czwartek): Nowy Jork UTC-5, sesja 14:30-21:00 UTC
    assert not gieldy.w_sesji_wg_godzin(NY, utc(2026, 12, 3, 14, 29))
    assert gieldy.w_sesji_wg_godzin(NY, utc(2026, 12, 3, 14, 30))
    assert not gieldy.w_sesji_wg_godzin(NY, utc(2026, 12, 3, 21, 0))


def test_sesja_warszawa_i_londyn_latem():
    # 01.07.2026 (środa): Warszawa UTC+2, Londyn UTC+1
    assert gieldy.w_sesji_wg_godzin(WA, utc(2026, 7, 1, 7, 0))       # 9:00 w Warszawie
    assert not gieldy.w_sesji_wg_godzin(WA, utc(2026, 7, 1, 15, 0))  # 17:00
    assert gieldy.w_sesji_wg_godzin(LO, utc(2026, 7, 1, 7, 0))       # 8:00 w Londynie


def test_weekend_bez_sesji():
    assert not gieldy.w_sesji_wg_godzin(WA, utc(2026, 12, 5, 10, 0))  # sobota


def test_zegar_yahoo_wygrywa_z_godzinami():
    # w godzinach sesji, ale Yahoo mówi CLOSED (np. święto) - zegar pokazuje „poza sesją” i źródło stanu
    z = gieldy.zegar(WA, utc(2026, 12, 3, 10, 0), "CLOSED")
    assert z["sesja"] is False and z["zrodlo_stanu"] == "Yahoo Finance"
    z = gieldy.zegar(WA, utc(2026, 12, 3, 10, 0))
    assert z["sesja"] is True and "bez świąt" in z["zrodlo_stanu"]
    assert z["godzina"] == "11:00"


def test_hongkong_przerwa_obiadowa():
    """D53: Hongkong w pasku zamiast Paryża; przerwa 12:00–13:00 to nie sesja."""
    HK = gieldy.GIELDY["hk"]
    assert gieldy.ZEGARY == ("ny", "wa", "hk", "lo")
    assert gieldy.w_sesji_wg_godzin(HK, utc(2026, 12, 3, 3, 59))       # 11:59 w Hongkongu
    assert not gieldy.w_sesji_wg_godzin(HK, utc(2026, 12, 3, 4, 30))   # 12:30 - przerwa
    assert gieldy.w_sesji_wg_godzin(HK, utc(2026, 12, 3, 5, 0))         # 13:00
    assert not gieldy.w_sesji_wg_godzin(HK, utc(2026, 12, 3, 8, 0))     # 16:00
    z = gieldy.zegar(HK, utc(2026, 12, 3, 4, 30))
    assert z["sesja"] is False and "przerwa 12:00–13:00" in z["godziny"] and z["przerwa"] == ["12:00", "13:00"]


def test_kazda_gielda_xtb_ma_zegar_d61():
    import tickery
    assert set(gieldy.Z_XTB) == set(tickery.GIELDY)
    assert all(g in gieldy.GIELDY for g in gieldy.Z_XTB.values())


def test_sesja_kryptowalut_i_walut():
    """D84: kryptowaluty całą dobę; waluty od niedzieli 23:00 do piątku 23:00 czasu polskiego (zima: UTC+1)."""
    assert gieldy.w_sesji_xtb("KR", utc(2026, 12, 5, 12, 0))  # sobota
    assert gieldy.w_sesji_xtb("FX", utc(2026, 12, 4, 21, 59))  # piątek 22:59
    assert not gieldy.w_sesji_xtb("FX", utc(2026, 12, 4, 22, 0))  # piątek 23:00
    assert not gieldy.w_sesji_xtb("FX", utc(2026, 12, 5, 12, 0))  # sobota
    assert not gieldy.w_sesji_xtb("FX", utc(2026, 12, 6, 21, 59))  # niedziela 22:59
    assert gieldy.w_sesji_xtb("FX", utc(2026, 12, 6, 22, 0))  # niedziela 23:00
    assert gieldy.w_sesji_xtb("PL", utc(2026, 12, 3, 10, 0)) and not gieldy.w_sesji_xtb("XX", utc(2026, 12, 3, 10, 0))
