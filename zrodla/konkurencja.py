"""Konkurencja (D73, D74, pomiary P12 i P13 – ANALIZA 10): wyszukiwarka spółek Yahoo w branży spółki, USA i Europa.

Yahoo filtruje po branży i kraju giełdy, ale zwraca też obce akcje (SAP.WA na GPW) i kopie tej samej spółki na innych
giełdach (.F, .VI, .XC). Zostają tylko notowania główne – symbol z listy firm Damodarana (Capital IQ) przełożony na
symbol Yahoo (w USA bez rynku OTC). Yahoo sortuje po kapitalizacji w walucie lokalnej, więc każdy kraj osobno i kolejność po kapitalizacji
w USD. Tylko giełdy obsługiwane przez skaner (`tickery.GIELDY`) – każdą spółkę z listy da się otworzyć.
Do Yahoo wychodzi tylko nazwa branży i kod kraju."""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import yfinance as yf
from yfinance import EquityQuery

import tickery
from zrodla import damodaran
from zrodla.wycena import kurs_usd

ZRODLO = "Yahoo Finance (wyszukiwarka spółek, wskaźniki)"
NAJWYZEJ = 12
NA_KRAJ = 100  # P13: w USA i Niemczech pierwsze 25 wyników to kopie, ADR-y z OTC i akcje uprzywilejowane (Puma na 42. miejscu)
WALUTA_KAPITALIZACJI = {"GBp": "GBP", "ILA": "ILS", "ZAc": "ZAR"}  # kurs w pensach, kapitalizacja Yahoo w funtach (P12)
NAZWY_GIELD = {"US": "USA", "PL": "GPW", "FR": "Paryż", "UK": "Londyn", "DE": "Frankfurt", "NL": "Amsterdam", "ES": "Madryt",
               "IT": "Mediolan", "CH": "Szwajcaria", "DK": "Kopenhaga", "SE": "Sztokholm", "NO": "Oslo", "FI": "Helsinki",
               "BE": "Bruksela", "PT": "Lizbona", "CZ": "Praga"}
KRAJE = list(tickery.GIELDY)
# giełdy Capital IQ notowań głównych; bez OTC – tam są głównie małe spółki, których XTB nie oferuje
GIELDY_CIQ = {**damodaran.GIELDY, "US": tuple(g for g in damodaran.GIELDY["US"] if g != "OTCPK")}


def szukaj(branza: str, kraj: str) -> list[dict]:
    """Wyszukiwarka spółek Yahoo: branża i kraj giełdy (kod małymi literami), od największej kapitalizacji w walucie lokalnej."""
    q = EquityQuery("and", [EquityQuery("eq", ["industry", branza]), EquityQuery("eq", ["region", kraj])])
    return yf.screen(q, sortField="intradaymarketcap", sortAsc=False, size=NA_KRAJ).get("quotes", [])


def symbol_yahoo(symbol_ciq: str, gielda_xtb: str) -> str:
    """Symbol Capital IQ (lista Damodarana) -> Yahoo: „VOLV B” -> VOLV-B.ST, „BRK.B” -> BRK-B."""
    return symbol_ciq.replace(" ", "-").replace(".", "-") + tickery.GIELDY[gielda_xtb][0]


def notowania_glowne(firmy: list[list[str]]) -> set[str]:
    """Symbole Yahoo notowań głównych spółek z giełd obsługiwanych przez skaner."""
    gielda = {ciq: xtb for xtb in KRAJE for ciq in GIELDY_CIQ.get(xtb, ())}
    return {symbol_yahoo(f[2], gielda[f[1]]) for f in firmy if f[1] in gielda}


def branza_yahoo(info: dict) -> str:
    """Branża z Ticker.info w zapisie wyszukiwarki: „Software - Application” -> „Software—Application”."""
    b = info.get("industry")
    if not b:
        raise LookupError("Yahoo nie podaje branży spółki")
    return b.replace(" - ", "—")


def wybierz(symbol: str, gielda_xtb: str, wyniki: dict[str, list[dict]], glowne: set[str], fx) -> list[dict]:
    """Spółka i najwięksi konkurenci (najwyżej NAJWYZEJ) według kapitalizacji w USD: [{symbol, gielda, ticker}]."""
    sym_gielda = {}
    for xtb, lista in wyniki.items():
        for q in lista:
            if q.get("symbol") in glowne and q.get("marketCap") and q.get("currency"):
                usd = q["marketCap"] * fx(WALUTA_KAPITALIZACJI.get(q["currency"], q["currency"]))
                sym_gielda[q["symbol"]] = (usd, xtb, tickery.z_yahoo(q["symbol"], q.get("exchange")))
    kolejnosc = sorted(sym_gielda, key=lambda s: sym_gielda[s][0], reverse=True)[:NAJWYZEJ]
    if symbol not in kolejnosc:  # spółka bez wyniku wyszukiwarki albo spoza 12 największych – zawsze na liście
        kolejnosc = kolejnosc[:NAJWYZEJ - 1] + [symbol]
        kolejnosc.sort(key=lambda s: sym_gielda.get(s, (0,))[0], reverse=True)
    return [{"symbol": s, "gielda": NAZWY_GIELD[sym_gielda[s][1] if s in sym_gielda else gielda_xtb],
             "ticker": sym_gielda[s][2] if s in sym_gielda else None} for s in kolejnosc]


def konkurenci(folder: Path, symbol: str, gielda_xtb: str, szukaj_=szukaj, info=None, fx=kurs_usd) -> dict:
    """Lista konkurentów: {branza, spolki: [{symbol, gielda, ticker}]} albo LookupError z powodem.
    ticker None – spółka analizowana spoza wyników wyszukiwarki (ticker zna wywołujący)."""
    branza = branza_yahoo(info if info is not None else yf.Ticker(symbol).info)
    glowne, fx = notowania_glowne(damodaran._firmy(folder)), lru_cache(None)(fx)  # kurs waluty raz na listę
    with ThreadPoolExecutor(8) as pula:
        wyniki = dict(zip(KRAJE, pula.map(lambda x: _bezpiecznie(szukaj_, branza, tickery.GIELDY[x][1].lower()), KRAJE)))
    if all(w is None for w in wyniki.values()):
        raise LookupError("brak danych z wyszukiwarki spółek Yahoo")
    spolki = wybierz(symbol, gielda_xtb, {k: v for k, v in wyniki.items() if v}, glowne, fx)
    if len(spolki) < 2:
        raise LookupError(f"wyszukiwarka Yahoo nie znalazła innych spółek z branży {branza} w USA ani na giełdach europejskich")
    return {"branza": branza, "spolki": spolki}


def _bezpiecznie(f, *a):
    """Błąd jednego kraju to brak spółek z tego kraju, nie przerwanie całej listy."""
    try:
        return f(*a)
    except Exception:  # noqa: BLE001
        return None
