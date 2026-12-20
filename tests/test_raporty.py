"""Raporty IR: parsery SEC EDGAR i Bankier.pl na danych syntetycznych, kalendarz i dywidendy bez sieci."""
import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

import kalendarz
from zrodla import raporty

OSTATNIE = {  # kształt pola filings.recent z data.sec.gov/submissions
    "form": ["4", "8-K", "10-Q", "8-K/A", "6-K", "13F-HR"],
    "accessionNumber": ["0000000001-26-000001", "0000000001-26-000002", "0000000001-26-000003",
                        "0000000001-26-000004", "0000000001-26-000005", "0000000001-26-000006"],
    "acceptanceDateTime": ["2026-11-20T21:00:00.000Z", "2026-11-17T21:20:51.000Z", "2026-11-18T12:00:00.000Z",
                           "", "2026-11-10T10:00:00.000Z", "2026-11-01T10:00:00.000Z"],
    "filingDate": ["2026-11-20", "2026-11-17", "2026-11-18", "2026-11-12", "2026-11-10", "2026-11-01"],
    "primaryDocument": ["x.xml", "abc-20261117.htm", "abc-q3.htm", "abc-a.htm", "abc-monthly.htm", "f.xml"],
    "items": ["", "2.02,9.01", "", "5.02", "", ""],
    "reportDate": ["", "2026-11-17", "2026-10-26", "", "", "2026-09-30"],
}


def test_z_edgar_tylko_raporty_ir_z_tytulami_po_polsku():
    pary = raporty.z_edgar(OSTATNIE, 123)
    r = [p[0] for p in pary]
    assert [x.typ for x in r] == ["8-K", "10-Q", "8-K/A", "6-K"]  # bez Form 4 i 13F
    assert r[0].tytul == "Raport bieżący: wyniki finansowe" and r[0].wyniki
    assert r[0].url == "https://www.sec.gov/Archives/edgar/data/123/000000000126000002/abc-20261117.htm"
    assert pary[0][1].endswith("/000000000126000002/0000000001-26-000002-index.html")
    assert r[1].tytul == "Raport kwartalny za okres do 2026-10-26" and r[1].wyniki
    assert r[2].tytul == "Raport bieżący: zmiany we władzach spółki (korekta)" and not r[2].wyniki
    assert r[2].czas is not None  # pusty czas przyjęcia -> data złożenia


def test_zalaczniki_99_z_indeksu():
    html = """<table class="tableFile"><tr><th>Seq</th></tr>
      <tr><td>1</td><td>8-K</td><td><a href="/ix?doc=/Archives/x/abc.htm">abc.htm</a></td><td>8-K</td><td>1</td></tr>
      <tr><td>2</td><td>EX-99.1</td><td><a href="/Archives/edgar/data/1/2/q3pr.htm">q3pr.htm</a></td><td>EX-99.1</td><td>2</td></tr>
      <tr><td>3</td><td>INVESTOR PRESENTATION</td><td><a href="/Archives/edgar/data/1/2/deck.pdf">deck.pdf</a></td><td>EX-99.2</td><td>3</td></tr>
      <tr><td>4</td><td>LOGO</td><td><a href="/Archives/edgar/data/1/2/l.jpg">l.jpg</a></td><td>GRAPHIC</td><td>4</td></tr></table>"""
    z = raporty.zalaczniki_z_indeksu(html)
    assert z == [{"typ": "EX-99.1", "opis": "q3pr.htm", "url": "https://www.sec.gov/Archives/edgar/data/1/2/q3pr.htm"},
                 {"typ": "EX-99.2", "opis": "INVESTOR PRESENTATION", "url": "https://www.sec.gov/Archives/edgar/data/1/2/deck.pdf"}]


def test_z_bankiera_komunikaty_espi_ebi():
    html = """<ul>
      <li><div class="m-quotes-announcements-item"><span class="m-quotes-announcements-item__date">27.10.2026 17:30</span>
        <a class="m-quotes-announcements-item__anchor" href="https://www.bankier.pl/wiadomosc/X-Wyniki-finansowe-QSr-3-2026-1.html">Wyniki finansowe QSr 3/2026</a>
        <div class="a-quotes-badge -orange-500 -priority">Ważny</div><div class="a-quotes-badge -white -source">espi</div></div></li>
      <li><div class="m-quotes-announcements-item"><span class="m-quotes-announcements-item__date">29.10.2026 08:53</span>
        <a class="m-quotes-announcements-item__anchor" href="/wiadomosc/X-Dobre-Praktyki-2.html">Informacja o stanie stosowania Dobrych Praktyk</a>
        <div class="a-quotes-badge -white -source">ebi</div></div></li>
      <li><div class="m-quotes-announcements-item"><span class="m-quotes-announcements-item__date">zła data</span>
        <a class="m-quotes-announcements-item__anchor" href="javascript:alert(1)">obcy adres</a></div></li></ul>"""
    r = raporty.z_bankiera(html)
    assert len(r) == 2  # adres spoza bankier.pl odrzucony
    assert (r[0].typ, r[0].wyniki, r[0].waga) == ("ESPI", True, "ważny")
    assert r[0].czas == datetime(2026, 10, 27, 16, 30, tzinfo=timezone.utc).timestamp()  # 17:30 CET
    assert (r[1].typ, r[1].wyniki, r[1].waga) == ("EBI", False, None)
    assert r[1].url == "https://www.bankier.pl/wiadomosc/X-Dobre-Praktyki-2.html"


