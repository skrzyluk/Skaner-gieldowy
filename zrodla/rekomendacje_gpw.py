"""Rekomendacje biur maklerskich dla spółek z GPW (D80, D81; pomiary P14, P15).

Bankier.pl – pełna historia rekomendacji spółki (strona spółki). Strefa Inwestorów – lista rekomendacji z 12 miesięcy
dla wszystkich spółek z plikiem PDF raportu; skaner dopisuje z niej tylko link do raportu (plików nie pobiera).
Wychodzi tylko symbol spółki. Uczciwy User-Agent (D35).
"""
import re
from datetime import date

import httpx
from bs4 import BeautifulSoup

BANKIER = "Bankier.pl"
STREFA = "Strefa Inwestorów"
NAGLOWEK = {"User-Agent": "SkanerGieldowy"}
URL_BANKIER = "https://www.bankier.pl/gielda/notowania/akcje/{symbol}/rekomendacje"
URL_STREFA = "https://strefainwestorow.pl/rekomendacje/lista-rekomendacji/wszystkie"
DNI_DOPASOWANIA = 10  # Strefa podaje datę publikacji, Bankier.pl datę wydania – kilka dni różnicy (P15)


def _kwota(x: str) -> float | None:
    x = re.sub(r"[^\d,.\-]", "", x.replace("\xa0", "")).replace(",", ".")
    try:
        return float(x)
    except ValueError:
        return None


def _data(x: str) -> str | None:
    """'2026-12-07' albo '07-12-2026' -> '2026-12-07'."""
    if m := re.match(r"(\d{4})-(\d\d)-(\d\d)", x):
        return m.group(0)
    if m := re.match(r"(\d\d)-(\d\d)-(\d{4})", x):
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    return None


def _tabela(s: BeautifulSoup, wybor: str, kolumna: str):
    """Tabela z kolumną o danej nazwie i mapa nazwa kolumny -> indeks."""
    for t in s.select(wybor):
        naglowki = [th.get_text(" ", strip=True) for th in t.find_all("th")]
        if any(n.startswith(kolumna) for n in naglowki):
            return t, {n: i for i, n in enumerate(naglowki)}
    return None, {}


def _kol(mapa: dict, poczatek: str) -> int:
    return next(i for n, i in mapa.items() if n.startswith(poczatek))


def z_bankiera(html: str) -> list[dict]:
    t, m = _tabela(BeautifulSoup(html, "html.parser"), "table", "Charakter")
    if t is None:
        return []
    k = {"data": _kol(m, "Data"), "ocena": _kol(m, "Charakter"), "cel": _kol(m, "Cena docelowa"),
         "kurs": _kol(m, "Cena w dn"), "inst": _kol(m, "Instytucja")}
    wynik, widziane = [], set()
    for tr in t.find_all("tr"):
        c = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        if len(c) <= max(k.values()) or not (d := _data(c[k["data"]])):
            continue
        r = {"data": d, "ocena": c[k["ocena"]], "cel": _kwota(c[k["cel"]]), "kurs_wydania": _kwota(c[k["kurs"]]),
             "instytucja": c[k["inst"]] or None, "raport": None, "raport_data": None}
        klucz = (d, r["ocena"].lower(), r["cel"])  # Bankier.pl podaje czasem jedną rekomendację pod dwoma podmiotami grupy
        if klucz not in widziane:
            widziane.add(klucz)
            wynik.append(r)
    return sorted(wynik, key=lambda r: r["data"], reverse=True)


def ze_strefy(html: str) -> dict[str, list[dict]]:
    """Symbol GPW -> [{data, cel, plik}] z listy rekomendacji z 12 miesięcy."""
    t, m = _tabela(BeautifulSoup(html, "html.parser"), "table.table-recommendations-desktop", "Spółka")
    if t is None:
        return {}
    k = {"spolka": _kol(m, "Spółka"), "cel": _kol(m, "Cena docelowa"), "data": _kol(m, "Data")}
    wynik: dict[str, list[dict]] = {}
    for tr in t.find_all("tr"):
        c = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        a = tr.select_one("a[href*='/attachments/']")
        if len(c) <= max(k.values()) or not a or not (s := re.search(r"\(([A-Z0-9]+)\)\s*$", c[k["spolka"]])):
            continue
        plik = a["href"]
        if plik.startswith("/"):
            plik = "https://strefainwestorow.pl" + plik
        if not plik.startswith("https://strefainwestorow.pl/") or not (d := _data(c[k["data"]])):
            continue
        wynik.setdefault(s.group(1), []).append({"data": d, "cel": _kwota(c[k["cel"]]), "plik": plik})
    return wynik


def polacz(rekomendacje: list[dict], raporty: list[dict]) -> list[dict]:
    """Link do raportu ze Strefy przy rekomendacji z Bankier.pl: ten sam cel, data w ciągu DNI_DOPASOWANIA dni."""
    def dni(a: str, b: str) -> int:
        return abs((date.fromisoformat(a) - date.fromisoformat(b)).days)
    for r in rekomendacje:
        pasujace = [x for x in raporty if r["cel"] is not None and x["cel"] is not None and abs(x["cel"] - r["cel"]) < 0.005
                    and dni(x["data"], r["data"]) <= DNI_DOPASOWANIA]
        if pasujace:
            x = min(pasujace, key=lambda x: dni(x["data"], r["data"]))
            r["raport"], r["raport_data"] = x["plik"], x["data"]
    return rekomendacje


def bankier(symbol: str) -> list[dict]:
    r = httpx.get(URL_BANKIER.format(symbol=symbol), headers=NAGLOWEK, timeout=20, follow_redirects=True)
    r.raise_for_status()
    return z_bankiera(r.text)


def strefa() -> dict[str, list[dict]]:
    r = httpx.get(URL_STREFA, headers=NAGLOWEK, timeout=30, follow_redirects=True)
    r.raise_for_status()
    return ze_strefy(r.text)
