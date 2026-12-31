"""Okna terminala z dziennikiem aplikacji (D135): monitoring na żywo przy starcie i logi z Ustawień.
Osobny proces, który tylko czyta dane/dziennik.log; zamknięcie okna nie dotyka aplikacji."""
import argparse
import ctypes
import re
import subprocess
import sys
import time
from pathlib import Path

CO_ILE = 0.5  # s
_POCZATEK = re.compile(r"^\d{4}-\d\d-\d\d (\d\d:\d\d:\d\d),\d+ \[[^\]]*\] ")


def otworz(tytul: str, plik: Path, *opcje: str) -> None:
    # bez przekierowań i dziedziczenia uchwytów: exe czeka na zamknięcie strumieni aplikacji, a okno logów może zostać otwarte
    subprocess.Popen([sys.executable, __file__, tytul, str(plik), *opcje], creationflags=subprocess.CREATE_NEW_CONSOLE)


def monitoring(plik: Path, pid: int) -> None:
    """Zdarzenia od teraz do końca procesu `pid`."""
    otworz("Skaner giełdowy – monitoring", plik, "--od", str(plik.stat().st_size if plik.exists() else 0), "--pid", str(pid))


def logi(plik: Path) -> None:
    """Cały zapisany dziennik i dalsze wpisy na bieżąco."""
    otworz("Skaner giełdowy – logi", plik)


def _poprzedni(plik: Path) -> Path:
    return plik.with_name(plik.name + ".1")  # nazwa z RotatingFileHandler


def _czytaj(plik: Path, od: int) -> tuple[str, int]:
    """Pełne wiersze od pozycji `od` i nowa pozycja; niedokończony wiersz zostaje na następny odczyt."""
    try:
        with plik.open("rb") as f:
            f.seek(od)
            dane = f.read()
    except OSError:  # jeszcze nie ma pliku albo trwa jego zamiana
        return "", od
    dane = dane[:dane.rfind(b"\n") + 1]
    return dane.decode("utf-8", "replace").replace("\r\n", "\n"), od + len(dane)


def nowe(plik: Path, od: int) -> tuple[str, int]:
    """Wpisy od pozycji `od`; plik krótszy niż `od` został zamieniony na nowy, więc najpierw koniec poprzedniego."""
    if plik.exists() and plik.stat().st_size < od:
        koniec, _ = _czytaj(_poprzedni(plik), od)
        poczatek, od = _czytaj(plik, 0)
        return koniec + poczatek, od
    return _czytaj(plik, od)


def skroc(tekst: str) -> str:
    """Monitoring: sama godzina, bez daty i wersji."""
    return "\n".join(_POCZATEK.sub(r"\1 ", w) for w in tekst.split("\n"))


def _czekaj_na(pid: int):
    """Funkcja czekająca CO_ILE s; False, gdy proces `pid` się skończył."""
    k32 = ctypes.WinDLL("kernel32")
    k32.OpenProcess.restype = ctypes.c_void_p
    k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    uchwyt = k32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    return lambda: bool(uchwyt) and k32.WaitForSingleObject(uchwyt, int(CO_ILE * 1000)) == 0x102  # WAIT_TIMEOUT


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("tytul")
    parser.add_argument("plik", type=Path)
    parser.add_argument("--od", type=int, help="pozycja w pliku; bez niej cały dziennik")
    parser.add_argument("--pid", type=int, help="okno zamyka się z tym procesem")
    a = parser.parse_args()
    ctypes.windll.kernel32.SetConsoleTitleW(a.tytul)
    czekaj = _czekaj_na(a.pid) if a.pid else lambda: time.sleep(CO_ILE) or True
    od = a.od or 0
    if a.od is None:
        print(_czytaj(_poprzedni(a.plik), 0)[0], end="")
        if not a.plik.exists():
            print("Brak wpisów w dzienniku.", flush=True)
    try:
        while True:
            tekst, od = nowe(a.plik, od)
            if tekst:
                print(skroc(tekst) if a.pid else tekst, end="", flush=True)
            if not czekaj():
                return
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
