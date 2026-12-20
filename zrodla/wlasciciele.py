"""Właściciele (etap 5b, D60, D62): struktura akcjonariatu i najwięksi inwestorzy z Yahoo, transakcje insiderów z Finnhub
(zapas: Yahoo), zgłoszenia 5% akcji (13D/13G) z SEC EDGAR, a dla GPW tabela akcjonariuszy i komunikaty z kategorii
„Akcjonariusze” z Bankier.pl. Wychodzi tylko symbol spółki (do SEC także adres kontaktowy, D10).
Treść z sieci to dane: nazwy inwestorów i tytuły komunikatów trafiają do interfejsu wyłącznie jako tekst."""
import math
import re
import time
from datetime import datetime, timedelta, timezone

import httpx
import yfinance as yf
from bs4 import BeautifulSoup

from zrodla import finnhub, raporty

NAGLOWEK = {"User-Agent": "SkanerGieldowy"}
PROG_ZMIANY = 2.0  # D62: zmiana akcji 10 największych w kwartale poniżej ±2% – „bez wyraźnej zmiany”


def _liczba(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else x


# ---------- Yahoo: struktura i najwięksi inwestorzy ----------

def pakiety(df, ile: int = 10) -> list[dict]:
    """institutional_holders / mutualfund_holders -> [{nazwa, akcje, udzial %, zmiana %, stan_na}]."""
    if df is None or df.empty:
        return []
    wynik = []
    for _, r in df.head(ile).iterrows():
        data = r.get("Date Reported")
        wynik.append({"nazwa": str(r.get("Holder", "")), "akcje": _liczba(r.get("Shares")),
                      "udzial": None if _liczba(r.get("pctHeld")) is None else _liczba(r.get("pctHeld")) * 100,
                      "zmiana": None if _liczba(r.get("pctChange")) is None else _liczba(r.get("pctChange")) * 100,
                      "stan_na": data.strftime("%Y-%m-%d") if hasattr(data, "strftime") else None})
    return wynik


def zmiana_lacznie(lista: list[dict]) -> dict:
    """Zmiana łącznej liczby akcji pozycji z listy w ostatnim kwartale (z udziału i zmiany każdej pozycji)."""
    teraz = przed = 0.0
    for p in lista:
        if p["akcje"] and p["zmiana"] is not None and p["zmiana"] > -100:
            teraz += p["akcje"]
            przed += p["akcje"] / (1 + p["zmiana"] / 100)
    if not przed:
        return {"zmiana": None, "tekst": "brak danych o zmianach", "poziom": None}
    z = (teraz / przed - 1) * 100
    tekst = "kupują" if z >= PROG_ZMIANY else "sprzedają" if z <= -PROG_ZMIANY else "bez wyraźnej zmiany"
    return {"zmiana": z, "tekst": tekst, "poziom": "nd"}  # D62: zmiana u instytucji bez oceny dobra/zła


def yahoo(symbol: str) -> dict:
    t = yf.Ticker(symbol)
    struktura = {}
    mh = t.major_holders
    if mh is not None and not mh.empty and "Value" in mh.columns:
        v = mh["Value"]
        g = lambda k: _liczba(v.get(k))  # noqa: E731
        struktura = {"insiderzy": None if g("insidersPercentHeld") is None else g("insidersPercentHeld") * 100,
                     "instytucje": None if g("institutionsPercentHeld") is None else g("institutionsPercentHeld") * 100,
                     "instytucje_w_obrocie": None if g("institutionsFloatPercentHeld") is None else g("institutionsFloatPercentHeld") * 100,
                     "liczba_instytucji": g("institutionsCount")}
    instytucje, fundusze = pakiety(t.institutional_holders), pakiety(t.mutualfund_holders)
    return {"struktura": struktura, "instytucje": instytucje, "fundusze": fundusze,
            "zmiana_instytucji": zmiana_lacznie(instytucje), "zmiana_funduszy": zmiana_lacznie(fundusze)}


# ---------- transakcje insiderów ----------

RODZAJE = {"P": "kupno", "S": "sprzedaż", "G": "darowizna", "A": "przyznanie akcji", "M": "wykonanie opcji",
           "X": "wykonanie opcji", "F": "akcje na podatek", "D": "zbycie na rzecz spółki", "C": "konwersja",
           "W": "dziedziczenie", "J": "inna"}


def podsumuj_insiderow(transakcje: list[dict]) -> dict:
    """D62: więcej zakupów niż sprzedaży – dobry; przewaga sprzedaży – przeciętny (nigdy słaby: plany 10b5-1, podatki)."""
    zakupy = [t for t in transakcje if t["kod"] == "P"]
    sprzedaze = [t for t in transakcje if t["kod"] == "S"]
    wart = lambda lista: sum(abs(t["wartosc"]) for t in lista if t["wartosc"])  # noqa: E731
    if len(zakupy) > len(sprzedaze):
        ocena = {"poziom": "dobry", "tekst": "przewaga zakupów"}
    elif sprzedaze:
        ocena = {"poziom": "sredni", "tekst": "przewaga sprzedaży" if len(sprzedaze) > len(zakupy) else "tyle samo zakupów i sprzedaży"}
    else:
        ocena = {"poziom": "nd", "tekst": "bez zakupów i sprzedaży"}
    return {"zakupy": len(zakupy), "sprzedaze": len(sprzedaze), "wartosc_zakupow": wart(zakupy),
            "wartosc_sprzedazy": wart(sprzedaze), "ocena": ocena}


def agreguj_finnhub(dane: list[dict], teraz: datetime | None = None) -> list[dict]:
    """Wiersze Finnhub (jedna cena = jeden wiersz) -> jedno zgłoszenie Form 4: osoba, rodzaj i dzień złożenia
    (zgłoszenie obejmuje często kilka dni transakcji; data w wierszu = ostatnia z nich); 12 mies., bez opcji."""
    teraz = teraz or datetime.now(timezone.utc)
    od = (teraz - timedelta(days=365)).strftime("%Y-%m-%d")
    grupy: dict[tuple, list] = {}
    for x in dane:
        if x.get("isDerivative") or (x.get("transactionDate") or "") < od:
            continue
        grupy.setdefault((x.get("name"), x.get("transactionCode"), x.get("filingDate") or x.get("transactionDate")), []).append(x)
    wynik = []
    for (osoba, kod, _), xs in grupy.items():
        data = max(x["transactionDate"] for x in xs)
        ceny = [x["transactionPrice"] for x in xs if x.get("transactionPrice")]
        zmiana = sum(x.get("change") or 0 for x in xs)
        po = [x["share"] for x in xs if x.get("share") is not None]
        wynik.append({"data": data, "osoba": osoba, "kod": kod, "rodzaj": RODZAJE.get(kod, f"inna (kod {kod})"),
                      "akcje": zmiana, "cena_od": min(ceny) if ceny else None, "cena_do": max(ceny) if ceny else None,
                      "wartosc": sum((x.get("change") or 0) * (x.get("transactionPrice") or 0) for x in xs) or None,
                      "po_transakcji": (min(po) if zmiana < 0 else max(po)) if po else None})
    return sorted(wynik, key=lambda t: t["data"] or "", reverse=True)


def insiderzy_finnhub(symbol: str) -> dict:
    lista = agreguj_finnhub(finnhub._get("stock/insider-transactions", symbol=symbol).get("data") or [])  # noqa: SLF001
    return {"transakcje": lista, "podsumowanie": podsumuj_insiderow(lista), "zrodlo": "Finnhub (Form 4 z SEC)"}


TEKST_YAHOO = [("Purchase", "P"), ("Sale", "S"), ("Gift", "G"), ("Award", "A"), ("Grant", "A"), ("Exercise", "M"),
               ("Conversion", "C")]


def insiderzy_yahoo(symbol: str) -> dict:
    """Zapas (D60): Yahoo podaje transakcje z opisem po angielsku, bez ceny każdego zlecenia."""
    df = yf.Ticker(symbol).insider_transactions
    od = datetime.now(timezone.utc) - timedelta(days=365)
    lista = []
    for _, r in (df.iterrows() if df is not None else []):
        data = r.get("Start Date")
        if not hasattr(data, "strftime") or data.tz_localize(None) < od.replace(tzinfo=None):
            continue
        tekst = str(r.get("Text") or "")
        kod = next((k for slowo, k in TEKST_YAHOO if slowo.lower() in tekst.lower()), "J")
        akcje = _liczba(r.get("Shares"))
        znak = -1 if kod in ("S", "G", "F", "D") else 1
        lista.append({"data": data.strftime("%Y-%m-%d"), "osoba": str(r.get("Insider") or ""), "kod": kod,
                      "rodzaj": RODZAJE.get(kod, "inna"), "akcje": None if akcje is None else znak * akcje,
                      "cena_od": None, "cena_do": None, "wartosc": _liczba(r.get("Value")), "po_transakcji": None})
    return {"transakcje": lista, "podsumowanie": podsumuj_insiderow(lista), "zrodlo": "Yahoo Finance (zapas)"}


# ---------- SEC: zgłoszenia 13D/13G ----------

FORMY_13 = ("SC 13D", "SC 13G", "SCHEDULE 13D", "SCHEDULE 13G")


def forma_13(f: str) -> str:
    rdzen = "13D" if "13D" in f else "13G"
    return f"{rdzen}/A – zmiana" if f.endswith("/A") else rdzen


def z_13_xml(tekst: str) -> dict:
    """primary_doc.xml (format SEC od 12.2024) -> {emitent_cik, emitent, inwestor, udzial}."""
    pole = lambda n: re.search(rf"<(?:\w+:)?{n}>\s*([^<]+?)\s*</", tekst)  # noqa: E731
    udzial = None
    for m in re.finditer(r"<(?:\w+:)?classPercent>\s*([^<]+?)\s*</", tekst):
        try:
            udzial = float(m.group(1).replace(",", ".").rstrip("%"))
            break
        except ValueError:
            continue
    cik = pole("issuerCik")
    return {"emitent_cik": int(cik.group(1)) if cik and cik.group(1).isdigit() else None,
            "emitent": pole("issuerName").group(1) if pole("issuerName") else None,
            "inwestor": pole("reportingPersonName").group(1) if pole("reportingPersonName") else None, "udzial": udzial}


def zgloszenia_sec(symbol: str, user_agent: str, lat: int = 2, ile: int = 12) -> dict:
    """-> {o_spolce, przez_spolke, zagraniczny}. Lista zgłoszeń spółki w SEC zawiera też te, które spółka złożyła
    o innych emitentach (ANALIZA 4.5) – rozdzielane po polu issuerCik dokumentu."""
    with httpx.Client(headers={"User-Agent": user_agent}, timeout=20) as k:
        nr = raporty.cik(k, symbol)
        if not nr:
            raise LookupError("SEC nie zna tego symbolu")
        sub = raporty._sec_get(k, f"https://data.sec.gov/submissions/CIK{nr:010d}.json").json()  # noqa: SLF001
        ost = sub["filings"]["recent"]
        formy = set(ost["form"][:200])
        zagraniczny = bool(formy & {"20-F", "40-F", "6-K"}) and "4" not in formy
        od = (datetime.now(timezone.utc) - timedelta(days=365 * lat)).strftime("%Y-%m-%d")
        o_spolce, przez_spolke = [], []
        for i, f in enumerate(ost["form"]):
            if not f.startswith(FORMY_13) or ost["filingDate"][i] < od:
                continue
            if len(o_spolce) + len(przez_spolke) >= ile:
                break
            acc, dok = ost["accessionNumber"][i], ost["primaryDocument"][i]
            folder = f"https://www.sec.gov/Archives/edgar/data/{nr}/{acc.replace('-', '')}"
            wpis = {"data": ost["filingDate"][i], "forma": forma_13(f), "url": f"{folder}/{dok}",
                    "inwestor": None, "emitent": None, "udzial": None}
            if dok.endswith("primary_doc.xml"):
                try:
                    x = z_13_xml(raporty._sec_get(k, f"{folder}/primary_doc.xml").text)  # noqa: SLF001
                except httpx.HTTPError:
                    x = {"emitent_cik": None}
                wpis.update({k2: x.get(k2) for k2 in ("inwestor", "emitent", "udzial")})
                o_nas = x.get("emitent_cik") == nr if x.get("emitent_cik") else not acc.startswith(f"{nr:010d}")
            else:
                o_nas = not acc.startswith(f"{nr:010d}")  # starszy format bez danych: złożone przez spółkę = jej numer w zgłoszeniu
            (o_spolce if o_nas else przez_spolke).append(wpis)
    return {"o_spolce": o_spolce, "przez_spolke": przez_spolke, "zagraniczny": zagraniczny, "zrodlo": raporty.SEC}


# ---------- GPW: Bankier.pl ----------

def _int(tekst: str):
    t = re.sub(r"[^\d]", "", tekst or "")
    return int(t) if t else None


def _proc(tekst: str):
    m = re.search(r"(\d+(?:,\d+)?)\s*%", tekst or "")
    return float(m.group(1).replace(",", ".")) if m else None


def z_akcjonariatu(html: str) -> list[dict]:
    """Tabela „Najwięksi akcjonariusze” z /akcjonariat: nazwa, akcje, głosy, udział w głosach, data zmiany."""
    s = BeautifulSoup(html, "html.parser")
    t = s.find("table", class_="m-quotes-data-table")
    wynik = []
    for tr in (t.find_all("tr") if t else []):
        td = tr.find_all("td", recursive=False)
        if len(td) != 4:
            continue  # nagłówek albo rozwinięcie „Udziały w innych spółkach”
        nazwa = td[0].find("span", class_="a-span")
        akcje, glosy = td[1].find("span", class_="-value"), td[2].find("span", class_="-value")
        data = td[3].get_text(" ", strip=True)
        if (nazwa or td[0]).get_text(strip=True) == "Suma":
            continue
        wynik.append({"nazwa": (nazwa or td[0]).get_text(" ", strip=True), "akcje": _int(akcje.get_text() if akcje else ""),
                      "glosy": _int(glosy.get_text() if glosy else ""), "udzial_glosow": _proc(td[2].get_text(" ")),
                      "data": data if re.fullmatch(r"\d{4}-\d{2}-\d{2}", data) else None})
    return wynik


def gpw(symbol: str) -> dict:
    with httpx.Client(headers=NAGLOWEK, timeout=20, follow_redirects=True) as k:
        r = k.get(f"https://www.bankier.pl/gielda/notowania/akcje/{symbol}/akcjonariat")
        r.raise_for_status()
        akcjonariusze = z_akcjonariatu(r.text)
        time.sleep(0.5)
        r = k.get(f"https://www.bankier.pl/gielda/notowania/akcje/{symbol}/komunikaty", params={"main_category": 27})
        r.raise_for_status()
        komunikaty = [{"tytul": x.tytul, "url": x.url, "czas": x.czas} for x in raporty.z_bankiera(r.text)[:10]]
    return {"akcjonariusze": akcjonariusze, "komunikaty": komunikaty, "zrodlo": raporty.BANKIER}
