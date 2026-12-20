"""Reakcja kursu na wydarzenia spółki (D107): wyniki, ważne raporty i dni ex-dywidendy na wykresie i w Kalendarzu.
Liczy kod z dziennych świec; zmiana kursu po wydarzeniu nie znaczy, że wydarzenie ją wywołało."""
from bisect import bisect_left
from datetime import datetime, timedelta
from statistics import mean
from zoneinfo import ZoneInfo

from gieldy import Gielda
from zrodla.raporty import OKRESOWE

ZWYKLE_SESJE = 60   # z tylu sesji przed wydarzeniem liczony jest zwykły dzienny ruch kursu
MIN_SESJI = 20      # krócej notowana spółka: bez oceny
OPOZNIENIE = timedelta(minutes=30)  # zamknięcie sesji w Yahoo: po dogrywce i z opóźnieniem 15 min


def reakcja(swiece: list[dict], daty: list[str], t: int, gielda: Gielda, teraz: datetime, dywidenda: float = 0) -> dict:
    """Zmiana kursu w % od zamknięcia przed wydarzeniem do końca 1. i 5. sesji po nim. Pierwsza sesja to ta, która kończy się
    po wydarzeniu: raport po zamknięciu działa na następną. wplyw: wzrost / spadek / brak (ruch mniejszy niż zwykły dzienny
    ruch spółki) albo None z powodem. Dywidenda doliczana do kursu, bo w dniu ex kurs spada o jej kwotę."""
    strefa = ZoneInfo(gielda.strefa)
    x, lokalnie = datetime.fromtimestamp(t, strefa), teraz.astimezone(strefa)
    i = bisect_left(daty, x.date().isoformat())
    if i < len(daty) and daty[i] == x.date().isoformat() and x.time() >= gielda.zamkniecie:
        i += 1
    koniec = datetime.combine(lokalnie.date(), gielda.zamkniecie, strefa) + OPOZNIENIE
    n = len(daty) - (bool(daty) and daty[-1] == lokalnie.date().isoformat() and lokalnie < koniec)  # bez sesji w toku
    if i >= n:
        return {"r1": None, "r5": None, "wplyw": None, "powod": "pierwsza sesja po wydarzeniu jeszcze się nie skończyła"}
    if i <= MIN_SESJI:
        return {"r1": None, "r5": None, "wplyw": None, "powod": "za krótka historia notowań przed wydarzeniem"}
    c = [s["c"] for s in swiece[max(0, i - 1 - ZWYKLE_SESJE):i + 5]]
    k = min(i, ZWYKLE_SESJE + 1)  # miejsce pierwszej sesji w wycinku
    zwykly = mean(abs(c[j] / c[j - 1] - 1) for j in range(1, k))
    r1 = (c[k] + dywidenda) / c[k - 1] - 1
    r5 = (c[k + 4] + dywidenda) / c[k - 1] - 1 if i + 4 < n else None
    return {"r1": r1 * 100, "r5": r5 and r5 * 100, "wplyw": "brak" if abs(r1) < zwykly else "wzrost" if r1 > 0 else "spadek",
            "powod": None}


def zdarzenia(kalendarz: dict | None, raporty: list, swiece: list[dict], gielda: Gielda, teraz: datetime) -> list[dict]:
    """Minione wydarzenia z reakcją kursu, od najstarszych: {t, data, rodzaj: wyniki/dywidenda/raport, …dane, r1, r5, wplyw, powod}.
    data_yahoo: dzień, pod którym te same wyniki stoją w Kalendarzu.
    Godzina wyników z raportu spółki (SEC, ESPI) z tego samego dnia. Yahoo podaje dobrą godzinę tylko dla USA
    (CD Projekt 24.11.2026: 01:00 zamiast 17:12) – gdzie indziej bez raportu nie ma oceny reakcji."""
    strefa, daty, wynik = ZoneInfo(gielda.strefa), [s["t"] for s in swiece], []
    dzien = lambda t: datetime.fromtimestamp(t, strefa).date()  # noqa: E731
    godziny: dict[str, object] = {}  # dzień -> najwcześniejszy raport z wynikami
    for r in sorted((r for r in raporty if r.wyniki and r.czas), key=lambda r: r.czas):
        if r.typ.removesuffix("/A") not in OKRESOWE:  # 10-Q i 10-K wychodzą po ogłoszeniu wyników w 8-K
            godziny.setdefault(dzien(r.czas).isoformat(), r)

    def dodaj(t, data, rodzaj, dane, dokladna=True, dywidenda=0):
        if t <= teraz.timestamp():
            ocena = reakcja(swiece, daty, t, gielda, teraz, dywidenda) if dokladna else \
                {"r1": None, "r5": None, "wplyw": None, "powod": "brak dokładnej godziny publikacji"}
            wynik.append({"t": t, "data": data, "rodzaj": rodzaj, **dane, **ocena})

    for w in (kalendarz or {}).get("wyniki", []):
        dnia = datetime.fromisoformat(w["data"]).date()  # raport z wieczora Yahoo zapisuje czasem pod następnym dniem
        r = godziny.get(w["data"]) or godziny.get((dnia - timedelta(days=1)).isoformat())
        dodaj(r.czas if r else w["czas"], dzien(r.czas).isoformat() if r else w["data"], "wyniki",
              {"eps": w["eps_rzeczywisty"], "eps_oczekiwany": w["eps_oczekiwany"], "data_yahoo": w["data"]},
              bool(r) or (gielda.id == "ny" and w["godzina_ny"] != "00:00"))
    znane = [datetime.fromisoformat(z["data"]).date() for z in wynik]
    for data, r in godziny.items():  # wyniki, których dat Yahoo nie zna
        if all(abs((dzien(r.czas) - d).days) > 5 for d in znane):
            dodaj(r.czas, data, "wyniki", {"tytul": r.tytul})
    for x in (kalendarz or {}).get("dywidendy", []):
        if x["kwota"] is not None:
            dodaj(x["czas"], x["data"], "dywidenda", {"kwota": x["kwota"]}, dywidenda=x["kwota"])
    for r in raporty:
        if r.wazny and r.czas:
            dodaj(r.czas, dzien(r.czas).isoformat(), "raport", {"typ": r.typ, "tytul": r.tytul.removeprefix("Raport bieżący: ")})
    return sorted(wynik, key=lambda z: z["t"])
