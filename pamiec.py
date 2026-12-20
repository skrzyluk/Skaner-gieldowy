"""Pamięć wyników ze źródeł (D111): wynik na czas ważności; wyjątek i wynik odrzucony przez `trzymaj` nie zostają."""
import threading
import time


class Pamiec:
    def __init__(self):
        self._zapisy: dict = {}  # klucz -> (czas pobrania, wynik)
        self._najdluzej = 0.0  # najdłuższa ważność, o jaką pytano: starsze zapisy znikają przy kolejnym zapisie
        self._blokada = threading.Lock()

    def pobierz(self, klucz, waznosc: float, funkcja, trzymaj=lambda wynik: True) -> tuple[float, object]:
        """(czas pobrania, wynik) z pamięci, gdy młodszy niż `waznosc` (s); inaczej funkcja(). Ujemna ważność: zawsze od nowa.
        Pobieranie poza blokadą, jak przed D111: dwa równoległe pobrania tego samego klucza są możliwe."""
        teraz = time.time()
        with self._blokada:
            self._najdluzej = max(self._najdluzej, waznosc)
            zapis = self._zapisy.get(klucz)
        if zapis and teraz - zapis[0] <= waznosc:
            return zapis
        wynik = funkcja()
        if trzymaj(wynik):
            with self._blokada:
                for k in [k for k, (czas, _) in self._zapisy.items() if teraz - czas > self._najdluzej]:
                    del self._zapisy[k]
                self._zapisy[klucz] = (teraz, wynik)
        return teraz, wynik

    def zapomnij(self, klucz=None) -> None:
        """Bez klucza: cała pamięć."""
        with self._blokada:
            if klucz is None:
                self._zapisy.clear()
            else:
                self._zapisy.pop(klucz, None)
