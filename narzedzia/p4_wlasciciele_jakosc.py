"""P4: pomiar źródeł dla etapu 5b – Właściciele i Kontrola jakości (D33).

Dla każdej pozycji z najnowszego wyciągu XTB (folder z Ustawień) sprawdza:
- Właściciele: Yahoo (struktura, instytucje, fundusze, transakcje insiderów), Finnhub (transakcje insiderów,
  akcjonariusze, fundusze – USA), SEC EDGAR (Form 4 i Schedule 13D/13G w zgłoszeniach spółki – USA),
  Bankier.pl (komunikaty o zmianie stanu posiadania i transakcjach osób z zarządu – GPW);
- Kontrola jakości: czy sprawozdania roczne Yahoo mają pola do Piotroski F (dwa ostatnie lata) i Altman Z,
  wskaźniki z info Yahoo, wartość godziwa DCF z FMP.
Wynik: dane/p4/wyniki.json (poza repozytorium) i podsumowanie w konsoli (do docs/ANALIZA.md).
Do serwisów wychodzą tylko tickery. Klucze nie trafiają do wyników ani na ekran.

Użycie:  .venv\\Scripts\\python.exe narzedzia\\p4_wlasciciele_jakosc.py
"""
import json
import re
import statistics
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pandas as pd
import yfinance as yf

KORZEN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KORZEN))
import portfel  # noqa: E402
import tickery  # noqa: E402
import ustawienia  # noqa: E402
from zrodla import raporty  # noqa: E402

DANE = KORZEN / "dane"
TERAZ = datetime.now(timezone.utc)

# pola sprawozdań rocznych Yahoo (nazwy wierszy yfinance)
PIOTROSKI = {
    "wyniki": ["Net Income", "Total Revenue", "Gross Profit"],
    "bilans": ["Total Assets", "Current Assets", "Current Liabilities", "Long Term Debt", "Ordinary Shares Number"],
    "przeplywy": ["Operating Cash Flow"],
}
ALTMAN = {
    "wyniki": ["EBIT", "Total Revenue"],
    "bilans": ["Total Assets", "Current Assets", "Current Liabilities", "Retained Earnings",
               "Total Liabilities Net Minority Interest"],
}
INFO = ["returnOnEquity", "returnOnAssets", "grossMargins", "operatingMargins", "profitMargins", "debtToEquity",
        "currentRatio", "freeCashflow", "revenueGrowth", "earningsGrowth", "payoutRatio", "marketCap"]

# GPW: zmiana stanu posiadania (art. 69 ustawy o ofercie) i transakcje osób pełniących obowiązki zarządcze (art. 19 MAR)
WZOR_UDZIAL = re.compile(r"stan\w* posiadania|zmian\w* (udział|liczby głosów|stanu)|przekrocz\w* progu|art\.? ?69|"
                         r"znacz\w* pakiet|akcjonariusz", re.I)
WZOR_INSIDER = re.compile(r"art\.? ?19|osob\w* pełniąc|obowiązki zarządcze|transakcj\w* (na akcjach|osoby)|MAR\b", re.I)


def ok(ile=0, najnowsze=None, uwagi=""):
    wiek = round((TERAZ - najnowsze).days) if najnowsze is not None else None
    return {"ok": ile > 0, "ile": ile, "wiek_dni": wiek, "uwagi": uwagi}


def mierz(f, *a):
    start = time.time()
    try:
        w = f(*a)
    except httpx.HTTPStatusError as e:
        w = {"ok": False, "ile": 0, "wiek_dni": None, "uwagi": f"HTTP {e.response.status_code}"}
    except Exception as e:  # noqa: BLE001 – pomiar: każdy błąd to wynik
        w = {"ok": False, "ile": 0, "wiek_dni": None, "uwagi": type(e).__name__}
    w["czas_s"] = round(time.time() - start, 2)
    return w


def najnowsza(df: pd.DataFrame, kolumny) -> datetime | None:
    for k in kolumny:
        if df is not None and not df.empty and k in df.columns:
            d = pd.to_datetime(df[k], errors="coerce", utc=True).max()
            if pd.notna(d):
                return d.to_pydatetime()
    return None


