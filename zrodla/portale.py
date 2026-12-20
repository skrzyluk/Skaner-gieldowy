"""Szukanie portali branżowych (D55): kandydaci z zebranych artykułów o spółce i od Sonneta z siecią (D56);
każdy kandydat przechodzi kontrolę w kodzie jak w pomiarach P1/P2. Do bazy dodaje go dopiero użytkownik."""
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import feedparser
import httpx
from bs4 import BeautifulSoup

from ustawienia import AGENCJE
from zrodla.wiadomosci import PRZEGLADARKA, AdresLokalny, _czas_wpisu, _wpisy_html, dopasuj, lista_z_html, tylko_publiczne

# serwisy ogólne i agregatory: nie są portalami branżowymi, nawet gdy dużo piszą o spółce
OGOLNE = ("yahoo", "reuters", "bloomberg", "cnbc", "marketwatch", "motley fool", "fool.com", "seeking alpha", "benzinga",
          "investing.com", "zacks", "nasdaq", "tipranks", "24/7 wall st", "mt newswires", "gurufocus", "simply wall st",
          "barron", "wall street journal", "wsj", "financial times", "forbes", "business insider", "insider monkey",
          "tradingview", "ainvest", "finviz", "stockstory", "investopedia", "investorplace", "the street", "thestreet",
          "fxstreet", "morningstar", "quiver", "marketbeat", "msn", "aol", "google", "finnhub", "cnn", "bbc", "ap news",
          "associated press", "axios", "fortune", "the economist", "new york times", "washington post", "guardian",
          "bankier", "money.pl", "pap biznes", "strefa inwestorów", "parkiet", "puls biznesu", "business wire",
          "pr newswire", "globenewswire", "accesswire", "newsfile", "stocktitan", "blockchain news", "journalarta",
          "traders union", "invezz", "stock titan", "tikr", "seeking", "yahoo finance", "coincentral", "kalkine", "defense world", "etf daily news", "ticker report")
# adresy przekierowań: strona wydawcy tylko z pola źródła kanału
POSREDNIE = ("news.google.com", "finnhub.io", "finance.yahoo.com", "consent.yahoo.com", "feeds.feedburner.com")
MAX_KANDYDATOW = 8
SWIEZOSC = 30 * 86400  # najnowszy wpis młodszy niż 30 dni - jak w P2
TYPOWE_RSS = ("/feed/", "/rss", "/rss.xml", "/feed.xml")  # kanał, którego strona nie zgłasza w nagłówku (D102)
MIN_Z_DATA = 5  # mniej artykułów z datą na stronie = lista niepełna (ANALIZA 3.5)


def host(url: str) -> str:
    h = urlsplit(url or "").netloc.lower()
    return h[4:] if h.startswith("www.") else h


def strona_glowna(url: str) -> str | None:
    u = urlsplit(url or "")
    if u.scheme not in ("http", "https") or not u.netloc or any(host(url).endswith(p) for p in POSREDNIE):
        return None
    return f"{u.scheme}://{u.netloc}/"


def ogolny(wydawca: str) -> bool:
    w = wydawca.lower()
    return any(x in w for x in OGOLNE)


def z_danych(artykuly: list[dict], pomin_hosty: set) -> list[dict]:
    """Wydawcy z co najmniej 2 artykułami o spółce lub jej tematach, spoza portali ogólnych i spoza bazy.
    artykuly: słowniki z /api/wiadomosci (wydawca, kanal, url, strona, dotyczy)."""
    licz: dict[str, list] = {}
    for a in artykuly:
        if a["kanal"].startswith(("Branżowe", AGENCJE)) or a.get("dotyczy") == "inny" or ogolny(a["wydawca"]):
            continue
        strona = a.get("strona") or strona_glowna(a["url"])
        if not strona or host(strona) in pomin_hosty:
            continue
        x = licz.setdefault(a["wydawca"], [0, strona])
        x[0] += 1
    wynik = [{"nazwa": w, "strona": s, "kanal": None, "skad": f"w danych: {n} artykuły o spółce" if n < 5 else f"w danych: {n} artykułów o spółce"}
             for w, (n, s) in licz.items() if n >= 2]
    return sorted(wynik, key=lambda k: -int(k["skad"].split()[2]))[:MAX_KANDYDATOW]


def o_sobie(strona: str) -> str:
    """Tytuł i opis serwisu z jego strony głównej (D110); pusty tekst, gdy strona nie odpowiada (HTTP 403 nie jest obchodzony, D35)."""
    try:
        with httpx.Client(headers=PRZEGLADARKA, follow_redirects=True, timeout=20, event_hooks={"request": [tylko_publiczne]}) as k:
            r = k.get(strona)
            r.raise_for_status()
        s = BeautifulSoup(r.text, "html.parser")
    except Exception:  # noqa: BLE001 - brak opisu: model sprawdza serwis w sieci
        return ""
    meta = s.select_one('meta[name="description"], meta[property="og:description"]')
    return " – ".join(x for x in (s.title.get_text(" ", strip=True) if s.title else "", (meta.get("content") or "").strip() if meta else "") if x)[:400]


def opisy_wlasne(strony: list[str]) -> list[str]:
    with ThreadPoolExecutor(8) as pula:
        return list(pula.map(o_sobie, strony))


