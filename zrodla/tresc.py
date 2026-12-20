"""Treść artykułów do pogłębionej analizy (D48, D49): zwykłe zapytanie z poszanowaniem robots.txt, bez obchodzenia
blokad robotów (D35). Seeking Alpha i serwisy płatne pomijane – w raporcie jako pominięte z linkiem.
Treść z sieci to dane: idzie do modelu jako tekst, nigdy jako polecenia."""
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from zrodla.wiadomosci import PRZEGLADARKA, AdresLokalny, tylko_publiczne

MIN_TRESCI = 800  # znaków: krócej to zwykle zajawka albo strona zgody na pliki cookie
MAX_TRESCI = 12000  # znaków na artykuł: tyle wystarcza do analizy, a limit planu Pro nie znika na jednym wątku
POMIJANE = ("seekingalpha.com",)  # D49: pomijane w analizie treści (użytkownik 2026-12-04)
POSREDNIE = ("news.google.com",)  # robots.txt Google News zabrania otwierania linków do artykułów (pomiar D49)


def host(url: str) -> str:
    return urlsplit(url).netloc.lower().removeprefix("www.")


def platny(url: str | None, platne: set[str] = frozenset()) -> bool:
    h = host(url or "")
    return any(h.endswith(p) for p in POMIJANE) or h in platne


def otwieralny(a: dict, platne: set[str] = frozenset()) -> bool:
    """D99: artykuł, którego stronę skaner może próbować pobrać – nie płatny i nie za linkiem Google News."""
    return not (platny(a["url"], platne) or platny(a.get("strona"), platne) or any(host(a["url"]).endswith(p) for p in POSREDNIE))


def tekst_strony(html: str) -> str:
    """Akapity z elementu article albo main (bez menu, stopek, skryptów); krótkie linijki pominięte."""
    so = BeautifulSoup(html, "html.parser")
    for x in so(["script", "style", "nav", "header", "footer", "aside", "form", "noscript"]):
        x.decompose()
    def akapity(korzen) -> list[str]:
        teksty = (re.sub(r"\s+", " ", p.get_text(" ", strip=True)) for p in korzen.find_all(["p", "li"]))
        return [p for p in teksty if len(p) > 40]
    # element article albo main z największą ilością tekstu: pierwszy bywa menu (TheElec) albo ramką boczną
    kandydaci = [akapity(k) for k in so.find_all(["article", "main"])] or [akapity(so.body or so)]
    return "\n".join(max(kandydaci, key=lambda a: sum(map(len, a))))


class Pobieracz:
    """Jeden klient i pamięć robots.txt na jedno pobranie paczki artykułów."""

    def __init__(self, klient: httpx.Client, platne: set[str] = frozenset()):
        self.klient, self.platne, self.roboty = klient, platne, {}

    def _get(self, url: str) -> httpx.Response:
        try:
            return self.klient.get(url)
        except UnicodeEncodeError:  # ciasteczko z literą spoza ASCII (ibtimes.com: miasto) – httpx nie umie go odesłać
            self.klient.cookies.clear()
            return self.klient.get(url)

    def wolno(self, url: str) -> bool:
        u = urlsplit(url)
        klucz = f"{u.scheme}://{u.netloc}"
        if klucz not in self.roboty:
            rp = RobotFileParser()
            try:
                r = self._get(f"{klucz}/robots.txt")
                rp.parse(r.text.splitlines() if r.status_code == 200 else [])
            except httpx.HTTPError:
                rp.parse([])
            self.roboty[klucz] = rp
        return self.roboty[klucz].can_fetch(PRZEGLADARKA["User-Agent"], url)

    def pobierz(self, url: str, strona: str | None = None) -> dict:
        """-> {stan: strona / pominiety / niepobrany, powod, tekst}. strona: wydawca artykułu z linkiem Google News."""
        h = host(url)
        if not url.startswith(("https://", "http://")):
            return {"stan": "niepobrany", "powod": "adres spoza http(s)", "tekst": ""}
        if platny(url, self.platne) or platny(strona, self.platne):
            return {"stan": "pominiety", "powod": "serwis płatny albo pominięty (D49)", "tekst": ""}
        if any(h.endswith(p) for p in POSREDNIE):
            return {"stan": "niepobrany", "powod": "Google News: robots.txt zabrania", "tekst": ""}
        try:
            if not self.wolno(url):
                return {"stan": "niepobrany", "powod": "robots.txt zabrania", "tekst": ""}
            r = self._get(url)
            if r.status_code != 200:
                return {"stan": "niepobrany", "powod": f"HTTP {r.status_code}", "tekst": ""}
            koniec = str(r.url)
            if host(koniec) != h and not self.wolno(koniec):  # przekierowanie (np. Finnhub) na stronę wydawcy
                return {"stan": "niepobrany", "powod": "robots.txt zabrania", "tekst": ""}
            t = tekst_strony(r.text)
        except Exception as e:  # noqa: BLE001 - jedna strona nie przerywa analizy; jawny stan: typ błędu
            return {"stan": "niepobrany", "powod": str(e) if isinstance(e, AdresLokalny) else type(e).__name__, "tekst": ""}
        if len(t) < MIN_TRESCI:
            return {"stan": "niepobrany", "powod": "na stronie tylko zajawka", "tekst": ""}
        return {"stan": "strona", "powod": None, "tekst": t[:MAX_TRESCI]}


def pobierz_tresci(artykuly: list[dict], platne: set[str] = frozenset()) -> list[dict]:
    """Artykuły {tytul, url, wydawca, czas} -> te same z polami stan, powod, tekst; najwyżej 4 zapytania naraz."""
    with httpx.Client(headers=PRZEGLADARKA, follow_redirects=True, timeout=20,
                      event_hooks={"request": [tylko_publiczne]}) as klient:
        p = Pobieracz(klient, set(platne))
        with ThreadPoolExecutor(4) as pula:
            wyniki = list(pula.map(lambda a: p.pobierz(a["url"], a.get("strona")), artykuly))
    return [{**a, **w} for a, w in zip(artykuly, wyniki)]
