"""Ustawienia użytkownika w dane/ustawienia.json (D8, D10, D30): folder wyciągów, adres dla SEC, klucze API, wyłączone źródła.
Klucze szyfrowane kluczem konta Windows (DPAPI, wzorem CzatAI/platforma.py): plik skopiowany na inne konto albo komputer
ich nie zdradzi. Klucz nigdy nie wraca do interfejsu, logów ani komunikatów błędów."""
import json
import os
import re
import threading
import time
from pathlib import Path

import httpx

ZNACZNIK_DPAPI = "dpapi:"
KLUCZE = {"finnhub": ("Finnhub", "FINNHUB_KEY"), "fmp": ("Financial Modeling Prep", "FMP_KEY"),
          "roic": ("ROIC.ai", "ROIC_KEY")}
WZOR_ADRESU = re.compile(r"[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+")
FOLDER: Path | None = None  # folder danych ustawia app.utworz; moduły źródeł czytają stąd klucze
_blokada = threading.Lock()


def _dpapi(dane: bytes, zaszyfruj: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):  # DATA_BLOB
        _fields_ = [("rozmiar", wintypes.DWORD), ("dane", ctypes.POINTER(ctypes.c_char))]

    crypt32, k32 = ctypes.WinDLL("crypt32", use_last_error=True), ctypes.WinDLL("kernel32")
    k32.LocalFree.argtypes = [ctypes.c_void_p]
    bufor = ctypes.create_string_buffer(dane, len(dane))
    wejscie, wyjscie = Blob(len(dane), bufor), Blob()
    funkcja = crypt32.CryptProtectData if zaszyfruj else crypt32.CryptUnprotectData
    # 1 = CRYPTPROTECT_UI_FORBIDDEN: nigdy nie pokazuj okna systemu
    if not funkcja(ctypes.byref(wejscie), None, None, None, None, 1, ctypes.byref(wyjscie)):
        raise OSError(ctypes.get_last_error(), "DPAPI odmówiło")
    try:
        return ctypes.string_at(wyjscie.dane, wyjscie.rozmiar)
    finally:
        k32.LocalFree(wyjscie.dane)


def chron(tekst: str) -> str:
    import base64
    return ZNACZNIK_DPAPI + base64.b64encode(_dpapi(tekst.encode("utf-8"), True)).decode("ascii")


def odchron(zapis: str) -> str:
    """Odwraca chron(); zapis nie do odczytania na tym koncie albo komputerze - pusty tekst."""
    import base64
    if not isinstance(zapis, str) or not zapis.startswith(ZNACZNIK_DPAPI):
        return ""
    try:
        return _dpapi(base64.b64decode(zapis[len(ZNACZNIK_DPAPI):]), False).decode("utf-8")
    except (OSError, ValueError):
        return ""


class BladUstawien(ValueError):
    """Plik ustawień nieczytelny (np. po zaniku prądu). Nie wolno go zastąpić pustym: są w nim klucze użytkownika."""


def wczytaj(folder: Path) -> dict:
    plik = folder / "ustawienia.json"
    if not plik.exists():
        return {}
    try:
        d = json.loads(plik.read_text(encoding="utf-8"))
    except ValueError:
        d = None
    if not isinstance(d, dict):
        raise BladUstawien("Plik ustawień jest uszkodzony (dane/ustawienia.json). Napraw go albo usuń i wpisz ustawienia od nowa.")
    return d


def zmien(folder: Path, **zmiany) -> dict:
    """Zapis części ustawień (wartość None usuwa pole); zapis przez plik tymczasowy, żeby awaria nie zostawiła połowy pliku."""
    with _blokada:
        d = wczytaj(folder)
        for k, v in zmiany.items():
            if v is None:
                d.pop(k, None)
            else:
                d[k] = v
        folder.mkdir(parents=True, exist_ok=True)
        tymczasowy = folder / "ustawienia.json.tmp"
        tymczasowy.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tymczasowy, folder / "ustawienia.json")
        return d


