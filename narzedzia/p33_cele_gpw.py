"""P33 – datowane cele instytucji dla GPW (D128): stockanalysis.com i Bankier.pl wobec dzisiejszego średniego celu Yahoo.

Wychodzi tylko symbol. Użycie: python narzedzia/p33_cele_gpw.py SYMBOL [SYMBOL…]; wynik na ekranie.
"""
import re
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import mean

import httpx
import yfinance as yf
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from zrodla import rekomendacje_gpw  # noqa: E402

URL = "https://stockanalysis.com/quote/wse/{}/ratings/"


def stockanalysis(symbol: str) -> list[tuple]:
    r = httpx.get(URL.format(symbol), headers=rekomendacje_gpw.NAGLOWEK, timeout=30, follow_redirects=True)
    r.raise_for_status()
    wynik = []
    for tr in BeautifulSoup(r.text, "html.parser").select("table tbody tr"):
        c = [td.get_text(" ", strip=True).replace("\xa0", " ") for td in tr.find_all("td")]
        kwoty = re.findall(r"zł ([\d,.]+)", c[5]) if len(c) == 8 else []
        if kwoty:
            wynik.append((datetime.strptime(c[7], "%b %d, %Y").date().isoformat(), c[1], float(kwoty[-1].replace(",", ""))))
    return wynik


def srednia(cele: list[tuple], dzien: date, okno: int = 183) -> tuple[float | None, int]:
    od, do = (dzien - timedelta(days=okno)).isoformat(), dzien.isoformat()
    w = {firma: cel for data, firma, cel in sorted(cele) if od < data <= do}
    return (mean(w.values()) if w else None), len(w)


def bankier(symbol: str) -> list[tuple]:
    return [(r["data"], r["instytucja"] or "?", r["cel"]) for r in rekomendacje_gpw.bankier(symbol) if r["cel"]]


def main(symbole: list[str]) -> None:
    dzis = date.today()
    for s in symbole:
        try:
            sa = stockanalysis(s)
        except httpx.HTTPStatusError as e:
            sa = []
            print(s, "stockanalysis: HTTP", e.response.status_code)
        yahoo = (yf.Ticker(s + ".WA").analyst_price_targets or {}).get("mean")
        # ta sama kwota w obu serwisach = ta sama rekomendacja (nazwy instytucji różnią się pisownią)
        razem = sa + [b for b in bankier(s) if not any(abs(b[2] - x[2]) < 0.005 for x in sa)]
        opis = []
        for nazwa, cele in (("sa", sa), ("razem", razem)):
            t = [srednia(cele, dzis - timedelta(days=d)) for d in (0, 90, 182)]
            a = t[0][0]
            opis.append(f"{nazwa}: {a and round(a, 1)} ({f'{(a / yahoo - 1) * 100:+.1f}%' if a and yahoo else '–'}), instytucji dziś/-90/-182: {[x[1] for x in t]}")
        print(f"{s}: Yahoo {yahoo and round(yahoo, 1)} | " + " | ".join(opis), flush=True)
        time.sleep(1)


if __name__ == "__main__":
    main(sys.argv[1:])
