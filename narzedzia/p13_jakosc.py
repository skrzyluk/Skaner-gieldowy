"""P13: czy Yahoo ma dane do nowych ocen Kontroli jakości dla spółek z portfela.

Grupy (wybór użytkownika 2026-12-08):
- ROIC a koszt kapitału: EBIT, stopa podatku, kapitał zainwestowany;
- jakość zysku i rozwodnienie: FCF / zysk netto, rozliczenia memoriałowe (Sloan), liczba akcji r/r, SBC / przychody;
- bezpieczeństwo: pokrycie odsetek (EBIT / odsetki), dywidenda z FCF, Beneish M-Score (8 składników, 2 lata);
- krótka sprzedaż: odsetek akcji w obrocie, dni na pokrycie, data stanu (USA).
Na ekran tylko tickery, liczba spółek z kompletem danych i przykładowe wskaźniki – bez liczb z portfela.

Użycie:  .venv\\Scripts\\python.exe narzedzia\\p13_jakosc.py
"""
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import yfinance as yf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import portfel  # noqa: E402
import tickery  # noqa: E402
import ustawienia  # noqa: E402
from zrodla.yahoo import rzis  # noqa: E402

DANE = Path(__file__).resolve().parent.parent / "dane"
BENEISH = {"rzis": ["Total Revenue", "Cost Of Revenue", "Selling General And Administration", "Net Income"],
           "bilans": ["Accounts Receivable", "Current Assets", "Net PPE", "Total Assets", "Current Liabilities", "Long Term Debt"],
           "przeplywy": ["Operating Cash Flow", "Depreciation And Amortization"]}


def wartosc(df, pole, kol=0):
    try:
        x = df.loc[pole].iloc[kol]
        return None if x != x else float(x)  # NaN -> None
    except (KeyError, IndexError):
        return None


def zmierz(ticker: str) -> dict:
    t = yf.Ticker(tickery.yahoo(ticker))
    r, b, p, i = rzis(t.income_stmt), t.balance_sheet, t.cashflow, t.info  # D75: przychody z Operating Revenue
    w = {}
    ebit, podatek, kz = wartosc(r, "EBIT"), wartosc(r, "Tax Rate For Calcs"), wartosc(b, "Invested Capital")
    kz1 = wartosc(b, "Invested Capital", 1)
    w["roic"] = ebit * (1 - (podatek or 0.21)) / ((kz + kz1) / 2 if kz1 else kz) if ebit is not None and kz else None
    zn, fcf, ocf, akt = wartosc(r, "Net Income"), wartosc(p, "Free Cash Flow"), wartosc(p, "Operating Cash Flow"), wartosc(b, "Total Assets")
    w["fcf_zysk"] = fcf / zn if fcf is not None and zn and zn > 0 else None
    w["sloan"] = (zn - ocf) / akt if None not in (zn, ocf) and akt else None
    a0, a1 = wartosc(b, "Ordinary Shares Number"), wartosc(b, "Ordinary Shares Number", 1)
    w["akcje_rr"] = a0 / a1 - 1 if a0 and a1 else None
    sbc, prz = wartosc(p, "Stock Based Compensation"), wartosc(r, "Total Revenue")
    w["sbc"] = sbc / prz if sbc is not None and prz else None
    ods = wartosc(r, "Interest Expense")
    w["odsetki"] = ebit / ods if ebit is not None and ods else ("bez odsetek" if ebit is not None and ods in (None, 0) else None)
    dyw = wartosc(p, "Cash Dividends Paid")
    w["dywidenda_fcf"] = -dyw / fcf if dyw and fcf and fcf > 0 else ("bez dywidendy" if not dyw else None)
    brak = [f for k, pola in BENEISH.items() for f in pola for kol in (0, 1)
            if wartosc({"rzis": r, "bilans": b, "przeplywy": p}[k], f, kol) is None]
    w["beneish_braki"] = sorted(set(brak))
    w["krotka"] = i.get("shortPercentOfFloat")
    w["krotka_dni"] = i.get("shortRatio")
    w["krotka_data"] = i.get("dateShortInterest")
    w["branza"] = i.get("industry")
    return w


def main():
    u = ustawienia.wczytaj(DANE)
    pozycje = [x.ticker for x in portfel.wczytaj(portfel.najnowszy_wyciag(u["folder_wyciagow"])).pozycje if x.kategoria == "STOCK"]
    with ThreadPoolExecutor(8) as pula:
        wyniki = dict(zip(pozycje, pula.map(lambda t: _bezpiecznie(zmierz, t), pozycje)))
    print(f"spółek: {len(pozycje)}")
    for klucz in ("roic", "fcf_zysk", "sloan", "akcje_rr", "sbc", "odsetki", "dywidenda_fcf", "krotka", "krotka_dni"):
        jest = [t for t, w in wyniki.items() if w.get(klucz) is not None]
        print(f"{klucz:14} {len(jest):2}/{len(pozycje)}  brak: {[t for t in pozycje if t not in jest]}")
    pelny = [t for t, w in wyniki.items() if w.get("beneish_braki") == []]
    print(f"beneish komplet {len(pelny)}/{len(pozycje)}; najczęstsze braki:",
          Counter(f for w in wyniki.values() for f in w.get("beneish_braki", [])).most_common(5))
    for t in ("ORCL.US", "AMD.US", "INTC.US", "PKO.PL", "KER.FR"):
        w = wyniki.get(t) or {}
        d = w.get("krotka_data")
        print(t, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in w.items() if k not in ("beneish_braki", "krotka_data")},
              "stan krótkiej:", datetime.fromtimestamp(d, timezone.utc).date() if d else None)


def _bezpiecznie(f, *a):
    try:
        return f(*a)
    except Exception as e:  # noqa: BLE001
        return {"blad": type(e).__name__}


if __name__ == "__main__":
    sys.exit(main())
