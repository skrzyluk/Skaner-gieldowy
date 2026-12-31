"""Odświeżanie kursów w tle: co 5 min instrumenty w sesji (D84: kryptowaluty całą dobę), wszystkie co 30 min
i na żądanie.
Kontrola bazy źródeł (D50): każdy aktywny serwis raz w tygodniu."""
import threading
import time
from datetime import datetime, timezone

import dziennik
import gieldy
import tickery
import ustawienia
from baza import Baza
from zrodla import wiadomosci, yahoo

CO_ILE_W_SESJI = 5 * 60
CO_ILE_POZA_SESJA = 30 * 60


class Odswiezacz:
    def __init__(self, baza: Baza, tickery_portfela, pobierz=yahoo.kursy):
        self.baza = baza
        self.tickery_portfela = tickery_portfela  # () -> list[str] symboli XTB
        self.pobierz = pobierz
        self.ostatnie: float | None = None  # koniec ostatniego odświeżenia
        self.ostatnie_pelne: float | None = None  # koniec ostatniego odświeżenia wszystkich instrumentów
        self.trwa = False
        self._budzik = threading.Event()
        self._blokada = threading.Lock()

    def odswiez(self, tylko_w_sesji: bool = False) -> None:
        if not self._blokada.acquire(blocking=False):
            return  # już trwa
        self.trwa = True
        try:
            symbole, chwila = {}, datetime.now(timezone.utc)
            for t in self.tickery_portfela():
                if tylko_w_sesji and not gieldy.w_sesji_xtb(t.rpartition(".")[2], chwila):
                    continue  # poza sesją kurs się nie zmienia; pełne odświeżenie co 30 min
                try:
                    y = tickery.yahoo(t)
                except ValueError:
                    continue  # D61: giełda nieobsługiwana – jawny stan w /api/stan, reszta portfela się odświeża
                if y:
                    symbole[y] = t
                else:
                    self.baza.zapisz(t, yahoo.ZRODLO, None, "brak symbolu w Yahoo (mapowanie.json)")
            od, udane = time.monotonic(), 0
            if symbole:
                dziennik.wpis("KURSY", f"odświeżanie, symbole: {len(symbole)}")
            for y, wynik in self.pobierz(list(symbole)).items():
                udane += bool(wynik) and not isinstance(wynik, Exception)
                if isinstance(wynik, Exception):
                    self.baza.zapisz(symbole[y], yahoo.ZRODLO, None, opis_kursu(wynik))
                else:
                    self.baza.zapisz(symbole[y], yahoo.ZRODLO, wynik, None if wynik else "Yahoo nie podało ceny")
            if symbole:
                dziennik.wpis("KURSY", f"gotowe: {udane} z {len(symbole)}", od)
            self.ostatnie = time.time()
            if not tylko_w_sesji:
                self.ostatnie_pelne = self.ostatnie
        finally:
            self.trwa = False
            self._blokada.release()

    def teraz(self) -> None:
        self._budzik.set()

    def _odstep(self) -> int:
        teraz = datetime.now(timezone.utc)
        sesja = any(gieldy.w_sesji_xtb(p, teraz) for p in {t.rpartition(".")[2] for t in self.tickery_portfela()})
        return CO_ILE_W_SESJI if sesja else CO_ILE_POZA_SESJA

    def _petla(self) -> None:
        pelne = True
        while True:
            try:
                self.odswiez(tylko_w_sesji=not pelne)
            except Exception as e:  # noqa: BLE001 - np. brak wyciągu; pętla ma żyć dalej
                dziennik.zapisz("Odświeżanie kursów", e)
            try:
                odstep = self._odstep()
            except Exception:  # noqa: BLE001 - bez portfela nie wiemy, które giełdy; czekamy dłużej
                odstep = CO_ILE_POZA_SESJA
            na_zadanie = self._budzik.wait(odstep)
            self._budzik.clear()
            pelne = na_zadanie or time.time() - (self.ostatnie_pelne or 0) >= CO_ILE_POZA_SESJA

    def start(self) -> None:
        threading.Thread(target=self._petla, name="odswiezanie", daemon=True).start()


KONTROLA_CO = 7 * 86400       # D50: każdy serwis raz w tygodniu
NIEUDANE_DO_ARCHIWUM = 3      # nieudane kontrole z rzędu
CISZA_DO_ARCHIWUM = 60 * 86400  # brak nowych wpisów


def opis_kursu(e: Exception) -> str:
    """Błąd kursu do bazy: typ wyjątku, a źródło wyłączone w Ustawieniach (D30) - jawnie."""
    return ustawienia.WYLACZONE if str(e) == ustawienia.WYLACZONE else f"błąd: {type(e).__name__}"


