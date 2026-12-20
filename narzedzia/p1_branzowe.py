"""P1 (D35): pomiar kandydatów na źródła branżowe. Dla każdego serwisu: kanał RSS (podany albo znaleziony na stronie
głównej przez <link rel="alternate">), liczba wpisów, najnowszy wpis, zgoda robots.txt. Serwis bez RSS to kandydat
do odczytu listy artykułów z HTML. Lista według branż, bez spółek z portfela.
Uruchomienie: .venv\\Scripts\\python.exe -m narzedzia.p1_branzowe > wynik.md"""
import calendar
import time
from concurrent.futures import ThreadPoolExecutor

import feedparser
import httpx

from zrodla.portale import robots, znajdz_rss
from zrodla.wiadomosci import PRZEGLADARKA

# branża -> [(nazwa, strona główna, kanał RSS albo None = szukaj na stronie)]
KANDYDACI = {
    "półprzewodniki": [
        ("Semiconductor Engineering", "https://semiengineering.com/", "https://semiengineering.com/feed/"),
        ("EE Times", "https://www.eetimes.com/", "https://www.eetimes.com/feed/"),
        ("Tom's Hardware", "https://www.tomshardware.com/", "https://www.tomshardware.com/feeds/all"),
        ("TechPowerUp", "https://www.techpowerup.com/", "https://www.techpowerup.com/rss/news"),
        ("ServeTheHome", "https://www.servethehome.com/", "https://www.servethehome.com/feed/"),
        ("The Next Platform", "https://www.nextplatform.com/", "https://www.nextplatform.com/feed/"),
        ("Chips and Cheese", "https://chipsandcheese.com/", "https://chipsandcheese.com/feed/"),
        ("SemiAnalysis", "https://newsletter.semianalysis.com/", "https://newsletter.semianalysis.com/feed"),
        ("Fabricated Knowledge", "https://www.fabricatedknowledge.com/", "https://www.fabricatedknowledge.com/feed"),
        ("TrendForce", "https://www.trendforce.com/presscenter/news", "https://www.trendforce.com/news/rss"),
        ("DigiTimes Asia", "https://www.digitimes.com/", None),
        ("Blocks & Files", "https://blocksandfiles.com/", "https://blocksandfiles.com/feed/"),
        ("IEEE Spectrum", "https://spectrum.ieee.org/", "https://spectrum.ieee.org/feeds/feed.rss"),
        ("The Register", "https://www.theregister.com/", "https://www.theregister.com/headlines.atom"),
        ("HPCwire", "https://www.hpcwire.com/", "https://www.hpcwire.com/feed/"),
        ("TheElec", "https://www.thelec.net/", "https://www.thelec.net/rss/allArticle.xml"),
        ("BusinessKorea", "https://www.businesskorea.co.kr/", "https://www.businesskorea.co.kr/rss/allArticle.xml"),
        ("Bits&Chips", "https://bits-chips.com/", "https://bits-chips.com/feed/"),
        ("Electronics Weekly", "https://www.electronicsweekly.com/", "https://www.electronicsweekly.com/feed/"),
    ],
    "oprogramowanie, AI, chmura": [
        ("TechCrunch", "https://techcrunch.com/", "https://techcrunch.com/feed/"),
        ("The Verge", "https://www.theverge.com/", "https://www.theverge.com/rss/index.xml"),
        ("Ars Technica", "https://arstechnica.com/", "https://feeds.arstechnica.com/arstechnica/index"),
        ("VentureBeat", "https://venturebeat.com/", "https://venturebeat.com/feed/"),
        ("SiliconANGLE", "https://siliconangle.com/", "https://siliconangle.com/feed/"),
        ("GeekWire", "https://www.geekwire.com/", "https://www.geekwire.com/feed/"),
        ("Diginomica", "https://diginomica.com/", "https://diginomica.com/feed"),
        ("CX Today", "https://www.cxtoday.com/", "https://www.cxtoday.com/feed/"),
        ("No Jitter", "https://www.nojitter.com/", "https://www.nojitter.com/rss.xml"),
        ("Import AI", "https://importai.substack.com/", "https://importai.substack.com/feed"),
        ("Simon Willison", "https://simonwillison.net/", "https://simonwillison.net/atom/everything/"),
        ("Breaking Defense", "https://breakingdefense.com/", "https://breakingdefense.com/feed/"),
        ("Defense One", "https://www.defenseone.com/", "https://www.defenseone.com/rss/all/"),
    ],
    "centra danych i zasilanie": [
        ("Data Center Dynamics", "https://www.datacenterdynamics.com/en/", None),
        ("Data Center Frontier", "https://www.datacenterfrontier.com/", None),
    ],
    "farmacja i ochrona zdrowia": [
        ("Fierce Pharma", "https://www.fiercepharma.com/", "https://www.fiercepharma.com/rss/xml"),
        ("Fierce Biotech", "https://www.fiercebiotech.com/", "https://www.fiercebiotech.com/rss/xml"),
        ("Fierce Healthcare", "https://www.fiercehealthcare.com/", "https://www.fiercehealthcare.com/rss/xml"),
        ("Endpoints News", "https://endpts.com/", "https://endpts.com/feed/"),
        ("STAT", "https://www.statnews.com/", "https://www.statnews.com/feed/"),
        ("BioPharma Dive", "https://www.biopharmadive.com/", "https://www.biopharmadive.com/feeds/news/"),
        ("Healthcare Dive", "https://www.healthcaredive.com/", "https://www.healthcaredive.com/feeds/news/"),
        ("FDA – komunikaty", "https://www.fda.gov/", "https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/press-releases/rss.xml"),
        ("BioSpace", "https://www.biospace.com/", None),
    ],
    "nieruchomości (REIT)": [
        ("GlobeSt", "https://www.globest.com/", None),
        ("Nareit REIT.com", "https://www.reit.com/news", None),
        ("Commercial Observer", "https://commercialobserver.com/", "https://commercialobserver.com/feed/"),
        ("Bisnow", "https://www.bisnow.com/", "https://www.bisnow.com/feed"),
        ("Net Lease Advisor", "https://www.netleaseadvisor.com/", None),
    ],
    "energetyka i uran": [
        ("World Nuclear News", "https://www.world-nuclear-news.org/", "https://www.world-nuclear-news.org/rss"),
        ("Utility Dive", "https://www.utilitydive.com/", "https://www.utilitydive.com/feeds/news/"),
        ("Canary Media", "https://www.canarymedia.com/", None),
        ("ANS Nuclear Newswire", "https://www.ans.org/news/", None),
        ("NucNet", "https://www.nucnet.org/", "https://www.nucnet.org/feed"),
        ("POWER Magazine", "https://www.powermag.com/", "https://www.powermag.com/feed/"),
        ("Electrek", "https://electrek.co/", "https://electrek.co/feed/"),
        ("Mining.com", "https://www.mining.com/", "https://www.mining.com/feed/"),
        ("Neutron Bytes", "https://neutronbytes.com/", "https://neutronbytes.com/feed/"),
    ],
    "przemysł i dystrybucja": [
        ("IndustryWeek", "https://www.industryweek.com/", None),
        ("Supply Chain Dive", "https://www.supplychaindive.com/", "https://www.supplychaindive.com/feeds/news/"),
        ("Manufacturing Dive", "https://www.manufacturingdive.com/", "https://www.manufacturingdive.com/feeds/news/"),
        ("Facilities Dive", "https://www.facilitiesdive.com/", "https://www.facilitiesdive.com/feeds/news/"),
        ("EHS Today", "https://www.ehstoday.com/", None),
        ("OH&S Online", "https://ohsonline.com/", None),
        ("Electrical Wholesaling", "https://www.ewweb.com/", None),
        ("Electronic Design", "https://www.electronicdesign.com/", None),
    ],
    "banki i płatności": [
        ("Banking Dive", "https://www.bankingdive.com/", "https://www.bankingdive.com/feeds/news/"),
        ("Payments Dive", "https://www.paymentsdive.com/", "https://www.paymentsdive.com/feeds/news/"),
        ("Finextra", "https://www.finextra.com/", "https://www.finextra.com/rss/headlines.aspx"),
        ("American Banker", "https://www.americanbanker.com/", "https://www.americanbanker.com/feed"),
    ],
    "edukacja": [
        ("EdSurge", "https://www.edsurge.com/", "https://www.edsurge.com/articles_rss"),
        ("The PIE News", "https://thepienews.com/", "https://thepienews.com/feed/"),
        ("ICEF Monitor", "https://monitor.icef.com/", "https://monitor.icef.com/feed/"),
    ],
    "dobra luksusowe": [
        ("Luxury Daily", "https://www.luxurydaily.com/", "https://www.luxurydaily.com/feed/"),
        ("Jing Daily", "https://jingdaily.com/", "https://jingdaily.com/feed/"),
        ("WWD", "https://wwd.com/", "https://wwd.com/feed/"),
        ("FashionNetwork", "https://ww.fashionnetwork.com/", None),
        ("Business of Fashion", "https://www.businessoffashion.com/", None),
    ],
    "Chiny – gospodarka": [
        ("SCMP – gospodarka", "https://www.scmp.com/economy", "https://www.scmp.com/rss/92/feed"),
        ("China Briefing", "https://www.china-briefing.com/", "https://www.china-briefing.com/news/feed/"),
        ("Caixin Global", "https://www.caixinglobal.com/", None),
        ("Sixth Tone", "https://www.sixthtone.com/", None),
    ],
    "Polska – rynek": [
        ("Parkiet", "https://www.parkiet.com/", None),
        ("PAP Biznes", "https://biznes.pap.pl/", "https://biznes.pap.pl/rss"),
        ("Money.pl", "https://www.money.pl/", None),
        ("Business Insider Polska", "https://businessinsider.com.pl/", "https://businessinsider.com.pl/.feed"),
        ("Comparic", "https://comparic.pl/", "https://comparic.pl/feed/"),
        ("ISBnews", "https://www.isbnews.pl/", None),
        ("Puls Biznesu", "https://www.pb.pl/", None),
        ("StockWatch.pl", "https://www.stockwatch.pl/", None),
    ],
    "Polska – ubezpieczenia": [
        ("Gazeta Ubezpieczeniowa", "https://www.gu.com.pl/", None),
        ("Polska Izba Ubezpieczeń", "https://piu.org.pl/", None),
    ],
    "Polska – budownictwo i infrastruktura": [
        ("Rynek Infrastruktury", "https://www.rynekinfrastruktury.pl/", None),
        ("Inżynieria.com", "https://inzynieria.com/", None),
        ("Rynek Kolejowy", "https://www.rynek-kolejowy.pl/", None),
        ("WNP.pl", "https://www.wnp.pl/", None),
        ("Builder", "https://www.builderpolska.pl/", None),
    ],
    "Polska – IT i rynek pracy": [
        ("ITwiz", "https://itwiz.pl/", "https://itwiz.pl/feed/"),
        ("CRN Polska", "https://crn.pl/", "https://crn.pl/feed"),
        ("Telko.in", "https://www.telko.in/", None),
        ("PulsHR", "https://www.pulshr.pl/", None),
        ("HR Dive", "https://www.hrdive.com/", "https://www.hrdive.com/feeds/news/"),
    ],
    "wyświetlacze OLED i elektronika drukowana": [
        ("OLED-Info", "https://www.oled-info.com/", "https://www.oled-info.com/rss.xml"),
        ("Perovskite-Info", "https://www.perovskite-info.com/", "https://www.perovskite-info.com/rss.xml"),
        ("Printed Electronics Now", "https://www.printedelectronicsnow.com/", None),
        ("Display Daily", "https://displaydaily.com/", None),
        ("IDTechEx – artykuły", "https://www.idtechex.com/en/research-articles", None),
    ],
}


