"""P21: agencje informacyjne i ogólne serwisy biznesowe jako źródło wiadomości (prośba użytkownika 2026-12-14: Reuters,
AP, PAP Biznes, NBC News „itp.; sprawdź możliwe serwisy i dodaj je do źródeł”).

Dla każdego kandydata: kanał RSS (podany, autodiscovery, typowe ścieżki), robots.txt, najnowszy wpis, odpowiedź na uczciwy
User-Agent „SkanerGieldowy” (odmowa = serwis odpada, D35), treść 3 najnowszych artykułów przez `zrodla.tresc` i liczba
wpisów z nazwą spółki z listy dużych spółek (lista stała, nie portfel). Serwis bez RSS: robots.txt i odpowiedź strony.
Część 2 (`google`): ile artykułów Reuters i AP o spółce daje Google News z `site:`.

Użycie:  .venv\\Scripts\\python.exe -m narzedzia.p21_agencje [google]
Wynik: dane/p21/wynik.json i tabela na ekranie.
"""
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote_plus

import feedparser
import httpx

from narzedzia.p16_portale_pl import robots, zmierz
from narzedzia.p19_portale_us_eu import DANE, sciezka_kanalu
from narzedzia.p20_portale_de_fr_it_es import czytelnosc
from zrodla.wiadomosci import GOOGLE, PRZEGLADARKA, _rss

UCZCIWY = {"User-Agent": "SkanerGieldowy"}
DUZE = ("Visa", "Apple", "Mastercard", "Berkshire Hathaway", "Coca-Cola", "PepsiCo", "Meta", "Tesla", "Cisco", "Qualcomm", "Chevron", "Intel",
        "AMD", "Oracle", "JPMorgan", "Walmart", "Boeing", "Pfizer", "Merck", "Exxon", "Netflix", "Disney", "Philips", "SAP",
        "Siemens", "LVMH", "Airbus", "Shell", "Nestle", "Novo Nordisk", "Samsung", "Toyota", "Bitcoin")
DUZE_PL = ("PKO", "Pekao", "Pepco", "Orlen", "KGHM", "Allegro", "Dino", "CD Projekt", "LPP", "PGE", "Tauron", "mBank", "Żabka",
           "Benefit Systems", "Kruk", "Asseco", "Cyfrowy Polsat", "XTB", "JSW", "Santander")