def opis_bledu(e: Exception) -> str:
    """Krótki powód do komunikatu „Brak danych z …”: wyłączone źródło (D30), kod HTTP albo typ wyjątku."""
    if str(e) == ustawienia.WYLACZONE:
        return ustawienia.WYLACZONE
    odp = getattr(e, "response", None)
    return f"HTTP {odp.status_code}" if odp is not None and hasattr(odp, "status_code") else type(e).__name__


class KontrolaZrodel:
    """Raz w tygodniu sprawdza każdy aktywny, bezpłatny serwis: czy kanał działa i jak świeży jest najnowszy wpis.
    Po 3 nieudanych kontrolach z rzędu albo 60 dniach bez wpisów serwis trafia do archiwum (z powodem, do przywrócenia)."""

    def __init__(self, baza: Baza, czasy_wpisow=wiadomosci.czasy_wpisow, opisz=None):
        self.baza, self.czasy_wpisow, self.opisz = baza, czasy_wpisow, opisz
        self.ostatnia: int | None = None  # koniec ostatniego przebiegu
        self._opisuje = threading.Lock()

    def uzupelnij_opisy(self, paczka: int = 40) -> int:
        """Krótkie opisy serwisów bez opisu (Haiku z siecią), paczkami; zwraca liczbę zapisanych."""
        if not self.opisz or not self._opisuje.acquire(blocking=False):
            return 0
        try:
            ile = 0
            while braki := [(s["nazwa"], s["adres"], s["branze"]) for s in self.baza.serwisy() if not s.get("opis")][:paczka]:
                opisy = self.opisz(braki)
                self.baza.zapisz_opisy(opisy)
                ile += len(opisy)
                if len(opisy) < len(braki):  # model pominął część - ponowi przy następnym przebiegu
                    break
            return ile
        finally:
            self._opisuje.release()

    def opisz_w_tle(self) -> None:
        threading.Thread(target=self._opisz_bezpiecznie, name="opisy-zrodel", daemon=True).start()

    def _opisz_bezpiecznie(self) -> None:
        try:
            self.uzupelnij_opisy()
        except Exception as e:  # noqa: BLE001 - brak opisu to jawny stan „–”, nie awaria
            dziennik.zapisz("Opisy bazy źródeł", e)

    def kontroluj(self, teraz: int | None = None) -> int:
        """Sprawdza serwisy, którym minął tydzień od kontroli; zwraca ich liczbę."""
        teraz = teraz or int(time.time())
        ile, od = 0, time.monotonic()
        if "portale" in ustawienia.wylaczone():  # D30: wyłączone źródło nie jest odpytywane
            return 0
        for s in self.baza.serwisy():
            if s["stan"] != "aktywny" or s["platny"] or (s["kontrola"] and teraz - s["kontrola"] < KONTROLA_CO):
                continue
            try:
                czasy = self.czasy_wpisow(s["adres"], s["html"])
                blad = None if czasy else "brak wpisów"
            except Exception as e:  # noqa: BLE001 - wynik kontroli, nie awaria
                czasy, blad = [], opis_bledu(e)
            ostatni = max((c for c in czasy if c), default=s["ostatni_wpis"])
            nieudane = s["nieudane"] + 1 if blad else 0
            if nieudane >= NIEUDANE_DO_ARCHIWUM:
                archiwum = f"{nieudane} nieudane kontrole z rzędu ({blad})"
            elif not blad and ostatni and teraz - ostatni > CISZA_DO_ARCHIWUM:
                archiwum = f"brak nowych wpisów od {(teraz - ostatni) // 86400} dni"
            else:
                archiwum = None
            self.baza.zapisz_kontrole(s["id"], teraz, blad, nieudane, ostatni, archiwum)
            ile += 1
        self.ostatnia = int(time.time())
        if ile:
            dziennik.wpis("ŹRÓDŁO", f"kontrola bazy źródeł, serwisy: {ile}", od)
        return ile

    def _petla(self) -> None:
        time.sleep(120)  # po starcie najpierw kursy i strona spółki
        while True:
            try:
                self.kontroluj()
            except Exception as e:  # noqa: BLE001 - pętla ma żyć dalej
                dziennik.zapisz("Kontrola bazy źródeł", e)
            self._opisz_bezpiecznie()
            time.sleep(6 * 3600)

    def start(self) -> None:
        threading.Thread(target=self._petla, name="kontrola-zrodel", daemon=True).start()