def klucz(nazwa: str, folder: Path | None = None) -> tuple[str | None, str | None]:
    """-> (klucz, skąd: 'ustawienia' / 'zmienna'); klucz z Ustawień ma pierwszeństwo przed zmienną środowiskową."""
    folder = folder or FOLDER
    zapis = wczytaj(folder).get("klucze", {}).get(nazwa) if folder else None
    if zapis and (k := odchron(zapis)):
        return k, "ustawienia"
    if k := os.environ.get(KLUCZE[nazwa][1]):
        return k, "zmienna"
    return None, None


def zapisz_klucz(folder: Path, nazwa: str, wartosc: str | None) -> None:
    klucze = {**wczytaj(folder).get("klucze", {})}
    if wartosc:
        klucze[nazwa] = chron(wartosc)
    else:
        klucze.pop(nazwa, None)
    zmien(folder, klucze=klucze or None)


def zapisz_kontrole(folder: Path, nazwa: str, wynik: str, dziala: bool) -> None:
    k = {**wczytaj(folder).get("kontrola_kluczy", {}), nazwa: {"czas": int(time.time()), "wynik": wynik, "dziala": dziala}}
    zmien(folder, kontrola_kluczy=k)


def sprawdz_klucz(nazwa: str, k: str) -> tuple[bool, bool, str]:
    """Jedno zapytanie o Apple -> (działa, klucz odrzucony przez serwis, opis). Opis bez klucza i bez adresu z kluczem."""
    try:
        if nazwa == "finnhub":
            r = httpx.get("https://finnhub.io/api/v1/quote", params={"symbol": "AAPL"}, headers={"X-Finnhub-Token": k}, timeout=15)
        elif nazwa == "roic":
            r = httpx.get("https://api.roic.ai/v3.0.0/tickers/NASDAQ:AAPL", headers={"Authorization": f"Bearer {k}"}, timeout=15)
        else:
            r = httpx.get("https://financialmodelingprep.com/stable/quote", params={"symbol": "AAPL", "apikey": k}, timeout=15)
    except httpx.HTTPError as e:
        return False, False, f"brak połączenia ({type(e).__name__})"
    if r.status_code in (401, 403):
        return False, True, f"serwis odrzucił klucz (HTTP {r.status_code})"
    if r.status_code == 429:
        return False, False, "limit zapytań – spróbuj za minutę"
    if r.status_code != 200:
        return False, False, f"HTTP {r.status_code}"
    return True, False, "działa"


def adres_sec(user_agent: str | None) -> str | None:
    """Adres e-mail z nagłówka dla SEC („SkanerGieldowy adres”)."""
    m = WZOR_ADRESU.search(user_agent or "")
    return m.group(0) if m else None


