"""Raporty z relacji inwestorskich (D12, D29). USA: SEC EDGAR; GPW: komunikaty ESPI/EBI ze strony spółki na Bankier.pl.
Wychodzi tylko symbol spółki (do SEC także adres kontaktowy w User-Agent, którego SEC wymaga - D10).
Treść z sieci to dane: tytuły trafiają do interfejsu wyłącznie jako tekst."""
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import datetime
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup

from zrodla.wiadomosci import PRZEGLADARKA

SEC = "SEC EDGAR"
BANKIER = "Bankier.pl"
WARSZAWA = ZoneInfo("Europe/Warsaw")

FORMY = {"8-K": "Raport bieżący", "6-K": "Raport bieżący emitenta zagranicznego", "10-Q": "Raport kwartalny",
         "10-K": "Raport roczny", "20-F": "Raport roczny emitenta zagranicznego",
         "40-F": "Raport roczny emitenta zagranicznego"}
OKRESOWE = {"10-Q", "10-K", "20-F", "40-F"}
# punkty raportu 8-K (formularz SEC), skrócone po polsku
PUNKTY_8K = {
    "1.01": "istotna umowa", "1.02": "rozwiązanie istotnej umowy", "1.05": "incydent cyberbezpieczeństwa",
    "2.01": "nabycie lub zbycie aktywów", "2.02": "wyniki finansowe", "2.03": "nowe zobowiązanie finansowe",
    "2.05": "koszty restrukturyzacji", "2.06": "odpis z tytułu utraty wartości", "3.01": "notowanie akcji na giełdzie",
    "3.02": "niezarejestrowana sprzedaż akcji", "3.03": "zmiana praw akcjonariuszy", "4.01": "zmiana audytora",
    "4.02": "korekta wcześniejszych sprawozdań", "5.01": "zmiana kontroli nad spółką", "5.02": "zmiany we władzach spółki",
    "5.03": "zmiana statutu", "5.07": "głosowanie akcjonariuszy", "7.01": "ujawnienie informacji (Reg FD)",
    "8.01": "inne zdarzenia", "9.01": "sprawozdania i załączniki",
}
# punkty 8-K, które zwykle zmieniają ocenę spółki (D107); wyniki (2.02) osobno, reszta to głównie formalności
WAZNE_8K = {"1.01", "1.02", "1.05", "2.01", "2.05", "2.06", "3.01", "4.01", "4.02", "5.01", "5.02"}
# tytuły komunikatów GPW z wynikami: „Wyniki finansowe QSr 3/2026”, „Raport kwartalny…”
WYNIKI_GPW = re.compile(r"^Wyniki finansowe|raport (kwartalny|półroczny|roczny)", re.IGNORECASE)
# 6-K nie ma punktów jak 8-K: wyniki kwartalne poznać po nazwie dokumentu, np. „a2026q3-przykładowy tickerquarterlyen.htm” (P8)
WYNIKI_6K = re.compile(r"quarter|result|earning", re.IGNORECASE)
MAX_TRESCI_RAPORTU = 60000  # znaków na streszczenie (P8: najdłuższy raport, komunikat i komentarz CFO – 46 tys.)
DOKUMENTOW_RAPORTU = 2  # załączniki 99.x do streszczenia: komunikat prasowy i zwykle komentarz zarządu albo prezentacja


@dataclass
class Raport:
    tytul: str
    url: str
    czas: int | None      # przyjęcie przez SEC / publikacja ESPI, sekundy UTC
    typ: str              # 8-K, 10-Q, ESPI, EBI…
    zrodlo: str
    wyniki: bool = False  # raport okresowy albo komunikat o wynikach
    waga: str | None = None  # ocena redakcji Bankier.pl (ważny, średni), nie skanera
    zalaczniki: list | None = field(default_factory=list)  # [{typ, opis, url}]; None = nie udało się pobrać
    wazny: bool = False   # D107: 8-K z punktem z WAZNE_8K albo komunikat GPW ważny według Bankier.pl; bez raportów z wynikami


# ---------- SEC EDGAR ----------

