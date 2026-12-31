"""Wiadomości o spółce z wielu kanałów (pomiar źródeł: docs/ANALIZA.md, P0). Wychodzą tylko nazwa i symbol.
Treść z sieci to dane: interfejs pokazuje ją wyłącznie jako tekst. Każdy kanał zwraca jawny stan (ile, błąd)."""
import calendar
import codecs
import ipaddress
import re
import socket
import threading
import time
import unicodedata
import zlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from itertools import zip_longest
from zoneinfo import ZoneInfo
from urllib.parse import parse_qs, quote_plus, urljoin, urlsplit

import feedparser
import httpcore
import httpx
from bs4 import BeautifulSoup
from bs4.dammit import EncodingDetector
import yfinance as yf

import tickery
import ustawienia
from zrodla import finnhub, lokalne as lokalne_
from zrodla.branzowe import KRAJ_KANALU

PRZEGLADARKA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                              "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"}


MAX_STRONY = 15 * 1024 * 1024  # D138, D139: bajtów jednej odpowiedzi, po rozpakowaniu


class AdresLokalny(httpx.RequestError):
    pass


class ZaDuzaStrona(httpx.RequestError):
    pass


class _SiecPubliczna(httpcore.SyncBackend):
    """Połączenia dla adresów z obcej treści (link z kanału, propozycja AI): bez tego komputera i sieci lokalnej, także po
    przekierowaniu. Łączy się ze sprawdzonym adresem IP, więc druga odpowiedź DNS niczego nie zmienia (D138)."""

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        try:
            adresy = list(dict.fromkeys(i[4][0] for i in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)))
        except (OSError, UnicodeError) as e:
            raise httpcore.ConnectError(str(e)) from e
        if any(not ipaddress.ip_address(a.split("%")[0]).is_global for a in adresy):
            raise AdresLokalny("adres lokalny zablokowany")
        for a in adresy:
            try:
                return super().connect_tcp(a, port, timeout, local_address, socket_options)
            except (httpcore.ConnectError, httpcore.ConnectTimeout) as e:  # np. IPv6 bez trasy: następny adres
                blad = e
        raise blad


class _Tresc(httpx.SyncByteStream):
    """Treść odpowiedzi rozpakowana najwyżej do MAX_STRONY; httpx rozpakowuje bez limitu."""

    def __init__(self, strumien, kodowanie: str):
        self.strumien, self.kodowanie = strumien, kodowanie

    def __iter__(self):
        rozpakuj = zlib.decompressobj(47) if self.kodowanie in ("gzip", "x-gzip", "deflate") else None  # 47: gzip albo zlib
        razem = 0
        for dane in self.strumien:
            if rozpakuj:
                limit = MAX_STRONY + 1 - razem
                try:
                    dane = rozpakuj.decompress(dane, limit)
                except zlib.error as e:
                    if razem or self.kodowanie != "deflate":
                        raise httpx.DecodingError(str(e)) from e
                    rozpakuj = zlib.decompressobj(-15)  # „deflate” bez nagłówka zlib
                    try:
                        dane = rozpakuj.decompress(dane, limit)
                    except zlib.error as e2:
                        raise httpx.DecodingError(str(e2)) from e2
            razem += len(dane)
            if razem > MAX_STRONY:
                raise ZaDuzaStrona(f"strona większa niż {MAX_STRONY // 1024 ** 2} MB")
            yield dane

    def close(self) -> None:
        self.strumien.close()


class _Transport(httpx.HTTPTransport):
    def __init__(self):
        ssl = httpx.create_ssl_context()
        super().__init__(verify=ssl)
        self._pool = httpcore.ConnectionPool(ssl_context=ssl, max_connections=100, max_keepalive_connections=20, keepalive_expiry=5,
                                             network_backend=_SiecPubliczna())  # limity domyślne httpx

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        o = super().handle_request(request)
        kodowanie = o.headers.get("content-encoding", "").strip().lower()
        naglowki = [(k, v) for k, v in o.headers.raw if k.lower() not in (b"content-encoding", b"content-length")]
        return httpx.Response(o.status_code, headers=naglowki, stream=_Tresc(o.stream, kodowanie), extensions=o.extensions)


def _kodowanie(tresc: bytes) -> str:
    """Kodowanie strony bez charset w nagłówku HTTP: z deklaracji w HTML (serwisy z Azji: GBK, EUC-KR, Shift_JIS)."""
    k = (EncodingDetector.find_declared_encoding(tresc, is_html=True) or "utf-8").lower()
    try:
        codecs.lookup(k)
    except LookupError:
        return "utf-8"
    return "gb18030" if k in ("gb2312", "gbk") else k  # strony z deklaracją gb2312 używają też znaków spoza niego


def nowy_klient() -> httpx.Client:
    """Klient do stron i kanałów z obcej treści: straż adresów lokalnych, limit wielkości strony i rozpoznanie kodowania."""
    return httpx.Client(headers=PRZEGLADARKA, follow_redirects=True, timeout=20, transport=_Transport(),
                        default_encoding=_kodowanie)


