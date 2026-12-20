"""Wydarzenia (D63): wejście z ocenionych artykułów, odczyt odpowiedzi AI, kiedy układać, „Sprawdź w sieci”, jawne błędy."""
import json
import time

from fastapi.testclient import TestClient

import ai
import app as aplikacja
from baza import Baza

PORT = 8010
HOST = {"host": f"127.0.0.1:{PORT}"}
POST = {**HOST, "X-Skaner": "1"}


def _a(tytul, czas, **k):
    return {"tytul": tytul, "tytul_pl": None, "wydawca": k.pop("wydawca", "W"), "czas": czas, "zdarzenie": k.pop("zdarzenie", "Z1"),
            "watek": None, "dotyczy": "glowny", "waga": "zwykly", "rekomendacja": False, "temat": None, **k}


def test_zdarzenia_spolki_filtruje_i_grupuje():
    teraz = 10 * 86400
    lista = [_a("A1", teraz - 100, zdarzenie="Wyniki", waga="wartosciowy", wydawca="X"),
             _a("A2", teraz - 50, zdarzenie="Wyniki", wydawca="Y", tytul_pl="A2 po polsku"),
             _a("B", teraz - 10, zdarzenie="Umowa"),
             _a("szum", teraz, zdarzenie="S", waga="szum"), _a("obca", teraz, zdarzenie="O", dotyczy="inny"),
             _a("rek", teraz, zdarzenie="R", rekomendacja=True), _a("branża", teraz, zdarzenie="T", temat="HBM"),
             _a("stary", teraz - 8 * 86400, zdarzenie="Stare"), _a("bez daty", None, zdarzenie="BD"), _a("bez oceny", teraz, zdarzenie=None)]
    zd = ai.zdarzenia_spolki(lista, teraz)
    assert [z["zdarzenie"] for z in zd] == ["Umowa", "Wyniki"]  # najnowsze pierwsze, odfiltrowane pozostałe
    w = zd[1]
    assert (w["artykulow"], w["wydawcy"], w["wartosciowy"], w["tytuly"]) == (2, ["X", "Y"], True, ["A1", "A2 po polsku"])
    assert zd[0]["wartosciowy"] is False


def test_wydarzenia_odczyt_odpowiedzi(monkeypatch):
    zd = [{"zdarzenie": "Wyniki"}, {"zdarzenie": "Umowa"}]
    wywolania = []

    def wywolaj(folder, model, prompt, schemat, wejscie, czas_max=300, *, mcp=(), wysilek="low"):
        wywolania.append((model, prompt, wysilek, json.loads(wejscie)))
        ok = {"tytul": " T ", "kategoria": "wyniki", "streszczenie": "S", "wplyw": "W", "sila": "wysoki", "kierunek": "negatywny",
              "sprawdzone": True}
        return {"wydarzenia": [{**ok, "zdarzenia": [0, 1, 1, 7]},
                               {**ok, "zdarzenia": [9]},  # tylko spoza wejścia
                               {**ok, "zdarzenia": [0], "sila": "ogromny"},
                               {**ok, "zdarzenia": [0], "kategoria": "plotka"},
                               {**ok, "zdarzenia": [0], "wplyw": "  "}]}

    monkeypatch.setattr(ai, "_wywolaj", wywolaj)
    bez = ai.wydarzenia(zd, {"nazwa": "Intel", "symbol": "INTC", "branze": ["x"]}, None)
    assert bez == [{"zdarzenia": ["Wyniki", "Umowa"], "tytul": "T", "kategoria": "wyniki", "streszczenie": "S", "wplyw": "W",
                    "sila": "wysoki", "kierunek": "negatywny", "sprawdzone": False}]  # bez sieci nic nie jest „sprawdzone”
    assert ai.wydarzenia(zd, {"nazwa": "Intel"}, None, siec=True)[0]["sprawdzone"] is True
    (m1, p1, w1, we1), (_, p2, w2, _) = wywolania
    assert m1 == ai.MODEL_WYDARZEN and (w1, w2) == ("low", "medium")
    assert ai.DOPISEK_SIECI_WYDARZEN not in p1 and p2.endswith(ai.DOPISEK_SIECI_WYDARZEN)
    assert we1["spolka"] == {"nazwa": "Intel", "symbol": "INTC"} and [z["i"] for z in we1["zdarzenia"]] == [0, 1]


def _aplikacja(tmp_path, uloz, wylaczone=()):
    teraz = int(time.time())
    art = [{"tytul": t, "url": f"https://a.example/{t}", "wydawca": "W", "kanal": "K", "czas": teraz - 60, "typ": "wiadomość",
            "takze": [], "temat": None, "tylko_data": False, "rekomendacja": False, "strona": None} for t in ("Intel A", "Intel B")]

    def ocen(tytuly, spolka, folder, zd, wydawcy=()):
        return {t: {"pl": t, "dotyczy": "glowny", "zdarzenie": f"Z {t}", "rekomendacja": False, "waga": "wartosciowy", "powod": None}
                for t in tytuly}

    if wylaczone:
        (tmp_path / "ustawienia.json").write_text(json.dumps({"wylaczone_zrodla": list(wylaczone)}), encoding="utf-8")
    return aplikacja.utworz(tmp_path, PORT, lambda s: {}, None, None, None, lambda *a: (art, []),
                            pobierz_klasyfikacje=lambda s: {"typ": "EQUITY", "branza": "Semiconductors"}, ocen=ocen,
                            uloz_watki=lambda zd, s, f, ist: {}, uloz_wydarzenia=uloz)


