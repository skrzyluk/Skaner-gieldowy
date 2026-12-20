"""D107: reakcja kursu na wydarzenia – pierwsza sesja po wydarzeniu, próg zwykłego ruchu, godzina wyników z raportu."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

import app as aplikacja
import reakcje
from gieldy import GIELDY
from zrodla.raporty import Raport, z_bankiera, z_edgar

WA, NY = GIELDY["wa"], GIELDY["ny"]
TERAZ = datetime(2026, 12, 16, 22, 0, tzinfo=timezone.utc)


def swiece(zmiany: dict[str, float], do="2026-12-16") -> list[dict]:
    """Dni robocze od 1.06.2026; kurs na przemian +1% i −1%, w podanych dniach – podana zmiana."""
    d, c, wynik = date(2026, 6, 1), 100.0, []
    while d.isoformat() <= do:
        if d.weekday() < 5:
            c *= 1 + zmiany.get(d.isoformat(), 0.01 if len(wynik) % 2 else -0.01)
            wynik.append({"t": d.isoformat(), "c": c})
        d += timedelta(days=1)
    return wynik


def chwila(tekst: str, gielda) -> int:
    return int(datetime.fromisoformat(tekst).replace(tzinfo=ZoneInfo(gielda.strefa)).timestamp())


def licz(zmiany, kiedy, gielda=WA, teraz=TERAZ, do="2026-12-16", **k):
    s = swiece(zmiany, do)
    return reakcje.reakcja(s, [x["t"] for x in s], chwila(kiedy, gielda), gielda, teraz, **k)


def test_pierwsza_sesja_po_wydarzeniu():
    zmiany = {"2026-11-24": -0.05, "2026-11-25": 0.10}
    assert licz(zmiany, "2026-11-24T16:59")["r1"] == pytest.approx(-5)  # przed zamknięciem: ten sam dzień
    assert licz(zmiany, "2026-11-24T17:00")["r1"] == pytest.approx(10)  # po sesji: następny dzień
    assert licz(zmiany, "2026-11-24T17:12")["wplyw"] == "wzrost" and licz(zmiany, "2026-11-24T08:00")["wplyw"] == "spadek"
    assert licz({"2026-11-23": 0.07}, "2026-11-21T12:00")["r1"] == pytest.approx(7)  # sobota: poniedziałek


def test_brak_wplywu_to_ruch_mniejszy_niz_zwykly():
    assert licz({"2026-11-24": 0.009}, "2026-11-24T10:00")["wplyw"] == "brak"
    assert licz({"2026-11-24": 0.011}, "2026-11-24T10:00")["wplyw"] == "wzrost"
    # dzień ex: kurs spadł o dywidendę, więc reakcji nie ma
    assert licz({"2026-11-24": -0.05}, "2026-11-24T00:00")["wplyw"] == "spadek"
    s = swiece({"2026-11-24": -0.05})
    przed = next(x["c"] for x in s if x["t"] == "2026-11-23")
    r = licz({"2026-11-24": -0.05}, "2026-11-24T00:00", dywidenda=przed * 0.05)
    assert r["wplyw"] == "brak" and r["r1"] == pytest.approx(0)


def test_sesja_w_toku_i_krotka_historia():
    w_toku = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
    r = licz({}, "2026-12-16T08:00", teraz=w_toku)
    assert r["wplyw"] is None and "nie skończyła" in r["powod"]
    assert licz({}, "2026-12-16T08:00")["r1"] is not None  # po sesji
    assert licz({}, "2026-12-15T18:00", teraz=w_toku)["wplyw"] is None
    r = licz({}, "2026-12-10T08:00", teraz=w_toku)
    assert r["r1"] is not None and r["r5"] is None  # piąta sesja trwa
    assert "za krótka" in licz({}, "2026-06-10T08:00")["powod"]


def test_zdarzenia_godzina_wynikow_z_raportu():
    w = lambda data, godz, g: {"czas": chwila(f"{data}T{godz}", g), "data": data, "godzina_ny": "16:00", "eps_rzeczywisty": 1.0, "eps_oczekiwany": 0.9}
    espi = [Raport("Wyniki finansowe QSr 3/2026", "u", chwila("2026-11-24T17:12", WA), "ESPI", "Bankier.pl", True),
            Raport("Wyniki finansowe PSr 2026", "u", chwila("2026-09-02T17:18", WA), "ESPI", "Bankier.pl", True),
            Raport("Umowa", "u", chwila("2026-10-05T10:00", WA), "ESPI", "Bankier.pl", wazny=True),
            Raport("Formalność", "u", chwila("2026-10-06T10:00", WA), "ESPI", "Bankier.pl")]
    kal = {"wyniki": [w("2026-08-05", "01:00", WA), w("2026-11-24", "01:00", WA), w("2027-02-01", "01:00", WA)],
           "dywidendy": [{"czas": chwila("2026-09-10T00:00", WA), "data": "2026-09-10", "kwota": 1.0}]}
    z = reakcje.zdarzenia(kal, espi, swiece({"2026-11-25": 0.10}), WA, TERAZ)
    assert [(x["data"], x["rodzaj"]) for x in z] == [("2026-08-05", "wyniki"), ("2026-09-02", "wyniki"), ("2026-09-10", "dywidenda"),
                                                     ("2026-10-05", "raport"), ("2026-11-24", "wyniki")]
    assert z[0]["wplyw"] is None and "godziny" in z[0]["powod"]  # GPW bez raportu: godzina z Yahoo jest zła
    assert z[1]["tytul"] == "Wyniki finansowe PSr 2026"  # dnia nie było w Yahoo
    assert z[4]["r1"] == pytest.approx(10)  # 17:12 według ESPI, nie 01:00 według Yahoo
    kal["wyniki"] = [w("2026-11-25", "01:00", WA)]  # Yahoo: dzień później niż ESPI
    z = [x for x in reakcje.zdarzenia(kal, espi, swiece({"2026-11-25": 0.10}), WA, TERAZ) if x.get("data_yahoo")]
    assert [(x["data"], x["data_yahoo"], round(x["r1"])) for x in z] == [("2026-11-24", "2026-11-25", 10)]
    usa = reakcje.zdarzenia({"wyniki": [w("2026-11-24", "16:00", NY)], "dywidendy": []}, [], swiece({"2026-11-25": 0.10}), NY, TERAZ)
    assert usa[0]["r1"] == pytest.approx(10)
    assert reakcje.zdarzenia(None, [], [], WA, TERAZ) == []


def test_wazne_raporty():
    recent = {"form": ["8-K", "8-K", "8-K", "10-Q"], "items": ["5.02,9.01", "2.02,5.02", "5.07", ""], "accessionNumber": ["1", "2", "3", "4"],
              "primaryDocument": ["a", "b", "c", "d"], "acceptanceDateTime": ["2026-11-23T13:57:00Z"] * 4, "filingDate": ["2026-11-23"] * 4}
    assert [(r.wazny, r.wyniki) for r, _ in z_edgar(recent, 1)] == [(True, False), (False, True), (False, False), (False, True)]
    poz = lambda t, w: (f'<div class="m-quotes-announcements-item"><a class="m-quotes-announcements-item__anchor" href="/x">{t}</a>'
                        f'<span class="m-quotes-announcements-item__date">24.11.2026 17:12</span><span class="-priority">{w}</span></div>')
    assert [r.wazny for r in z_bankiera(poz("Umowa", "ważny") + poz("Wyniki finansowe QSr 3/2026", "ważny") + poz("Walne", "średni"))] == [True, False, False]


def test_api_zdarzenia(tmp_path):
    awaria = [1]

    def raporty(*a):
        if awaria:
            raise LookupError("źródło nie odpowiada")
        return [Raport("Raport bieżący: istotna umowa", "u", chwila("2026-11-24T08:00", NY), "8-K", "SEC EDGAR", wazny=True)]
    app = aplikacja.utworz(tmp_path, 8010, lambda s: {}, lambda s, i, z: swiece({"2026-11-24": 0.05}), pobierz_historie_raportow=raporty,
                           pobierz_kalendarz=lambda s: {"wyniki": [], "dywidendy": [], "nastepne_wyniki": {"daty": []},
                                                        "dywidenda": {"ex": None, "wyplata": None, "stopa_proc": None, "wyplata_z_zysku_proc": None}})
    with TestClient(app, base_url="http://127.0.0.1:8010") as k:
        g = lambda t: k.get("/api/zdarzenia", params={"ticker": t}, headers={"host": "127.0.0.1:8010"})
        d = g("AMD.US").json()
        assert d["zdarzenia"] == [] and d["bledy"] == ["Brak danych z SEC EDGAR: źródło nie odpowiada"]
        awaria.clear()  # wynik z brakami nie został w pamięci
        z = g("AMD.US").json()["zdarzenia"]
        assert [(x["tytul"], x["wplyw"]) for x in z] == [("istotna umowa", "wzrost")] and z[0]["r1"] == pytest.approx(5)
        assert g("BTCUSD.KR").status_code in (400, 404)
