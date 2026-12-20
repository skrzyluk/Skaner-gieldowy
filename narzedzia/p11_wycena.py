"""P11: wartość godziwa bez FMP – DCF z zabezpieczeniami i wycena mnożnikami branży (Damodaran).

Dla każdej spółki z najnowszego wyciągu:
- DCF: podstawa = średni wolny przepływ (FCF) z 3–4 lat (Yahoo), wzrost lat 1–5 = prognoza analityków +1y
  (w zapasie oczekiwany wzrost branży Damodarana), ograniczony do 0–20%, w latach 6–10 schodzi liniowo do stopy
  wolnej od ryzyka; stopa dyskonta = koszt kapitału branży (Damodaran, USD), wartość końcowa Gordona; minus dług netto.
  Wynik dla kosztu kapitału −1 / 0 / +1 pkt proc.
- Mnożniki: zysk netto × C/Z branży, EBITDA × EV/EBITDA branży − dług netto, dla finansów kapitał × C/WK branży.
Wszystko liczone w USD i porównane z kapitalizacją (stosunek wartości do ceny) – bez liczby akcji i kursu ADR.
Pliki Damodarana w dane/p11/ i dane/damodaran/ (poza repozytorium). Wynik: dane/p11/wyniki.json; na ekran tylko
tickery i stosunki do ceny – bez liczb z portfela.

Użycie:  .venv\\Scripts\\python.exe narzedzia\\p11_wycena.py
"""
import json
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import xlrd
import yfinance as yf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import portfel  # noqa: E402
import tickery  # noqa: E402
import ustawienia  # noqa: E402
from zrodla import damodaran  # noqa: E402

DANE = Path(__file__).resolve().parent.parent / "dane"
P11 = DANE / "p11"
PE = {"": "pedata", "Europe": "peEurope", "emerg": "peemerg", "Rest": "peRest"}
EV = {"": "vebitda", "Europe": "vebitdaEurope", "emerg": "vebitdaemerg", "Rest": "vebitdaRest"}
PBV = {"": "pbvdata", "Europe": "pbvEurope", "emerg": "pbvemerg", "Rest": "pbvRest"}
FINANSE = ("Bank", "Insurance", "Brokerage", "Financial Svcs", "Investments & Asset", "Reinsurance")
BEZ_DCF = ("REIT", "R.E.I.T.", "Utility", "Power", "Real Estate")


def arkusz(sciezka: Path):
    sh = xlrd.open_workbook(sciezka).sheet_by_name("Industry Averages")
    r = next(r for r in range(sh.nrows) if sh.cell_value(r, 0) == "Industry Name")
    return sh, r


def kolumny(sciezka: Path, idx: dict[str, int]) -> dict[str, dict]:
    sh, r = arkusz(sciezka)
    return {str(sh.cell_value(i, 0)).strip(): {k: sh.cell_value(i, j) for k, j in idx.items()}
            for i in range(r + 1, sh.nrows) if sh.cell_value(i, 0)}


def stopa_wolna(sciezka: Path) -> float:
    sh, r = arkusz(sciezka)
    wiersz = next(sh.row_values(i) for i in range(r) if str(sh.cell_value(i, 0)).startswith("Long Term Treasury"))
    return next(x for x in wiersz if isinstance(x, float))


def kurs_usd(waluta: str) -> float:
    if waluta == "USD":
        return 1.0
    return float(yf.Ticker(f"{waluta}USD=X").fast_info["last_price"])


def dcf(fcf: float, g1: float, g_konc: float, stopa: float) -> float:
    """Wartość firmy: lata 1–5 wzrost g1, 6–10 liniowo do g_konc, potem Gordon."""
    wartosc, przeplyw = 0.0, fcf
    for rok in range(1, 11):
        g = g1 if rok <= 5 else g1 + (g_konc - g1) * (rok - 5) / 5
        przeplyw *= 1 + g
        wartosc += przeplyw / (1 + stopa) ** rok
    return wartosc + przeplyw * (1 + g_konc) / (stopa - g_konc) / (1 + stopa) ** 10