def _czekaj(k, warunek):
    for _ in range(200):
        d = k.get("/api/wydarzenia", params={"ticker": "INTC.US"}, headers=HOST).json()
        if warunek(d):
            return d
        time.sleep(0.05)
    raise AssertionError(d)


def test_wydarzenia_kiedy_ukladac_i_siec(tmp_path):
    wywolania = []

    def uloz(zd, spolka, folder, siec):
        wywolania.append(([z["zdarzenie"] for z in zd], spolka["symbol"], siec))
        return [{"zdarzenia": [zd[0]["zdarzenie"]], "tytul": "Wydarzenie", "kategoria": "wyniki", "streszczenie": "S", "wplyw": "W",
                 "sila": "wysoki", "kierunek": "pozytywny", "sprawdzone": siec}]

    with TestClient(_aplikacja(tmp_path, uloz), base_url=f"http://127.0.0.1:{PORT}") as k:
        d = _czekaj(k, lambda d: d["wydarzenia"] and not d["w_toku"])  # po ocenie Haiku samo, raz
        assert d["siec"] is False and d["nowe"] == 0 and d["zdarzen"] == 2 and d["artykulow"] == 2 and d["blad"] is None
        assert d["model"] == "Claude Sonnet" and d["nastepne"] == d["czas"] + 7200
        assert len(wywolania) == 1 and wywolania[0][1:] == ("INTC", False)
        assert sorted(wywolania[0][0]) == ["Z Intel A", "Z Intel B"]
        k.get("/api/wydarzenia", params={"ticker": "INTC.US"}, headers=HOST)
        assert len(wywolania) == 1  # nic nowego - bez wywołania
        # nowe zdarzenie wartościowe przed upływem 2 godz.: znacznik, bez wywołania; po 2 godz.: nowe ułożenie
        b = Baza(tmp_path / "skaner.db")
        b.zapisz_wydarzenia("INTC.US", int(time.time()) - 3600, ai.MODEL_WYDARZEN, False, ["Z Intel A"], d["wydarzenia"])
        assert k.get("/api/wydarzenia", params={"ticker": "INTC.US"}, headers=HOST).json()["nowe"] == 1
        assert len(wywolania) == 1
        b.zapisz_wydarzenia("INTC.US", int(time.time()) - 3 * 3600, ai.MODEL_WYDARZEN, False, ["Z Intel A"], d["wydarzenia"])
        d = _czekaj(k, lambda d: d["nowe"] == 0 and not d["w_toku"])
        assert len(wywolania) == 2
        # „Sprawdź w sieci”: tylko z X-Skaner, zawsze nowe ułożenie z siecią
        assert k.post("/api/wydarzenia", json={"ticker": "INTC.US"}, headers=HOST).status_code == 403
        assert k.post("/api/wydarzenia", json={"ticker": 5}, headers=POST).status_code == 400
        k.post("/api/wydarzenia", json={"ticker": "INTC.US"}, headers=POST)
        d = _czekaj(k, lambda d: d["siec"] and not d["w_toku"])
        assert wywolania[-1][2] is True and d["wydarzenia"][0]["sprawdzone"] is True


def test_wydarzenia_blad_i_wylaczony_claude(tmp_path):
    wywolania = []

    def zly(zd, spolka, folder, siec):
        wywolania.append(siec)
        raise LookupError("brak Claude Code (claude.exe) – zob. D7")

    with TestClient(_aplikacja(tmp_path, zly), base_url=f"http://127.0.0.1:{PORT}") as k:
        d = _czekaj(k, lambda d: d["blad"])
        assert d["blad"].startswith("brak Claude Code") and d["wydarzenia"] is None
        k.get("/api/wydarzenia", params={"ticker": "INTC.US"}, headers=HOST)
        assert wywolania == [False]  # po błędzie bez ponowień w pętli
    wywolania.clear()
    wyl = tmp_path / "wyl"
    wyl.mkdir()
    with TestClient(_aplikacja(wyl, zly, wylaczone=["claude"]), base_url=f"http://127.0.0.1:{PORT}") as k:
        d = k.get("/api/wydarzenia", params={"ticker": "INTC.US"}, headers=HOST).json()
        assert d["blad"] == "wyłączone w Ustawieniach" and d["ocena"] is False and d["w_toku"] is None
        k.post("/api/wydarzenia", json={"ticker": "INTC.US"}, headers=POST)
    assert wywolania == []