_sec_blokada = threading.Lock()
_sec_ostatnie = [0.0]
_ciki = {"czas": 0.0, "mapa": {}}


def _sec_get(klient: httpx.Client, url: str) -> httpx.Response:
    with _sec_blokada:  # limit SEC: 10 zapytań/s (D10)
        przerwa = 0.11 - (time.monotonic() - _sec_ostatnie[0])
        if przerwa > 0:
            time.sleep(przerwa)
        _sec_ostatnie[0] = time.monotonic()
    r = klient.get(url)
    r.raise_for_status()
    return r


def cik(klient: httpx.Client, symbol: str) -> int | None:
    """Numer CIK spółki z listy symboli SEC (odświeżanej raz na dobę)."""
    if time.time() - _ciki["czas"] > 86400:
        dane = _sec_get(klient, "https://www.sec.gov/files/company_tickers.json").json()
        _ciki.update(czas=time.time(), mapa={v["ticker"].upper(): int(v["cik_str"]) for v in dane.values()})
    return _ciki["mapa"].get(symbol.upper())


def _czas_iso(tekst: str) -> int | None:
    try:
        return int(datetime.fromisoformat(tekst.replace("Z", "+00:00")).timestamp())
    except (AttributeError, ValueError):
        return None


def z_edgar(ostatnie: dict, nr_cik: int, limit: int = 40) -> list[tuple[Raport, str]]:
    """Raporty z odpowiedzi data.sec.gov/submissions (pole filings.recent) -> [(raport, adres strony z załącznikami)].
    Pomija formularze spoza relacji inwestorskich (np. Form 4 insiderów, 13F)."""
    wynik = []
    for i, forma in enumerate(ostatnie["form"]):
        rdzen = forma.removesuffix("/A")
        if rdzen not in FORMY:
            continue
        nr = ostatnie["accessionNumber"][i]
        folder = f"https://www.sec.gov/Archives/edgar/data/{nr_cik}/{nr.replace('-', '')}"
        punkty = [p for p in (ostatnie.get("items") or [""] * (i + 1))[i].split(",") if p]
        tytul = FORMY[rdzen]
        if rdzen == "8-K":
            nazwy = [PUNKTY_8K.get(p, f"punkt {p}") for p in punkty if p != "9.01"] or \
                    [PUNKTY_8K["9.01"] for p in punkty if p == "9.01"]
            if nazwy:
                tytul += ": " + ", ".join(nazwy)
        elif rdzen in OKRESOWE and ostatnie.get("reportDate", [""] * (i + 1))[i]:
            tytul += f" za okres do {ostatnie['reportDate'][i]}"
        if forma.endswith("/A"):
            tytul += " (korekta)"
        dokument = ostatnie["primaryDocument"][i]
        czas = _czas_iso(ostatnie["acceptanceDateTime"][i]) or _czas_iso(ostatnie["filingDate"][i] + "T00:00:00+00:00")
        raport = Raport(tytul, f"{folder}/{dokument}" if dokument else f"{folder}/", czas, forma, SEC,
                        rdzen in OKRESOWE or "2.02" in punkty or (rdzen == "6-K" and bool(WYNIKI_6K.search(dokument or ""))))
        raport.wazny = rdzen == "8-K" and not raport.wyniki and bool(WAZNE_8K & set(punkty))
        wynik.append((raport, f"{folder}/{nr}-index.html"))
        if len(wynik) >= limit:
            break
    return wynik


def zalaczniki_z_indeksu(html: str) -> list[dict]:
    """Załączniki 99.x (komunikaty prasowe, prezentacje) ze strony indeksu raportu SEC."""
    wynik = []
    for tr in BeautifulSoup(html, "html.parser").select("table.tableFile tr"):
        td = tr.find_all("td")
        if len(td) < 4 or not td[2].a:
            continue
        typ, opis, href = td[3].get_text(strip=True), td[1].get_text(" ", strip=True), td[2].a["href"]
        if typ.startswith("EX-99") and href.startswith("/Archives/"):
            plik = td[2].a.get_text(strip=True)
            wynik.append({"typ": typ, "opis": opis if opis and opis != typ else plik, "url": "https://www.sec.gov" + href})
    return wynik