def test_bankier_zmieniony_uklad_strony_to_blad(monkeypatch):
    """D100: strona bez znanych elementów to jawny błąd, nie „brak raportów”."""
    import httpx
    monkeypatch.setattr(raporty.httpx, "get", lambda url, **k: httpx.Response(200, text="<p>nowy układ</p>", request=httpx.Request("GET", url)))
    with pytest.raises(LookupError, match="nie udało się odczytać listy komunikatów"):
        raporty.bankier("PKO")


def test_zbierz_gielda_bez_zrodla_i_brak_adresu_sec():
    assert raporty.zbierz("FR", "KER", None, "x")["blad"].startswith("brak źródła raportów")
    assert "sec_user_agent" in raporty.zbierz("US", "AMD", "AMD", None)["blad"]


DANE = {
    "nastepne_wyniki": {"daty": ["2027-02-24"], "szacowana": False, "eps_sr": 2.88, "eps_min": 2.8, "eps_max": 3.11, "przychody_sr": 1.3e11},
    "wyniki": [{"czas": 1, "data": "2026-11-17", "godzina_ny": "16:00", "eps_oczekiwany": 2.47, "eps_rzeczywisty": 2.68, "niespodzianka_proc": 8.36},
               {"czas": 2, "data": "2027-02-24", "godzina_ny": "16:00", "eps_oczekiwany": 2.88, "eps_rzeczywisty": None, "niespodzianka_proc": None}],
    "dywidenda": {"ex": "2026-12-02", "wyplata": "2026-12-23"},
    "dywidendy": [{"czas": 0, "data": "2026-12-02", "kwota": 0.25}],
}


def test_nadchodzace_wyniki_i_wyplata():
    z = kalendarz.nadchodzace(DANE, date(2026, 12, 3), usa=True)
    assert [x["rodzaj"] for x in z] == ["dywidenda_wyplata", "wyniki"]  # dzień ex już minął
    assert z[0]["kwota"] == 0.25 and z[1]["pora"] == "po sesji" and z[1]["eps_sr"] == 2.88
    assert kalendarz.nadchodzace(DANE, date(2026, 12, 3), usa=False)[1]["pora"] is None


def test_pora_wynikow():
    assert kalendarz.pora_wynikow("08:00") == "przed sesją"
    assert kalendarz.pora_wynikow("16:05") == "po sesji"
    assert kalendarz.pora_wynikow("00:00") is None and kalendarz.pora_wynikow("12:00") is None


def test_dywidendy_sumy_roczne_cagr_12m():
    lista = [{"data": f"{r}-06-01", "kwota": k} for r, k in [(2020, 1.0), (2021, 1.1), (2022, 1.2), (2023, 1.3), (2024, 1.4), (2025, 2.0)]]
    lista += [{"data": "2026-03-01", "kwota": 1.0}, {"data": "2026-09-01", "kwota": 1.5}]
    p = kalendarz.dywidendy(lista, date(2026, 12, 3))
    assert p["roczne"][0] == {"rok": 2026, "suma": 2.5, "ile": 2, "w_toku": True, "zmiana_proc": None}
    assert p["roczne"][1]["zmiana_proc"] == pytest.approx(42.857, abs=0.01)
    assert p["cagr_5l_proc"] == pytest.approx(((2.0 / 1.0) ** 0.2 - 1) * 100)
    assert p["suma_12m"] == 2.5 and p["ostatnie"][0]["data"] == "2026-09-01"
    assert kalendarz.dywidendy([], date(2026, 12, 3))["suma_12m"] is None


@pytest.mark.siec
def test_edgar_i_bankier_na_zywo():
    ust = Path(__file__).resolve().parent.parent / "dane" / "ustawienia.json"
    ua = json.loads(ust.read_text(encoding="utf-8")).get("sec_user_agent") if ust.exists() else None
    if not ua:
        pytest.skip("brak sec_user_agent w dane/ustawienia.json")
    us = raporty.zbierz("US", "AMD", "AMD", ua)
    assert us["blad"] is None and any(r["typ"].startswith(("10-Q", "10-K", "8-K")) for r in us["raporty"])
    pl = raporty.zbierz("PL", "PKO", None, None)
    assert pl["raporty"] and all(r["typ"] in ("ESPI", "EBI") for r in pl["raporty"])
