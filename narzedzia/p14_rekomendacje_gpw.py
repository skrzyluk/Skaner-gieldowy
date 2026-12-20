"""P14: rekomendacje biur maklerskich dla spółek z GPW – Bankier.pl i BiznesRadar (odłożone z etapu 5, wybór użytkownika 2026-12-09).

Dla każdej spółki z GPW w portfelu: strona rekomendacji spółki w obu serwisach (zgoda robots.txt, kod HTTP), liczba
rekomendacji, najnowsza data, liczba z ostatnich 6 miesięcy (próg NIEAKTUALNE z CLAUDE.md), obecność ceny docelowej,
instytucji i pliku z raportem. Do serwisów wychodzi tylko symbol spółki. Na ekran tylko symbole i liczby rekomendacji –
bez liczb z portfela.

Użycie:  .venv\\Scripts\\python.exe narzedzia\\p14_rekomendacje_gpw.py
"""
import re
import sys
import time
import urllib.robotparser
from datetime import date, timedelta
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import portfel  # noqa: E402
import ustawienia  # noqa: E402
from zrodla.wiadomosci import PRZEGLADARKA  # noqa: E402

DANE = Path(__file__).resolve().parent.parent / "dane"
SERWISY = {"Bankier.pl": ("https://www.bankier.pl", "/gielda/notowania/akcje/{s}/rekomendacje"),
           "BiznesRadar": ("https://www.biznesradar.pl", "/rekomendacje-spolki/{s}")}
DATA = re.compile(r"(\d{4})-(\d\d)-(\d\d)|(\d\d) (\w{3}) (\d{4})")  # Bankier: 2026-12-07; BiznesRadar: 07 gru 2026
MIESIACE = ["sty", "lut", "mar", "kwi", "maj", "cze", "lip", "sie", "wrz", "paź", "lis", "gru"]


def roboty(host: str) -> urllib.robotparser.RobotFileParser:
    r = urllib.robotparser.RobotFileParser()
    r.parse(httpx.get(host + "/robots.txt", headers=PRZEGLADARKA, timeout=20).text.splitlines())
    return r


def wiersze(html: str) -> tuple[list[str], list[list]]:
    s = BeautifulSoup(html, "html.parser")
    # tabela rekomendacji: z kolumną „Charakter” (Bankier) albo „Rodzaj” (BiznesRadar); bez niej spółka nie ma rekomendacji
    t = next((x for x in s.find_all("table") if {"Charakter", "Rodzaj"} & {c.get_text(strip=True) for c in x.find_all("th")}), None)
    if not t:
        return [], []
    naglowek = [c.get_text(" ", strip=True) for c in t.find_all("th")]
    rows = []
    for r in t.find_all("tr"):
        komorki = r.find_all("td")
        if komorki:
            rows.append([c.get_text(" ", strip=True) for c in komorki] + [bool(r.select("a[href$='.pdf']"))])
    return naglowek, rows


def data_wiersza(r: list) -> date | None:
    for c in r[:-1]:
        m = DATA.match(c) if isinstance(c, str) else None
        if m:
            g = m.groups()
            return date(int(g[0]), int(g[1]), int(g[2])) if g[0] else date(int(g[5]), MIESIACE.index(g[4]) + 1, int(g[3]))
    return None


def main():
    p = portfel.wczytaj(portfel.najnowszy_wyciag(ustawienia.wczytaj(DANE)["folder_wyciagow"]))
    symbole = [poz.ticker.rpartition(".")[0] for poz in p.pozycje if poz.ticker.endswith(".PL")]
    print(f"Spółki z GPW: {len(symbole)} ({', '.join(symbole)})\n")
    granica = date.today() - timedelta(days=183)
    for serwis, (host, wzor) in SERWISY.items():
        rb = roboty(host)
        print(f"== {serwis}")
        for s in symbole:
            url = host + wzor.format(s=s)
            if not rb.can_fetch(PRZEGLADARKA["User-Agent"], url):
                print(f"  {s:5} robots.txt zabrania")
                continue
            t0 = time.time()
            r = httpx.get(url, headers=PRZEGLADARKA, timeout=25, follow_redirects=True)
            naglowek, rows = wiersze(r.text) if r.status_code == 200 else ([], [])
            daty = [d for d in map(data_wiersza, rows) if d]
            print(f"  {s:5} HTTP {r.status_code} {time.time() - t0:4.1f} s · rekomendacji {len(rows):3} · z 6 mies. "
                  f"{sum(d >= granica for d in daty):2} · najnowsza {max(daty) if daty else '–'} · z plikiem {sum(x[-1] for x in rows):3}"
                  f"{'' if str(r.url).endswith(wzor.format(s=s)) else ' · przekierowanie ' + str(r.url)[:70]}")
            time.sleep(1)
        print(f"  kolumny: {' | '.join(naglowek)}\n")


if __name__ == "__main__":
    main()
