"""Podsumowania z Wnioskami (D65): kurs okresu (świece zamrożone = brak danych), wybór zdarzeń, odczyt odpowiedzi AI,
archiwum artykułów, dzień sam i reszta na żądanie, jawne stany."""
import json
import time

import pytest
from fastapi.testclient import TestClient

import ai
import app as aplikacja
import podsumowania
from baza import Baza

PORT = 8010
HOST = {"host": f"127.0.0.1:{PORT}"}
POST = {**HOST, "X-Skaner": "1"}
TERAZ = 1_796_000_000  # 2026-11-30


def _s(t, c, v=1000.0):
    return {"t": t, "o": c, "h": c, "l": c, "c": c, "v": v}


def test_kurs_okresu():
    sw = [_s("2026-11-20", 100), _s("2026-11-23", 110), _s("2026-11-27", 105), _s("2026-11-30", 99.75)]
    d = podsumowania.kurs(sw, "d", TERAZ)
    assert (d["zmiana_proc"], d["od"], d["do"], d["data_od"], d["data"]) == (-5.0, 105, 99.75, "2026-11-27", "2026-11-30")
    assert podsumowania.kurs(sw, "t", TERAZ)["zmiana_proc"] == -0.25  # zamknięcie sprzed 23.11 (100) wobec ostatniego
    assert podsumowania.kurs(sw[1:], "m", TERAZ) == {"blad": "brak świecy sprzed okresu"}
    # jedna świeca bez obrotu na końcu (dzień bez sesji) – pomijana; więcej – dane zamrożone, nie „bez zmian”
    assert podsumowania.kurs(sw + [_s("2026-12-01", 99.75, 0)], "d", TERAZ)["zmiana_proc"] == -5.0
    zamr = sw[:2] + [_s("2026-11-27", 73.68, 0), _s("2026-11-30", 73.68, 0)]
    assert podsumowania.kurs(zamr, "t", TERAZ) == {"blad": "świece dzienne bez obrotu od 2026-11-27"}
    assert podsumowania.kurs([], "d", TERAZ) == {"blad": "brak świec dziennych"}


def _a(tytul, czas, zdarzenie, waga="zwykly", **k):
    return {"tytul": tytul, "tytul_pl": None, "wydawca": "W", "czas": czas, "zdarzenie": zdarzenie, "dotyczy": "glowny",
            "waga": waga, "rekomendacja": False, "temat": None, "watek": None, **k}


def test_zdarzenia_okresu(monkeypatch):
    monkeypatch.setattr(podsumowania, "MAX_ZDARZEN", 2)
    lista = [_a("A", TERAZ - 100, "Z1"), _a("B", TERAZ - 200, "Z2", "wartosciowy"), _a("C", TERAZ - 300, "Z3", "wartosciowy"),
             _a("D", TERAZ - 2 * 86400, "Z4", "wartosciowy"), _a("szum", TERAZ, "S", "szum")]
    zd, wszystkich = podsumowania.zdarzenia(lista, TERAZ, "d")
    assert ([z["zdarzenie"] for z in zd], wszystkich) == (["Z2", "Z3"], 3)  # wartościowe pierwsze, potem kolejność od najnowszych
    assert [z["zdarzenie"] for z in podsumowania.zdarzenia(lista, TERAZ, "t")[0]] == ["Z2", "Z3"]


def test_odczyt_podsumowania(monkeypatch):
    def wywolaj(folder, model, prompt, schemat, wejscie, czas_max=300, *, mcp=(), wysilek="low"):
        wywolania.append((model, mcp, json.loads(wejscie)))
        return odpowiedz

    wywolania = []
    odpowiedz = {"podsumowanie": " P ", "najwazniejsze": [{"tekst": f"p{i}", "kierunek": "pozytywny"} for i in range(6)]
                 + [{"tekst": "x", "kierunek": "euforyczny"}],
                 "wnioski": {"argumenty_za": ["a", " ", "b", "c", "d"], "argumenty_przeciw": [], "obserwuj": ["o"]}}
    monkeypatch.setattr(ai, "_wywolaj", wywolaj)
    w = ai.podsumowanie({"spolka": {"nazwa": "Intel"}}, None)
    assert w["podsumowanie"] == "P" and len(w["najwazniejsze"]) == 5 and w["wnioski"]["argumenty_za"] == ["a", "b", "c"]
    assert w["wnioski"]["argumenty_przeciw"] == [] and wywolania[0][:2] == (ai.MODEL_PODSUMOWAN, ())
    for pusta in ("", "x"):  # P26: wypełniacz bez punktów to też brak podsumowania
        odpowiedz = {"podsumowanie": pusta, "najwazniejsze": [], "wnioski": {}}
        with pytest.raises(RuntimeError):
            ai.podsumowanie({}, None)