GOOGLE = {"en": "hl=en-US&gl=US&ceid=US:en", "pl": "hl=pl&gl=PL&ceid=PL:pl"}
# kanały główne giełdy; wydania krajowe Google News i Bing News ma każda spółka (D126)
KANALY_GIELDY = {
    "US": ("Yahoo Finance", "Finnhub", "Google News EN", "Google News – Reuters i AP", "Seeking Alpha", "Nasdaq"),
    "PL": ("Google News PL", "Bankier.pl", "Strefa Inwestorów"),
}
KANALY_EUROPY = ("Yahoo Finance", "Google News – Reuters i AP")
# D95: Reuters i AP nie wpuszczają robotów (HTTP 401/403, robots.txt) – tytuły z Google News
REUTERS_AP = ("site:reuters.com", "site:apnews.com")
# D117, D118: prasa 13 krajów; jeden stan na wyszukiwarkę
GOOGLE_LOKALNE, BING_LOKALNE = "Google News – rynki lokalne", "Bing News – rynki lokalne"
# D125, D126: wydania USA i Europy; jeden stan na wyszukiwarkę
GOOGLE_ZACHOD, BING_ZACHOD = "Google News – USA i Europa", "Bing News – USA i Europa"
LIMIT_ZACHODU = 200  # z wydań USA i Europy poza krajem giełdy; duża spółka ma do 100 wpisów w każdym wydaniu
LIMIT_LOKALNYCH = 500  # D119: artykułów na spółkę, po deduplikacji; do zmiany po pomiarze wydajności
_google_naraz = threading.Semaphore(2)  # wspólny dla wszystkich spółek: serie zapytań kończą się HTTP 429 (P21, P27)
PRZERWA_429 = 3  # sekundy do jedynej ponownej próby
SLEDZACE = ("utm_", "guccounter", ".tsrc", "mod=", "ncid=", "yptr=")
KOMUNIKATY = ("pr newswire", "globenewswire", "business wire", "accesswire", "newsfile")
OPINIE = ("seeking alpha", "motley fool", "zacks", "investorplace", "24/7 wall st", "simply wall st", "benzinga")


NAZWY_WYDAWCOW = {"Yahoo Finance": "Yahoo", "The Motley Fool": "Motley Fool", "Barrons.com": "Barron's", "SeekingAlpha": "Seeking Alpha",
                  "Simply Wall St.": "Simply Wall St"}  # D68: nazwy jednego serwisu z różnych kanałów (pomiar 07.12.2026)


@dataclass
class Artykul:
    tytul: str
    url: str
    wydawca: str
    kanal: str
    czas: int | None   # publikacja, sekundy UTC
    typ: str = "wiadomość"   # wiadomość / komunikat / opinia - według wydawcy, nie według treści
    takze: list = field(default_factory=list)  # inne kanały z tym samym artykułem
    temat: str | None = None  # kanał branżowy (D35): None = o spółce, tekst = temat spółki, który pasuje
    tylko_data: bool = False  # strona artykułu podaje sam dzień publikacji, bez godziny
    rekomendacja: bool = False  # tytuł powtarza rekomendację lub cenę docelową analityka (D36, reguły; AI w etapie 6)
    strona: str | None = None  # strona główna wydawcy z pola źródła kanału (Google News) - do szukania portali (D55)
    kraj: str | None = None  # D117: kod kraju wydawcy albo wydania wyszukiwarki; None = kanał główny
    grupa: int = 1  # D125: 0 = kraj giełdy spółki, 1 = USA i Europa, 2 = reszta świata

    def __post_init__(self):  # D68: jeden serwis pod jedną nazwą (Finnhub podaje „Yahoo”, Google News i Yahoo – „Yahoo Finance”)
        self.wydawca = NAZWY_WYDAWCOW.get(self.wydawca, self.wydawca)


_CJK = "\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff"  # chińskie i japońskie
_BEZ_SPACJI = _CJK + "\u0e00-\u0e7f"  # oraz tajskie: tekst bez spacji między słowami
_BEZ_GRANIC = _BEZ_SPACJI + "\uac00-\ud7a3\u0600-\u06ff"  # oraz koreańskie i arabskie: cząstki doklejone do nazwy
_ZNAK_CJK = re.compile(f"[{_CJK}\uac00-\ud7a3]")
_ZNAK_BEZ_GRANIC = re.compile(f"[{_BEZ_GRANIC}]")


def dlugosc(tekst: str) -> float:
    """Długość w przeliczeniu na pismo łacińskie: znak chiński, japoński i koreański niesie tyle treści, co ok. 2,5 litery."""
    return len(tekst) + 1.5 * len(_ZNAK_CJK.findall(tekst))


def _bez_akcentow(t: str) -> str:
    # NFC na końcu: rozłożona sylaba koreańska pasowałaby do początku innej
    return unicodedata.normalize("NFC", "".join(c for c in unicodedata.normalize("NFKD", t.lower()) if not unicodedata.combining(c)))


def slowa_kluczowe(nazwa: str, symbol: str) -> tuple:
    pierwsze = nazwa.split()[0] if nazwa.split() else ""
    return tuple(s for s in {_bez_akcentow(nazwa), _bez_akcentow(symbol), _bez_akcentow(pierwsze) if len(pierwsze) >= 4 else ""} if s)


def dotyczy(tekst: str, slowa: tuple) -> bool:
    """Nazwa jako całe słowo; w pismach bez granic słów – jako fragment. Nazwa łacińska może stykać się ze znakiem takiego pisma."""
    t = _bez_akcentow(tekst)
    litera = rf"[^\W{_BEZ_GRANIC}]"
    return any(s in t if _ZNAK_BEZ_GRANIC.search(s) else re.search(rf"(?<!{litera}){re.escape(s)}(?!{litera})", t) for s in slowa)


def typ_wg_wydawcy(wydawca: str) -> str:
    w = wydawca.lower()
    if any(x in w for x in KOMUNIKATY):
        return "komunikat"
    return "opinia" if any(x in w for x in OPINIE) else "wiadomość"


