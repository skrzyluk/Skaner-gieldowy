"""Stałe i funkcje bez stanu aplikacji, wspólne dla modułów tras (D111)."""
import calendar
import math
import re
import time
import unicodedata
from datetime import date, datetime, timezone

from fastapi import HTTPException

import gieldy
import tickery
import ustawienia as ustawienia_
from zrodla import tresc as tresc_


WZOR_TICKERA = re.compile(r"[A-Z0-9][A-Z0-9.\-]{0,14}\.[A-Z]{2}")
PROG_STAROSCI_KURSU = 20 * 60  # kurs starszy niż 20 min w czasie sesji = nieaktualny (zasada w CLAUDE.md)
WAZNOSC_STANU_RYNKU = 15 * 60  # stan sesji od Yahoo starszy niż to nie obowiązuje: po zamknięciu giełda wypada z krótkiego odświeżania


def stary_kurs(n: dict, teraz: float) -> bool:
    """Nieaktualny tylko w czasie sesji: poza sesją ostatnia transakcja z wczoraj jest właściwą ceną."""
    if n.get("czas") is None:
        return False
    if n.get("stan_rynku") and teraz - n.get("pobrano", teraz) < WAZNOSC_STANU_RYNKU:
        sesja = n["stan_rynku"] == "REGULAR"
    else:
        sesja = gieldy.w_sesji_xtb(tickery.rozbij(n["ticker"])[1], datetime.fromtimestamp(teraz, timezone.utc))
    return sesja and teraz - n["czas"] > PROG_STAROSCI_KURSU


def bez_ogonkow(tekst: str) -> str:
    """Do szukania (D83): małe litery bez polskich znaków; Yahoo podaje nazwy spółek z GPW bez ogonków."""
    t = unicodedata.normalize("NFKD", tekst.lower().replace("ł", "l"))
    return "".join(z for z in t if not unicodedata.combining(z))


def trafienie(fraza: str, symbol: str, nazwa: str) -> int | None:
    """Ranga dopasowania (mniej = lepiej): symbol dokładnie, początek symbolu, początek słowa nazwy, fragment nazwy;
    None – brak. Argumenty już po bez_ogonkow."""
    if symbol == fraza:
        return 0
    if symbol.startswith(fraza):
        return 1
    if re.search(rf"(^|[\s/.\-]){re.escape(fraza)}", nazwa):
        return 2
    return 3 if len(fraza) >= 3 and fraza in nazwa else None  # krótka fraza w środku słowa to szum


OKRESY_MAPY = {"d", "t", "m", "k", "r0", "r"}  # D79: dzień, tydzień, miesiąc, 3 miesiące, od początku roku, rok


def poczatek_okresu(okres: str, dzis: date) -> date:
    """Data początku okresu mapy (D79); miesiąc odejmowany kalendarzowo, z dniem obciętym do długości miesiąca."""
    if okres == "t":
        return date.fromordinal(dzis.toordinal() - 7)
    if okres == "r0":
        return date(dzis.year - 1, 12, 31)
    mies = {"m": 1, "k": 3, "r": 12}[okres]
    r, m = divmod(dzis.month - 1 - mies, 12)
    rok, m = dzis.year + r, m + 1
    return dzis.replace(year=rok, month=m, day=min(dzis.day, calendar.monthrange(rok, m)[1]))


def zmiana_okresu(swiece: list[dict], od: str, cena: float | None) -> dict | None:
    """Zmiana z okresu (D79): bieżący kurs (albo ostatnie zamknięcie) wobec zamknięcia z ostatniej sesji nie później
    niż `od`. Spółka notowana krócej – od pierwszej sesji, z `krotko`. Bez świec – None."""
    swiece = [s for s in swiece if s.get("c")]
    if not swiece:
        return None
    baza = None
    for s in swiece:
        if s["t"] > od:
            break
        baza = s
    krotko, baza = baza is None, baza or swiece[0]
    teraz = cena if cena is not None else swiece[-1]["c"]
    return {"z": (teraz / baza["c"] - 1) * 100, "od": baza["t"], "przed": baza["c"], "teraz": teraz, "krotko": krotko}