def test_archiwum(tmp_path):
    b = Baza(tmp_path / "skaner.db")
    teraz = int(time.time())
    b.archiwizuj("INTC.US", [{"url": "u1", "czas": teraz - 10, "tytul": "A"}, {"url": "u2", "czas": teraz - 100 * 86400, "tytul": "stary"},
                           {"url": None, "czas": teraz, "tytul": "bez adresu"}, {"url": "u3", "czas": None, "tytul": "bez daty"}],
                 teraz, podsumowania.PRZECHOWYWANIE)
    b.archiwizuj("INTC.US", [{"url": "u1", "czas": teraz - 10, "tytul": "A zmieniony"}], teraz + 5, podsumowania.PRZECHOWYWANIE)
    lista, od = b.archiwum("INTC.US", teraz - 86400)
    assert [a["tytul"] for a in lista] == ["A"] and od == teraz  # bez starych, bez adresu i daty; pierwszy zapis zostaje
    assert b.archiwum("AMD.US", 0) == ([], None)


def _aplikacja(tmp_path, podsumuj, artykuly, wylaczone=()):
    tmp_path.mkdir(exist_ok=True)
    if wylaczone:
        (tmp_path / "ustawienia.json").write_text(json.dumps({"wylaczone_zrodla": list(wylaczone)}), encoding="utf-8")

    def ocen(tytuly, spolka, folder, zd, wydawcy=()):
        return {t: {"pl": t, "dotyczy": "glowny", "zdarzenie": f"Z {t}", "rekomendacja": False, "waga": "wartosciowy", "powod": None}
                for t in tytuly}

    dni = [time.strftime("%Y-%m-%d", time.gmtime(time.time() - i * 86400)) for i in range(40, -1, -1)]
    swiece = [_s(t, 100 + i) for i, t in enumerate(dni)]
    return aplikacja.utworz(tmp_path, PORT, lambda s: {}, lambda *a: swiece, None, None, lambda *a: (artykuly, []),
                            pobierz_klasyfikacje=lambda s: {"typ": "EQUITY", "branza": "Semiconductors"}, ocen=ocen,
                            uloz_watki=lambda zd, s, f, ist: {}, uloz_wydarzenia=lambda *a: [],
                            pobierz_raporty=lambda *a: {"zrodlo": "SEC EDGAR", "raporty": [], "blad": None},
                            pobierz_kalendarz=lambda s: (_ for _ in ()).throw(ValueError("x")), podsumuj=podsumuj)


def _art(tytul, czas):
    return {"tytul": tytul, "url": f"https://a.example/{tytul}", "wydawca": "W", "kanal": "K", "czas": czas, "typ": "wiadomość",
            "takze": [], "temat": None, "tylko_data": False, "rekomendacja": False, "strona": None}


def _czekaj(k, okres, warunek):
    for _ in range(200):
        d = k.get("/api/podsumowania", params={"ticker": "INTC.US", "okres": okres}, headers=HOST).json()
        if warunek(d):
            return d
        time.sleep(0.05)
    raise AssertionError(d)


def test_dzien_sam_reszta_na_zadanie_archiwum(tmp_path):
    teraz = int(time.time())
    wywolania = []

    def podsumuj(we, folder):
        wywolania.append(we)
        return {"podsumowanie": "P", "najwazniejsze": [], "wnioski": {"argumenty_za": [], "argumenty_przeciw": [], "obserwuj": []}}

    # artykuł sprzed 20 dni tylko w archiwum (kanały go już nie dają), z oceną w bazie
    b = Baza(tmp_path / "skaner.db")
    b.archiwizuj("INTC.US", [_art("Stary", teraz - 20 * 86400)], teraz - 20 * 86400, podsumowania.PRZECHOWYWANIE)
    b.zapisz_oceny("INTC.US", {"Stary": {"dotyczy": "glowny", "zdarzenie": "Z Stary", "rekomendacja": False, "waga": "zwykly"}}, "m")
    with TestClient(_aplikacja(tmp_path, podsumuj, [_art("Nowy", teraz - 60)]), base_url=f"http://127.0.0.1:{PORT}") as k:
        d = _czekaj(k, "d", lambda d: d["wynik"] and not d["w_toku"])  # po ocenie Haiku samo, raz
        assert d["model"] == "Claude Sonnet" and d["info"]["zdarzen"] == 1 and d["blad"] is None and d["nowe"] == 0
        assert d["info"]["kurs"]["zmiana_proc"] == pytest.approx(140 / 139 * 100 - 100, abs=0.01)
        assert d["archiwum_od"] == teraz - 20 * 86400
        we = wywolania[0]
        assert [z["zdarzenie"] for z in we["zdarzenia"]] == ["Z Nowy"] and we["kurs"]["data"] == time.strftime("%Y-%m-%d", time.gmtime())
        assert we["spolka"]["symbol"] == "INTC" and we["okres"]["nazwa"].startswith("dzień")
        k.get("/api/podsumowania", params={"ticker": "INTC.US", "okres": "d"}, headers=HOST)
        assert len(wywolania) == 1  # podsumowanie z dziś – bez wywołania
        # tydzień i miesiąc: GET nie wywołuje AI; POST tylko z X-Skaner
        t = k.get("/api/podsumowania", params={"ticker": "INTC.US", "okres": "t"}, headers=HOST).json()
        assert t["wynik"] is None and not t["w_toku"] and t["teraz"]["zdarzen"] == 1 and len(wywolania) == 1
        assert k.post("/api/podsumowania", json={"ticker": "INTC.US", "okres": "m"}, headers=HOST).status_code == 403
        for zle in ({"ticker": "INTC.US", "okres": "r"}, {"ticker": 5, "okres": "m"}):
            assert k.post("/api/podsumowania", json=zle, headers=POST).status_code == 400
        assert k.get("/api/podsumowania", params={"ticker": "INTC.US", "okres": "x"}, headers=HOST).status_code == 400
        k.post("/api/podsumowania", json={"ticker": "INTC.US", "okres": "m"}, headers=POST)
        m = _czekaj(k, "m", lambda d: d["wynik"] and not d["w_toku"])
        assert sorted(z["zdarzenie"] for z in wywolania[-1]["zdarzenia"]) == ["Z Nowy", "Z Stary"]  # miesiąc z archiwum
        assert m["info"]["zdarzen"] == 2