def jedna(p, firmy, srednie, rf) -> dict:
    symbol = tickery.yahoo(p.ticker)
    w = {"ticker": p.ticker}
    if p.kategoria != "STOCK" or not symbol:
        return w | {"stan": "ETF – nie dotyczy"}
    t = yf.Ticker(symbol)
    info = t.info
    gielda = tickery.rozbij(p.ticker)[1]
    f = damodaran.znajdz(firmy, gielda, tickery.rozbij(p.ticker)[0], info.get("longName"))
    if not f:
        return w | {"stan": "brak w zbiorze Damodarana"}
    region = damodaran.REGIONY.get(f["region"], ("?",))[0]
    if region not in PE:
        return w | {"stan": f"brak plików mnożników dla regionu {f['region']}"}
    br = f["branza"]
    s = {k: srednie[k][region].get(br, {}) for k in srednie}
    fx_fin = kurs_usd(info.get("financialCurrency") or info.get("currency"))
    fx_kurs = kurs_usd(info["currency"]) * (0.01 if info["currency"] in ("GBp", "ILA", "ZAc") else 1)
    kap = info["marketCap"] * kurs_usd(info["currency"])  # Yahoo: kapitalizacja w walucie notowań
    dlug_netto = ((info.get("totalDebt") or 0) - (info.get("totalCash") or 0)) * fx_fin
    w |= {"branza": br, "region": region or "US", "waluta": info["currency"], "fin": info.get("financialCurrency"),
          "kurs": info.get("currentPrice") or info.get("regularMarketPrice")}

    def do_ceny(wartosc_kapitalu):
        return round(wartosc_kapitalu / kap, 3) if wartosc_kapitalu is not None else None

    # mnożniki
    zysk = info.get("netIncomeToCommon")
    pe = s["pe"].get("pe_agr")
    w["cz"] = do_ceny(zysk * fx_fin * pe) if zysk and zysk > 0 and isinstance(pe, float) else None
    w["cz_sred"] = do_ceny(zysk * fx_fin * s["pe"]["pe_tr"]) if zysk and zysk > 0 and isinstance(s["pe"].get("pe_tr"), float) else None
    ebitda, ev = info.get("ebitda"), s["ev"].get("ev_dod")
    jest_fin = any(x in br for x in FINANSE)
    w["ev_ebitda"] = do_ceny(ebitda * fx_fin * ev - dlug_netto) if ebitda and ebitda > 0 and isinstance(ev, float) and not jest_fin else None
    kapital = (info.get("bookValue") or 0) * (info.get("sharesOutstanding") or 0)
    pbv = s["pbv"].get("pbv")
    w["cwk"] = do_ceny(kapital * fx_fin * pbv) if jest_fin and kapital > 0 and isinstance(pbv, float) else None
    w["mnozniki_wsp"] = {"pe_agr": pe, "pe_tr": s["pe"].get("pe_tr"), "ev": ev, "pbv": pbv}
    w["cz_spolki"] = round(kap / (zysk * fx_fin), 1) if zysk and zysk > 0 else None
    w["cel"] = round(info["targetMeanPrice"] / w["kurs"], 2) if info.get("targetMeanPrice") and w["kurs"] else None

    # DCF
    if jest_fin or any(x in br for x in BEZ_DCF):
        return w | {"dcf_stan": "DCF nie dotyczy branży"}
    try:
        fcf_s = t.cashflow.loc["Free Cash Flow"].dropna()
        prz_s = t.income_stmt.loc["Total Revenue"].dropna()
    except KeyError:
        return w | {"dcf_stan": "brak FCF"}
    lata = [d for d in fcf_s.index if d in prz_s.index and prz_s[d] > 0][:4]
    if len(lata) < 3:
        return w | {"dcf_stan": f"FCF tylko z {len(lata)} lat"}
    marze = [float(fcf_s[d] / prz_s[d]) for d in lata]
    marza = statistics.mean(marze)
    przychod = info.get("totalRevenue") or float(prz_s[lata[0]])
    baza = marza * przychod * fx_fin
    w["fcf_lata"], w["marza_fcf"], w["marze"] = len(lata), round(marza, 3), [round(m, 3) for m in marze]
    w["stary_dcf"] = do_ceny(dcf(statistics.mean(float(fcf_s[d]) for d in lata) * fx_fin, 0.05, rf, 0.09) - dlug_netto) \
        if statistics.mean(float(fcf_s[d]) for d in lata) > 0 else None
    if baza <= 0:
        return w | {"dcf_stan": "średnia marża FCF ujemna"}
    if min(marze) <= 0 or max(marze) / min(marze) > 3:
        w["dcf_zmienne"] = True
    g1 = None
    try:
        re_ = t.revenue_estimate
        g1 = float(re_.loc["+1y", "growth"]) if re_ is not None and "+1y" in re_.index else None
    except Exception:  # noqa: BLE001
        pass
    zrodlo_g = "przychody +1y"
    if g1 is None or g1 != g1:
        g1, zrodlo_g = s["pe"].get("wzrost5"), "branża 5 lat"
    if not isinstance(g1, float):
        g1, zrodlo_g = 0.05, "domyślnie 5%"
    g1 = min(max(g1, 0.0), 0.20)
    stopa = s["wacc"].get("wacc")
    if not isinstance(stopa, float):
        return w | {"dcf_stan": "brak kosztu kapitału branży"}
    wyniki = {}
    for d in (-0.01, 0, 0.01):
        st = stopa + d
        if st - rf < 0.02:
            wyniki[d] = None
            continue
        wyniki[d] = do_ceny(dcf(baza, g1, rf, st) - dlug_netto)
    if wyniki[0.01] is None or wyniki[-0.01] is None or wyniki[-0.01] / wyniki[0.01] > 2:
        w["dcf_wrazliwy"] = True
    return w | {"dcf_stan": "ok", "g1": round(g1, 3), "g_zrodlo": zrodlo_g, "wacc": round(stopa, 4),
                "dcf_nizej": wyniki[0.01], "dcf": wyniki[0], "dcf_wyzej": wyniki[-0.01]}


