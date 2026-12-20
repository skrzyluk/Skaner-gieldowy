"""Wartość godziwa skanera (D72, pomiar P11 – ANALIZA 9): własny model DCF i wycena mnożnikami branży.

Wejście: Yahoo Finance (wolne przepływy i przychody roczne, przychody 12 mies., prognoza przychodów, dług, gotówka, zysk,
EBITDA, kapitał) i Damodaran (koszt kapitału branży w USD, C/Z, EV/EBITDA, C/WK branży, rentowność obligacji USA).
Wszystko liczone w USD i odniesione do kapitalizacji: wartość akcji = kurs × wartość kapitału / kapitalizacja – bez liczby
akcji i przeliczenia ADR. Metoda, która nie pasuje do spółki, daje jawny powód zamiast liczby."""
import math
import statistics

import yfinance as yf

from zrodla.yahoo import rzis

POZIOMY = ("dobry", "sredni", "slaby")
FINANSE = ("Bank", "Insurance", "Reinsurance", "Brokerage", "Financial Svcs", "Investments & Asset")
NIERUCHOMOSCI = ("REIT", "Real Estate")
ENERGETYKA = ("Utility", "Power")
MIN_LAT, MAKS_LAT = 3, 4
MAKS_WZROST = 0.20
ZMIENNOSC = 3  # najwyższa marża FCF ponad 3× najniższa – przepływy zmienne (P11: spółki cykliczne)
WRAZLIWOSC = 2  # wartość przy stopie −1 pkt ponad 2× wartości przy +1 pkt – wynik zbyt wrażliwy (P11)
ODSTEP = 0.02  # stopa dyskontowa bliżej niż 2 pkt od wzrostu końcowego – model Gordona niestabilny
MNIEJSZE = ("GBp", "ILA", "ZAc")  # notowania w setnych częściach waluty


