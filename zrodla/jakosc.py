"""Kontrola jakości (etap 5b, D60, D62): Piotroski F i Altman Z liczone lokalnie ze sprawozdań rocznych Yahoo,
wskaźniki jakości z Yahoo z oceną (względem średniej branży Damodarana albo progami ogólnymi), wartość godziwa:
DCF i mnożniki skanera (D72, `wycena.py`) oraz DCF z FMP.

Brak pola w sprawozdaniu to kryterium bez danych (wynik „x z y możliwych”), nigdy zero. Banki i ubezpieczyciele:
Altman Z, marża brutto i operacyjna, dług do kapitału i płynność – „nie dotyczy”."""
import math

import yfinance as yf

from zrodla import jakosc_zysku as jakosc_zysku_, wycena as wycena_
from zrodla.yahoo import rzis

ZRODLO = "Yahoo Finance"
POLA_RZIS = ["Net Income", "Total Revenue", "Gross Profit", "EBIT",
             # D77: ROIC, pokrycie odsetek, Beneish
             "Tax Rate For Calcs", "Interest Expense", "Net Interest Income", "Cost Of Revenue", "Selling General And Administration"]
POLA_BILANS = ["Total Assets", "Current Assets", "Current Liabilities", "Long Term Debt", "Ordinary Shares Number",
               "Retained Earnings", "Total Liabilities Net Minority Interest", "Invested Capital", "Accounts Receivable", "Net PPE"]
POLA_PRZEPLYWY = ["Operating Cash Flow", "Free Cash Flow", "Stock Based Compensation", "Cash Dividends Paid",
                  "Depreciation And Amortization"]
POLA_INFO = ["returnOnEquity", "returnOnAssets", "grossMargins", "operatingMargins", "profitMargins", "debtToEquity",
             "currentRatio", "freeCashflow", "revenueGrowth", "earningsGrowth", "financialCurrency", "currency", "marketCap",
             "sector", "industry", "longName", "shortName", "quoteType",
             # wycena (D72)
             "totalRevenue", "totalDebt", "totalCash", "ebitda", "netIncomeToCommon", "bookValue", "sharesOutstanding",
             "currentPrice", "regularMarketPrice",
             # D77: krótka sprzedaż (USA), czy spółka płaci dywidendę
             "shortPercentOfFloat", "shortRatio", "dateShortInterest", "dividendRate"]
# nazwy pól w dopełniaczu do komunikatu „Yahoo nie podaje …”
POLSKIE = {"Net Income": "zysku netto", "Total Revenue": "przychodów", "Gross Profit": "zysku brutto", "EBIT": "EBIT",
           "Total Assets": "aktywów", "Current Assets": "aktywów obrotowych", "Current Liabilities": "zobowiązań krótkoterminowych",
           "Long Term Debt": "długu długoterminowego", "Ordinary Shares Number": "liczby akcji",
           "Retained Earnings": "zysków zatrzymanych", "Total Liabilities Net Minority Interest": "zobowiązań",
           "Operating Cash Flow": "przepływów operacyjnych", "kapitalizacja": "kapitalizacji"}