def main():
    u = ustawienia.wczytaj(DANE)
    pozycje = portfel.wczytaj(portfel.najnowszy_wyciag(u["folder_wyciagow"])).pozycje
    folder = DANE
    firmy = damodaran._firmy(folder)
    srednie = {"pe": {}, "ev": {}, "pbv": {}, "wacc": {}}
    for reg in PE:
        srednie["pe"][reg] = kolumny(P11 / f"{PE[reg]}.xls", {"pe_tr": 4, "pe_agr": 7, "wzrost5": 8})
        srednie["ev"][reg] = kolumny(P11 / f"{EV[reg]}.xls", {"ev_dod": 3, "ev_wsz": 7})
        srednie["pbv"][reg] = kolumny(P11 / f"{PBV[reg]}.xls", {"pbv": 2})
        srednie["wacc"][reg] = kolumny(damodaran.pobierz_plik(folder, f"wacc{reg}.xls"), {"wacc": 10})
    rf = stopa_wolna(DANE / "damodaran" / "wacc.xls")

    def bezpiecznie(p):
        try:
            return jedna(p, firmy, srednie, rf)
        except Exception as e:  # noqa: BLE001
            return {"ticker": p.ticker, "stan": f"błąd {type(e).__name__}: {e}"}

    with ThreadPoolExecutor(6) as ex:
        wyniki = list(ex.map(bezpiecznie, pozycje))
    (P11 / "wyniki.json").write_text(json.dumps(wyniki, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"stopa wolna od ryzyka {rf:.4f}")
    print(f"{'ticker':9} {'branża':22} {'DCF -1/0/+1':16} {'stary':5} {'C/Z':5} {'EV/EB':5} {'C/WK':5} {'cel':5} {'C/Z sp/br':10} uwagi")
    f = lambda w, k: "–" if w.get(k) is None else f"{w[k]:.2f}"  # noqa: E731
    for w in wyniki:
        if "branza" not in w:
            print(f"{w['ticker']:9} {w.get('stan')}")
            continue
        d = "/".join(f(w, k) for k in ("dcf_nizej", "dcf", "dcf_wyzej")) if w.get("dcf_stan") == "ok" else w.get("dcf_stan")
        uw = ("ZMIENNE " if w.get("dcf_zmienne") else "") + ("WRAŻLIWY " if w.get("dcf_wrazliwy") else "") + f"g={w['g1']} ({w['g_zrodlo']}), wacc={w['wacc']}, marże={w.get('marze')}" if w.get("dcf_stan") == "ok" else ""
        pe = w["mnozniki_wsp"]["pe_agr"]
        czz = f"{w.get('cz_spolki')}/{pe:.1f}" if isinstance(pe, float) else "–"
        print(f"{w['ticker']:9} {w['branza'][:22]:22} {d[:16]:16} {f(w, 'stary_dcf'):5} {f(w, 'cz'):5} {f(w, 'ev_ebitda'):5} "
              f"{f(w, 'cwk'):5} {f(w, 'cel'):5} {czz:10} {uw}")
    ok = [w for w in wyniki if w.get("dcf_stan") == "ok" and not w.get("dcf_zmienne") and not w.get("dcf_wrazliwy")]
    mn = [w for w in wyniki if w.get("cz") or w.get("ev_ebitda") or w.get("cwk")]
    print(f"DCF pokazany: {len(ok)}/{len(wyniki)}; mnożniki: {len(mn)}/{len(wyniki)}; oba: {len([w for w in ok if w in mn])}")


if __name__ == "__main__":
    sys.exit(main())