# ---------- Właściciele ----------
def y_struktura(t):
    df = t.major_holders
    return ok(0 if df is None else len(df))


def y_instytucje(t):
    df = t.institutional_holders
    return ok(0 if df is None else len(df), najnowsza(df, ["Date Reported"]))


def y_fundusze(t):
    df = t.mutualfund_holders
    return ok(0 if df is None else len(df), najnowsza(df, ["Date Reported"]))


def y_insiderzy(t):
    df = t.insider_transactions
    return ok(0 if df is None else len(df), najnowsza(df, ["Start Date"]))


def finnhub(sciezka, symbol, k, pole="data"):
    time.sleep(1.1)  # limit darmowego planu: 60 zapytań/min
    r = httpx.get(f"https://finnhub.io/api/v1/{sciezka}", params={"symbol": symbol},
                  headers={"X-Finnhub-Token": k}, timeout=20)
    r.raise_for_status()
    dane = (r.json() or {}).get(pole) or []
    daty = [d.get("transactionDate") or d.get("filingDate") or d.get("reportDate") for d in dane]
    daty = [datetime.fromisoformat(d).replace(tzinfo=timezone.utc) for d in daty if d]
    rok = [d for d in daty if d > TERAZ - timedelta(days=365)]
    return ok(len(dane), max(daty) if daty else None, f"{len(rok)} z ostatnich 12 mies.")


def sec(symbol, user_agent):
    with httpx.Client(headers={"User-Agent": user_agent}, timeout=20) as k:
        nr = raporty.cik(k, symbol)
        if not nr:
            return ok(uwagi="brak CIK")
        ost = raporty._sec_get(k, f"https://data.sec.gov/submissions/CIK{nr:010d}.json").json()["filings"]["recent"]
    rok = TERAZ - timedelta(days=365)
    f4, s13 = [], []
    for forma, data in zip(ost["form"], ost["filingDate"]):
        d = datetime.fromisoformat(data).replace(tzinfo=timezone.utc)
        if d < rok:
            continue
        if forma in ("4", "4/A"):
            f4.append(d)
        elif "13D" in forma or "13G" in forma:
            s13.append(d)
    return {"form4": ok(len(f4), max(f4) if f4 else None), "13dg": ok(len(s13), max(s13) if s13 else None),
            "zakres_dni": (TERAZ - datetime.fromisoformat(ost["filingDate"][-1]).replace(tzinfo=timezone.utc)).days}


def gpw(symbol):
    lista = raporty.bankier(symbol)
    czasy = [datetime.fromtimestamp(r.czas, timezone.utc) for r in lista if r.czas]
    udzial = [r for r in lista if WZOR_UDZIAL.search(r.tytul)]
    insider = [r for r in lista if WZOR_INSIDER.search(r.tytul)]
    zakres = (TERAZ - min(czasy)).days if czasy else None
    return {"komunikaty": len(lista), "zakres_dni": zakres,
            "udzial": ok(len(udzial), max((datetime.fromtimestamp(r.czas, timezone.utc) for r in udzial if r.czas), default=None)),
            "insider": ok(len(insider), max((datetime.fromtimestamp(r.czas, timezone.utc) for r in insider if r.czas), default=None)),
            "przyklady": [r.tytul[:90] for r in (udzial + insider)[:4]]}


# ---------- Kontrola jakości ----------
def pola(t, wymagane, lata):
    """-> (komplet, brakujące pola); pole jest, gdy ma wartość w `lata` najnowszych latach."""
    tabele = {"wyniki": t.income_stmt, "bilans": t.balance_sheet, "przeplywy": t.cashflow}
    brak = []
    for nazwa, lista in wymagane.items():
        df = tabele[nazwa]
        for p in lista:
            if df is None or df.empty or p not in df.index or df.loc[p].iloc[:lata].isna().any() \
                    or len(df.columns) < lata:
                brak.append(p)
    return not brak, brak


