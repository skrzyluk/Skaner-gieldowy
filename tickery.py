"""Mapowanie symboli XTB (przykładowy ticker.US, przykładowy ticker.PL) na symbole serwisów danych. Wyjątki: mapowanie.json."""
import json
import re
from pathlib import Path

# przyrostek XTB -> (przyrostek Yahoo, kod kraju); przyrostki XTB ze specyfikacji
# instrumentów XTB (rynek zorganizowany, 12.2024), przyrostki Yahoo z pomiaru P5 (ANALIZA 4.3, D61)
GIELDY = {
    "US": ("", "US"),
    "PL": (".WA", "PL"),
    "FR": (".PA", "FR"),
    "UK": (".L", "GB"),
    "DE": (".DE", "DE"),
    "NL": (".AS", "NL"),
    "ES": (".MC", "ES"),
    "IT": (".MI", "IT"),
    "CH": (".SW", "CH"),
    "DK": (".CO", "DK"),
    "SE": (".ST", "SE"),
    "NO": (".OL", "NO"),
    "FI": (".HE", "FI"),
    "BE": (".BR", "BE"),
    "PT": (".LS", "PT"),
    "CZ": (".PR", "CZ"),
}
KLASY_AKCJI = {"DK", "SE"}  # XTB: VOLVB.SE, Yahoo: VOLV-B.ST

# D84: kryptowaluty (w USD – Yahoo nie podaje ich w PLN) i pary walut jako pseudo-giełdy skanera, stała lista (P17).
# Poza GIELDY: Konkurencja i mapa portfela liczą tylko prawdziwe giełdy.
RYNKI = {"KR": "-USD", "FX": "=X"}  # przyrostek -> przyrostek Yahoo
# symbol -> (nazwa, zapytanie Google News EN, zapytanie Google News PL albo None – pomiar P17: „EUR/USD” po polsku 0 wyników)
INSTRUMENTY = {
    "BTC.KR": ("Bitcoin", '"Bitcoin"', '"Bitcoin"'),
    "ETH.KR": ("Ethereum", '"Ethereum"', '"Ethereum"'),
    "SOL.KR": ("Solana", '"Solana" crypto', '"Solana" kryptowaluta'),
    "XRP.KR": ("XRP", '"XRP" crypto', '"XRP" kryptowaluta'),
    "BNB.KR": ("BNB", '"BNB" crypto', '"BNB" kryptowaluta'),
    "DOGE.KR": ("Dogecoin", '"Dogecoin"', '"Dogecoin"'),
    "ADA.KR": ("Cardano", '"Cardano" crypto', '"Cardano" kryptowaluta'),
    "EURUSD.FX": ("euro / dolar", '"EUR/USD"', None),
    "GBPUSD.FX": ("funt / dolar", '"GBP/USD"', None),
    "USDJPY.FX": ("dolar / jen", '"USD/JPY"', '"USD/JPY" OR "kurs jena"'),
    "USDCHF.FX": ("dolar / frank", '"USD/CHF"', None),
    "EURPLN.FX": ("euro / złoty", '"EUR/PLN"', '"EUR/PLN" OR "kurs euro"'),
    "USDPLN.FX": ("dolar / złoty", '"USD/PLN"', '"USD/PLN" OR "kurs dolara"'),
    "CHFPLN.FX": ("frank / złoty", '"CHF/PLN"', '"CHF/PLN" OR "kurs franka"'),
    "GBPPLN.FX": ("funt / złoty", '"GBP/PLN"', '"GBP/PLN" OR "kurs funta"'),
}


def rynek(ticker: str) -> str | None:
    """Przyrostek pseudo-giełdy (KR, FX) dla instrumentu z listy D84; None dla spółek i ETF."""
    return ticker.rpartition(".")[2] if ticker in INSTRUMENTY else None

_PLIK_WYJATKOW = Path(__file__).with_name("mapowanie.json")


def _wyjatki() -> dict:
    if _PLIK_WYJATKOW.exists():
        return json.loads(_PLIK_WYJATKOW.read_text(encoding="utf-8"))
    return {}


def rozbij(ticker_xtb: str) -> tuple[str, str]:
    symbol, _, gielda = ticker_xtb.rpartition(".")
    if not symbol or (gielda not in GIELDY and ticker_xtb not in INSTRUMENTY):
        raise ValueError(f"Nieznana giełda w symbolu XTB: {ticker_xtb}")
    return symbol, gielda


def kraj(ticker_xtb: str) -> str:
    return GIELDY[rozbij(ticker_xtb)[1]][1]


def yahoo(ticker_xtb: str) -> str | None:
    wyjatek = _wyjatki().get(ticker_xtb, {})
    if "yahoo" in wyjatek:
        return wyjatek["yahoo"]  # None = brak notowań w Yahoo
    symbol, gielda = rozbij(ticker_xtb)
    if gielda in RYNKI:
        return symbol + RYNKI[gielda]  # BTC -> BTC-USD, EURPLN -> EURPLN=X
    if gielda == "ES":
        symbol = re.sub(r"(?<=\D)\d$", "", symbol)  # SAN1 -> SAN
    elif gielda in KLASY_AKCJI and "." not in symbol and len(symbol) > 3 and symbol[-1] in "AB":
        symbol = symbol[:-1] + "-" + symbol[-1]  # VOLVB -> VOLV-B; wyjątki (ALFA, GMAB…) w mapowanie.json
    return symbol.replace(".", "-") + GIELDY[gielda][0]  # BRK.B -> BRK-B


# giełdy Yahoo (pole exchange) bez przyrostka w symbolu = USA
GIELDY_USA_YAHOO = {"NMS", "NYQ", "NGM", "NCM", "ASE", "PCX", "BTS", "PNK", "OQB", "OQX", "NAS"}


def z_yahoo(symbol: str, gielda_yahoo: str | None = None) -> str | None:
    """Symbol Yahoo -> symbol w formacie XTB (CDR.WA -> CDR.PL); None dla giełd, których skaner nie obsługuje."""
    for xtb, (przyrostek, _) in GIELDY.items():
        if przyrostek and symbol.endswith(przyrostek):
            s = symbol[: -len(przyrostek)]
            return (s.replace("-", "") if xtb in KLASY_AKCJI else s.replace("-", ".")) + "." + xtb
    if "." not in symbol and gielda_yahoo in GIELDY_USA_YAHOO:
        return symbol.replace("-", ".") + ".US"
    return None


def usa(ticker_xtb: str) -> str | None:
    """Symbol dla serwisów obejmujących tylko USA (Finnhub, FMP darmowe, SEC EDGAR); None dla innych giełd."""
    wyjatek = _wyjatki().get(ticker_xtb, {})
    if "usa" in wyjatek:
        return wyjatek["usa"]
    symbol, gielda = rozbij(ticker_xtb)
    return symbol.replace(".", "-") if gielda == "US" else None
