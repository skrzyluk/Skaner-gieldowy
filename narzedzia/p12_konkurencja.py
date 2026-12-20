"""P12: konkurencja dla spółek spoza USA – lista porównawcza z wyszukiwarki spółek Yahoo (branża Yahoo, kraj).

Dla każdej spółki z najnowszego wyciągu notowanej poza USA (ETF pomijane):
- branża Yahoo spółki (info.industry), wyszukiwarka Yahoo (yf.screen) w tej branży osobno dla każdego kraju Europy;
- tylko notowanie główne spółki: symbol z listy firm Damodarana (indname.xls, Capital IQ) przełożony na symbol Yahoo –
  bez obcych akcji na GPW (SAP.WA) i bez kopii na innych giełdach (.F, .VI, .XC);
- kapitalizacja przeliczona na USD (Yahoo sortuje w walucie lokalnej: pensy jak funty);
- wynik: konkurenci z kraju spółki i najwięksi w Europie, czas, liczba zapytań.
Na ekran tylko tickery spółek – bez liczb z portfela.

Użycie:  .venv\\Scripts\\python.exe narzedzia\\p12_konkurencja.py
"""
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yfinance as yf
from yfinance import EquityQuery as Q

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import portfel  # noqa: E402
import tickery  # noqa: E402
import ustawienia  # noqa: E402
from zrodla import damodaran  # noqa: E402

DANE = Path(__file__).resolve().parent.parent / "dane"
# region Yahoo -> (giełda Damodarana/Capital IQ, przyrostek Yahoo)
KRAJE = {"pl": [("WSE", ".WA")], "fr": [("ENXTPA", ".PA")], "gb": [("LSE", ".L"), ("AIM", ".L")], "de": [("XTRA", ".DE")],
         "nl": [("ENXTAM", ".AS")], "ch": [("SWX", ".SW")], "it": [("BIT", ".MI")], "es": [("BME", ".MC")],
         "se": [("OM", ".ST")], "dk": [("CPSE", ".CO")], "no": [("OB", ".OL")], "fi": [("HLSE", ".HE")],
         "be": [("ENXTBR", ".BR")], "pt": [("ENXTLS", ".LS")], "at": [("WBAG", ".VI")], "ie": [("ISE", ".IR")]}
DOM = {"PL": "pl", "FR": "fr", "UK": "gb", "DE": "de", "NL": "nl"}
MNIEJSZE = {"GBp": "GBP", "ILA": "ILS", "ZAc": "ZAR"}  # kurs w pensach, ale kapitalizacja Yahoo w funtach (P12: HAS.L)
_fx: dict = {}


def glowne() -> set[str]:
    """Symbole Yahoo notowań głównych spółek europejskich z listy Damodarana."""
    wynik = set()
    przyrostki = {g: p for lista in KRAJE.values() for g, p in lista}
    for f in damodaran._firmy(DANE):
        p = przyrostki.get(f[1])
        if p:
            wynik.add(f[2].replace(" ", "-").replace(".", "-") + p)
    return wynik


def usd(kwota, waluta):
    if kwota is None or not waluta:
        return None
    waluta = MNIEJSZE.get(waluta, waluta)
    if waluta not in _fx:
        _fx[waluta] = 1.0 if waluta == "USD" else float(yf.Ticker(f"{waluta}USD=X").fast_info["last_price"])
    return kwota * _fx[waluta]


def szukaj(branza: str, region: str, rozmiar: int = 25) -> list[dict]:
    r = yf.screen(Q("and", [Q("eq", ["industry", branza]), Q("eq", ["region", region])]),
                  sortField="intradaymarketcap", sortAsc=False, size=rozmiar)
    return r.get("quotes", [])


def main():
    u = ustawienia.wczytaj(DANE)
    pozycje = [p for p in portfel.wczytaj(portfel.najnowszy_wyciag(u["folder_wyciagow"])).pozycje
               if p.kategoria == "STOCK" and not tickery.usa(p.ticker)]
    g = glowne()
    print(f"notowań głównych w Europie (Damodaran): {len(g)}")
    for p in pozycje:
        t0 = time.time()
        symbol = tickery.yahoo(p.ticker)
        info = yf.Ticker(symbol).info
        branza = (info.get("industry") or "").replace(" - ", "—")
        dom = DOM.get(tickery.rozbij(p.ticker)[1])
        with ThreadPoolExecutor(8) as ex:
            wyniki = dict(zip(KRAJE, ex.map(lambda r: szukaj(branza, r), KRAJE)))
        wszystkie = [q for lista in wyniki.values() for q in lista]
        odrzucone = [q["symbol"] for q in wszystkie if q["symbol"] not in g]
        dobre = [q for q in wszystkie if q["symbol"] in g]
        for q in dobre:
            q["usd"] = usd(q.get("marketCap"), q.get("currency"))
        dobre.sort(key=lambda q: q["usd"] or 0, reverse=True)
        kraj = [q["symbol"] for q in dobre if q["region"] == dom or q["symbol"].endswith(KRAJE[dom][0][1])]
        europa = [q["symbol"] for q in dobre][:10]
        ma_siebie = symbol in g
        print(f"\n{p.ticker} [{branza}] {time.time() - t0:.1f} s, wyników {len(wszystkie)}, odrzuconych (nie główne) {len(odrzucone)},"
              f" spółka na liście głównych: {ma_siebie}")
        print(f"  kraj ({len(kraj)}): {kraj[:10]}")
        print(f"  Europa top 10: {europa}")
        print(f"  odrzucone przykłady: {odrzucone[:8]}")


if __name__ == "__main__":
    sys.exit(main())