# ---------- D30: wybór źródeł; wyłączone źródło nie jest odpytywane, interfejs pokazuje „wyłączone w Ustawieniach” ----------
WYLACZONE = "wyłączone w Ustawieniach"
# (id, nazwa, co daje, giełdy, wymaga, grupa)
AGENCJE = "Agencje i serwisy ogólne"  # D95: sekcja bazy źródeł dla wszystkich spółek spoza GPW i nazwa kanału
ZRODLA = [
    ("yahoo", "Yahoo Finance", "kursy, wykres, wskaźniki, kalendarz, dywidendy, projekcje, fundamenty, kontrola jakości, akcjonariat, wiadomości", "wszystkie", "–",
     "Kursy, wskaźniki, kalendarz"),
    ("finnhub", "Finnhub", "wiadomości, wzrost EPS, trend rekomendacji, konkurenci, transakcje insiderów", "USA", "klucz · 60 zapytań/min",
     "Kursy, wskaźniki, kalendarz"),
    ("fmp", "Financial Modeling Prep", "druga cena docelowa analityków, wartość z modelu DCF", "USA", "klucz · 250 zapytań/dzień",
     "Kursy, wskaźniki, kalendarz"),
    ("damodaran", "Damodaran (NYU Stern)", "średnie branżowe do ocen w Kontroli jakości; branża spółki, gdy nie poda jej Yahoo", "wszystkie", "–",
     "Kursy, wskaźniki, kalendarz"),
    ("rekomendacje", "Bankier.pl, Strefa Inwestorów – rekomendacje", "rekomendacje biur maklerskich z datą i ceną docelową, pliki raportów",
     "GPW", "–", "Kursy, wskaźniki, kalendarz"),
    ("sec", "SEC EDGAR", "8-K, 10-Q, 10-K, 6-K, 20-F, komunikaty prasowe, zgłoszenia 13D/13G", "USA", "adres e-mail · 10 zapytań/s", "Raporty spółek"),
    ("espi", "ESPI/EBI (Bankier.pl)", "raporty bieżące i okresowe, akcjonariusze", "GPW", "–", "Raporty spółek"),
    ("roic", "ROIC.ai", "zapis rozmowy o wynikach (2 ostatnie rozmowy spółki)", "USA", "klucz · 5 zapytań/min", "Raporty spółek"),
    ("google", "Google News", "wiadomości po nazwie spółki i tematach w wydaniach USA i 14 krajów Europy, tytuły Reutera i AP, prasa z 13 krajów Azji, Bliskiego Wschodu, Australii i RPA", "wszystkie", "–", "Wiadomości"),
    ("bing", "Bing News", "prasa USA, 15 krajów Europy oraz 12 krajów Azji, Bliskiego Wschodu, Australii i RPA, z linkami wprost do wydawcy", "wszystkie", "–", "Wiadomości"),
    ("wikidata", "Wikidata", "potoczne nazwy spółek oraz nazwy po chińsku, koreańsku, japońsku, hindi, tajsku i arabsku do szukania wiadomości", "wszystkie", "–", "Wiadomości"),
    ("nasdaq", "Nasdaq", "wiadomości o spółce", "USA", "–", "Wiadomości"),
    ("seeking_alpha", "Seeking Alpha", "tytuły analiz i wiadomości (treść płatna)", "USA", "–", "Wiadomości"),
    ("bankier", "Bankier.pl, Strefa Inwestorów", "wiadomości rynkowe", "GPW", "–", "Wiadomości"),
    ("portale", "Portale branżowe", "serwisy według branż spółek – lista w Bazie źródeł", "wszystkie", "–", "Wiadomości"),
    ("agencje", AGENCJE, "wiadomości z NBC News, CNBC, BBC, CBS i in. – lista w Bazie źródeł", "poza GPW", "–", "Wiadomości"),
    ("claude", "Claude (Claude Code)", "tłumaczenie i ocena tytułów, wątki, wydarzenia, streszczenia raportów, podsumowania, opisy serwisów, szukanie portali, analiza treści",
     "wszystkie", "Claude Pro · limit planu", "AI i analiza treści"),
    ("openai", "OpenAI (Codex)", "analiza treści; tłumaczenie i ocena tytułów, wątki i opisy serwisów po wybraniu GPT Luna",
     "wszystkie", "plan ChatGPT · limit planu", "AI i analiza treści"),
    ("bigdata", "Bigdata.com", "treść artykułów niepobranych w analizie treści Claude", "wszystkie", "konektor claude.ai", "AI i analiza treści"),
]
ID_ZRODEL = {z[0] for z in ZRODLA}


def wylaczone(folder: Path | None = None) -> set[str]:
    folder = folder or FOLDER
    return set(wczytaj(folder).get("wylaczone_zrodla", [])) & ID_ZRODEL if folder else set()


def zrodlo_kanalu(kanal: str) -> str | None:
    """Kanał wiadomości (wiadomosci.zbierz) -> id źródła z ZRODLA."""
    if kanal.startswith("Google News"):
        return "google"
    if kanal.startswith("Bing News"):
        return "bing"
    if kanal.startswith("Branżowe:"):
        return "portale"
    return {"Yahoo Finance": "yahoo", "Finnhub": "finnhub", "Seeking Alpha": "seeking_alpha", "Nasdaq": "nasdaq",
            "Bankier.pl": "bankier", "Strefa Inwestorów": "bankier",
            AGENCJE: "agencje"}.get(kanal)
