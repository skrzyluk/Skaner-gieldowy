"""Kraje i języki wiadomości lokalnych (D117), wydania krajowe USA i Europy (D125) oraz nazwy spółek w tych językach (D120).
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
# D125, D126: USA i Europa: kod -> (nazwa, wydanie Google News, rynek Bing News, słowo giełdowe do zapytania w kraju giełdy).
# Dania nie ma wydania Google News.
ZACHOD = {
    "US": ("USA", "hl=en-US&gl=US&ceid=US:en", "mkt=en-US", "stock"),
    "GB": ("Wielka Brytania", "hl=en-GB&gl=GB&ceid=GB:en", "mkt=en-GB", "shares"),
    "DE": ("Niemcy", "hl=de&gl=DE&ceid=DE:de", "mkt=de-DE", "Aktie"), "FR": ("Francja", "hl=fr&gl=FR&ceid=FR:fr", "mkt=fr-FR", "action"),
    "IT": ("Włochy", "hl=it&gl=IT&ceid=IT:it", "mkt=it-IT", "azioni"), "ES": ("Hiszpania", "hl=es&gl=ES&ceid=ES:es", "mkt=es-ES", "acciones"),
    "PL": ("Polska", "hl=pl&gl=PL&ceid=PL:pl", "mkt=pl-PL", "akcje"),
    "NL": ("Holandia", "hl=nl&gl=NL&ceid=NL:nl", "mkt=nl-NL", "aandeel"), "CH": ("Szwajcaria", "hl=de&gl=CH&ceid=CH:de", "mkt=de-CH", "Aktie"),
    "BE": ("Belgia", "hl=fr&gl=BE&ceid=BE:fr", "mkt=fr-BE", "action"),
    "PT": ("Portugalia", "hl=pt-PT&gl=PT&ceid=PT:pt-150", "mkt=pt-PT", "ações"),
    "SE": ("Szwecja", "hl=sv&gl=SE&ceid=SE:sv", "mkt=sv-SE", "aktie"), "NO": ("Norwegia", "hl=no&gl=NO&ceid=NO:no", "mkt=nb-NO", "aksje"),
    "DK": ("Dania", None, "mkt=da-DK", "aktie"), "FI": ("Finlandia", "hl=fi&gl=FI&ceid=FI:fi", "mkt=fi-FI", "osake"),
    "CZ": ("Czechy", "hl=cs&gl=CZ&ceid=CZ:cs", "mkt=cs-CZ", "akcie"),
}
# D126: „new information” w języku wydania; dopisywane do nazwy spółki w każdym zapytaniu
NOWE_INFORMACJE = {
    "en": "new information", "de": "neue Informationen", "fr": "nouvelles informations", "it": "nuove informazioni", "es": "nueva información",
    "pl": "nowe informacje", "nl": "nieuwe informatie", "pt": "novas informações", "sv": "ny information", "no": "ny informasjon",
    "nb": "ny informasjon", "da": "nye oplysninger", "fi": "uutta tietoa", "cs": "nové informace", "zh-CN": "新信息", "zh-TW": "新資訊",
    "ko": "새로운 정보", "ja": "新情報", "hi": "नई जानकारी", "th": "ข้อมูลใหม่", "id": "informasi baru", "ms": "maklumat baharu",
    "vi": "thông tin mới", "ar": "معلومات جديدة",
}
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
# D125: Yahoo podaje pełną nazwę („… AG”, „… S.p.A.”), a prasa pisze samą nazwę
_FORMA = re.compile(
    r"^(?:The|AB|Telefonaktiebolaget) (?=\S)|[\s,]+(?:\(publ\)|(?:& ?)?Co\.?|KGaA|AG|SE|Inc\.?|Corp\.?|Corporation|Incorporated|Company|Limited|"
    r"L[Tt][Dd]\.?|PLC|plc|N\.?V\.?|S\.?A\.?|SA/NV|S\.? ?[Pp]\.? ?A\.?|A/S|ASA|AB|Oyj|a\. ?s\.|SGPS|Spółka Akcyjna|"
    r"Aktiengesellschaft(?: in \w+)?|[Ss]ociété (?:[Ee]uropéenne|[Aa]nonyme|en commandite par actions))$"
    r"|(?:(?<=\S{4})|(?<=[A-Z]{3}))\s+(?:Group|Holdings?|Technolog(?:y|ies)|Platforms)$")  # „Man Group” zostaje, „UBS Group” nie
_blokada = threading.Lock()


def bez_formy_prawnej(nazwa: str) -> str:
    while len(krotka := _FORMA.sub("", nazwa, count=1).strip(" ,&")) >= 2 and krotka != nazwa:
        nazwa = krotka
    return nazwa


def jezyk_wydania(parametry: str) -> str:
    """Klucz NOWE_INFORMACJE z parametrów wydania Google News (hl=…) albo rynku Bing News (mkt=…)."""
    return re.match(r"(?:hl|mkt)=(zh-..|..)", parametry)[1]


def kraj_artykulu(kraj: str, jezyk: str | None, tytul: str, strona: str | None) -> str | None:
    """Kraj wydawcy, a gdy domena go nie zdradza – kraj wydania wyszukiwarki; None = to nie prasa lokalna."""
    host = "." + (urlsplit(strona or "").hostname or "")
    for k in KRAJE:
        if host.endswith((f".{k.lower()}", *(f".{w}" for w in WYDAWCY.get(k, ())))):
            return k
    slad = re.compile(f"[{JEZYKI[jezyk][1]}]") if jezyk else SLADY.get(kraj)
    return kraj if slad and slad.search(tytul) else None


# D127: kraj wydawcy do plakietki; kraje spoza KRAJE i ZACHOD, z których trafiają się artykuły
INNE = {"CA": "Kanada", "IE": "Irlandia", "AT": "Austria", "HK": "Hongkong", "SG": "Singapur", "IL": "Izrael", "QA": "Katar", "NZ": "Nowa Zelandia",
        "TR": "Turcja", "BR": "Brazylia", "MX": "Meksyk", "AR": "Argentyna", "CL": "Chile", "GR": "Grecja", "HU": "Węgry", "RO": "Rumunia",
        "SK": "Słowacja", "LU": "Luksemburg", "UA": "Ukraina", "RU": "Rosja", "PH": "Filipiny", "PK": "Pakistan", "NG": "Nigeria", "KE": "Kenia"}
NAZWY_KRAJOW = {**INNE, **{k: v[0] for k, v in (*ZACHOD.items(), *KRAJE.items())}}
_KODY = {**{k.lower(): k for k in NAZWY_KRAJOW}, "uk": "GB", "us": "US"}
# Wydawcy bez domeny krajowej: człon domeny albo nazwa bez spacji i znaków (Finnhub i Yahoo podają samą nazwę). Tylko pewne
# siedziby; wydawca spoza listy zostaje bez kraju
_SIEDZIBY = {kod: frozenset(nazwy.split()) for kod, nazwy in {
    "US": """yahoo yahoofinance yahoofinancevideo benzinga benzingapredictionmarkets seekingalpha fool motleyfool themotleyfool nasdaq 247wallst cnbc
        tikr tomshardware semafor barrons tradingview gurufocus gurufocuscom coindesk investors investorsbusinessdaily qz quartz trefis marketbeat
        barchart barchartcom techcrunch siliconangle apnews ap associatedpress zacks bloomberg bloombergcom coinmarketcap wsj wallstreetjournal
        thewallstreetjournal stocktwits geekwire fortune forexcom semiconductordigest nbcnews bitcoinmagazine thenewstack thestreet realmoneypro decrypt
        businessinsider theblock latimes losangelestimes forbes mtnewswires semiengineering cbsnews venturebeat marketwatch insidermonkey investopedia
        semianalysis theverge datacenterfrontier endpts endpointsnews cnn stonex pbs arstechnica servethehome upi abcnews ieee fintel ciodive axios globest
        quiverquant quiverquantitative statnews wwd footwearnews defenseone eetimes cmegroup npr kiplinger futurism networkworld
        datacenterknowledge thefly webull retaildive nytimes thenewyorktimes semiwiki prnewswire businesswire globenewswire accesswire washingtonpost
        thewashingtonpost wired biopharmadive mashable morningstar coinbase unchainedcrypto ibtimes pharmacytimes electronicdesign gizmodo mensjournal
        foxbusiness foxnews usatoday time newsweek politico thehill sfgate chicagotribune barrons engadget zdnet cnet theinformation variety
        hollywoodreporter espn si sportico complex sneakernews hypebae healthcaredive utilitydive pymnts fastcompany motherjones robinhood usnews vaneck mlssoccer
        golfwrx newsbreak""",
    "GB": """reuters bbc theguardian ft financialtimes economist theeconomist cxtoday datacenterdynamics electronicsweekly diginomica proactiveinvestors
        proactive uktech pharmaceuticaltechnology pharmaphorum theregister telegraph independent skynews cityam sharecast morningstaruk businessoffashion juststyle pvtech energystoragenews thepharmaletter ig liverpoolfc""",
    "PL": "parkiet wyborcza xtb bankier bankierpl strefainwestorow businessinsiderpolska tvp tvpinfo oko okopress", "DE": "dw deutschewelle finanzennet dpa dpaafx cryptoticker cryptotickerio highsnobiety",
    "FR": "finyear marketscreener zonebourse boursorama boursier journalducoin afp tradingsat", "ES": "fxstreet expansion elpais lavanguardia elespanol eleconomista marca",
    "IT": "ilsole24ore ansa corriere", "NL": "techzine techzineeurope ing ingthink", "BE": "chartmill", "SE": "evertiq", "AT": "boerseexpress notebookcheck", "IE": "siliconrepublic",
    "CA": "theglobeandmail globeandmail bnnbloomberg financialpost kalkineca", "AU": "simplywall simplywallst kalkine kalkinemedia tmgm",
    "IL": "tipranks oledinfo calcalistech globes etoro", "SG": "channelnewsasia straitstimes businesstimes", "HK": "hypebeast scmp southchinamorningpost",
    "QA": "aljazeera", "KR": "thelec tokenpost yna koreaherald", "TW": "trendforce digitimes biggo", "JP": "snkrdunk nikkei nikkeiasia",
    "IN": "economictimes theeconomictimes kotakneo upstox",
}.items()}
_POSREDNICY = ("finnhub.io", "news.google.com", "msn.com", "youtu.be")  # adres nie mówi nic o wydawcy


def _klucz(tekst: str) -> str:
    return re.sub(r"[^a-z0-9]", "", tekst.lower())


def _kraj_hosta(host: str) -> str | None:
    """Domena krajowa (gazeta.de) albo krajowe wydanie serwisu (uk.finance.yahoo.com)."""
    czlony = host.split(".")
    if len(czlony) < 2:
        return None
    return _KODY.get(czlony[-1]) or (_KODY.get(czlony[0]) if len(czlony) > 2 and czlony[0] not in ("my", "id", "ar") else None)


def kraj_wydawcy(artykul: dict) -> str | None:
    """Nazwa kraju do plakietki (D122, D127): domena krajowa, znany wydawca, na końcu kraj wydania wyszukiwarki. Bez wydań
    angielskich USA i Wielkiej Brytanii, bo oddają prasę z całego świata. None = kraj nieznany."""
    host = (urlsplit(artykul.get("strona") or artykul["url"]).hostname or "").removeprefix("www.")
    if host.endswith(_POSREDNICY):
        host = ""
    nazwa = artykul["wydawca"].split(" via ")[0].lower().removeprefix("www.")
    znane = lambda klucze: next((k for k, w in _SIEDZIBY.items() if w & klucze), None)
    kod = (_kraj_hosta(host) or next((k for k, w in WYDAWCY.items() if f".{host}".endswith(tuple(f".{x}" for x in w))), None)
           or znane({_klucz(nazwa)}) or znane({_klucz(c) for c in host.split(".")[-2:-1]})
           or (_kraj_hosta(nazwa) if re.fullmatch(r"[\w-]+(\.[\w-]+)+", nazwa) else None)
           or (artykul.get("kraj") if artykul.get("kraj") not in ("US", "GB") else None))
    return NAZWY_KRAJOW.get(kod)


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
    if "en" in encja.get("labels", {}):  # D125: potoczna nazwa („BMW” zamiast „Bayerische Motoren Werke”)
        wynik["en"] = [bez_formy_prawnej(encja["labels"]["en"]["value"])]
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
        ids = [x["id"] for x in pytaj(action="wbsearchentities", search=bez_formy_prawnej(nazwa), language="en", limit=10).get("search", [])]
        if not ids:
            return {}
        kody = "|".join(["en", *(k for kody, _ in JEZYKI.values() for k in kody)])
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
    if wpis and ("en" in wpis["nazwy"] or date.today() - date.fromisoformat(wpis["data"]) < PONOWNIE):
        return wpis["nazwy"]
    nazwy = {**pobierz(ticker, nazwa), **(wpis["nazwy"] if wpis else {})}  # poprawki ręczne zostają
    with _blokada:
        mapa = _wczytaj(folder)
        mapa[ticker] = {"nazwy": nazwy, "data": date.today().isoformat()}
        tymczasowy = folder / f"{PLIK}.tmp"
        tymczasowy.write_text(json.dumps(mapa, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tymczasowy, folder / PLIK)
    return nazwy


def wszystkie(nazwy: dict[str, list[str]]) -> list[str]:
    return list(dict.fromkeys(n for lista in nazwy.values() for n in lista))