def _liczba(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else x


def lata_ze_sprawozdan(rzis, bilans, przeplywy, ile: int = 3) -> list[dict]:
    """Sprawozdania roczne Yahoo -> [{okres, pole: wartość}] od najnowszego; bilans i przepływy dopasowane po dacie okresu."""
    if rzis is None or rzis.empty:
        return []
    wynik = []
    for okres in list(rzis.columns)[:ile]:
        rok = {"okres": okres.strftime("%Y-%m-%d")}
        for df, pola in ((rzis, POLA_RZIS), (bilans, POLA_BILANS), (przeplywy, POLA_PRZEPLYWY)):
            for p in pola:
                rok[p] = _liczba(df.at[p, okres]) if df is not None and p in df.index and okres in df.columns else None
        wynik.append(rok)
    return wynik


def dane_yahoo(symbol: str) -> dict:
    t = yf.Ticker(symbol)
    info = t.info or {}
    try:
        wycena = wycena_.dane_yahoo(t, info)
    except Exception as e:  # noqa: BLE001 – wycena bez danych nie przerywa reszty zakładki
        wycena = {"blad": f"błąd: {type(e).__name__}"}
    return {"info": {k: info.get(k) for k in POLA_INFO}, "lata": lata_ze_sprawozdan(rzis(t.income_stmt), t.balance_sheet, t.cashflow),
            "wycena": wycena}


def finansowa(info: dict) -> bool:
    """Bank albo ubezpieczyciel (Yahoo: Banks – …, Insurance – …): część wskaźników nie dotyczy."""
    b = (info.get("industry") or "").lower()
    return b.startswith(("banks", "insurance")) or "bank" in b.split(" - ")[0]


def _iloraz(a, b):
    return a / b if a is not None and b not in (None, 0) else None


# ---------- Piotroski F ----------

def _kryterium(grupa, nazwa, teraz, wczesniej, punkt, rodzaj, brak=None, nie_dotyczy=False, obok=None):
    """teraz/wczesniej – wartość w ostatnim i poprzednim roku; obok – druga wartość z ostatniego roku (porównanie w tym samym roku)."""
    stan = "nie dotyczy" if nie_dotyczy else ("brak danych" if punkt is None else "ok")
    return {"grupa": grupa, "nazwa": nazwa, "teraz": teraz, "wczesniej": wczesniej, "obok": obok, "rodzaj": rodzaj,
            "punkt": None if stan != "ok" else int(punkt), "stan": stan,
            "brak": list(dict.fromkeys(POLSKIE.get(x, x) for x in brak or []))}


def piotroski(lata: list[dict], fin: bool) -> dict:
    """9 kryteriów z dwóch ostatnich lat (ROA i rotacja aktywów względem aktywów na początek roku)."""
    if len(lata) < 2:
        return {"blad": "za mało sprawozdań rocznych (potrzebne 2 lata)"}
    t, p = lata[0], lata[1]
    pp = lata[2] if len(lata) > 2 else {}
    g = lambda rok, pole: rok.get(pole)  # noqa: E731

    def braki(*para):
        return [pole for rok, pole in para if g(rok, pole) is None]

    roa_t, roa_p = _iloraz(g(t, "Net Income"), g(p, "Total Assets")), _iloraz(g(p, "Net Income"), g(pp, "Total Assets"))
    dz_t, dz_p = _iloraz(g(t, "Long Term Debt"), g(t, "Total Assets")), _iloraz(g(p, "Long Term Debt"), g(p, "Total Assets"))
    pl_t, pl_p = _iloraz(g(t, "Current Assets"), g(t, "Current Liabilities")), _iloraz(g(p, "Current Assets"), g(p, "Current Liabilities"))
    mb_t, mb_p = _iloraz(g(t, "Gross Profit"), g(t, "Total Revenue")), _iloraz(g(p, "Gross Profit"), g(p, "Total Revenue"))
    ra_t, ra_p = _iloraz(g(t, "Total Revenue"), g(p, "Total Assets")), _iloraz(g(p, "Total Revenue"), g(pp, "Total Assets"))
    cfo, ni = g(t, "Operating Cash Flow"), g(t, "Net Income")
    ak_t, ak_p = g(t, "Ordinary Shares Number"), g(p, "Ordinary Shares Number")
    porownaj = lambda a, b, f: f(a, b) if a is not None and b is not None else None  # noqa: E731

    k = [
        _kryterium("Rentowność", "Zwrot z aktywów (ROA) dodatni", roa_t, None, None if roa_t is None else roa_t > 0, "proc",
                   braki((t, "Net Income"), (p, "Total Assets"))),
        _kryterium("Rentowność", "Przepływy operacyjne dodatnie", cfo, None, None if cfo is None else cfo > 0, "kwota",
                   braki((t, "Operating Cash Flow"))),
        _kryterium("Rentowność", "ROA wyższe niż rok wcześniej", roa_t, roa_p, porownaj(roa_t, roa_p, lambda a, b: a > b), "proc",
                   braki((t, "Net Income"), (p, "Total Assets"), (p, "Net Income"), (pp, "Total Assets"))),
        _kryterium("Rentowność", "Przepływy operacyjne wyższe niż zysk netto", cfo, None, porownaj(cfo, ni, lambda a, b: a > b), "kwota",
                   braki((t, "Operating Cash Flow"), (t, "Net Income")), obok=ni),
        _kryterium("Zadłużenie i płynność", "Dług długoterminowy do aktywów niższy", dz_t, dz_p,
                   porownaj(dz_t, dz_p, lambda a, b: a < b), "proc",
                   braki((t, "Long Term Debt"), (p, "Long Term Debt"), (t, "Total Assets"), (p, "Total Assets"))),
        _kryterium("Zadłużenie i płynność", "Płynność bieżąca wyższa", pl_t, pl_p, porownaj(pl_t, pl_p, lambda a, b: a > b), "liczba",
                   braki((t, "Current Assets"), (t, "Current Liabilities"), (p, "Current Assets"), (p, "Current Liabilities")),
                   nie_dotyczy=fin),
        _kryterium("Zadłużenie i płynność", "Bez emisji akcji", ak_t, ak_p, porownaj(ak_t, ak_p, lambda a, b: a <= b), "akcje",
                   braki((t, "Ordinary Shares Number"), (p, "Ordinary Shares Number"))),
        _kryterium("Efektywność", "Marża brutto wyższa", mb_t, mb_p, porownaj(mb_t, mb_p, lambda a, b: a > b), "proc",
                   braki((t, "Gross Profit"), (p, "Gross Profit"), (t, "Total Revenue"), (p, "Total Revenue")), nie_dotyczy=fin),
        _kryterium("Efektywność", "Rotacja aktywów wyższa", ra_t, ra_p, porownaj(ra_t, ra_p, lambda a, b: a > b), "liczba",
                   braki((t, "Total Revenue"), (p, "Total Assets"), (p, "Total Revenue"), (pp, "Total Assets"))),
    ]
    liczone = [x for x in k if x["stan"] == "ok"]
    wynik, mozliwe = sum(x["punkt"] for x in liczone), len(liczone)
    return {"wynik": wynik, "mozliwe": mozliwe, "kryteria": k, "okresy": [t["okres"], p["okres"]],
            "ocena": ocena_piotroski(wynik, mozliwe)}


def ocena_piotroski(wynik: int, mozliwe: int) -> dict:
    if mozliwe < 5:
        return {"poziom": None, "tekst": "za mało danych do oceny"}
    if wynik * 9 >= 7 * mozliwe:  # 7–9 z 9, proporcjonalnie przy mniejszej liczbie możliwych
        return {"poziom": "dobry", "tekst": "mocna kondycja"}
    if wynik * 9 <= 3 * mozliwe:
        return {"poziom": "slaby", "tekst": "słaba kondycja"}
    return {"poziom": "sredni", "tekst": "przeciętna kondycja"}


# ---------- Altman Z ----------

def altman(rok: dict, kapitalizacja, fin: bool) -> dict:
    if fin:
        return {"nie_dotyczy": "model dla spółek niefinansowych, a to bank albo ubezpieczyciel"}
    potrzebne = ["Current Assets", "Current Liabilities", "Total Assets", "Retained Earnings", "EBIT",
                 "Total Liabilities Net Minority Interest", "Total Revenue"]
    brak = [p for p in potrzebne if rok.get(p) is None] + ([] if kapitalizacja else ["kapitalizacja"])
    if brak or not rok.get("Total Assets") or not rok.get("Total Liabilities Net Minority Interest"):
        return {"blad": "Yahoo nie podaje " + ", ".join(POLSKIE.get(x, x) for x in brak) if brak else "aktywa albo zobowiązania równe zero"}
    ta = rok["Total Assets"]
    skladniki = [
        ("Kapitał obrotowy / aktywa", (rok["Current Assets"] - rok["Current Liabilities"]) / ta, 1.2),
        ("Zyski zatrzymane / aktywa", rok["Retained Earnings"] / ta, 1.4),
        ("EBIT / aktywa", rok["EBIT"] / ta, 3.3),
        ("Kapitalizacja / zobowiązania", kapitalizacja / rok["Total Liabilities Net Minority Interest"], 0.6),
        ("Przychody / aktywa", rok["Total Revenue"] / ta, 1.0),
    ]
    z = sum(w * wg for _, w, wg in skladniki)
    if z > 2.99:
        ocena = {"poziom": "dobry", "tekst": "strefa bezpieczna"}
    elif z >= 1.81:
        ocena = {"poziom": "sredni", "tekst": "strefa szara"}
    else:
        ocena = {"poziom": "slaby", "tekst": "strefa zagrożenia"}
    return {"wynik": z, "okres": rok["okres"], "ocena": ocena,
            "skladniki": [{"nazwa": n, "wartosc": w, "waga": wg, "wklad": w * wg} for n, w, wg in skladniki]}


def altman_spolki(info: dict, rok: dict, fx: dict | None, fin: bool) -> dict:
    """D100: kapitalizacja (waluta notowań) przeliczona na walutę sprawozdań, np. ADR w USD i sprawozdania w TWD.
    fx: kursy do USD z `wycena.dane_yahoo`; bez kursu – jawny brak zamiast wyniku z dwóch walut."""
    kap, waluta = _liczba(info.get("marketCap")), info.get("currency")
    sprawozdania = info.get("financialCurrency") or waluta
    if kap and waluta != sprawozdania and not fin:
        if not fx:
            return {"blad": f"brak kursu do przeliczenia kapitalizacji z {waluta} na {sprawozdania}"}
        kap *= fx["kurs"] / fx["fin"]
    return altman(rok, kap, fin)


# ---------- wskaźniki jakości z oceną (D62) ----------

SLOWA = {"m": ("dobry", "przeciętny", "słaby"), "f": ("dobra", "przeciętna", "słaba"), "n": ("dobre", "przeciętne", "słabe")}
POZIOMY = ("dobry", "sredni", "slaby")
LEPSZY, GORSZY = {"m": "lepszy", "f": "lepsza", "n": "lepsze"}, {"m": "gorszy", "f": "gorsza", "n": "gorsze"}
# klucz, nazwa, pole Yahoo, mnożnik do %, rodzaj gramatyczny, klucz średniej branży, progi ogólne (dobry ≥, przeciętny ≥),
# progi dla banków i ubezpieczycieli ("nd" = nie dotyczy, None = te same), niżej lepiej
WSKAZNIKI = [
    ("roe", "ROE", "returnOnEquity", 100, "m", "roe", (15, 8), None, False),
    ("roa", "ROA", "returnOnAssets", 100, "m", None, (8, 3), (1, 0.5), False),
    ("marza_brutto", "Marża brutto", "grossMargins", 100, "f", "brutto", (40, 20), "nd", False),
    ("marza_operacyjna", "Marża operacyjna", "operatingMargins", 100, "f", "operacyjna", (15, 5), "nd", False),
    ("marza_netto", "Marża netto", "profitMargins", 100, "f", "netto", (10, 3), None, False),
    ("dlug", "Dług do kapitału", "debtToEquity", 1, "m", "dlug", (50, 150), "nd", True),
    ("plynnosc", "Płynność bieżąca", "currentRatio", 1, "f", None, (1.5, 1), "nd", False),
    ("fcf", "Wolne przepływy (FCF)", "freeCashflow", 1, "n", None, None, None, False),
    ("wzrost_przychodow", "Wzrost przychodów r/r", "revenueGrowth", 100, "m", None, (10, 0), None, False),
    ("wzrost_zysku", "Wzrost zysku r/r", "earningsGrowth", 100, "m", None, (10, 0), None, False),
]


def _prog(x: float, progi: tuple, nizej_lepiej: bool) -> int:
    a, b = progi
    if nizej_lepiej:
        return 0 if x < a else 1 if x <= b else 2
    return 0 if x >= a else 1 if x >= b else 2


def _ocena(klucz, x, rodzaj, ogolne, fin_progi, nizej_lepiej, branza, fin) -> dict:
    """-> {poziom, tekst, branza, prog}; poziom None = bez oceny (nie dotyczy, brak danych)."""
    if fin and fin_progi == "nd":
        return {"poziom": "nd", "tekst": "nie dotyczy", "branza": None, "prog": None}
    if x is None:
        return {"poziom": None, "tekst": "brak danych", "branza": None, "prog": None}
    if klucz == "fcf":
        i = 0 if x > 0 else 2 if x < 0 else 1
        return {"poziom": POZIOMY[i], "tekst": ("dodatnie", "zerowe", "ujemne")[i], "branza": None, "prog": None}
    if klucz.startswith("wzrost"):
        i = _prog(x, ogolne, False)
        return {"poziom": POZIOMY[i], "tekst": ("szybki", "umiarkowany", "spadek")[i], "branza": None, "prog": "próg ogólny ≥ 10%"}
    if branza is not None and branza > 0 and not (nizej_lepiej and x < 0):
        r = x / branza
        if nizej_lepiej:
            i = 0 if r <= 0.75 else 1 if r <= 1.25 else 2
            tekst = ("niższy niż w branży", "na poziomie branży", "wyższy niż w branży")[i]
        else:
            i = 0 if r >= 1.25 else 1 if r >= 0.75 else 2
            tekst = (LEPSZY[rodzaj] + " od branży", "na poziomie branży", GORSZY[rodzaj] + " od branży")[i]
        return {"poziom": POZIOMY[i], "tekst": tekst, "branza": branza, "prog": None}
    if nizej_lepiej and x < 0:
        return {"poziom": None, "tekst": "ujemny kapitał – bez oceny", "branza": None, "prog": None}
    progi = fin_progi if fin and isinstance(fin_progi, tuple) else ogolne
    i = _prog(x, progi, nizej_lepiej)
    jedn = "" if klucz == "plynnosc" else "%"
    znak = "<" if nizej_lepiej else "≥"
    prog = f"próg {'dla finansów' if fin and isinstance(fin_progi, tuple) else 'ogólny'} {znak} {str(progi[0]).replace('.', ',')}{jedn}"
    return {"poziom": POZIOMY[i], "tekst": SLOWA[rodzaj][i], "branza": None, "prog": prog}


def wskazniki(info: dict, branza: dict | None, fin: bool) -> list[dict]:
    srednie = (branza or {}).get("wartosci", {})
    wynik = []
    for klucz, nazwa, pole, mnoznik, rodzaj, kb, ogolne, fin_progi, nizej in WSKAZNIKI:
        x = _liczba(info.get(pole))
        x = None if x is None else x * mnoznik
        o = _ocena(klucz, x, rodzaj, ogolne, fin_progi, nizej, srednie.get(kb) if kb else None, fin)
        wynik.append({"klucz": klucz, "nazwa": nazwa, "wartosc": x, **o})
    return wynik


def ocena_dcf(d: dict) -> dict:
    """DCF z FMP: kurs FMP względem wartości z modelu, progi ±25% (D62)."""
    if not d.get("dcf") or not d.get("kurs") or d["dcf"] <= 0:
        return {**d, "roznica": None, "ocena": {"poziom": None, "tekst": "FMP nie podał kursu albo wartości dodatniej"}}
    r = (d["kurs"] / d["dcf"] - 1) * 100
    return {**d, "roznica": r, "ocena": wycena_.ocena(r)}


def ocena_zbiorcza(licz: dict) -> dict:
    """Pasek ocen: ponad połowa ocenionych wskaźników dobra – dobre, ponad połowa słaba – słabe, inaczej mieszane."""
    n = sum(licz[p] for p in POZIOMY)
    if not n:
        return {"poziom": None, "tekst": "brak ocen"}
    if licz["dobry"] * 2 > n:
        return {"poziom": "dobry", "tekst": "dobre"}
    if licz["slaby"] * 2 > n:
        return {"poziom": "slaby", "tekst": "słabe"}
    return {"poziom": "sredni", "tekst": "mieszane"}


def policz(dane: dict, branza: dict, dcf: dict, wycena_branzy: dict | None = None, usa: bool = False) -> dict:
    """Komplet zakładki. branza, dcf (FMP) i wycena_branzy (Damodaran do D72): {zrodlo, dane, blad} – brak to jawny stan."""
    info, lata = dane["info"], dane["lata"]
    fin = finansowa(info)
    b = branza.get("dane")
    lista = wskazniki(info, b, fin)
    oceniane = [w for w in lista if w["poziom"] in POZIOMY]
    licz = {p: sum(w["poziom"] == p for w in oceniane) for p in POZIOMY}
    d = dcf.get("dane")
    jz = jakosc_zysku_.policz(lata, info, fin, usa, ((wycena_branzy or {}).get("dane") or {}).get("wartosci", {}).get("wacc"))
    if "licznik" in jz:
        jz["licznik"]["ocena"] = ocena_zbiorcza(jz["licznik"])
    return {"waluta": info.get("financialCurrency") or info.get("currency"), "finansowa": fin, "okresy": [r["okres"] for r in lata],
            "piotroski": piotroski(lata, fin),
            "altman": altman_spolki(info, lata[0], (dane.get("wycena") or {}).get("fx"), fin) if lata else {"blad": "brak sprawozdań rocznych w Yahoo"},
            "wskazniki": lista, "licznik": {**licz, "nd": sum(w["poziom"] == "nd" for w in lista), "ocena": ocena_zbiorcza(licz)},
            "branza": b, "blad_branzy": branza.get("blad"),
            "dcf": {"zrodlo": dcf.get("zrodlo"), "dane": ocena_dcf(d) if d else None, "blad": dcf.get("blad")},
            "wycena": wycena_.policz(info, dane.get("wycena"), wycena_branzy or {"blad": "brak danych z Damodaran"}),
            "jakosc_zysku": jz}
