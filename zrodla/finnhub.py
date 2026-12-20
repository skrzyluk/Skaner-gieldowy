"""Finnhub (tylko USA w planie darmowym). Klucz z Ustawień (DPAPI, D8) albo ze zmiennej FINNHUB_KEY.
Klucz nigdy nie trafia do komunikatów błędów ani logów - błąd zwraca tylko typ wyjątku."""
import httpx

import ustawienia

ZRODLO = "Finnhub"
ADRES = "https://finnhub.io/api/v1"


def klucz() -> str | None:
    return ustawienia.klucz("finnhub")[0]


def metryki(symbol: str) -> dict:
    """/stock/metric: wskaźniki spółki (m.in. epsGrowth5Y w procentach)."""
    return _get("stock/metric", symbol=symbol, metric="all").get("metric") or {}


def _get(sciezka: str, **param):
    k = klucz()
    if not k:
        raise LookupError("brak klucza Finnhub – wpisz go w Ustawieniach")
    odp = httpx.get(f"{ADRES}/{sciezka}", params=param, headers={"X-Finnhub-Token": k}, timeout=15)
    odp.raise_for_status()
    return odp.json()


def rekomendacje(symbol: str) -> list[dict]:
    """/stock/recommendation: trend rekomendacji w kolejnych miesiącach (okres = pierwszy dzień miesiąca), najnowsze 4."""
    return [{"okres": x["period"], **{k: x.get(k, 0) for k in ("strongBuy", "buy", "hold", "sell", "strongSell")}}
            for x in (_get("stock/recommendation", symbol=symbol) or [])[:4]]