KANDYDACI = {  # (serwis, strona, kanał albo None)
    "świat": [
        ("Reuters", "https://www.reuters.com/markets/", None),
        ("Associated Press", "https://apnews.com/business", None),
        ("NBC News – Business", "https://www.nbcnews.com/business", "https://feeds.nbcnews.com/nbcnews/public/business"),
        ("CNBC – Top News", "https://www.cnbc.com/", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
        ("CNBC – Business", "https://www.cnbc.com/business/", "https://www.cnbc.com/id/10001147/device/rss/rss.html"),
        ("CNBC – Technology", "https://www.cnbc.com/technology/", "https://www.cnbc.com/id/19854910/device/rss/rss.html"),
        ("CNBC – Earnings", "https://www.cnbc.com/earnings/", "https://www.cnbc.com/id/15839135/device/rss/rss.html"),
        ("CBS News – MoneyWatch", "https://www.cbsnews.com/moneywatch/", "https://www.cbsnews.com/latest/rss/moneywatch"),
        ("ABC News – Business", "https://abcnews.go.com/Business", "https://abcnews.go.com/abcnews/businessheadlines"),
        ("CNN Business", "https://edition.cnn.com/business", "http://rss.cnn.com/rss/money_latest.rss"),
        ("Fox Business", "https://www.foxbusiness.com/", "https://moxie.foxbusiness.com/google-publisher/latest.xml"),
        ("NPR – Business", "https://www.npr.org/sections/business/", "https://feeds.npr.org/1006/rss.xml"),
        ("PBS NewsHour – Economy", "https://www.pbs.org/newshour/economy", "https://www.pbs.org/newshour/feeds/rss/economy"),
        ("UPI – Business", "https://www.upi.com/Business_News/", "https://rss.upi.com/news/business_news.rss"),
        ("BBC – Business", "https://www.bbc.com/business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
        ("BBC – Technology", "https://www.bbc.com/innovation", "https://feeds.bbci.co.uk/news/technology/rss.xml"),
        ("The Guardian – Business", "https://www.theguardian.com/business", "https://www.theguardian.com/uk/business/rss"),
        ("The Guardian – Technology", "https://www.theguardian.com/technology", "https://www.theguardian.com/uk/technology/rss"),
        ("Sky News – Business", "https://news.sky.com/business", "https://feeds.skynews.com/feeds/rss/business.xml"),
        ("The Independent – Business", "https://www.independent.co.uk/business", "https://www.independent.co.uk/business/rss"),
        ("City A.M.", "https://www.cityam.com/", None),
        ("Euronews – Business", "https://www.euronews.com/business", "https://www.euronews.com/rss?level=vertical&name=business"),
        ("France 24 – Business", "https://www.france24.com/en/business-tech/", "https://www.france24.com/en/business-tech/rss"),
        ("Deutsche Welle – Business", "https://www.dw.com/en/business/s-1431", "https://rss.dw.com/rdf/rss-en-bus"),
        ("Politico Europe", "https://www.politico.eu/", None),
        ("Al Jazeera", "https://www.aljazeera.com/economy/", "https://www.aljazeera.com/xml/rss/all.xml"),
        ("Yonhap – Economy", "https://en.yna.co.kr/", "https://en.yna.co.kr/RSS/economy.xml"),
        ("Kyodo News", "https://english.kyodonews.net/", "https://english.kyodonews.net/rss/all.xml"),
        ("Nikkei Asia", "https://asia.nikkei.com/", "https://asia.nikkei.com/rss/feed/nar"),
        ("The Japan Times – Business", "https://www.japantimes.co.jp/business/", "https://www.japantimes.co.jp/feed/"),
        ("Channel NewsAsia – Business", "https://www.channelnewsasia.com/business", "https://www.channelnewsasia.com/api/v1/rss-outbound-feed?_format=xml&category=6936"),
        ("The Straits Times – Business", "https://www.straitstimes.com/business", "https://www.straitstimes.com/news/business/rss.xml"),
        ("The Economic Times – Markets", "https://economictimes.indiatimes.com/markets", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"),
        ("MarketWatch – Top Stories", "https://www.marketwatch.com/", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
        ("Bloomberg – Markets", "https://www.bloomberg.com/markets", "https://feeds.bloomberg.com/markets/news.rss"),
        ("Financial Times", "https://www.ft.com/", "https://www.ft.com/rss/home"),
        ("The Wall Street Journal – Markets", "https://www.wsj.com/", "https://feeds.content.dowjones.io/public/rss/RSSMarketsMain"),
        ("The New York Times – Business", "https://www.nytimes.com/section/business", "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml"),
        ("The Washington Post – Business", "https://www.washingtonpost.com/business/", "https://feeds.washingtonpost.com/rss/business"),
        ("Los Angeles Times – Business", "https://www.latimes.com/business", "https://www.latimes.com/business/rss2.0.xml"),
        ("Fortune", "https://fortune.com/", "https://fortune.com/feed/"),
        ("Forbes – Business", "https://www.forbes.com/business/", "https://www.forbes.com/business/feed/"),
        ("Business Insider", "https://www.businessinsider.com/", "https://feeds.businessinsider.com/custom/all"),
        ("Axios", "https://www.axios.com/", "https://api.axios.com/feed/"),
        ("Quartz", "https://qz.com/", "https://qz.com/rss"),
        ("Investing.com – Stock Market News", "https://www.investing.com/news/stock-market-news", "https://www.investing.com/rss/news_25.rss"),
        ("TheStreet", "https://www.thestreet.com/", None),
        ("Investopedia", "https://www.investopedia.com/", None),
        ("Kiplinger", "https://www.kiplinger.com/", "https://www.kiplinger.com/feed/all"),
        ("Semafor", "https://www.semafor.com/", "https://www.semafor.com/rss.xml"),
        ("RTTNews", "https://www.rttnews.com/", "https://www.rttnews.com/RSS/Todaystop.xml"),
        ("PR Newswire", "https://www.prnewswire.com/", "https://www.prnewswire.com/rss/news-releases-list.rss"),
        ("GlobeNewswire – spółki publiczne", "https://www.globenewswire.com/", "https://www.globenewswire.com/RssFeed/orgclass/1/feedTitle/GlobeNewswire%20-%20News%20about%20Public%20Companies"),
        ("Business Wire", "https://www.businesswire.com/", None),
        ("ANSA – Economia", "https://www.ansa.it/sito/notizie/economia/economia.shtml", "https://www.ansa.it/sito/notizie/economia/economia_rss.xml"),
        ("EFE – Economía", "https://efe.com/economia/", "https://efe.com/economia/feed/"),
        ("tagesschau – Wirtschaft", "https://www.tagesschau.de/wirtschaft", "https://www.tagesschau.de/wirtschaft/index~rss2.xml"),
        ("n-tv – Wirtschaft", "https://www.n-tv.de/wirtschaft/", "https://www.n-tv.de/wirtschaft/rss"),
        ("franceinfo – Économie", "https://www.franceinfo.fr/economie/", "https://www.franceinfo.fr/economie.rss"),
        ("BFM Business", "https://www.bfmtv.com/economie/", "https://www.bfmtv.com/rss/economie/"),
    ],
    "Polska": [
        ("PAP Biznes", "https://biznes.pap.pl/", "https://biznes.pap.pl/rss"),
        ("PAP", "https://www.pap.pl/", None),
        ("ISBnews", "https://isbnews.pl/", None),
        ("TVN24 Biznes", "https://tvn24.pl/biznes", "https://tvn24.pl/biznes.xml"),
        ("Polsat News – Biznes", "https://www.polsatnews.pl/", "https://www.polsatnews.pl/rss/biznes.xml"),
        ("RMF24 – Ekonomia", "https://www.rmf24.pl/ekonomia", "https://www.rmf24.pl/ekonomia/feed"),
        ("Interia Biznes", "https://biznes.interia.pl/", "https://biznes.interia.pl/feed"),
        ("Rzeczpospolita – Ekonomia", "https://www.rp.pl/ekonomia", "https://www.rp.pl/rss_main"),
        ("Dziennik Gazeta Prawna", "https://www.gazetaprawna.pl/", "https://rss.gazetaprawna.pl/GazetaPrawna"),
        ("Forsal", "https://forsal.pl/", "https://rss.gazetaprawna.pl/Forsalpl"),
        ("Forbes Polska", "https://www.forbes.pl/", "https://www.forbes.pl/rss.xml"),
        ("Wprost Biznes", "https://biznes.wprost.pl/", "https://biznes.wprost.pl/rss"),
        ("300Gospodarka", "https://300gospodarka.pl/", None),
        ("WNP", "https://www.wnp.pl/", "https://www.wnp.pl/rss/serwis_rss.xml"),
        ("Onet Biznes", "https://businessinsider.com.pl/", None),
        ("Next Gazeta", "https://next.gazeta.pl/", None),
        ("Polskie Radio 24 – Gospodarka", "https://polskieradio24.pl/", None),
        ("Obserwator Gospodarczy", "https://obserwatorgospodarczy.pl/", None),
    ],
}


def jeden(x: tuple) -> dict:
    grupa, nazwa, strona, kanal = x
    w = zmierz(grupa, nazwa, strona, kanal, None)
    if w["blad"]:  # kanał z listy nie działa albo strona go nie ogłasza – szukanie od nowa
        for k in (None, sciezka_kanalu(strona)) if kanal else (sciezka_kanalu(strona),):
            p = zmierz(grupa, nazwa, strona, k, None) if k or kanal else w
            if not p["blad"]:
                w = p
                break
    w |= {"strona": strona, "uczciwy": None, "trafienia": 0, "stany": {}, "powody": {}}
    with httpx.Client(headers=UCZCIWY, follow_redirects=True, timeout=20) as k:
        try:
            r = k.get(w["kanal"] or strona)
            w["uczciwy"] = r.status_code
            if not w["kanal"]:
                w["robots"] = robots(k, strona)
            wpisy = feedparser.parse(r.content).entries if w["kanal"] else []
        except httpx.HTTPError as e:
            w["uczciwy"], wpisy = type(e).__name__, []
    wz = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, DUZE_PL + DUZE)) + r")(?!\w)", re.I)
    w["trafienia"] = sum(1 for e in wpisy if wz.search(f"{e.get('title', '')} {e.get('summary', '')}"))
    if not w["blad"]:
        c = czytelnosc(w)
        w |= {"stany": c["stany"], "powody": c["powody"]}
    return w


def ok(w: dict) -> bool:
    return (not w["blad"] and w["robots"] == "tak" and w["uczciwy"] == 200 and w["najnowszy_h"] is not None
            and w["najnowszy_h"] < 7 * 24)


def google() -> None:
    with httpx.Client(headers=PRZEGLADARKA, follow_redirects=True, timeout=20) as k:
        for nazwa in ("AMD", "Intel", "Pfizer", "Oracle"):
            for domeny in (("reuters.com", "apnews.com"),):
                q = f'"{nazwa}" ({" OR ".join(f"site:{d}" for d in domeny)}) when:7d'
                a = _rss(k, f"https://news.google.com/rss/search?q={quote_plus(q)}&{GOOGLE['en']}", "x", None, (nazwa.lower(),))
                time.sleep(5)  # Google News ogranicza zapytania (HTTP 429 przy serii bez przerw)
                print(nazwa, domeny, len(a), {x.wydawca for x in a}, [x.tytul[:70] for x in a[:2]])


def main() -> None:
    zadania = [(g, *x) for g, lista in KANDYDACI.items() for x in lista]
    with ThreadPoolExecutor(12) as pula:
        wyniki = list(pula.map(jeden, zadania))
    (DANE / "p21").mkdir(exist_ok=True)
    (DANE / "p21" / "wynik.json").write_text(json.dumps(wyniki, ensure_ascii=False, indent=1), encoding="utf-8")
    print("| Grupa | Serwis | Kanał | Wpisów | Najnowszy (h) | robots.txt | UA skanera | Treść | Trafienia | Wynik |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for w in wyniki:
        print(f"| {w['sekcja']} | {w['nazwa']} | {w['kanal'] or '–'} | {w['ile']} | {w['najnowszy_h']} | {w['robots']} | {w['uczciwy']} | "
              f"{w['stany'].get('strona', 0)} z {sum(w['stany'].values())} {'; '.join(w['powody'])} | {w['trafienia']} | {w['blad'] or ('OK' if ok(w) else 'odpada')} |")
    print(f"\n{sum(map(ok, wyniki))} z {len(wyniki)} przechodzi")


if __name__ == "__main__":
    google() if sys.argv[1:] == ["google"] else main()
