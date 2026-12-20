"""Podsumowania dnia, tygodnia i miesiąca z Wnioskami (D65): wejście z danych skanera i zmiana kursu w okresie.
Bez sieci: zdarzenia z ocenionych artykułów (bieżące i z archiwum), wydarzenia (D63), streszczenia raportów (D64), kalendarz."""
import time
from datetime import datetime, timezone

import ai

OKRESY = {"d": 86400, "t": 7 * 86400, "m": 30 * 86400}
NAZWY = {"d": "dzień (ostatnie 24 godz.)", "t": "tydzień (7 dni)", "m": "miesiąc (30 dni)"}
MAX_ZDARZEN = 60  # P9: przy 108 zdarzeniach z tygodnia wejście ok. 27 tys. znaków; wartościowe i najnowsze najpierw
PRZECHOWYWANIE = 90 * 86400  # archiwum artykułów (D65)


def zdarzenia(artykuly: list[dict], teraz: float, okres: str) -> tuple[list[dict], int]:
    """Zdarzenia z okresu (reguły jak wejście Wydarzeń, D63), najwyżej MAX_ZDARZEN; (wybrane, ile wszystkich)."""
    wszystkie = ai.zdarzenia_spolki(artykuly, teraz, OKRESY[okres])
    wybrane = sorted(wszystkie, key=lambda z: not z["wartosciowy"])[:MAX_ZDARZEN]  # sortowanie stabilne: w grupie najnowsze
    kolej = {z["zdarzenie"]: i for i, z in enumerate(wszystkie)}
    return sorted(wybrane, key=lambda z: kolej[z["zdarzenie"]]), len(wszystkie)


def _zamrozona(s: dict) -> bool:
    """Świeca bez obrotu i z jedną ceną – Yahoo powtarza ostatnią cenę (P9: spółka z GPW od 05.10.2026)."""
    return not s.get("v") and s["o"] == s["h"] == s["l"] == s["c"]


def kurs(swiece: list[dict], okres: str, teraz: float) -> dict:
    """Zmiana kursu ze świec dziennych: dzień – ostatnia sesja wobec poprzedniej; tydzień i miesiąc – ostatnie zamknięcie
    wobec zamknięcia sprzed okresu. Świece zamrożone to brak danych, nie „bez zmian”: {blad} zamiast liczb."""
    if not swiece:
        return {"blad": "brak świec dziennych"}
    koniec = len(swiece)
    while koniec and _zamrozona(swiece[koniec - 1]):
        koniec -= 1
    if len(swiece) - koniec > 1:  # jedna świeca bez obrotu na końcu bywa (dzień bez sesji); więcej – dane zamrożone
        return {"blad": f"świece dzienne bez obrotu od {swiece[koniec]['t']}"}
    dobre = [s for s in swiece[:koniec] if not _zamrozona(s)]
    if okres == "d":
        if len(dobre) < 2:
            return {"blad": "za mało świec dziennych"}
        przed, ost = dobre[-2], dobre[-1]
    else:
        poczatek = datetime.fromtimestamp(teraz - OKRESY[okres], timezone.utc).strftime("%Y-%m-%d")
        wczesniej = [s for s in dobre if s["t"] < poczatek]
        if not wczesniej:
            return {"blad": "brak świecy sprzed okresu"}
        przed, ost = wczesniej[-1], dobre[-1]
    return {"zmiana_proc": round((ost["c"] / przed["c"] - 1) * 100, 2), "od": round(przed["c"], 4), "do": round(ost["c"], 4),
            "data_od": przed["t"], "data": ost["t"]}


def wejscie(spolka: dict, okres: str, teraz: float, zd: list[dict], wydarzenia: list[dict] | None, raporty: list[dict],
            kurs_: dict, waluta: str | None, kalendarz: list[dict]) -> dict:
    """JSON dla ai.podsumowanie. wydarzenia: ostatnie ułożenie (D63) – tylko te ze zdarzeniami z okresu;
    raporty: [{tytul, czas, wynik}] streszczeń z okresu."""
    nazwy = {z["zdarzenie"] for z in zd}
    return {"spolka": {"nazwa": spolka.get("nazwa"), "symbol": spolka.get("symbol")},
            "okres": {"nazwa": NAZWY[okres], "od": _czas(teraz - OKRESY[okres]), "do": _czas(teraz)},
            "zdarzenia": [{k: z[k] for k in ("zdarzenie", "artykulow", "wydawcy", "wartosciowy", "tytuly", "od")} for z in zd],
            "wydarzenia": [{k: w[k] for k in ("tytul", "kategoria", "streszczenie", "wplyw", "sila", "kierunek")}
                           for w in wydarzenia or [] if nazwy & set(w["zdarzenia"])],
            "raporty": [{"tytul": r["tytul"], "data": time.strftime("%Y-%m-%d", time.gmtime(r["czas"])),
                         **{k: r["wynik"].get(k) for k in ("okres", "wyniki", "prognoza", "nastroj", "najwazniejsze")}} for r in raporty],
            "kurs": {**kurs_, "waluta": waluta} if "zmiana_proc" in kurs_ else None,
            "kalendarz": [{k: round(v, 2) if isinstance(v, float) else v for k, v in z.items()} for z in kalendarz[:5]]}  # P9: „EPS 1,75953”


def _czas(t: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(t))
