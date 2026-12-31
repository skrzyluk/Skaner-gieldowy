"""Zadania w tle według klucza (D111): najwyżej jedno naraz na klucz, błąd zapamiętany z czasem – jawny stan w interfejsie."""
import threading
import time

import dziennik


class Zadania:
    def __init__(self, nazwa: str, opis_bledu=lambda e: type(e).__name__):
        self.nazwa, self._opis = nazwa, opis_bledu
        self._w_toku: dict = {}  # klucz -> wartość pokazywana w interfejsie (np. sposób szukania, model)
        self._bledy: dict = {}  # klucz -> (opis błędu, czas)
        self._blokada = threading.Lock()

    def start(self, klucz, funkcja, *args, wartosc=True) -> bool:
        """Uruchamia funkcja(*args) w wątku; False, gdy zadanie z tym kluczem już trwa."""
        with self._blokada:
            if klucz in self._w_toku:
                return False
            self._w_toku[klucz] = wartosc
        threading.Thread(target=self._pracuj, args=(klucz, funkcja, args), name=self.nazwa, daemon=True).start()
        return True

    def _pracuj(self, klucz, funkcja, args) -> None:
        od = time.monotonic()
        dziennik.wpis("ZADANIE", f"{self.nazwa}: start")
        try:
            funkcja(*args)
            self._bledy.pop(klucz, None)
            dziennik.wpis("ZADANIE", f"{self.nazwa}: gotowe", od)
        except Exception as e:  # noqa: BLE001 - jawny stan w interfejsie; wcześniejszy wynik zostaje
            self._bledy[klucz] = (self._opis(e), time.time())
            dziennik.zapisz(f"Zadanie {self.nazwa}", e)
        finally:
            with self._blokada:
                self._w_toku.pop(klucz, None)

    def w_toku(self) -> dict:
        with self._blokada:
            return dict(self._w_toku)

    def blad(self, klucz, przerwa: float | None = None) -> str | None:
        """Opis ostatniego błędu; None, gdy go nie ma albo jest starszy niż przerwa (s)."""
        b = self._bledy.get(klucz)
        if not b or (przerwa is not None and time.time() - b[1] > przerwa):
            return None
        return b[0]

    def bledy(self) -> dict:
        return dict(self._bledy)

    def zapomnij_blad(self, klucz) -> None:
        self._bledy.pop(klucz, None)