def edgar(symbol: str, user_agent: str, ile_z_zalacznikami: int = 12, limit: int = 40) -> list[Raport]:
    with httpx.Client(headers={"User-Agent": user_agent}, timeout=20) as klient:
        nr_cik = cik(klient, symbol)
        if not nr_cik:
            raise LookupError(f"SEC EDGAR nie zna symbolu {symbol}")
        ostatnie = _sec_get(klient, f"https://data.sec.gov/submissions/CIK{nr_cik:010d}.json").json()["filings"]["recent"]
        pary = z_edgar(ostatnie, nr_cik, limit)
        do_pobrania = [p for p in pary if p[0].typ.removesuffix("/A") in ("8-K", "6-K")][:ile_z_zalacznikami]

        def zalaczniki(para):
            raport, indeks = para
            try:
                raport.zalaczniki = zalaczniki_z_indeksu(_sec_get(klient, indeks).text)
            except httpx.HTTPError:
                raport.zalaczniki = None  # jawny brak w interfejsie; link do raportu zostaje

        with ThreadPoolExecutor(4) as pula:
            list(pula.map(zalaczniki, do_pobrania))
    for raport, _ in pary:
        if raport.typ.startswith("6-K"):  # 6-K nie ma punktów jak 8-K: nazwa pliku mówi więcej niż nic
            raport.tytul += f" ({raport.url.rsplit('/', 1)[-1].rsplit('.', 1)[0]})"
    return [r for r, _ in pary]


# ---------- treść raportu wynikowego do streszczenia (D64) ----------

def streszczalny(r: dict) -> bool:
    """Komunikat o wynikach: 8-K (punkt 2.02) albo 6-K z wynikami z SEC, komunikat ESPI o wynikach z Bankier.pl.
    Raporty 10-Q i 10-K nie: liczby z nich są w komunikacie prasowym, a dokument ma ponad 100 stron."""
    if not r.get("wyniki"):
        return False
    return r.get("zrodlo") == BANKIER or r.get("typ", "").removesuffix("/A") in ("8-K", "6-K")


def tekst_html(html: str) -> str:
    s = BeautifulSoup(html, "html.parser")
    for x in s(["script", "style"]):
        x.decompose()
    return re.sub(r"\s+", " ", s.get_text(" ")).strip()


def dokumenty_raportu(r: dict) -> list[str]:
    """Adresy załączników do streszczenia: pierwsze EX-99 w HTML (komunikat prasowy, komentarz zarządu)."""
    if r.get("zalaczniki") is None:
        raise LookupError("brak danych z SEC EDGAR: nie udało się pobrać listy załączników")
    adresy = [z["url"] for z in r["zalaczniki"] if z["url"].lower().endswith((".htm", ".html"))][:DOKUMENTOW_RAPORTU]
    if not adresy:
        raise LookupError("raport bez komunikatu prasowego (załącznika EX-99)")
    return adresy


def tresc_raportu(r: dict, user_agent: str | None) -> list[dict]:
    """[{dokument, tekst}] razem do MAX_TRESCI_RAPORTU znaków. Pobiera tylko adresy z listy raportów skanera (SEC, Bankier.pl)."""
    if r.get("zrodlo") == BANKIER:
        odp = httpx.get(r["url"], headers=PRZEGLADARKA, follow_redirects=True, timeout=30)
        odp.raise_for_status()
        s = BeautifulSoup(odp.text, "html.parser")
        dokumenty = [{"dokument": "komunikat ESPI (Bankier.pl)", "tekst": tekst_html(str(s.select_one("article") or s))}]
    else:
        if not user_agent:
            raise LookupError("brak adresu kontaktowego dla SEC – wpisz go w Ustawieniach")
        with httpx.Client(headers={"User-Agent": user_agent}, timeout=30) as klient:
            dokumenty = [{"dokument": u.rsplit("/", 1)[-1], "tekst": tekst_html(_sec_get(klient, u).text)} for u in dokumenty_raportu(r)]
    reszta, wynik = MAX_TRESCI_RAPORTU, []
    for d in dokumenty:
        if reszta and d["tekst"]:
            wynik.append({**d, "tekst": d["tekst"][:reszta]})
            reszta = max(0, reszta - len(d["tekst"]))
    if not wynik:
        raise LookupError("pusty dokument raportu")
    return wynik


