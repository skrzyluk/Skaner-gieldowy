"""Portfel z wyciągu XTB (XLSX, arkusz Open Positions). Plik jest tylko czytany, nigdy kopiowany."""
import warnings
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

import openpyxl

ARKUSZ = "Open Positions"


@dataclass(frozen=True)
class Pozycja:
    ticker: str      # symbol XTB, np. przykładowy ticker.US, przykładowy ticker.PL
    nazwa: str
    kategoria: str   # STOCK albo ETF
    akcje: float | None = None  # D70: kolumna Volume wiersza zbiorczego; spółka obserwowana – None


@dataclass(frozen=True)
class Portfel:
    plik: Path
    stan_na: datetime | None
    pozycje: list[Pozycja]


def najnowszy_wyciag(folder: str | Path) -> Path:
    """Najnowszy *.xlsx w folderze; pomija pliki blokady LibreOffice/Excela."""
    pliki = [p for p in Path(folder).glob("*.xlsx") if not p.name.startswith((".~lock", "~$"))]
    if not pliki:
        raise FileNotFoundError(f"Brak wyciągów *.xlsx w folderze {folder}")
    return max(pliki, key=lambda p: p.stat().st_mtime)


def wczytaj(plik: str | Path) -> Portfel:
    plik = Path(plik)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # XTB zapisuje plik bez stylu domyślnego
        # bez read_only: w tym trybie wyciąg XTB zwraca tylko pierwszy wiersz
        wb = openpyxl.load_workbook(plik, data_only=True)
    try:
        if ARKUSZ not in wb.sheetnames:
            raise ValueError(f"W pliku {plik.name} nie ma arkusza {ARKUSZ!r}")
        return _czytaj_arkusz(plik, wb[ARKUSZ])
    finally:
        wb.close()


def _czytaj_arkusz(plik: Path, ws) -> Portfel:
    stan_na = None
    kolumny = None
    pozycje: dict[str, Pozycja] = {}
    for wiersz in ws.iter_rows(values_only=True):
        if not wiersz or wiersz[0] is None:
            continue
        if wiersz[0] == "Data as of report generated" and isinstance(wiersz[1], datetime):
            stan_na = wiersz[1]
        elif kolumny is None:
            if "Ticker" in wiersz and "Category" in wiersz:
                kolumny = {nazwa: i for i, nazwa in enumerate(wiersz) if nazwa}
        else:
            kategoria = wiersz[kolumny["Category"]]
            ticker = wiersz[kolumny["Ticker"]]
            # wiersz zbiorczy pozycji ma kategorię; pod nim są pojedyncze transakcje bez niej
            if kategoria and ticker:
                v = wiersz[kolumny["Volume"]] if "Volume" in kolumny else None
                akcje = float(v) if isinstance(v, (int, float)) else None
                if ticker not in pozycje:
                    pozycje[ticker] = Pozycja(ticker, str(wiersz[kolumny["Instrument/Position"]]), kategoria, akcje)
                elif akcje is not None:  # ta sama spółka w drugim produkcie (np. Investment Plans): akcje się sumują
                    p = pozycje[ticker]
                    pozycje[ticker] = replace(p, akcje=(p.akcje or 0) + akcje)
    if kolumny is None:
        raise ValueError(f"W arkuszu {ARKUSZ!r} pliku {plik.name} nie ma wiersza nagłówka z kolumnami Ticker i Category")
    return Portfel(plik, stan_na, list(pozycje.values()))