def _liczba(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else x


def kurs_usd(waluta: str) -> float:
    if waluta == "USD":
        return 1.0
    kurs = _liczba(yf.Ticker(f"{waluta}USD=X").fast_info["last_price"])
    if not kurs:
        raise LookupError(f"brak kursu {waluta}/USD w Yahoo Finance")
    return kurs


def dane_yahoo(t, info: dict) -> dict:
    """Wejście z Yahoo poza `info`: lata [{okres, fcf, przychody}] od najnowszego, prognoza przychodów +1y, kursy walut do USD.
    Błąd sieci przy kursie walut – {"blad"}; brak prognozy to None (zapas: wzrost branży)."""
    waluta = info.get("currency")
    fin = info.get("financialCurrency") or waluta
    if not waluta:
        return {"blad": "Yahoo nie podaje waluty notowań"}
    if waluta in MNIEJSZE:
        # shortcut: notowania w pensach (Londyn) – kapitalizacja Yahoo bywa w innej jednostce niż kurs; obsłużyć przy pierwszej spółce z Londynu do wyceny
        return {"blad": f"wycena dla notowań w {waluta} nieobsługiwana"}
    try:
        fx = {"fin": kurs_usd(fin), "kurs": kurs_usd(waluta)}
    except LookupError as e:
        return {"blad": str(e)}
    lata = []
    cf, rz = t.cashflow, rzis(t.income_stmt)
    if cf is not None and rz is not None and "Free Cash Flow" in cf.index and "Total Revenue" in rz.index:
        for okres in cf.columns:
            fcf = _liczba(cf.at["Free Cash Flow", okres])
            prz = _liczba(rz.at["Total Revenue", okres]) if okres in rz.columns else None
            if fcf is not None and prz and prz > 0:
                lata.append({"okres": okres.strftime("%Y-%m-%d"), "fcf": fcf, "przychody": prz})
    wzrost = None
    try:
        p = t.revenue_estimate
        if p is not None and "+1y" in p.index:
            wzrost = _liczba(p.at["+1y", "growth"])
    except Exception:  # noqa: BLE001 – brak prognozy to zapas, nie błąd całej wyceny
        wzrost = None
    return {"lata": lata[:MAKS_LAT], "wzrost_przychodow": wzrost, "fx": fx}


def ocena(roznica: float) -> dict:
    """Kurs względem wyceny: ≥ 25% poniżej – dobry, ±25% – przeciętny, ≥ 25% powyżej – słaby (jak D62)."""
    i = 0 if roznica <= -25 else 2 if roznica >= 25 else 1
    return {"poziom": POZIOMY[i], "tekst": ("kurs poniżej wyceny", "kurs blisko wyceny", "kurs powyżej wyceny")[i]}


def wartosc_firmy(fcf: float, g1: float, g_konc: float, stopa: float) -> float:
    """Lata 1–5 wzrost g1, lata 6–10 liniowo do g_konc, potem model Gordona; wszystko zdyskontowane stopą."""
    wartosc, przeplyw = 0.0, fcf
    for rok in range(1, 11):
        przeplyw *= 1 + (g1 if rok <= 5 else g1 + (g_konc - g1) * (rok - 5) / 5)
        wartosc += przeplyw / (1 + stopa) ** rok
    return wartosc + przeplyw * (1 + g_konc) / (stopa - g_konc) / (1 + stopa) ** 10


def _proc(x: float) -> str:
    return f"{x * 100:.1f}".replace(".", ",").replace("-", "−") + "%"


def dcf(info: dict, y: dict, b: dict, wsp: dict) -> dict:
    """DCF skanera albo {"blad"}. wsp: {kurs, kap (USD), dlug_netto (USD) albo None, fx_fin}."""
    br, w = b["branza"], b["wartosci"]
    if any(x in br for x in FINANSE):
        return {"blad": "model DCF nie dotyczy banków i ubezpieczycieli – przepływy instytucji finansowej to nie wolne przepływy"}
    if any(x in br for x in NIERUCHOMOSCI):
        return {"blad": "model DCF nie dotyczy REIT-ów i spółek nieruchomości – przepływy zależą od zakupu nieruchomości na dług"}
    if any(x in br for x in ENERGETYKA):
        return {"blad": "model DCF nie dotyczy energetyki – koszt kapitału zbyt bliski wzrostowi długoterminowemu"}
    lata = y["lata"]
    if len(lata) < MIN_LAT:
        return {"blad": f"Yahoo podaje wolne przepływy z {len(lata)} lat (potrzebne {MIN_LAT})"}
    marze = [r["fcf"] / r["przychody"] for r in lata]
    marza = statistics.mean(marze)
    if marza <= 0:
        return {"blad": f"średnia marża FCF z {len(lata)} lat ujemna ({_proc(marza)})"}
    if min(marze) <= 0 or max(marze) / min(marze) > ZMIENNOSC:
        return {"blad": f"przepływy zbyt zmienne dla modelu – marża FCF w {len(lata)} latach od {_proc(min(marze))} do {_proc(max(marze))}"}
    if wsp["dlug_netto"] is None:
        return {"blad": "Yahoo nie podaje długu ani gotówki"}
    stopa, rf = w.get("wacc"), w.get("rf")
    if stopa is None or rf is None:
        return {"blad": "brak kosztu kapitału branży w zbiorze Damodarana"}
    prognoza, zrodlo = y.get("wzrost_przychodow"), "prognoza przychodów analityków na kolejny rok obrotowy"
    if prognoza is None:
        prognoza, zrodlo = w.get("wzrost5"), "oczekiwany wzrost zysków branży w 5 lat (Damodaran)"
    if prognoza is None:
        return {"blad": "brak prognozy przychodów i wzrostu branży"}
    g1 = min(max(prognoza, 0.0), MAKS_WZROST)
    przychody = _liczba(info.get("totalRevenue")) or lata[0]["przychody"]
    baza = marza * przychody * wsp["fx_fin"]
    kurs, kap = wsp["kurs"], wsp["kap"]

    def akcja(st):
        return None if st - rf < ODSTEP else kurs * (wartosc_firmy(baza, g1, rf, st) - wsp["dlug_netto"]) / kap
    nizej, srodek, wyzej = akcja(stopa + 0.01), akcja(stopa), akcja(stopa - 0.01)
    if srodek is None or srodek <= 0:
        return {"blad": "dług netto przewyższa wartość z modelu" if srodek is not None else
                "wynik zbyt wrażliwy na stopę dyskontową – koszt kapitału zbyt bliski wzrostowi długoterminowemu"}
    if nizej is None or wyzej is None or nizej <= 0 or wyzej / nizej > WRAZLIWOSC:
        return {"blad": "wynik zbyt wrażliwy na stopę dyskontową – zmiana o 1 pkt proc. zmienia wartość ponad dwukrotnie"}
    r = (kurs / srodek - 1) * 100
    return {"wartosc": srodek, "nizej": nizej, "wyzej": wyzej, "roznica": r, "ocena": ocena(r),
            "zalozenia": {"lat": len(lata), "marza": marza, "wzrost": g1, "wzrost_prognoza": prognoza, "wzrost_zrodlo": zrodlo,
                          "stopa": stopa, "rf": rf}}


def mnozniki(info: dict, b: dict, wsp: dict) -> tuple[list[dict], str | None]:
    """Cena przy średnim mnożniku branży: C/Z (zysk dodatni), EV/EBITDA (bez finansów), C/WK (tylko finanse)."""
    w, fin, kurs, kap, fx = b["wartosci"], any(x in b["branza"] for x in FINANSE), wsp["kurs"], wsp["kap"], wsp["fx_fin"]
    wiersze = []

    def dodaj(klucz, spolka, branza, kapital):
        if kapital > 0:
            r = (kap / kapital - 1) * 100
            wiersze.append({"klucz": klucz, "spolka": spolka, "branza": branza, "cena": kurs * kapital / kap, "roznica": r, "ocena": ocena(r)})
    zysk = _liczba(info.get("netIncomeToCommon"))
    if zysk and zysk > 0 and w.get("cz"):
        dodaj("C/Z", kap / (zysk * fx), w["cz"], zysk * fx * w["cz"])
    ebitda, dn = _liczba(info.get("ebitda")), wsp["dlug_netto"]
    if not fin and ebitda and ebitda > 0 and w.get("ev_ebitda") and dn is not None:
        dodaj("EV/EBITDA", (kap + dn) / (ebitda * fx), w["ev_ebitda"], ebitda * fx * w["ev_ebitda"] - dn)
    kapital = (_liczba(info.get("bookValue")) or 0) * (_liczba(info.get("sharesOutstanding")) or 0)
    if fin and kapital > 0 and w.get("cwk"):
        dodaj("C/WK", kap / (kapital * fx), w["cwk"], kapital * fx * w["cwk"])
    return wiersze, None if wiersze else "spółka nie ma dodatniego zysku netto, EBITDA ani kapitału – mnożniki nie dają wyceny"


def policz(info: dict, y: dict | None, branza: dict) -> dict:
    """Sekcja „Wartość godziwa” bez FMP. branza: {zrodlo, dane, blad} z damodaran.wycena."""
    kurs = _liczba(info.get("currentPrice")) or _liczba(info.get("regularMarketPrice"))
    b = branza.get("dane")
    wynik = {"kurs": kurs, "waluta": info.get("currency"),
             "branza": {k: b[k] for k in ("branza", "region", "data", "zrodlo")} if b else None, "blad_branzy": branza.get("blad")}
    y = y or {"blad": "brak danych z Yahoo Finance"}
    kap = _liczba(info.get("marketCap"))
    blad = _ze_zrodlem(y.get("blad"), "Yahoo Finance") or (None if kurs and kap else "Yahoo nie podaje kursu albo kapitalizacji")
    if blad or not b:
        powod = blad or _ze_zrodlem(branza.get("blad"), "Damodaran") or "brak danych z Damodaran"
        return {**wynik, "dcf": {"blad": powod}, "mnozniki": [], "blad_mnoznikow": powod, "mnozniki_razem": None}
    fx = y["fx"]
    dlug, gotowka = _liczba(info.get("totalDebt")), _liczba(info.get("totalCash"))
    wsp = {"kurs": kurs, "kap": kap * fx["kurs"], "fx_fin": fx["fin"],
           "dlug_netto": None if dlug is None and gotowka is None else ((dlug or 0) - (gotowka or 0)) * fx["fin"]}
    lista, blad_mn = mnozniki(info, b, wsp)
    razem = None
    if lista:  # pasek ocen bez DCF: kurs względem średniej ceny z mnożników
        cena = statistics.mean(m["cena"] for m in lista)
        r = (kurs / cena - 1) * 100
        razem = {"cena": cena, "roznica": r, "ocena": ocena(r)}
    return {**wynik, "dcf": dcf(info, y, b, wsp), "mnozniki": lista, "blad_mnoznikow": blad_mn, "mnozniki_razem": razem}


def _ze_zrodlem(blad: str | None, zrodlo: str) -> str | None:
    """Błąd sieci i źródło wyłączone z nazwą źródła – interfejs pokazuje je jako brak danych, nie jako ograniczenie modelu."""
    if blad and blad.startswith("błąd"):
        return f"brak danych z {zrodlo} ({blad})"
    if blad == "wyłączone w Ustawieniach":
        return f"źródło {zrodlo} wyłączone w Ustawieniach"
    return blad
