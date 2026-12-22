"""Kraje i języki wiadomości lokalnych (D117) oraz nazwy spółek w tych językach (D120).
Nazwy pochodzą z Wikidata i są zapisywane raz w dane/nazwy_lokalne.json (prywatne: zdradza skład portfela):
{ticker: {"nazwy": {język: [nazwa, ...]}, "data": ...}}; wpis można poprawić ręcznie. Do Wikidata wychodzi tylko nazwa spółki."""
import json
import os
import re
import threading
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import httpx

import tickery
from zrodla.branzowe import KRAJ_KANALU

ADRES = "https://www.wikidata.org/w/api.php"
NAGLOWEK = {"User-Agent": "StockNewsReader/1.0"}
PLIK = "nazwy_lokalne.json"
PONOWNIE = timedelta(days=30)  # spółka nieznana Wikidata: następna próba
MAX_NAZW = 3  # na język: zapytanie do wyszukiwarki ma zostać krótkie

# kod kraju -> (nazwa, strefa czasowa)
KRAJE = {
    "CN": ("Chiny", "Asia/Shanghai"), "TW": ("Tajwan", "Asia/Taipei"), "KR": ("Korea Płd.", "Asia/Seoul"),
    "JP": ("Japonia", "Asia/Tokyo"), "IN": ("Indie", "Asia/Kolkata"), "TH": ("Tajlandia", "Asia/Bangkok"),
    "ID": ("Indonezja", "Asia/Jakarta"), "MY": ("Malezja", "Asia/Kuala_Lumpur"), "VN": ("Wietnam", "Asia/Ho_Chi_Minh"),
    "SA": ("Arabia Saudyjska", "Asia/Riyadh"), "AE": ("ZEA", "Asia/Dubai"), "AU": ("Australia", "Australia/Sydney"),
    "ZA": ("RPA", "Africa/Johannesburg"),
}
# (kraj, parametry wydania, język nazw albo None = prasa pisze nazwy alfabetem łacińskim)
GOOGLE = (
    ("CN", "hl=zh-CN&gl=CN&ceid=CN:zh-Hans", "zh-cn"), ("TW", "hl=zh-TW&gl=TW&ceid=TW:zh-Hant", "zh-tw"),
    ("KR", "hl=ko&gl=KR&ceid=KR:ko", "ko"), ("JP", "hl=ja&gl=JP&ceid=JP:ja", "ja"),
    ("IN", "hl=hi&gl=IN&ceid=IN:hi", "hi"), ("IN", "hl=en-IN&gl=IN&ceid=IN:en", None),
    ("TH", "hl=th&gl=TH&ceid=TH:th", "th"), ("ID", "hl=id&gl=ID&ceid=ID:id", None),
    ("MY", "hl=ms-MY&gl=MY&ceid=MY:ms", None), ("MY", "hl=en-MY&gl=MY&ceid=MY:en", None),
    ("VN", "hl=vi&gl=VN&ceid=VN:vi", None), ("SA", "hl=ar&gl=SA&ceid=SA:ar", "ar"),
    ("AE", "hl=ar&gl=AE&ceid=AE:ar", "ar"), ("AU", "hl=en-AU&gl=AU&ceid=AU:en", None),
    ("ZA", "hl=en-ZA&gl=ZA&ceid=ZA:en", None),
)
BING = (  # bez Chin: Bing News nie zwraca tam wyników (sonda 2026-12-22)
    ("TW", "mkt=zh-TW", "zh-tw"), ("KR", "mkt=ko-KR", "ko"), ("JP", "mkt=ja-JP", "ja"), ("IN", "mkt=hi-IN", "hi"),
    ("IN", "mkt=en-IN", None), ("TH", "mkt=th-TH", "th"), ("ID", "mkt=id-ID", None), ("MY", "mkt=en-MY", None),
    ("VN", "mkt=vi-VN", None), ("SA", "mkt=ar-SA", "ar"), ("AE", "mkt=ar-AE", "ar"), ("AU", "mkt=en-AU", None),
    ("ZA", "mkt=en-ZA", None),
)
# język -> (kody Wikidata w kolejności, znaki pisma): nazwa bez znaku tego pisma to nazwa łacińska, którą skaner już ma
JEZYKI = {
    "zh-cn": (("zh-cn", "zh-hans", "zh"), "\u3400-\u9fff"), "zh-tw": (("zh-tw", "zh-hant", "zh-hk"), "\u3400-\u9fff"),
    "ko": (("ko",), "\uac00-\ud7a3"), "ja": (("ja",), "\u3040-\u30ff\u3400-\u9fff"), "hi": (("hi",), "\u0900-\u097f"),
    "th": (("th",), "\u0e00-\u0e7f"), "ar": (("ar",), "\u0600-\u06ff"),
}
# P27: wydania krajowe oddają też światowe serwisy po angielsku. Zostaje tytuł w języku kraju (pismo z JEZYKI, a przy
# alfabecie łacińskim znaki albo częste słowa) lub wydawca z domeną krajową; WYDAWCY: krajowi z domeną .com
SLADY = {
    "VN": re.compile("[ăđơưạ-ỹ]", re.IGNORECASE),
    **dict.fromkeys(("ID", "MY"), re.compile(
        r"\b(yang|dan|di|ke|dari|untuk|dengan|pada|ini|itu|akan|tidak|dalam|jadi|saham|harga|usai|bisa|boleh|lebih|baru|setelah|selepas|"
        r"hingga|mobil|kereta|juta|triliun|miliar|naik|turun|oleh|kepada|terhadap|sebagai|ribu|rugi|laba|untung)\b", re.IGNORECASE)),
}
WYDAWCY = {
    "IN": ("indiatimes.com", "livemint.com", "moneycontrol.com", "business-standard.com", "thehindu.com", "thehindubusinessline.com",
           "financialexpress.com", "ndtv.com", "ndtvprofit.com", "indianexpress.com", "hindustantimes.com", "zeebiz.com", "cnbctv18.com",
           "autocarindia.com", "team-bhp.com", "inc42.com", "news18.com", "deccanherald.com", "telegraphindia.com", "rediff.com"),
    "MY": ("theedgemalaysia.com", "malaymail.com", "paultan.org", "freemalaysiatoday.com", "bernama.com", "malaysiakini.com"),
    "AU": ("afr.com",),
    "ZA": ("news24.com", "bizcommunity.com", "miningweekly.com"),
}
for _adres, _kraj in KRAJ_KANALU.items():
    if "feedburner" not in _adres:
        WYDAWCY[_kraj] = (*WYDAWCY.get(_kraj, ()), urlsplit(_adres).hostname.removeprefix("www."))