def jakosc(t):
    info = t.info or {}
    pf, brak_pf = pola(t, PIOTROSKI, 2)
    az, brak_az = pola(t, ALTMAN, 1)
    lata = len(t.income_stmt.columns) if t.income_stmt is not None else 0
    return {"piotroski": pf, "brak_piotroski": brak_pf, "altman": az, "brak_altman": brak_az,
            "lata_sprawozdan": lata, "sektor": info.get("sector"),
            "info": {k: info.get(k) is not None for k in INFO}}


def fmp_dcf(symbol, k):
    r = httpx.get("https://financialmodelingprep.com/stable/discounted-cash-flow",
                  params={"symbol": symbol, "apikey": k}, timeout=20)
    if r.status_code != 200:
        return ok(uwagi=f"HTTP {r.status_code}")  # bez adresu (klucz w adresie)
    d = r.json()
    return ok(1 if d and d[0].get("dcf") is not None else 0)


def main():
    u = ustawienia.wczytaj(DANE)
    folder = u.get("folder_wyciagow")
    if not folder:
        sys.exit("Brak folderu wyciągów w Ustawieniach.")
    pozycje = portfel.wczytaj(portfel.najnowszy_wyciag(folder)).pozycje
    k_fh, k_fmp = ustawienia.klucz("finnhub", DANE)[0], ustawienia.klucz("fmp", DANE)[0]
    ua = u.get("sec_user_agent")
    print(f"Pozycje: {len(pozycje)}; Finnhub: {'tak' if k_fh else 'nie'}; FMP: {'tak' if k_fmp else 'nie'}; "
          f"SEC: {'tak' if ua else 'nie'}")
    wyniki = []
    for p in pozycje:
        _, gielda = tickery.rozbij(p.ticker)
        ys, us = tickery.yahoo(p.ticker), tickery.usa(p.ticker)
        w = {"ticker": p.ticker, "gielda": gielda, "kategoria": p.kategoria}
        t = yf.Ticker(ys) if ys else None
        if t:
            w["y_struktura"], w["y_instytucje"] = mierz(y_struktura, t), mierz(y_instytucje, t)
            w["y_fundusze"], w["y_insiderzy"] = mierz(y_fundusze, t), mierz(y_insiderzy, t)
            if p.kategoria == "STOCK":
                start = time.time()
                try:
                    w["jakosc"] = jakosc(t)
                except Exception as e:  # noqa: BLE001
                    w["jakosc"] = {"blad": type(e).__name__}
                w["jakosc"]["czas_s"] = round(time.time() - start, 2)
        if us and k_fh:
            w["fh_insiderzy"] = mierz(finnhub, "stock/insider-transactions", us, k_fh)
            w["fh_wlasciciele"] = mierz(finnhub, "stock/ownership", us, k_fh, "ownership")
            w["fh_fundusze"] = mierz(finnhub, "stock/fund-ownership", us, k_fh, "ownership")
        if us and ua:
            try:
                w["sec"] = sec(us, ua)
            except Exception as e:  # noqa: BLE001
                w["sec"] = {"blad": type(e).__name__}
        if us and k_fmp:
            w["fmp_dcf"] = mierz(fmp_dcf, us, k_fmp)
        if gielda == "PL":
            try:
                w["gpw"] = gpw(p.ticker.rpartition(".")[0])
            except Exception as e:  # noqa: BLE001
                w["gpw"] = {"blad": type(e).__name__}
        wyniki.append(w)
        print(".", end="", flush=True)
    print()
    (DANE / "p4").mkdir(exist_ok=True)
    (DANE / "p4" / "wyniki.json").write_text(json.dumps(wyniki, ensure_ascii=False, indent=1, default=str),
                                             encoding="utf-8")
    podsumuj(wyniki)


