"""Financial Modeling Prep (D18, D60): drugie źródło celu cenowego i wartość godziwa z modelu DCF, tylko spółki,
które obejmuje darmowy plan (P0: część spółek z USA). Klucz z Ustawień (DPAPI, D8) albo ze zmiennej FMP_KEY.
FMP przyjmuje klucz tylko w adresie, dlatego błąd zwraca wyłącznie kod HTTP, nigdy adres."""
import httpx

import ustawienia

ZRODLO = "FMP"


def _get(sciezka: str, symbol: str) -> list:
    k = ustawienia.klucz("fmp")[0]
    if not k:
        raise LookupError("brak klucza FMP – wpisz go w Ustawieniach")
    try:
        odp = httpx.get(f"https://financialmodelingprep.com/stable/{sciezka}", params={"symbol": symbol, "apikey": k}, timeout=15)
    except httpx.HTTPError as e:
        raise LookupError(f"błąd: {type(e).__name__}") from None  # bez adresu z kluczem
    if odp.status_code == 402:
        raise LookupError("plan darmowy FMP nie obejmuje tej spółki")
    if odp.status_code != 200:
        raise LookupError(f"FMP: HTTP {odp.status_code}")
    return odp.json() or []


def cel(symbol: str) -> dict:
    dane = _get("price-target-consensus", symbol)
    if not dane or dane[0].get("targetConsensus") is None:
        raise LookupError("FMP nie podał celu")
    d = dane[0]
    return {"sredni": d["targetConsensus"], "mediana": d.get("targetMedian"), "min": d.get("targetLow"), "max": d.get("targetHigh")}


def dcf(symbol: str) -> dict:
    """Wartość akcji z modelu DCF FMP (założenia FMP, skaner ich nie zmienia) i kurs, z którym FMP ją porównał."""
    dane = _get("discounted-cash-flow", symbol)
    if not dane or dane[0].get("dcf") is None:
        raise LookupError("FMP nie podał wartości DCF")
    d = dane[0]
    return {"dcf": d["dcf"], "kurs": d.get("Stock Price"), "data": d.get("date")}
