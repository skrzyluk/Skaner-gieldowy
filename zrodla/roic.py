"""ROIC.ai: zapis rozmowy o wynikach spółki z USA (D123, pomiar P29). Plan darmowy: 2 ostatnie rozmowy spółki, 5 zapytań na minutę,
tekst nie zawsze z oznaczeniem mówców. Klucz z Ustawień (DPAPI, D8) albo ze zmiennej ROIC_KEY; tylko w nagłówku, nigdy w adresie."""
import time
from datetime import date

import httpx

import ustawienia

ZRODLO = "ROIC.ai"
ADRES = "https://api.roic.ai/v3.0.0"
GIELDY = ("NASDAQ", "NYSE", "AMEX", "OTC")
DNI_OD_RAPORTU = 3  # komunikat bywa dzień przed rozmową; w P29 daty były te same
MAX_ZNAKOW = 200_000  # P29: 41–60 tys. znaków


def rozmowa(symbol_usa: str | None, data_raportu: str | None) -> dict | None:
    """Symbol z tickery.usa i data komunikatu o wynikach (RRRR-MM-DD) -> {tytul, tekst}; None, gdy ROIC nie ma tej rozmowy."""
    k = ustawienia.klucz("roic")[0]
    if not k:
        raise LookupError("brak klucza ROIC.ai – wpisz go w Ustawieniach")
    if not symbol_usa or not data_raportu:
        return None
    symbol, dzien = symbol_usa.replace("-", "."), date.fromisoformat(data_raportu)
    with httpx.Client(headers={"Authorization": f"Bearer {k}"}, timeout=30) as klient:
        def get(sciezka: str, **param) -> dict:
            r = klient.get(f"{ADRES}/{sciezka}", params=param)
            if r.status_code == 429:  # zadanie działa w tle: poczekaj raz na nową minutę limitu
                time.sleep(min(int(r.headers.get("Retry-After") or 60), 60) + 1)
                r = klient.get(f"{ADRES}/{sciezka}", params=param)
            if r.status_code in (401, 403):
                raise LookupError("ROIC.ai odrzucił klucz – sprawdź go w Ustawieniach")
            if r.status_code == 429:
                raise LookupError("limit zapytań ROIC.ai – spróbuj za minutę")
            r.raise_for_status()
            return r.json()

        znane = {t["symbol"] for t in get("tickers/search", query=symbol, search_by="symbol", limit=50).get("data", [])}
        notowanie = next((s for g in GIELDY if (s := f"{g}:{symbol}") in znane), None)
        if not notowanie:
            return None
        pasujace = []
        for z in get("company-events", identifier=notowanie, content="transcript", limit=5).get("data", []):
            surowy = next((t["id"] for t in z.get("transcripts") or [] if t["type"] == "raw"), None)  # redagowany: plan płatny
            if surowy and z.get("release_date"):
                pasujace.append((abs((date.fromisoformat(z["release_date"]) - dzien).days), surowy, z))
        if not pasujace or min(pasujace, key=lambda p: p[0])[0] > DNI_OD_RAPORTU:
            return None
        _, nr, z = min(pasujace, key=lambda p: p[0])
        tekst = (get(f"documents/transcripts/{nr}/raw").get("text") or "").strip()
    if not tekst:
        return None
    okres = f"Q{z['fiscal_quarter']} {z['fiscal_year']}, " if z.get("fiscal_quarter") and z.get("fiscal_year") else ""
    return {"tytul": f"{okres}{z['release_date']}", "tekst": tekst[:MAX_ZNAKOW]}