OKRESY_ANALIZY = {1: "z 24 godz.", 3: "z 3 dni", 7: "z 7 dni", 365: "ze wszystkich pobranych"}  # dni -> opis (D96)
MAX_PRZEGLADANYCH = 10  # spółek z wyszukiwarki pamiętanych w panelu (D97)


def do_analizy(artykuly: list[dict], okres: int, platne: set[str] = frozenset()) -> list[dict]:
    """D85, D96: wszystkie artykuły o spółce z okresu, z portali branżowych i pozostałych, od najnowszych; bez artykułów nie
    o spółce, rekomendacji i szumu; jeden artykuł na zdarzenie: najnowszy, który skaner może otworzyć,
    a gdy takiego nie ma – najnowszy (D99). Artykuł bez daty – tylko „wszystkie”."""
    teraz, zdarzenia, wynik = time.time(), {}, []  # zdarzenia: nazwa -> pozycja w wyniku
    for a in artykuly:  # od najnowszych, jak /api/wiadomosci
        if ((a["dotyczy"] == "inny" and not a.get("temat")) or a["rekomendacja"] or a["waga"] == "szum"
                or (okres < 365 and (not a["czas"] or teraz - a["czas"] > okres * 86400))):
            continue
        if (n := zdarzenia.get(a["zdarzenie"])) is not None:
            if not tresc_.otwieralny(wynik[n], platne) and tresc_.otwieralny(a, platne):
                wynik[n] = a
            continue
        if a["zdarzenie"]:
            zdarzenia[a["zdarzenie"]] = len(wynik)
        wynik.append(a)
    return wynik


def bez_nan(x):
    """NaN z pandas -> None (JSON nie zna NaN; brak danych ma być jawny)."""
    if isinstance(x, float) and math.isnan(x):
        return None
    if isinstance(x, dict):
        return {k: bez_nan(v) for k, v in x.items()}
    if isinstance(x, list):
        return [bez_nan(v) for v in x]
    return x


def rozbij_lub_400(ticker: str) -> tuple[str, str]:
    try:
        return tickery.rozbij(ticker)
    except ValueError as e:
        raise HTTPException(400, "Nieprawidłowy symbol.") from e


def symbol_yahoo(ticker: str) -> str:
    rozbij_lub_400(ticker)
    symbol = tickery.yahoo(ticker)
    if not symbol:
        raise HTTPException(404, f"Brak symbolu Yahoo dla {ticker}")
    return symbol


def czesc(funkcja, zrodlo: str | None, *a) -> dict:
    """Jedna sekcja z jednego źródła: wynik albo jawny powód braku (bez treści błędu sieci)."""
    try:
        return {"zrodlo": zrodlo, "dane": funkcja(*a), "blad": None}
    except LookupError as e:
        return {"zrodlo": zrodlo, "dane": None, "blad": str(e)}
    except Exception as e:  # noqa: BLE001
        return {"zrodlo": zrodlo, "dane": None, "blad": f"błąd: {type(e).__name__}"}


def drugie_zrodlo(funkcja, usa: str | None, zrodlo: str) -> dict:
    """Źródło tylko dla USA."""
    if not usa:
        return {"zrodlo": zrodlo, "dane": None, "blad": f"{zrodlo}: tylko spółki z USA"}
    return czesc(funkcja, zrodlo, usa)


def przejsciowy(blad) -> bool:
    """Błąd sieci albo źródło wyłączone: wyniku nie trzymamy w pamięci, następne otwarcie spróbuje ponownie."""
    return isinstance(blad, str) and (blad.startswith(("błąd", "brak danych z", "brak kursu")) or blad == ustawienia_.WYLACZONE)
