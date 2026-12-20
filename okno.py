"""Okno aplikacji: pywebview z silnikiem Edge (WebView2), wzorem CzatAI. Zamknięcie okna kończy aplikację.
Bez WebView2 - przeglądarka (pywebview przeszedłby na Internet Explorera, w którym interfejs nie działa)."""
import ctypes
import threading
import time
import winreg
from pathlib import Path

# identyfikator WebView2 Runtime (Evergreen) w Edge Update
_WEBVIEW2 = r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"


def webview2_zainstalowany() -> bool:
    for galaz, klucz in ((winreg.HKEY_LOCAL_MACHINE, _WEBVIEW2),
                         (winreg.HKEY_CURRENT_USER, _WEBVIEW2.replace("WOW6432Node\\", ""))):
        try:
            with winreg.OpenKey(galaz, klucz) as k:
                if winreg.QueryValueEx(k, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            continue
    return False


def dostepne() -> bool:
    try:
        import webview  # noqa: F401
    except ImportError:
        return False
    return webview2_zainstalowany()


class Api:
    """Funkcje okna dostępne w interfejsie jako window.pywebview.api (tylko w oknie aplikacji, nie w przeglądarce)."""

    def wybierz_folder(self) -> str | None:
        import webview
        wynik = webview.windows[0].create_file_dialog(webview.FileDialog.FOLDER)
        return wynik[0] if wynik else None


def uruchom(aplikacja, host: str, port: int, url: str, folder_danych: Path) -> None:
    """Serwer w tle, okno w wątku głównym; wraca po zamknięciu okna."""
    import uvicorn
    import webview

    serwer = uvicorn.Server(uvicorn.Config(aplikacja, host=host, port=port, log_level="warning"))
    watek = threading.Thread(target=serwer.run, name="serwer", daemon=True)
    watek.start()
    koniec = time.monotonic() + 30
    while not serwer.started and watek.is_alive() and time.monotonic() < koniec:
        time.sleep(0.1)
    if not serwer.started:
        raise RuntimeError("Serwer Skanera nie wystartował.")
    # własny identyfikator: bez niego pasek zadań pokazuje ikonę Pythona
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Skaner.gieldowy")
    webview.create_window("Skaner giełdowy", url, width=1600, height=960, min_size=(900, 600),
                          background_color="#121614", maximized=True, text_select=True, js_api=Api())
    # private_mode=False: localStorage (stan panelu i ustawienia widoku) zostaje między uruchomieniami
    webview.start(gui="edgechromium", private_mode=False, storage_path=str(folder_danych),
                  icon=str(Path(__file__).parent / "static" / "ikona.ico"))
    serwer.should_exit = True
    watek.join(timeout=15)