_STREFA = re.compile(r"([+-]\d\d:?\d\d|[A-Z]{1,5})\s*$")  # strefa na końcu daty wpisu
CZAS_LOKALNY_JAKO_GMT = {"https://www.mercomindia.com/feed"}  # P28


def _czas_wpisu(e, kanal: str = "") -> int | None:
    st = e.get("published_parsed") or e.get("updated_parsed")
    if not st:
        return None
    czas = calendar.timegm(st)
    kraj = KRAJ_KANALU.get(kanal)
    if kraj and (kanal in CZAS_LOKALNY_JAKO_GMT or not _STREFA.search(e.get("published") or e.get("updated") or "")):
        czas = int(datetime(*st[:6], tzinfo=ZoneInfo(lokalne_.KRAJE[kraj][1])).timestamp())
    # część kanałów podaje czas lokalny jako UTC (pomiar P1: TheElec, Finextra) - czas z przyszłości to czas nieznany
    return None if czas > time.time() + 600 else czas


def dopasuj(tekst: str, nazwy: tuple, tematy: tuple) -> tuple[bool, str | None]:
    """-> (pasuje, temat): nazwa spółki = (True, None), temat spółki = (True, temat), nic = (False, None)."""
    if dotyczy(tekst, nazwy):
        return True, None
    return next(((True, t) for t in tematy if dotyczy(tekst, (_bez_akcentow(t),))), (False, None))


_rss_pamiec: dict = {}  # adres kanału -> (czas pobrania, wpisy); wspólna dla wszystkich spółek
_rss_blokady: dict = {}
_rss_blokada = threading.Lock()


def zapomnij(adresy) -> None:
    """D87: „Odśwież artykuły” – kanały branżowe spółki pobierane od nowa przy najbliższym zbieraniu."""
    with _rss_blokada:
        for a in adresy:
            _rss_pamiec.pop(a, None)


def _wpisy_kanalu(klient, url: str, waznosc: int = 1800) -> list:
    """Kanał branżowy pobierany raz na 30 min, niezależnie od liczby spółek, które go czytają."""
    with _rss_blokada:
        blokada = _rss_blokady.setdefault(url, threading.Lock())
    with blokada:
        zapis = _rss_pamiec.get(url)
        if not zapis or time.time() - zapis[0] > waznosc:
            r = klient.get(url)
            r.raise_for_status()
            zapis = _rss_pamiec[url] = (time.time(), feedparser.parse(r.content).entries)
    return zapis[1]


def lista_z_html(html: str, adres: str, limit: int = 30) -> list[str]:
    """Adresy artykułów ze strony głównej serwisu bez RSS: odnośniki w nagłówkach i elementach article, w tej samej domenie."""
    domena, wynik = urlsplit(adres).netloc.removeprefix("www."), []
    for a in BeautifulSoup(html, "html.parser").find_all("a"):
        url = urljoin(adres, a.get("href", "")).split("#")[0]
        # poza nagłówkami (np. karuzela TrendForce) artykuł rozpoznany po dacie w adresie
        if not (a.find_parent(["h1", "h2", "h3", "h4", "article"]) or re.search(r"/20\d\d/\d\d/\d\d/", url)):
            continue
        if (dlugosc(a.get_text(strip=True)) > 25 and url.startswith("https://") and url not in wynik
                and urlsplit(url).netloc.removeprefix("www.").endswith(domena) and url.rstrip("/") != adres.rstrip("/")):
            wynik.append(url)
    return wynik[:limit]