_robots, _znajdz_rss = robots, znajdz_rss


def zmierz(branza, nazwa, strona, kanal):
    w = {"branza": branza, "nazwa": nazwa, "strona": strona, "kanal": kanal, "ile": 0, "najnowszy_h": None,
         "robots": "?", "blad": None, "czas_s": 0.0}
    start = time.time()
    with httpx.Client(headers=PRZEGLADARKA, follow_redirects=True, timeout=20) as k:
        try:
            if not kanal:
                kanal = w["kanal"] = _znajdz_rss(k, strona)
            if not kanal:
                w["blad"] = "brak RSS na stronie – kandydat do odczytu HTML"
            else:
                r = k.get(kanal)
                r.raise_for_status()
                wpisy = feedparser.parse(r.content).entries
                czasy = [calendar.timegm(t) for e in wpisy if (t := e.get("published_parsed") or e.get("updated_parsed"))]
                w["ile"] = len(wpisy)
                w["najnowszy_h"] = round((time.time() - max(czasy)) / 3600, 1) if czasy else None
                if not wpisy:
                    w["blad"] = "kanał bez wpisów"
            w["robots"] = _robots(k, kanal or strona)
        except httpx.HTTPStatusError as e:
            w["blad"] = f"HTTP {e.response.status_code}"
        except Exception as e:  # noqa: BLE001 - pomiar: typ błędu do tabeli
            w["blad"] = type(e).__name__
    w["czas_s"] = round(time.time() - start, 1)
    return w


def main():
    zadania = [(b, *x) for b, lista in KANDYDACI.items() for x in lista]
    with ThreadPoolExecutor(16) as pula:
        wyniki = list(pula.map(lambda z: zmierz(*z), zadania))
    print("| Branża | Serwis | Kanał | Wpisów | Najnowszy (h temu) | robots.txt | Uwagi |")
    print("|---|---|---|---|---|---|---|")
    for w in wyniki:
        print(f"| {w['branza']} | {w['nazwa']} | {w['kanal'] or '–'} | {w['ile']} | {w['najnowszy_h'] if w['najnowszy_h'] is not None else '–'} "
              f"| {w['robots']} | {w['blad'] or 'OK'} |")
    ok = sum(1 for w in wyniki if not w["blad"])
    print(f"\nRazem {len(wyniki)} serwisów, działa {ok}.")


if __name__ == "__main__":
    main()