def podsumuj(wyniki):
    gieldy = sorted({w["gielda"] for w in wyniki})

    def wiersz(nazwa, f):
        komorki = []
        for g in gieldy:
            grupa = [w for w in wyniki if w["gielda"] == g]
            wart = [f(w) for w in grupa]
            wart = [x for x in wart if x is not None]
            komorki.append(f"{sum(1 for x in wart if x)}/{len(wart)}" if wart else "–")
        print(f"| {nazwa} | " + " | ".join(komorki) + " |")

    def wiek(klucz, pod=None):
        v = [(w.get(klucz) or {}) for w in wyniki]
        v = [(x.get(pod) if pod else x) or {} for x in v]
        d = [x["wiek_dni"] for x in v if x.get("wiek_dni") is not None]
        return f"mediana wieku {statistics.median(d):.0f} dni" if d else ""

    print("| Źródło | " + " | ".join(gieldy) + " |")
    print("|---|" + "---|" * len(gieldy))
    for nazwa, k in [("Yahoo – struktura akcjonariatu", "y_struktura"), ("Yahoo – instytucje", "y_instytucje"),
                     ("Yahoo – fundusze", "y_fundusze"), ("Yahoo – transakcje insiderów", "y_insiderzy"),
                     ("Finnhub – transakcje insiderów", "fh_insiderzy"), ("Finnhub – akcjonariusze", "fh_wlasciciele"),
                     ("Finnhub – fundusze", "fh_fundusze"), ("FMP – DCF", "fmp_dcf")]:
        wiersz(nazwa, lambda w, k=k: (w[k]["ok"] if k in w else None))
        print(f"    {k}: {wiek(k)}; uwagi: {sorted({w[k]['uwagi'] for w in wyniki if k in w and w[k]['uwagi']})[:6]}")
    wiersz("SEC – Form 4 (12 mies.)", lambda w: w["sec"]["form4"]["ok"] if "form4" in w.get("sec", {}) else None)
    wiersz("SEC – 13D/13G (12 mies.)", lambda w: w["sec"]["13dg"]["ok"] if "13dg" in w.get("sec", {}) else None)
    print(f"    SEC zakres listy recent (dni): {sorted(w['sec'].get('zakres_dni') for w in wyniki if 'sec' in w and 'zakres_dni' in w['sec'])}")
    wiersz("Bankier – stan posiadania", lambda w: w["gpw"]["udzial"]["ok"] if "udzial" in w.get("gpw", {}) else None)
    wiersz("Bankier – transakcje zarządu (MAR)", lambda w: w["gpw"]["insider"]["ok"] if "insider" in w.get("gpw", {}) else None)
    for w in wyniki:
        if "gpw" in w:
            print(f"    {w['ticker']}: {w['gpw'].get('komunikaty')} komunikatów z {w['gpw'].get('zakres_dni')} dni; "
                  f"udział {w['gpw'].get('udzial', {}).get('ile')}, MAR {w['gpw'].get('insider', {}).get('ile')}; "
                  f"{w['gpw'].get('przyklady')}")
    wiersz("Piotroski F – komplet pól (2 lata)", lambda w: w["jakosc"].get("piotroski") if "jakosc" in w else None)
    wiersz("Altman Z – komplet pól", lambda w: w["jakosc"].get("altman") if "jakosc" in w else None)
    braki = {}
    for w in wyniki:
        for p in w.get("jakosc", {}).get("brak_piotroski", []) + w.get("jakosc", {}).get("brak_altman", []):
            braki.setdefault(p, set()).add(f"{w['ticker']}({(w['jakosc'].get('sektor') or '?')[:10]})")
    for p, kto in sorted(braki.items(), key=lambda x: -len(x[1])):
        print(f"    brak {p}: {len(kto)} – {sorted(kto)}")
    lata = [w["jakosc"]["lata_sprawozdan"] for w in wyniki if "lata_sprawozdan" in w.get("jakosc", {})]
    print(f"    lata sprawozdań rocznych: {sorted(lata)}")
    for k in INFO:
        wiersz(f"Yahoo info – {k}", lambda w, k=k: w["jakosc"]["info"][k] if "info" in w.get("jakosc", {}) else None)
    czasy = [w["jakosc"]["czas_s"] for w in wyniki if "jakosc" in w]
    print(f"    mediana czasu sprawozdań Yahoo: {statistics.median(czasy):.2f} s" if czasy else "")


if __name__ == "__main__":
    main()