def _czas_iso(tekst: str) -> tuple[int | None, bool]:
    """-> (sekundy UTC, tylko dzień). Czas bez strefy traktowany jako UTC."""
    try:
        d = datetime.fromisoformat(tekst.strip().replace("Z", "+00:00"))
    except ValueError:
        return None, False
    czas = int((d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp())
    return (None if czas > time.time() + 600 else czas), len(tekst.strip()) == 10


def artykul_z_html(html: str, url: str) -> dict | None:
    """Tytuł, opis i data publikacji ze strony artykułu: og:title, JSON-LD datePublished, meta albo time, data w adresie."""
    so = BeautifulSoup(html, "html.parser")
    og = so.select_one('meta[property="og:title"]')
    tytul = (og.get("content") if og else None) or (so.title.get_text() if so.title else "")
    data = next((m["content"] for m in (so.select_one(f'meta[{s}]') for s in (
        'property="article:published_time"', 'itemprop="datePublished"', 'name="pubdate"', 'name="date"')) if m and m.get("content")), None)
    if not data:
        m = re.search(r'"datePublished"\s*:\s*"([^"]+)"', " ".join(x.string or "" for x in so.select('script[type="application/ld+json"]')))
        t = so.select_one("time[datetime]")
        u = re.search(r"/(20\d\d)/(\d\d)/(\d\d)/", url)
        data = m.group(1) if m else t["datetime"] if t else "-".join(u.groups()) if u else None
    czas, tylko_data = _czas_iso(data) if data else (None, False)
    opis = so.select_one('meta[property="og:description"]')
    tytul = re.sub(r"\s+", " ", tytul).strip()
    return {"title": tytul, "link": url, "summary": opis.get("content", "") if opis else "", "czas": czas,
            "tylko_data": tylko_data} if tytul else None


_html_artykuly: dict = {}  # adres artykułu -> wpis; strona artykułu czytana raz


def _wpisy_html(klient, strona: str, waznosc: int = 1800) -> list:
    """Serwis bez RSS (D40): lista ze strony głównej co 30 min, każdy nowy artykuł czytany raz (tytuł i data)."""
    with _rss_blokada:
        blokada = _rss_blokady.setdefault(strona, threading.Lock())
    with blokada:
        zapis = _rss_pamiec.get(strona)
        if not zapis or time.time() - zapis[0] > waznosc:
            r = klient.get(strona)
            r.raise_for_status()
            nowe = [u for u in lista_z_html(r.text, str(r.url)) if u not in _html_artykuly]

            def czytaj(u):
                try:
                    o = klient.get(u)
                    o.raise_for_status()
                    _html_artykuly[u] = artykul_z_html(o.text, u)
                except httpx.HTTPError:
                    pass  # artykuł spróbuje się wczytać przy następnym odświeżeniu
            with ThreadPoolExecutor(4) as pula:  # najwyżej 4 zapytania naraz do jednego serwisu
                list(pula.map(czytaj, nowe))
            zapis = _rss_pamiec[strona] = (time.time(), [w for u in lista_z_html(r.text, str(r.url)) if (w := _html_artykuly.get(u))])
    return zapis[1]


def _kanal(sekcja: str) -> str:
    """Agencje i serwisy ogólne (D95) należą do pozostałych wiadomości, nie do ramki portali branżowych."""
    return sekcja if sekcja == ustawienia.AGENCJE else f"Branżowe: {sekcja}"


def _branzowy(klient, sekcja: str, serwis: str, url: str, nazwy: tuple, tematy: tuple, html: bool = False) -> list[Artykul]:
    wynik = []
    for e in (_wpisy_html if html else _wpisy_kanalu)(klient, url):
        tytul, link = (e.get("title") or "").strip(), e.get("link") or ""
        if html:  # tytuł strony bywa z nazwą serwisu: „Architektura w rytmie życia - BUILDER POLSKA”
            tytul = re.sub(rf"\s[-|–]\s[^-|–]*{re.escape(serwis.split()[0])}[^-|–]*$", "", tytul, flags=re.IGNORECASE)
        opis = re.sub(r"<[^>]+>", " ", e.get("summary") or "")
        pasuje, temat = dopasuj(f"{tytul} {opis}", nazwy, tematy)
        if tytul and link.startswith(("https://", "http://")) and pasuje:
            wynik.append(Artykul(tytul, link, serwis, _kanal(sekcja), e["czas"] if html else _czas_wpisu(e, url),
                                 temat=temat, tylko_data=bool(e.get("tylko_data")), kraj=KRAJ_KANALU.get(url)))
    return wynik


def _tematy_google(klient, url: str, nazwy: tuple, tematy: tuple) -> list[Artykul]:
    """Google News po tematach spółki, także bez jej nazwy (D35). Tylko artykuły z nazwą albo tematem w tytule:
    dopasowanie Google w samej treści dawało w pomiarze głównie szum (np. złącza przy temacie „NAND”)."""
    wynik = []
    for a in _rss(klient, url, "Google News – tematy", None, None):
        pasuje, a.temat = dopasuj(a.tytul, nazwy, tematy)
        if pasuje:
            wynik.append(a)
    return wynik


def _rss(klient, url: str, kanal: str, wydawca: str | None, slowa: tuple | None) -> list[Artykul]:
    r = klient.get(url)
    if r.status_code == 429:
        time.sleep(PRZERWA_429)
        r = klient.get(url)
    r.raise_for_status()
    wynik = []
    for e in feedparser.parse(r.content).entries:
        tytul, link = (e.get("title") or "").strip(), e.get("link") or ""
        if not tytul or not link:
            continue
        wyd = wydawca or (e.get("source") or {}).get("title") or e.get("news_source") or kanal
        if not wydawca and tytul.endswith(f" - {wyd}"):
            tytul = tytul[: -len(wyd) - 3]  # Google News dopisuje wydawcę do tytułu
        if slowa and not dotyczy(tytul + " " + (e.get("summary") or ""), slowa):
            continue
        wynik.append(Artykul(tytul, link, wyd, kanal, _czas_wpisu(e), strona=(e.get("source") or {}).get("href")))
    return wynik


def _google(klient, url: str, kanal: str, slowa: tuple) -> list[Artykul]:
    with _google_naraz:
        return _rss(klient, url, kanal, None, slowa)


def _lokalne(artykuly: list[Artykul], kraj: str, jezyk: str | None) -> list[Artykul]:
    for a in artykuly:
        a.kraj = lokalne_.kraj_artykulu(kraj, jezyk, a.tytul, a.strona)
    return [a for a in artykuly if a.kraj]


def _bing(klient, url: str, kanal: str, slowa: tuple) -> list[Artykul]:
    """Bing News: adres wydawcy z parametru `url` przekierowania; wpisy starsze niż 7 dni odpadają tutaj, bo kanał
    nie ma pewnego filtra czasu."""
    wynik = []
    for a in _rss(klient, url, kanal, None, slowa):
        a.url = parse_qs(urlsplit(a.url).query).get("url", [a.url])[0]
        if a.url.startswith(("https://", "http://")) and (a.czas is None or time.time() - a.czas <= 7 * 86400):
            a.strona = "{0.scheme}://{0.netloc}".format(urlsplit(a.url))
            wynik.append(a)
    return wynik


def _zachod(artykuly: list[Artykul], kraj: str) -> list[Artykul]:
    for a in artykuly:
        a.kraj = kraj
    return artykuly


def strona_spolki(strona: str | None, nazwy: tuple) -> bool:
    """D126: domena samej spółki (nazwa.com, news.nazwa.com, nazwa-group.com), nie serwis z nazwą w adresie (nazwablog.com)."""
    czlony = (urlsplit(strona or "").hostname or "").split(".")[:-1]
    klucze = [k for n in nazwy if len(k := re.sub(r"[\W_]", "", _bez_akcentow(n))) >= 3]
    return any(re.fullmatch(rf"{re.escape(k)}(-.+|group)?", c) for k in klucze for c in czlony)


def _ogranicz(artykuly: list[Artykul]) -> list[Artykul]:
    """D119, D125: limit prasy lokalnej i wydań USA i Europy, na zmianę z każdego kraju od najnowszych; kraj giełdy
    i kanały główne bez limitu."""
    nadmiar = set()
    for grupa, limit in ((1, LIMIT_ZACHODU), (2, LIMIT_LOKALNYCH)):
        kraje: dict[str, list] = {}
        for a in artykuly:
            if a.kraj and a.grupa == grupa:
                kraje.setdefault(a.kraj, []).append(a)
        nadmiar |= {id(a) for a in [a for runda in zip_longest(*kraje.values()) for a in runda if a][limit:]}
    return [a for a in artykuly if id(a) not in nadmiar]


def _reuters_ap(klient, url: str, slowa: tuple) -> list[Artykul]:
    """D95: tytuły Reutera i AP z Google News, bez stron notowań („… | Stock Price & Latest News”)."""
    return [a for a in _rss(klient, url, "Google News – Reuters i AP", None, slowa) if "Stock Price & Latest News" not in a.tytul]


def _yahoo(symbol: str) -> list[Artykul]:
    wynik = []
    for n in yf.Ticker(symbol).news or []:
        c = n.get("content", n)
        url = (c.get("canonicalUrl") or {}).get("url") or (c.get("clickThroughUrl") or {}).get("url")
        if not c.get("title") or not url:
            continue
        d = c.get("pubDate")
        czas = int(datetime.fromisoformat(d.replace("Z", "+00:00")).timestamp()) if isinstance(d, str) else None
        wynik.append(Artykul(c["title"], url, (c.get("provider") or {}).get("displayName") or "Yahoo Finance",
                             "Yahoo Finance", czas))
    return wynik


def _finnhub(symbol: str) -> list[Artykul]:
    k = finnhub.klucz()
    if not k:
        raise LookupError("brak klucza Finnhub")
    dzis = datetime.now(timezone.utc).date()
    r = httpx.get(f"{finnhub.ADRES}/company-news", headers={"X-Finnhub-Token": k}, timeout=15,
                  params={"symbol": symbol, "from": (dzis - timedelta(days=7)).isoformat(), "to": dzis.isoformat()})
    r.raise_for_status()
    return [Artykul(x["headline"], x["url"], x.get("source") or "Finnhub", "Finnhub", x.get("datetime"))
            for x in r.json() if x.get("headline") and x.get("url")]


def _klucz_url(url: str) -> str:
    u = urlsplit(url.lower())
    if "news.google." in u.netloc:
        return url  # przekierowanie Google: jedyny pewny klucz to cały adres
    # parametry zostają (np. finnhub.io/api/news?id=…), poza znacznikami śledzącymi
    zapytanie = "&".join(sorted(x for x in u.query.split("&") if x and not x.startswith(SLEDZACE)))
    return u.netloc.removeprefix("www.") + u.path.rstrip("/") + ("?" + zapytanie if zapytanie else "")


def _klucz_tytulu(tytul: str) -> str:
    # znaki samogłosek pism indyjskich i tajskiego nie są dla \w literami, a bez nich zostają same spółgłoski
    return re.sub(r"[^\w\u0900-\u0dff\u0e00-\u0e7f]+", " ", _bez_akcentow(tytul)).strip()


# słowa bez znaczenia przy porównywaniu tytułów (EN i PL)
STOP = frozenset("a an the to of in on for and or with at by from as is are its it this that after over says reports "
                 "w i na z do o sie ze za po od dla jak czy to nie".split())
PODOBIENSTWO = 0.75     # wspólne słowa / wszystkie słowa dwóch tytułów (Jaccard)
OKNO_PRZEDRUKU = 48 * 3600
# tytuły, które tylko powtarzają rekomendację lub cenę docelową analityka (D36); ocena treści przez AI w etapie 6
REKOMENDACJA = re.compile(
    r"price target|\bPT\b|upgrade[sd]?\b|downgrade[sd]?\b|initiates? coverage|reiterate[sd]?|\b(buy|sell|hold|neutral|"
    r"outperform|underperform|overweight|underweight|equal[- ]weight|market perform) rating|rating (on|for)\b|"
    r"analysts? (raise|cut|lift|lower|boost|see|says?|bullish|bearish)|street-high|top pick|"
    r"cen[aęy] docelow|rekomendacj|podnosi (cenę|wycenę)|obniża (cenę|wycenę)|zaleca (kupno|sprzedaż)|\bDM\b .*(kupuj|sprzedaj|trzymaj)",
    re.IGNORECASE)


def rekomendacja(tytul: str) -> bool:
    return bool(REKOMENDACJA.search(tytul))


def _slowa_tytulu(tytul: str) -> frozenset:
    """Słowa tytułu; w pismach bez spacji pary sąsiednich znaków."""
    wynik = set()
    for w in re.findall(rf"[{_BEZ_SPACJI}]+|[^{_BEZ_SPACJI}\s]+", _klucz_tytulu(tytul)):
        wynik |= {w[i:i + 2] for i in range(len(w) - 1)} if re.match(f"[{_BEZ_SPACJI}]", w) else {w}
    return frozenset(w for w in wynik if len(w) > 1 and w not in STOP)


def podobne(a: frozenset, b: frozenset) -> bool:
    return min(len(a), len(b)) >= 4 and len(a & b) / len(a | b) >= PODOBIENSTWO


def deduplikuj(artykuly: list[Artykul]) -> list[Artykul]:
    """Ten sam artykuł z kilku kanałów lub portali zostaje raz (D37): po adresie, po tytule i po podobnym tytule w ciągu
    48 godz. (przedruk z lekko zmienionym tytułem). Zostaje najwcześniejsza publikacja; reszta trafia do „także”:
    inny wydawca po nazwie wydawcy, ten sam wydawca z innego kanału po nazwie kanału. Link Google News (D95: skaner nie
    może go otworzyć) zastępuje adres i wydawca kopii o tym samym tytule."""
    wynik, po_url, po_tytule, slowa = [], {}, {}, []
    for a in sorted(artykuly, key=lambda x: x.czas if x.czas is not None else float("inf")):
        ku, kt, sa = _klucz_url(a.url), _klucz_tytulu(a.tytul), _slowa_tytulu(a.tytul)
        pierwszy = po_url.get(ku) or po_tytule.get(kt) or next(
            (p for p, sp in slowa if podobne(sa, sp) and (a.czas is None or p.czas is None or abs(a.czas - p.czas) <= OKNO_PRZEDRUKU)), None)
        if pierwszy:
            if "news.google.com" in pierwszy.url and "news.google.com" not in a.url and po_tytule.get(kt) is pierwszy:
                pierwszy.url, pierwszy.strona, po_url[ku] = a.url, a.strona, pierwszy
                pierwszy.wydawca, a.wydawca = a.wydawca, pierwszy.wydawca
            wpis = a.wydawca if a.wydawca != pierwszy.wydawca else a.kanal
            if wpis not in (pierwszy.kanal, pierwszy.wydawca) and wpis not in pierwszy.takze:
                pierwszy.takze.append(wpis)
            if a.temat is None:
                pierwszy.temat = None  # któraś kopia wymienia spółkę
            # artykuł jest też bliżej kraju giełdy albo w kanale głównym: ich kolejka i limit
            pierwszy.grupa, pierwszy.kraj = min((pierwszy.grupa, pierwszy.kraj), (a.grupa, a.kraj), key=lambda x: (x[0], x[1] is not None))
            continue
        po_url[ku], po_tytule[kt] = a, a
        slowa.append((a, sa))
        wynik.append(a)
    return wynik


def _nazwy_branzowe(nazwa: str, nazwy: tuple) -> tuple:
    """Kanały branżowe czytają cały serwis: tylko pełne nazwy (bez pierwszego słowa i krótkiego symbolu, np. „O”, „C”)."""
    return tuple(_bez_akcentow(n) for n in (nazwy or (lokalne_.bez_formy_prawnej(nazwa),)) if len(n) >= (2 if _ZNAK_CJK.search(n) else 3))


def branzowe_spolek(spolki: list[dict]) -> dict[str, dict]:
    """D47: artykuły z portali branżowych dla wielu spółek naraz, bez reszty kanałów; każdy kanał pobierany raz
    (wspólna pamięć z zbierz). spolki: {ticker, nazwa, serwisy, nazwy, tematy} -> ticker: {artykuly, bledy}.
    Artykuły po deduplikacji, z flagą rekomendacji – jak w sekcji „Z portali branżowych”."""
    kanaly = {(url, html) for x in spolki for _, _, url, html in x["serwisy"]}
    with nowy_klient() as klient:
        def pobierz(k):
            try:
                (_wpisy_html if k[1] else _wpisy_kanalu)(klient, k[0])
                return k, None
            except Exception as e:  # noqa: BLE001 - jawny stan: serwis bez danych, tylko typ błędu
                return k, f"HTTP {e.response.status_code}" if isinstance(e, httpx.HTTPStatusError) else type(e).__name__

        with ThreadPoolExecutor(16) as pula:
            bledy = {k[0]: b for k, b in pula.map(pobierz, kanaly) if b}
        wynik = {}
        for x in spolki:
            nazwy = _nazwy_branzowe(x["nazwa"], tuple(x["nazwy"]))
            artykuly = [a for sekcja, serwis, url, html in x["serwisy"] if url not in bledy
                        for a in _branzowy(klient, sekcja, serwis, url, nazwy, tuple(x["tematy"]), html)]
            for a in artykuly:
                a.rekomendacja = rekomendacja(a.tytul)
            wynik[x["ticker"]] = {"artykuly": deduplikuj(artykuly),
                                  "bledy": [s for _, s, url, _ in x["serwisy"] if url in bledy]}
    return wynik


def zbierz(gielda_xtb: str, nazwa: str, symbol: str, symbol_yahoo: str | None, symbol_usa: str | None,
           serwisy: tuple = (), nazwy: tuple = (), tematy: tuple = (), lokalne: dict | None = None):
    """-> (artykuły od najnowszych, stany kanałów). Kanał z błędem nie przerywa reszty.
    serwisy: (sekcja, nazwa, adres, html) z bazy źródeł dla branż spółki (D35, D50); nazwy i tematy: filtr kanałów
    branżowych (dane/tematy_spolek.json); lokalne: język -> nazwy spółki, szukanie w prasie 13 krajów (D117), None = bez.
    D125, D126: każda spółka szukana w kraju giełdy, w USA i Europie i w prasie 13 krajów."""
    nazwa = lokalne_.bez_formy_prawnej(nazwa)
    potoczne = tuple(n for n in (lokalne or {}).get("en", ()) if _bez_akcentow(n) != _bez_akcentow(nazwa))
    lacinskie = tuple(sorted((*potoczne, nazwa), key=len))  # krótsza pierwsza: „BMW” przed „Bayerische Motoren Werke”
    slowa = slowa_kluczowe(nazwa, symbol) + tuple(map(_bez_akcentow, potoczne))
    nazwy = _nazwy_branzowe(nazwa, nazwy)
    wyl = ustawienia.wylaczone()  # D30: wyłączony kanał nie jest odpytywany
    zrodlo = lambda s: ("agencje", ustawienia.AGENCJE) if s[0] == ustawienia.AGENCJE else ("portale", "Portale branżowe")
    wylaczone = list(dict.fromkeys(zrodlo(s)[1] for s in serwisy if zrodlo(s)[0] in wyl))
    serwisy = tuple(s for s in serwisy if zrodlo(s)[0] not in wyl)
    q = lambda zapytanie, jezyk: f"https://news.google.com/rss/search?q={quote_plus(zapytanie)}+when:7d&{GOOGLE[jezyk]}"
    with nowy_klient() as klient:
        zadania = {
            "Yahoo Finance": lambda: _yahoo(symbol_yahoo) if symbol_yahoo else [],
            "Finnhub": lambda: _finnhub(symbol_usa),
            "Google News EN": lambda: _rss(klient, q(f'"{nazwa}" {symbol} stock', "en"), "Google News EN", None, slowa),
            "Google News PL": lambda: _rss(klient, q(f'"{nazwa}" akcje', "pl"), "Google News PL", None, slowa),
            "Google News – Reuters i AP": lambda: [
                a for s in REUTERS_AP for a in _reuters_ap(klient, q(f'"{lacinskie[0]}" {s}', "en"), slowa)],
            "Seeking Alpha": lambda: _rss(klient, f"https://seekingalpha.com/api/sa/combined/{symbol_usa}.xml",
                                          "Seeking Alpha", "Seeking Alpha", None),
            "Nasdaq": lambda: _rss(klient, f"https://www.nasdaq.com/feed/rssoutbound?symbol={symbol_usa}", "Nasdaq", None, None),
            "Bankier.pl": lambda: _rss(klient, "https://www.bankier.pl/rss/wiadomosci.xml", "Bankier.pl", "Bankier.pl", slowa),
            "Strefa Inwestorów": lambda: _rss(klient, "https://strefainwestorow.pl/rss.xml", "Strefa Inwestorów",
                                              "Strefa Inwestorów", slowa),
        }
        kanaly = KANALY_GIELDY.get(gielda_xtb, KANALY_EUROPY)
        dom = tickery.GIELDY.get(gielda_xtb, ("", None))[1]
        rynek = tickery.INSTRUMENTY.get(f"{symbol}.{gielda_xtb}")
        if rynek:  # D84: kryptowaluta albo para walut – zapytania z listy instrumentów, bez filtra słów (P17)
            zadania["Google News EN"] = lambda: _rss(klient, q(rynek[1], "en"), "Google News EN", None, None)
            zadania["Google News PL"] = lambda: _rss(klient, q(rynek[2], "pl"), "Google News PL", None, None)
            # P21: zapytanie trafia też w treść artykułów nie na temat, więc tytuł musi wymieniać kryptowalutę
            zadania["Google News – Reuters i AP"] = lambda: [a for s in REUTERS_AP for a in _reuters_ap(
                klient, q(f"{rynek[1]} {s}", "en"), (rynek[0].lower(), symbol.lower(), "crypto", "cryptocurrency"))]
            kanaly = ("Yahoo Finance", "Google News EN") + (("Google News PL",) if rynek[2] else ())
            kanaly += ("Google News – Reuters i AP",) if gielda_xtb == "KR" else ()
        if tematy:
            jezyk = "pl" if gielda_xtb == "PL" else "en"
            url = q(" OR ".join(f'"{t}"' for t in tematy), jezyk)
            zadania["Google News – tematy"] = lambda: _tematy_google(klient, url, nazwy, tematy)
            kanaly += ("Google News – tematy",)
        for sekcja, serwis, url, html in serwisy:
            k = f"{_kanal(sekcja)}|{serwis}"
            zadania[k] = lambda sekcja=sekcja, serwis=serwis, url=url, html=html: _branzowy(klient, sekcja, serwis, url, nazwy, tematy, html)
            kanaly += (k,)
        # D126: nazwa i „new information” w języku wydania, w każdym kraju dla każdej spółki; bez cudzysłowu i bez OR (Bing News
        # zwraca wtedy 0 wpisów). Google na końcu, bo zapytania do niego czekają na siebie; kraj giełdy pierwszy.
        zachod = () if rynek else tuple(dict.fromkeys(k for k in (dom, *lokalne_.ZACHOD) if k))
        for kanal, wydania in (
                (BING_ZACHOD, [(k, lokalne_.ZACHOD[k][2], None) for k in zachod]), (BING_LOKALNE, lokalne_.BING if lokalne is not None else ()),
                (GOOGLE_ZACHOD, [(k, lokalne_.ZACHOD[k][1], None) for k in zachod if lokalne_.ZACHOD[k][1]]),
                (GOOGLE_LOKALNE, lokalne_.GOOGLE if lokalne is not None else ())):
            if not wydania:
                continue
            if ustawienia.zrodlo_kanalu(kanal) in wyl:
                wylaczone.append(kanal)
                continue
            bing = kanal in (BING_ZACHOD, BING_LOKALNE)
            for kraj, parametry, jezyk in wydania:
                miejscowe, jezyk_w = (lokalne or {}).get(jezyk, ()), lokalne_.jezyk_wydania(parametry)
                szukane = (*miejscowe[:1], *(() if bing and miejscowe else lacinskie if kraj == dom else lacinskie[:1]))
                pelne = tuple(map(_bez_akcentow, (*miejscowe, *lacinskie)))
                zapytania = [(f"{n} {lokalne_.NOWE_INFORMACJE[jezyk_w]}", pelne) for n in szukane]
                if kraj == dom and (bing or dom not in ("US", "PL")):  # USA i GPW mają je w „Google News EN” i „Google News PL”
                    slowo = "" if bing else f" {lokalne_.ZACHOD[kraj][3]}"
                    zapytania += [(f'"{n}"{slowo}', pelne + slowa_kluczowe(nazwa, "")) for n in szukane]
                for nr, (zapytanie, filtr) in enumerate(zapytania):
                    if bing:
                        funkcja, url = _bing, f"https://www.bing.com/news/search?q={quote_plus(zapytanie)}&format=rss&{parametry}"
                    else:
                        funkcja, url = _google, f"https://news.google.com/rss/search?q={quote_plus(zapytanie)}+when:7d&{parametry}"

                    def szukaj(f=funkcja, url=url, kanal=kanal, filtr=filtr, kraj=kraj, jezyk=jezyk, zostaw=kraj == dom or jezyk_w == "en"):
                        lista = [a for a in f(klient, url, kanal, filtr) if zostaw or not strona_spolki(a.strona, lacinskie)]
                        return _lokalne(lista, kraj, jezyk) if kraj in lokalne_.KRAJE else _zachod(lista, kraj)
                    k = f"{kanal}|{(lokalne_.KRAJE.get(kraj) or lokalne_.ZACHOD[kraj])[0]}|{parametry}|{nr}"
                    zadania[k] = szukaj
                    kanaly += (k,)

        def uruchom(k):
            start = time.time()
            if ustawienia.zrodlo_kanalu(k) in wyl:
                return k, [], ustawienia.WYLACZONE, 0
            try:
                return k, zadania[k](), None, time.time() - start
            except Exception as e:  # noqa: BLE001 - jawny stan „brak danych z X” w interfejsie, tylko typ błędu
                opis = f"HTTP {e.response.status_code}" if isinstance(e, httpx.HTTPStatusError) else type(e).__name__
                return k, [], opis, time.time() - start

        with ThreadPoolExecutor(min(len(kanaly), 16)) as pula:
            wyniki = list(pula.map(uruchom, kanaly))
    wszystkie = [a for _, lista, _, _ in wyniki for a in lista]
    for a in wszystkie:
        a.typ = typ_wg_wydawcy(a.wydawca)
        a.rekomendacja = rekomendacja(a.tytul)
        # kanały główne spółki z USA i z GPW są z kraju jej giełdy
        a.grupa = 2 if a.kraj in lokalne_.KRAJE else 0 if (a.kraj or (dom if dom in ("US", "PL") else "")) == dom else 1
    artykuly = _ogranicz(sorted(deduplikuj(wszystkie), key=lambda a: a.czas or 0, reverse=True))
    stany = [{"kanal": k, "ile": len(lista), "blad": blad} for k, lista, blad, _ in wyniki if "|" not in k]
    # kanały branżowe: jeden stan na sekcję, z nazwą serwisów bez danych
    for sekcja in dict.fromkeys(s[0] for s in serwisy):
        moje = [(k.split("|")[1], lista, blad) for k, lista, blad, _ in wyniki if k.startswith(f"{_kanal(sekcja)}|")]
        if moje:
            bledy = [f"{s} ({b})" for s, _, b in moje if b]
            stany.append({"kanal": _kanal(sekcja), "ile": sum(len(x) for _, x, _ in moje), "serwisy": len(moje),
                          "blad": f"{len(bledy)} z {len(moje)} serwisów bez danych: {', '.join(bledy)}" if bledy else None})
    for kanal in (GOOGLE_ZACHOD, BING_ZACHOD, GOOGLE_LOKALNE, BING_LOKALNE):
        if moje := [(k.split("|")[1], lista, blad) for k, lista, blad, _ in wyniki if k.startswith(f"{kanal}|")]:
            bledy = list(dict.fromkeys(f"{kraj} ({b})" for kraj, _, b in moje if b))
            stany.append({"kanal": kanal, "ile": sum(len(x) for _, x, _ in moje),
                          "blad": f"bez danych: {', '.join(bledy)}" if bledy else None})
    stany += [{"kanal": k, "ile": 0, "blad": ustawienia.WYLACZONE} for k in wylaczone]
    return [asdict(a) for a in artykuly], stany


def czasy_wpisow(adres: str, html: bool) -> list[int | None]:
    """Kontrola bazy źródeł (D50): czasy wpisów serwisu, pobrane na świeżo."""
    with nowy_klient() as klient:
        if html:
            return [e["czas"] for e in _wpisy_html(klient, adres, 0)]
        return [_czas_wpisu(e, adres) for e in _wpisy_kanalu(klient, adres, 0)]