def test_pusto_blad_i_wylaczony_claude(tmp_path):
    wywolania = []

    def zly(we, folder):
        wywolania.append(we)
        raise LookupError("brak Claude Code (claude.exe) – zob. D7")

    with TestClient(_aplikacja(tmp_path / "p", zly, []), base_url=f"http://127.0.0.1:{PORT}") as k:
        d = k.get("/api/podsumowania", params={"ticker": "INTC.US", "okres": "d"}, headers=HOST).json()
        assert d["pusto"] is True and not d["w_toku"] and d["wynik"] is None  # brak zdarzeń i raportów – bez wywołania
        k.post("/api/podsumowania", json={"ticker": "INTC.US", "okres": "t"}, headers=POST)
    assert wywolania == []
    with TestClient(_aplikacja(tmp_path / "b", zly, [_art("Nowy", int(time.time()) - 60)]), base_url=f"http://127.0.0.1:{PORT}") as k:
        d = _czekaj(k, "d", lambda d: d["blad"])
        assert d["blad"].startswith("brak Claude Code") and d["wynik"] is None
        k.get("/api/podsumowania", params={"ticker": "INTC.US", "okres": "d"}, headers=HOST)
        assert len(wywolania) == 1  # po błędzie bez ponowień w pętli
    with TestClient(_aplikacja(tmp_path / "w", zly, [_art("Nowy", int(time.time()) - 60)], wylaczone=["claude"]),
                    base_url=f"http://127.0.0.1:{PORT}") as k:
        d = k.get("/api/podsumowania", params={"ticker": "INTC.US", "okres": "d"}, headers=HOST).json()
        assert d["blad"] == "wyłączone w Ustawieniach" and not d["w_toku"]
        k.post("/api/podsumowania", json={"ticker": "INTC.US", "okres": "t"}, headers=POST)
    assert len(wywolania) == 1


def test_wejscie():
    zd = [{"zdarzenie": "Z1", "artykulow": 1, "wydawcy": ["W"], "wartosciowy": True, "tytuly": ["T"], "od": "x", "watek": None}]
    wyd = [{"zdarzenia": ["Z1"], "tytul": "A", "kategoria": "k", "streszczenie": "s", "wplyw": "w", "sila": "wysoki", "kierunek": "pozytywny"},
           {"zdarzenia": ["Z9"], "tytul": "spoza okresu", "kategoria": "k", "streszczenie": "s", "wplyw": "w", "sila": "niski",
            "kierunek": "niejasny"}]
    rap = [{"tytul": "R", "czas": TERAZ, "wynik": {"okres": "Q3", "wyniki": [], "prognoza": "", "nastroj": "brak", "najwazniejsze": [],
                                                    "dokumenty": ["x.htm"]}}]
    we = podsumowania.wejscie({"nazwa": "Intel", "symbol": "INTC", "branze": []}, "t", TERAZ, zd, wyd, rap, {"blad": "x"}, "USD",
                              [{"rodzaj": "wyniki", "data": "2027-02-25", "eps_sr": 1.75953}])
    assert [w["tytul"] for w in we["wydarzenia"]] == ["A"] and we["kurs"] is None and we["spolka"] == {"nazwa": "Intel", "symbol": "INTC"}
    assert we["raporty"][0]["data"] == "2026-11-30" and "dokumenty" not in we["raporty"][0]
    assert we["kalendarz"] == [{"rodzaj": "wyniki", "data": "2027-02-25", "eps_sr": 1.76}] and "watek" not in we["zdarzenia"][0]
    k = podsumowania.wejscie({}, "d", TERAZ, [], None, [], {"zmiana_proc": 1.0, "od": 1, "do": 2, "data_od": "a", "data": "b"}, "USD", [])
    assert k["kurs"]["waluta"] == "USD" and k["wydarzenia"] == []
