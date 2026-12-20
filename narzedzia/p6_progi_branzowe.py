"""P6: progi ocen według branży (D62) – czy średnie branżowe Damodarana (NYU Stern) obejmują spółki z portfela.

Sprawdza dla każdej pozycji z najnowszego wyciągu: (1) czy spółka jest na liście firm Damodarana (indname.xls,
po tickerze giełdowym), (2) branżę i region, (3) czy dla tej branży i regionu są średnie marż, ROE i długu.
Pliki Damodarana pobrane wcześniej do dane/p6/ (poza repozytorium). Wynik: dane/p6/wyniki.json i podsumowanie
bez liczb z portfela.

Użycie:  .venv\\Scripts\\python.exe narzedzia\\p6_progi_branzowe.py
"""
import json
import sys
from collections import Counter
from pathlib import Path

import xlrd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import portfel  # noqa: E402
import tickery  # noqa: E402
import ustawienia  # noqa: E402

DANE = Path(__file__).resolve().parent.parent / "dane"
P6 = DANE / "p6"
# giełda XTB -> prefiksy giełd w indname.xls (Capital IQ)
GIELDY = {"US": ("NasdaqGS", "NasdaqGM", "NasdaqCM", "NYSE", "NYSEAM", "NYSEArca", "BATS", "OTCPK"),
          "PL": ("WSE",), "FR": ("ENXTPA",), "UK": ("LSE",), "DE": ("XTRA", "DB"), "NL": ("ENXTAM",)}
# region Damodarana (Broad Group) -> przyrostek plików średnich
REGION = {"United States": "", "Developed Europe": "Europe", "Europe": "Europe", "Emerging Markets": "emerg", "Japan": "Japan",
          "Australia, NZ & Canada": "Rest"}


def spolki() -> dict[str, list[tuple]]:
    sh = xlrd.open_workbook(P6 / "indname.xls", on_demand=True).sheet_by_name("By geography")
    wynik: dict[str, list[tuple]] = {}
    for r in range(1, sh.nrows):
        nazwa, gt, branza, _, _, kraj, grupa, _ = sh.row_values(r)[:8]
        gielda, _, symbol = str(gt).partition(":")
        wynik.setdefault(symbol, []).append((gielda, nazwa, branza, kraj, grupa))
    return wynik


def srednie(plik: str, kolumny: dict[str, str]) -> dict[str, dict]:
    """-> {branża: {nazwa: wartość}}; kolumny: nagłówek w pliku -> nasza nazwa."""
    sciezka = P6 / f"{plik}.xls"
    if not sciezka.exists():
        return {}
    sh = xlrd.open_workbook(sciezka).sheet_by_name("Industry Averages")
    naglowek = next(r for r in range(sh.nrows) if sh.cell_value(r, 0) == "Industry Name")
    nazwy = [str(x) for x in sh.row_values(naglowek)]
    idx = {nasza: nazwy.index(n) for n, nasza in kolumny.items() if n in nazwy}
    return {sh.cell_value(r, 0): {k: sh.cell_value(r, i) for k, i in idx.items()} | {"firm": sh.cell_value(r, 1)}
            for r in range(naglowek + 1, sh.nrows) if sh.cell_value(r, 0)}


def main():
    u = ustawienia.wczytaj(DANE)
    pozycje = portfel.wczytaj(portfel.najnowszy_wyciag(u["folder_wyciagow"])).pozycje
    lista = spolki()
    wyniki, stany = [], Counter()
    regiony_srednie = {}
    for p in pozycje:
        symbol, gielda = tickery.rozbij(p.ticker)
        w = {"ticker": p.ticker, "kategoria": p.kategoria}
        if p.kategoria != "STOCK":
            w["stan"] = "ETF – nie dotyczy"
        else:
            kandydaci = [x for x in lista.get(symbol.replace(".", "-"), []) + lista.get(symbol, [])
                         if x[0] in GIELDY.get(gielda, ())]
            if not kandydaci and gielda == "US":
                # emitent zagraniczny: na liście pod giełdą macierzystą (np. Euronext Amsterdam, TSX); ten sam symbol
                kandydaci = lista.get(symbol, [])[:1]
                w["dopasowanie"] = "symbol na innej giełdzie" if kandydaci else None
            if not kandydaci:
                w["stan"] = "brak na liście Damodarana"
            else:
                g, nazwa, branza, kraj, grupa = kandydaci[0]
                region = REGION.get(grupa, "Global")
                if region not in regiony_srednie:
                    regiony_srednie[region] = {
                        "marze": srednie(f"margin{region}", {"Gross Margin": "brutto", "Net Margin": "netto",
                                                              "Pre-tax Unadjusted Operating Margin": "operacyjna"}),
                        "roe": srednie(f"roe{region}", {"ROE (unadjusted)": "roe"}),
                        "dlug": srednie(f"dbtfund{region}", {"Book Debt to Capital": "dlug_do_kapitalu_ksiegowy"}),
                    }
                s = regiony_srednie[region]
                w.update({"nazwa": nazwa, "branza": branza, "kraj": kraj, "region": grupa, "plik": f"margin{region}",
                          "marze": s["marze"].get(branza), "roe": s["roe"].get(branza), "dlug": s["dlug"].get(branza)})
                w["stan"] = "pełne średnie" if w["marze"] and w["roe"] and w["dlug"] else \
                    ("brak pliku regionu" if not s["marze"] else "brak branży w średnich")
        stany[w["stan"]] += 1
        wyniki.append(w)
    (P6 / "wyniki.json").write_text(json.dumps(wyniki, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Stany:", dict(stany))
    print("Regiony:", dict(Counter(w.get("region") for w in wyniki if w.get("region"))))
    print("Liczba firm w branży (min/mediana):", sorted(int(w["marze"]["firm"]) for w in wyniki if w.get("marze")))


if __name__ == "__main__":
    sys.exit(main())
