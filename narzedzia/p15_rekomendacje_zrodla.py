"""P15: dodatkowe polskie źródła rekomendacji dla GPW (prośba użytkownika 2026-12-09 przy akceptacji D80).

Porównuje z Bankier.pl (D80) dwa serwisy z czytelną tabelą: Strefa Inwestorów (lista zbiorcza z 12 miesięcy, z ISIN
i plikiem raportu) i money.pl (strona spółki po ISIN). Dla każdej spółki z GPW w portfelu: rekomendacje z 12 miesięcy
w każdym serwisie i te, których brakuje w drugim (dopasowanie po dacie ±3 dni i celu). Wychodzi tylko symbol albo ISIN.
Na ekran tylko symbole i rekomendacje – bez liczb z portfela.

Użycie:  .venv\\Scripts\\python.exe narzedzia\\p15_rekomendacje_zrodla.py
"""
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import portfel  # noqa: E402
import ustawienia  # noqa: E402
from zrodla.wiadomosci import PRZEGLADARKA  # noqa: E402

DANE = Path(__file__).resolve().parent.parent / "dane"
ISIN = re.compile(r"\bPL[A-Z0-9]{9}\d\b")


def pobierz(url: str) -> BeautifulSoup:
    r = httpx.get(url, headers=PRZEGLADARKA, timeout=30, follow_redirects=True)
    r.raise_for_status()
    time.sleep(1)
    return BeautifulSoup(r.text, "html.parser")


def kwota(x: str) -> float:
    return float(re.sub(r"[^\d,.\-]", "", x).replace(",", "."))


def data_pl(x: str) -> date:
    g = re.match(r"(\d{4})-(\d\d)-(\d\d)|(\d\d)-(\d\d)-(\d{4})", x).groups()
    return date(int(g[0]), int(g[1]), int(g[2])) if g[0] else date(int(g[5]), int(g[4]), int(g[3]))


def komorki(tr) -> list[str]:
    return [c.get_text(" ", strip=True) for c in tr.find_all("td")]


def bankier(symbol: str) -> tuple[list[tuple], str | None]:
    """Rekomendacje i ISIN spółki (ze strony Bankier.pl)."""
    s = pobierz(f"https://www.bankier.pl/gielda/notowania/akcje/{symbol}/rekomendacje")
    isin = ISIN.search(str(s))
    lista = [(data_pl(c[0]), c[1], kwota(c[3]), c[6], False) for c in map(komorki, s.select("table tr")) if len(c) >= 7]
    return lista, isin.group(0) if isin else None


def money(isin: str) -> list[tuple]:
    s = pobierz(f"https://www.money.pl/gielda/rekomendacje/?isin={isin}")
    return [(data_pl(c[1]), c[4], kwota(c[3]), c[5], False) for c in map(komorki, s.select("table tr")) if len(c) >= 6]


def strefa() -> dict[str, list[tuple]]:
    """ISIN -> rekomendacje z 12 miesięcy (jedna strona dla wszystkich spółek)."""
    s, wynik = pobierz("https://strefainwestorow.pl/rekomendacje/lista-rekomendacji/wszystkie"), {}
    for tr in s.select("table.table-recommendations-desktop tr"):
        c, a = komorki(tr), tr.select_one("a[href^='/notowania/spolki/']")
        if len(c) >= 8 and a:
            plik = bool(tr.select_one("a[href*='/attachments/']"))
            wynik.setdefault(a["href"].rsplit("/", 1)[1], []).append((data_pl(c[7]), c[1], kwota(c[3]), c[6], plik))
    return wynik


def jest(r: tuple, lista: list[tuple]) -> bool:
    return any(abs((r[0] - x[0]).days) <= 3 and abs(r[2] - x[2]) < 0.01 for x in lista)


def main():
    p = portfel.wczytaj(portfel.najnowszy_wyciag(ustawienia.wczytaj(DANE)["folder_wyciagow"]))
    symbole = [poz.ticker.rpartition(".")[0] for poz in p.pozycje if poz.ticker.endswith(".PL")]
    granica = date.today() - timedelta(days=365)
    st = strefa()
    print(f"Strefa Inwestorów: {sum(map(len, st.values()))} rekomendacji z 12 mies. dla {len(st)} spółek z GPW\n")
    for symbol in symbole:
        b, isin = bankier(symbol)
        mo, sf = (money(isin) if isin else []), st.get(isin, [])
        b12 = [r for r in b if r[0] >= granica]
        print(f"{symbol:4} ISIN {isin} · z 12 mies.: Bankier {len(b12)}, Strefa {len(sf)} (z plikiem {sum(r[4] for r in sf)}), "
              f"money.pl {len([r for r in mo if r[0] >= granica])} · money.pl = Bankier: "
              f"{sorted((r[0], r[2]) for r in mo) == sorted((r[0], r[2]) for r in b)}")
        for r in sf:
            if not jest(r, b):
                print(f"     tylko w Strefie: {r[0]} {r[1]} {r[2]:.2f} {r[3]}")
        for r in b12:
            if not jest(r, sf):
                print(f"     tylko w Bankier.pl: {r[0]} {r[1]} {r[2]:.2f} {r[3]}")


if __name__ == "__main__":
    main()
