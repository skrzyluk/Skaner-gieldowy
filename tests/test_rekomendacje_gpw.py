"""D80, D81: rekomendacje biur maklerskich dla GPW – parsery Bankier.pl i Strefy Inwestorów, łączenie, endpoint."""
from fastapi.testclient import TestClient

import app as aplikacja
from zrodla import rekomendacje_gpw as rg

PORT = 8010
HOST = {"host": f"127.0.0.1:{PORT}"}

BANKIER = """<table><tr><th>Data wydania</th><th>Charakter</th><th>Cena</th><th>Cena docelowa</th><th>Potencjał zmiany ceny</th>
<th>Cena w dn. wydania</th><th>Instytucja</th></tr>
<tr><td>2026-02-19</td><td>Kupuj</td><td>75,60 zł</td><td>155,50</td><td>105,69%</td><td>94,00 zł</td><td>Erste Bank</td></tr>
<tr><td>2026-12-02</td><td>Trzymaj</td><td>75,60 zł</td><td>81,40</td><td>7,67%</td><td>77,40 zł</td><td>Erste Securities Polska SA</td></tr>
<tr><td>2026-02-19</td><td>Kupuj</td><td>75,60 zł</td><td>155,50</td><td>105,69%</td><td>94,00 zł</td><td>Erste Securities Polska SA</td></tr>
<tr><td>2025-10-03</td><td>Wycena</td><td>75,60 zł</td><td>1 152,87</td><td>–</td><td>-</td><td>East Value Research GmbH</td></tr>
</table>"""

STREFA = """<table class="table table-recommendations-desktop"><tr><th>Spółka</th><th>Rodzaj</th><th>Cena aktualna</th>
<th>Cena docelowa</th><th>Potencjał zmiany ceny</th><th>Cena w dniu publikacji</th><th>Instytucja</th><th>Data publikacji Sortuj</th><th>Raport</th></tr>
<tr><td><a href="/notowania/spolki/PLSNTK000017">SYNEKTIK (SNT)</a></td><td>Trzymaj</td><td>75.60 zł</td><td>81.40 zł</td><td>7.67%</td>
<td>77.40 zł</td><td>Erste</td><td>03-12-2026</td><td><a href="/sites/default/files/attachments/1_XYZ_PL_RA.pdf">PDF</a></td></tr>
<tr><td><a href="/notowania/spolki/PLSNTK000017">SYNEKTIK (SNT)</a></td><td>Kupuj</td><td>75.60 zł</td><td>155.50 zł</td><td>1%</td>
<td>93.00 zł</td><td>Erste</td><td>19-02-2026</td><td><a href="https://zly.example/raport.pdf">PDF</a></td></tr>
<tr><td><a href="/notowania/spolki/PLMRBUD00015">MIRBUD (MRB)</a></td><td>Sprzedaj</td><td>708.80 zł</td><td>562.00 zł</td><td>-20%</td>
<td>716.20 zł</td><td>Noble Securities</td><td>18-09-2026</td><td></td></tr>
</table>"""


def test_bankier_powtorzenia_i_kolejnosc():
    lista = rg.z_bankiera(BANKIER)
    assert [r["data"] for r in lista] == ["2026-12-02", "2026-02-19", "2025-10-03"]  # od najnowszej, bez powtórzenia
    assert lista[1] == {"data": "2026-02-19", "ocena": "Kupuj", "cel": 155.5, "kurs_wydania": 94.0, "instytucja": "Erste Bank",
                        "raport": None, "raport_data": None}
    assert lista[2]["cel"] == 1152.87 and lista[2]["kurs_wydania"] is None  # spacja tysięcy; brak kursu jawnie
    assert rg.z_bankiera("<p>brak tabeli</p>") == []


def test_strefa_tylko_pliki_strefy():
    s = rg.ze_strefy(STREFA)
    assert s == {"SNT": [{"data": "2026-12-03", "cel": 81.4,
                          "plik": "https://strefainwestorow.pl/sites/default/files/attachments/1_XYZ_PL_RA.pdf"}]}


def test_polacz_cel_i_data():
    lista = rg.polacz(rg.z_bankiera(BANKIER), [{"data": "2026-12-03", "cel": 81.4, "plik": "p1"},
                                               {"data": "2026-03-10", "cel": 155.5, "plik": "za_pozno"}])
    assert [(r["raport"], r["raport_data"]) for r in lista] == [("p1", "2026-12-03"), (None, None), (None, None)]


def test_endpoint(tmp_path):
    wywolania = []

    def bankier(symbol):
        wywolania.append(symbol)
        if symbol == "BLAD":
            raise ConnectionError("sieć")
        return rg.z_bankiera(BANKIER)

    def strefa():
        raise TimeoutError
    app = aplikacja.utworz(tmp_path, PORT, pobierz_rekomendacje_gpw=bankier, pobierz_raporty_strefy=strefa)
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as k:
        assert k.get("/api/rekomendacje_gpw?ticker=AMD.US", headers=HOST).status_code == 400
        d = k.get("/api/rekomendacje_gpw?ticker=SNT.PL", headers=HOST).json()
        assert d["zrodlo"] == "Bankier.pl" and len(d["rekomendacje"]) == 3 and d["blad"] is None
        assert d["url"] == "https://www.bankier.pl/gielda/notowania/akcje/SNT/rekomendacje"
        assert d["raporty"] == {"zrodlo": "Strefa Inwestorów", "blad": "błąd: TimeoutError"}  # bez linków, jawnie
        k.get("/api/rekomendacje_gpw?ticker=SNT.PL", headers=HOST)
        b = k.get("/api/rekomendacje_gpw?ticker=BLAD.PL", headers=HOST).json()
        assert b["rekomendacje"] == [] and b["blad"] == "błąd: ConnectionError"
        k.get("/api/rekomendacje_gpw?ticker=BLAD.PL", headers=HOST)
    assert wywolania == ["SNT", "BLAD", "BLAD"]  # wynik w pamięci, błąd nie