# ---------- ESPI/EBI przez Bankier.pl ----------

def z_bankiera(html: str) -> list[Raport]:
    """Lista komunikatów ze strony /gielda/notowania/akcje/{SYMBOL}/komunikaty (pomiar P0, D12)."""
    wynik = []
    for x in BeautifulSoup(html, "html.parser").select("div.m-quotes-announcements-item"):
        a, d = x.select_one("a.m-quotes-announcements-item__anchor"), x.select_one(".m-quotes-announcements-item__date")
        url = urljoin("https://www.bankier.pl/", a.get("href", "")) if a else ""
        if not url.startswith("https://www.bankier.pl/"):
            continue
        try:
            czas = int(datetime.strptime(d.get_text(strip=True), "%d.%m.%Y %H:%M").replace(tzinfo=WARSZAWA).timestamp())
        except (AttributeError, ValueError):
            czas = None
        tytul = a.get_text(" ", strip=True)
        zrodlo, waga = x.select_one(".-source"), x.select_one(".-priority")
        waga, wyniki = waga.get_text(strip=True).lower() if waga else None, bool(WYNIKI_GPW.search(tytul))
        wynik.append(Raport(tytul, url, czas, zrodlo.get_text(strip=True).upper() if zrodlo else "komunikat", BANKIER,
                            wyniki, waga, wazny=waga == "ważny" and not wyniki))
    return wynik


def bankier(symbol: str, strona: int = 1) -> list[Raport]:
    r = httpx.get(f"https://www.bankier.pl/gielda/notowania/akcje/{symbol}/komunikaty{f'/{strona}' if strona > 1 else ''}",
                  headers=PRZEGLADARKA, follow_redirects=True, timeout=20)
    r.raise_for_status()
    lista = z_bankiera(r.text)
    if not lista and strona == 1:  # każda spółka z GPW ma komunikaty: pusta lista to zmieniony układ strony, nie brak raportów (D100)
        raise LookupError("nie udało się odczytać listy komunikatów ze strony spółki")
    return lista


def historia(gielda_xtb: str, symbol: str, symbol_usa: str | None, sec_user_agent: str | None) -> list[Raport]:
    """Dłuższa lista do zdarzeń na wykresie (D107), bez załączników: USA 200 raportów, GPW 6 stron po 25 komunikatów;
    giełda bez źródła raportów - pusta lista."""
    if gielda_xtb == "US":
        if not sec_user_agent:
            raise LookupError("brak adresu kontaktowego dla SEC")
        return edgar(symbol_usa or symbol, sec_user_agent, 0, 200)
    if gielda_xtb == "PL":
        with ThreadPoolExecutor(3) as pula:
            return [r for lista in pula.map(lambda s: bankier(symbol, s), range(1, 7)) for r in lista]
    return []


def zbierz(gielda_xtb: str, symbol: str, symbol_usa: str | None, sec_user_agent: str | None) -> dict:
    """-> {zrodlo, raporty, blad}. Giełda bez źródła to jawny stan, nie pusta lista."""
    if gielda_xtb == "US":
        if not sec_user_agent:
            return {"zrodlo": SEC, "raporty": [], "blad": "brak adresu kontaktowego dla SEC (ustawienie sec_user_agent)"}
        return {"zrodlo": SEC, "raporty": [asdict(r) for r in edgar(symbol_usa or symbol, sec_user_agent)], "blad": None}
    if gielda_xtb == "PL":
        return {"zrodlo": BANKIER, "raporty": [asdict(r) for r in bankier(symbol)], "blad": None}
    return {"zrodlo": None, "raporty": [],
            "blad": "brak źródła raportów dla tej giełdy w 1. wersji (plan: kanał RSS strony relacji inwestorskich)"}
