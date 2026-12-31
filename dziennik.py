"""Dziennik błędów w dane/dziennik.log (D130): czas, wersja, typ wyjątku i miejsce w kodzie.
Bez treści wyjątku: adres zapytania mógłby zawierać klucz API, a komunikat – dane z wyciągu."""
import logging
import sys
import threading
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path

_log = logging.getLogger("skaner")


def zapisz(co: str, e: BaseException) -> None:
    _log.error("%s: %s\n%s", co, type(e).__name__, "".join(traceback.format_tb(e.__traceback__)).rstrip())


def start(folder: Path, wersja: str) -> None:
    """Zapis do pliku (najwyżej 2 × 1 MB) i przechwycenie błędów, których nikt nie obsłużył."""
    folder.mkdir(parents=True, exist_ok=True)
    plik = RotatingFileHandler(folder / "dziennik.log", maxBytes=1_000_000, backupCount=1, encoding="utf-8", delay=True)
    plik.setFormatter(logging.Formatter(f"%(asctime)s [{wersja}] %(message)s"))
    _log.addHandler(plik)

    def glowny(typ, e, slad):
        if not issubclass(typ, KeyboardInterrupt):
            zapisz("Aplikacja przerwana", e)
        sys.__excepthook__(typ, e, slad)

    def w_watku(a):
        if a.exc_value is not None and a.exc_type is not SystemExit:
            zapisz(f"Wątek {a.thread.name if a.thread else '?'}", a.exc_value)
        threading.__excepthook__(a)
    sys.excepthook, threading.excepthook = glowny, w_watku