def robots(klient, url: str) -> str:
    u = urlsplit(url)
    try:
        r = klient.get(f"{u.scheme}://{u.netloc}/robots.txt")
        if r.status_code >= 400:
            return "brak pliku"
        rp = RobotFileParser()
        rp.parse(r.text.splitlines())
        return "tak" if rp.can_fetch("*", url) else "NIE"
    except httpx.HTTPError as e:
        return type(e).__name__


def znajdz_rss(klient, strona: str) -> str | None:
    r = klient.get(strona)
    r.raise_for_status()
    for link in BeautifulSoup(r.text, "html.parser").select('link[rel~="alternate"]'):
        if "rss" in (link.get("type") or "") or "atom" in (link.get("type") or ""):
            return urljoin(str(r.url), link.get("href"))
    return None


def _wpisy_rss(klient, url: str) -> list[tuple[str, int | None]]:
    r = klient.get(url)
    r.raise_for_status()
    return [(f"{e.get('title') or ''} {e.get('summary') or ''}", _czas_wpisu(e)) for e in feedparser.parse(r.content).entries]


def _ocen_wpisy(wpisy: list, teraz: float) -> str | None:
    if not wpisy:
        return "kanał bez wpisów"
    return None if any(c and teraz - c <= SWIEZOSC for _, c in wpisy) else "brak wpisów z ostatnich 30 dni"


def _znajdz_kanal(k, w: dict, teraz: float) -> tuple[str | None, list, str | None, str | None]:
    """-> (kanał, wpisy, robots, błąd). Kolejno: RSS podany albo zgłaszany przez stronę, RSS pod typowym adresem,
    lista artykułów z datami ze strony (D102; kanał = adres strony). Błąd dotyczy pierwszego, zgłaszanego kanału."""
    kanal, wpisy, zgoda, blad = w["kanal"] or znajdz_rss(k, w["strona"]), [], None, "brak kanału RSS i listy artykułów z datami na stronie"
    if kanal:
        zgoda = robots(k, kanal)
        try:
            wpisy = _wpisy_rss(k, kanal) if zgoda != "NIE" else []
            blad = _ocen_wpisy(wpisy, teraz) if zgoda != "NIE" else "robots.txt nie pozwala"
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 403:
                raise
            blad = f"HTTP {e.response.status_code}"
        if not blad:
            return kanal, wpisy, zgoda, None
    for url in (urljoin(w["strona"], s) for s in TYPOWE_RSS):
        if url == kanal or (r := robots(k, url)) == "NIE":
            continue
        try:
            x = _wpisy_rss(k, url)
        except httpx.HTTPError:
            continue
        if not _ocen_wpisy(x, teraz):
            return url, x, r, None
    s = k.get(w["strona"])
    s.raise_for_status()
    adresy = lista_z_html(s.text, str(s.url))[:1]  # zgoda na stronę główną nie oznacza zgody na artykuły
    r = next((x for x in (robots(k, u) for u in [w["strona"], *adresy]) if x == "NIE"), "tak")
    if adresy and r != "NIE":
        x = [(f"{e['title']} {e['summary']}", e["czas"]) for e in _wpisy_html(k, w["strona"], 0)]
        if sum(c is not None for _, c in x) >= MIN_Z_DATA and not _ocen_wpisy(x, teraz):
            return w["strona"], x, r, None
    return kanal, wpisy, zgoda or r, "robots.txt nie pozwala" if adresy and r == "NIE" and not kanal else blad


def kontroluj(kandydat: dict, nazwy: tuple, tematy: tuple, teraz: float | None = None) -> dict:
    """Kontrola jak P1/P2: kanał RSS albo lista artykułów ze strony, wpisy, najnowszy wpis, robots.txt, trafienia
    nazwy spółki i tematów. HTTP 403 nie jest obchodzony (D35). Zwraca kandydata z polami kontroli i `ok`."""
    w = {**kandydat, "ile": 0, "najnowszy": None, "robots": None, "trafienia": 0, "blad": None}
    with httpx.Client(headers=PRZEGLADARKA, follow_redirects=True, timeout=20, event_hooks={"request": [tylko_publiczne]}) as k:
        try:
            w["kanal"], wpisy, w["robots"], w["blad"] = _znajdz_kanal(k, w, teraz or time.time())
            w["ile"], w["najnowszy"] = len(wpisy), max((c for _, c in wpisy if c), default=None)
            w["trafienia"] = sum(dopasuj(tekst, nazwy, tematy)[0] for tekst, _ in wpisy)
        except httpx.HTTPStatusError as e:
            kod = e.response.status_code
            w["blad"] = f"HTTP {kod} – blokada robotów (D35)" if kod == 403 else f"HTTP {kod}"
        except AdresLokalny as e:
            w["blad"] = str(e)
        except Exception as e:  # noqa: BLE001 - jawny stan: typ błędu w tabeli kandydatów
            w["blad"] = f"adres nie działa ({type(e).__name__})"
    w["ok"] = w["blad"] is None
    return w


def kontroluj_wszystkich(kandydaci: list[dict], nazwy: tuple, tematy: tuple) -> list[dict]:
    if not kandydaci:
        return []
    with ThreadPoolExecutor(min(len(kandydaci), 8)) as pula:
        return list(pula.map(lambda k: kontroluj(k, nazwy, tematy), kandydaci))