# dopiski, których prasa zwykle pomija: forma prawna, 公司, 集团, objaśnienie w nawiasie
_DOPISKI = re.compile(r"\s*[(（].*?[)）]|[\s,]+[A-Za-z.]+$|(股份有限公司|股份公司|有限公司|公司|集团|集團|株式会社)$|^株式会社"
                      r"|\s?(주식회사|회사|컴퍼니)$|\s(कंपनी|इंक)$|^(شركة|مجموعة)\s")
_blokada = threading.Lock()


def kraj_artykulu(kraj: str, jezyk: str | None, tytul: str, strona: str | None) -> str | None:
    """Kraj wydawcy, a gdy domena go nie zdradza – kraj wydania wyszukiwarki; None = to nie prasa lokalna."""
    host = "." + (urlsplit(strona or "").hostname or "")
    for k in KRAJE:
        if host.endswith((f".{k.lower()}", *(f".{w}" for w in WYDAWCY.get(k, ())))):
            return k
    slad = re.compile(f"[{JEZYKI[jezyk][1]}]") if jezyk else SLADY.get(kraj)
    return kraj if slad and slad.search(tytul) else None


def _symbol(s: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", s.upper())  # BRK.B = BRK-B


def _nazwy(encja: dict) -> dict[str, list[str]]:
    """Etykieta i aliasy w piśmie danego języka, bez dopisków („公司”, „AG”) i bez wariantów zawierających już wybraną
    nazwę (znalazłaby je krótsza)."""
    wynik = {}
    for jezyk, (kody, znaki) in JEZYKI.items():
        kandydaci = [encja["labels"][k]["value"] for k in kody if k in encja.get("labels", {})]
        kandydaci += [a["value"] for k in kody for a in encja.get("aliases", {}).get(k, [])]
        wybrane = []
        for n in kandydaci:
            krotka = _DOPISKI.sub("", n).strip()
            n = krotka if len(krotka) >= 2 else n
            if len(n) >= 2 and re.search(f"[{znaki}]", n) and not any(w in n for w in wybrane):
                wybrane.append(n)
        if wybrane:
            wynik[jezyk] = wybrane[:MAX_NAZW]
    return wynik


def z_wikidata(ticker: str, nazwa: str) -> dict[str, list[str]]:
    """Język -> nazwy spółki; pusty słownik, gdy żadna znaleziona firma nie ma tego symbolu giełdowego (P414 z P249)."""
    symbol = _symbol((tickery.yahoo(ticker) or ticker).split(".")[0])
    with httpx.Client(headers=NAGLOWEK, timeout=15) as k:
        def pytaj(**parametry) -> dict:
            r = k.get(ADRES, params={"format": "json", **parametry})
            r.raise_for_status()
            d = r.json()
            if "error" in d:  # MediaWiki zgłasza część błędów (np. limit) z HTTP 200
                raise RuntimeError(d["error"].get("code"))
            return d
        ids = [x["id"] for x in pytaj(action="wbsearchentities", search=nazwa, language="en", limit=10).get("search", [])]
        if not ids:
            return {}
        kody = "|".join(k for kody, _ in JEZYKI.values() for k in kody)
        encje = pytaj(action="wbgetentities", ids="|".join(ids), props="labels|aliases|claims", languages=kody)["entities"]
    for i in ids:
        symbole = {_symbol(str(q["datavalue"]["value"])) for g in encje[i].get("claims", {}).get("P414", [])
                   for q in g.get("qualifiers", {}).get("P249", []) if "datavalue" in q}
        if symbol in symbole:
            return _nazwy(encje[i])
    return {}


def _wczytaj(folder: Path) -> dict:
    plik = folder / PLIK
    return json.loads(plik.read_text(encoding="utf-8")) if plik.exists() else {}


def zapisane(folder: Path, ticker: str) -> dict[str, list[str]]:
    """Nazwy już pobrane, bez zapytania do sieci."""
    with _blokada:
        return _wczytaj(folder).get(ticker, {}).get("nazwy", {})


def nazwy_spolki(folder: Path, ticker: str, nazwa: str, pobierz) -> dict[str, list[str]]:
    """Nazwy z pliku, a przy pierwszym otwarciu spółki z Wikidata. Błąd sieci: bez zapisu, następne otwarcie spróbuje ponownie."""
    with _blokada:
        wpis = _wczytaj(folder).get(ticker)
    if wpis and (wpis["nazwy"] or date.today() - date.fromisoformat(wpis["data"]) < PONOWNIE):
        return wpis["nazwy"]
    nazwy = pobierz(ticker, nazwa)
    with _blokada:
        mapa = _wczytaj(folder)
        mapa[ticker] = {"nazwy": nazwy, "data": date.today().isoformat()}
        tymczasowy = folder / f"{PLIK}.tmp"
        tymczasowy.write_text(json.dumps(mapa, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tymczasowy, folder / PLIK)
    return nazwy


def wszystkie(nazwy: dict[str, list[str]]) -> list[str]:
    return list(dict.fromkeys(n for lista in nazwy.values() for n in lista))
