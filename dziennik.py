"""Dziennik w dane/dziennik.log: błędy (D130: czas, wersja, typ wyjątku i miejsce w kodzie) i praca aplikacji (D135).
Bez treści wyjątku: adres zapytania mógłby zawierać klucz API, a komunikat – dane z wyciągu. Z tego samego powodu wpisy o pracy nie podają spółek ani adresów."""
import logging
import sys
import threading
import time
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path

PLIK = "dziennik.log"
_log = logging.getLogger("skaner")


class Plik(RotatingFileHandler):
    def doRollover(self) -> None:
        try:
            super().doRollover()
        except PermissionError:  # okno podglądu właśnie czyta plik: wpis idzie do starego, zamiana przy następnym
            pass


def zapisz(co: str, e: BaseException) -> None:
    _log.error("%s: %s\n%s", co, type(e).__name__, "".join(traceback.format_tb(e.__traceback__)).rstrip())


def wpis(rodzaj: str, tresc: str, od: float | None = None) -> None:
    """Zdarzenie w pracy aplikacji; od = time.monotonic() z początku, do czasu trwania."""
    czas = "" if od is None else f"{time.monotonic() - od:.1f} s".replace(".", ",")
    _log.info("%s", f"{rodzaj:<8}{tresc:<42} {czas}".rstrip())


def start(folder: Path, wersja: str) -> None:
    """Zapis do pliku (najwyżej 2 × 1 MB) i przechwycenie błędów, których nikt nie obsłużył."""
    folder.mkdir(parents=True, exist_ok=True)
    plik = Plik(folder / PLIK, maxBytes=1_000_000, backupCount=1, encoding="utf-8", delay=True)
    plik.setFormatter(logging.Formatter(f"%(asctime)s [{wersja}] %(message)s"))
    _log.addHandler(plik)
    _log.setLevel(logging.INFO)

    def glowny(typ, e, slad):
        if not issubclass(typ, KeyboardInterrupt):
            zapisz("Aplikacja przerwana", e)
        sys.__excepthook__(typ, e, slad)

    def w_watku(a):
        if a.exc_value is not None and a.exc_type is not SystemExit:
            zapisz(f"Wątek {a.thread.name if a.thread else '?'}", a.exc_value)
        threading.__excepthook__(a)
    sys.excepthook, threading.excepthook = glowny, w_watku
