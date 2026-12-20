"""P16: więcej polskich portali branżowych (prośba użytkownika 2026-12-09: „wyszukaj więcej źródeł i portali branżowych
dla spółek szczególnie polskich”). Metoda jak P1/P2 (narzedzia/p1_branzowe.py): kanał RSS (podany albo z autodiscovery),
liczba wpisów, najnowszy wpis, robots.txt; HTTP 403 i ochrony przed robotami nie są obchodzone (D35). Dodatkowo liczba
tytułów z kanału, które wymieniają spółkę z GPW z portfela (nazwy z wyciągu) – na ekran tylko liczba, bez nazw.
Lista kandydatów bez spółek z portfela. Kanały wpisane ręcznie znalezione pod typowymi ścieżkami (/feed/, /rss),
gdy strona nie ogłasza RSS w <link rel="alternate">.

Użycie:  .venv\\Scripts\\python.exe -m narzedzia.p16_portale_pl > wynik.md
"""
import calendar
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import feedparser
import httpx

import portfel
import ustawienia
from zrodla.portale import robots, znajdz_rss
from zrodla.wiadomosci import PRZEGLADARKA

DANE = Path(__file__).resolve().parent.parent / "dane"

# sekcja -> [(serwis, strona, kanał RSS albo None = autodiscovery)]
KANDYDACI = {
    "Polska – rynek": [
        ("ISBnews", "https://www.isbnews.pl/", None),
        ("Rzeczpospolita – ekonomia", "https://www.rp.pl/ekonomia", None),
        ("Forsal", "https://forsal.pl/", None),
        ("Interia Biznes", "https://biznes.interia.pl/", None),
        ("Bizblog (Spider's Web)", "https://bizblog.spidersweb.pl/", "https://bizblog.spidersweb.pl/feed"),
        ("Obserwator Finansowy", "https://www.obserwatorfinansowy.pl/", None),
        ("Strefa Biznesu", "https://strefabiznesu.pl/", "https://strefabiznesu.pl/rss"),
        ("Inwestycje.pl", "https://www.inwestycje.pl/", None),
        ("Wprost – biznes", "https://www.wprost.pl/biznes", None),
        ("Bankier.pl – giełda", "https://www.bankier.pl/gielda", None),
    ],
    "Polska – banki i finanse": [
        ("aleBank.pl", "https://alebank.pl/", "https://alebank.pl/feed/"),
        ("Fintek.pl", "https://fintek.pl/", "https://fintek.pl/feed/"),
        ("Cashless.pl", "https://www.cashless.pl/", "https://www.cashless.pl/rss"),
        ("KNF – komunikaty", "https://www.knf.gov.pl/", None),
    ],
    "Polska – ubezpieczenia": [
        ("Miesięcznik Ubezpieczeniowy", "https://www.miesiecznikubezpieczeniowy.pl/", None),
        ("Rzecznik Finansowy", "https://rf.gov.pl/", "https://rf.gov.pl/feed/"),
        ("UFG", "https://www.ufg.pl/", None),
        ("Bankier.pl – ubezpieczenia", "https://www.bankier.pl/ubezpieczenia", None),
    ],
    "Polska – budownictwo i infrastruktura": [
        ("Inżynier Budownictwa", "https://inzynierbudownictwa.pl/", "https://inzynierbudownictwa.pl/feed/"),
        ("PropertyNews", "https://www.propertynews.pl/", None),
        ("Muratorplus", "https://www.muratorplus.pl/", None),
        ("Kurier Kolejowy", "https://kurier-kolejowy.pl/", "https://kurier-kolejowy.pl/rss"),
        ("Transport Publiczny", "https://www.transport-publiczny.pl/", None),
        ("Eurobuild CEE", "https://eurobuildcee.com/", None),
    ],
    "Polska – IT i rynek pracy": [
        ("Computerworld", "https://www.computerworld.pl/", "https://www.computerworld.pl/feed/"),
        ("Brief", "https://brief.pl/", "https://brief.pl/feed/"),
        ("Spider's Web", "https://spidersweb.pl/", "https://spidersweb.pl/feed"),
        ("Antyweb", "https://antyweb.pl/", None),
        ("Mamstartup", "https://mamstartup.pl/", "https://mamstartup.pl/feed/"),
        ("Wirtualnemedia", "https://www.wirtualnemedia.pl/", None),
        ("Nowymarketing", "https://nowymarketing.pl/", "https://nowymarketing.pl/feed/"),
        ("Telepolis", "https://www.telepolis.pl/", None),
        ("HRpolska", "https://www.hrpolska.pl/", None),
        ("Kadry (Infor)", "https://kadry.infor.pl/", None),
        ("Bulldogjob", "https://bulldogjob.pl/news", None),
    ],
    "Polska – obronność i cyberbezpieczeństwo": [
        ("Defence24", "https://defence24.pl/", "https://defence24.pl/feed/"),
        ("CyberDefence24", "https://cyberdefence24.pl/", "https://cyberdefence24.pl/feed/"),
        ("Sekurak", "https://sekurak.pl/", "https://sekurak.pl/feed/"),
        ("Niebezpiecznik", "https://niebezpiecznik.pl/", "https://niebezpiecznik.pl/feed/"),
        ("Zbiam", "https://zbiam.pl/", "https://zbiam.pl/feed/"),
        ("Altair Agencja Lotnicza", "https://www.altair.com.pl/", None),
    ],
    "Polska – chemia, materiały i elektronika": [
        ("Evertiq", "https://evertiq.pl/", None),
        ("Elektronika B2B", "https://elektronikab2b.pl/", "https://elektronikab2b.pl/rss"),
        ("Elektronika Praktyczna", "https://ep.com.pl/", None),
        ("Chemia i Biznes", "https://chemiaibiznes.com.pl/", None),
        ("Polski Przemysł", "https://polskiprzemysl.com.pl/", "https://polskiprzemysl.com.pl/feed/"),
        ("Biotechnologia.pl", "https://biotechnologia.pl/", None),
        ("Plastech", "https://www.plastech.pl/", None),
    ],
    "Polska – energetyka": [
        ("CIRE.pl", "https://www.cire.pl/", None),
        ("Energetyka24", "https://energetyka24.com/", "https://energetyka24.com/feed/"),
    ],
}


def zmierz(sekcja: str, nazwa: str, strona: str, kanal: str | None, wzorzec: re.Pattern | None) -> dict:
    w = {"sekcja": sekcja, "nazwa": nazwa, "kanal": kanal, "ile": 0, "najnowszy_h": None, "robots": "?", "blad": None,
         "trafienia": 0}
    with httpx.Client(headers=PRZEGLADARKA, follow_redirects=True, timeout=20) as k:
        try:
            if not kanal:
                kanal = w["kanal"] = znajdz_rss(k, strona)
            if not kanal:
                w["blad"] = "brak RSS na stronie"
            else:
                r = k.get(kanal)
                r.raise_for_status()
                wpisy = feedparser.parse(r.content).entries
                czasy = [calendar.timegm(t) for e in wpisy if (t := e.get("published_parsed") or e.get("updated_parsed"))]
                w["ile"] = len(wpisy)
                w["najnowszy_h"] = round((time.time() - max(czasy)) / 3600, 1) if czasy else None
                if wzorzec:
                    w["trafienia"] = sum(1 for e in wpisy if wzorzec.search(f"{e.get('title', '')} {e.get('summary', '')}"))
                if not wpisy:
                    w["blad"] = "kanał bez wpisów"
            w["robots"] = robots(k, kanal or strona)
        except httpx.HTTPStatusError as e:
            w["blad"] = f"HTTP {e.response.status_code}"
        except Exception as e:  # noqa: BLE001 - pomiar: typ błędu do tabeli
            w["blad"] = type(e).__name__
    return w


def main():
    p = portfel.wczytaj(portfel.najnowszy_wyciag(ustawienia.wczytaj(DANE)["folder_wyciagow"]))
    nazwy = [poz.nazwa for poz in p.pozycje if poz.ticker.endswith(".PL") and poz.nazwa]
    ogolne = {"grupa", "sa", "s.a.", "spolka", "spółka", "akcyjna", "polska", "polski", "holding", "se", "group"}
    slowa = [next((s for s in n.split() if s.lower() not in ogolne and len(s) > 2), None) for n in nazwy]
    slowa = [s for s in slowa if s]
    wzorzec = re.compile(r"\b(" + "|".join(map(re.escape, slowa)) + r")\b", re.I) if slowa else None
    zadania = [(s, *x, wzorzec) for s, lista in KANDYDACI.items() for x in lista]
    with ThreadPoolExecutor(12) as pula:
        wyniki = list(pula.map(lambda z: zmierz(*z), zadania))
    print("| Sekcja | Serwis | Kanał | Wpisów | Najnowszy (h temu) | robots.txt | Tytuły o spółkach z GPW z portfela | Uwagi |")
    print("|---|---|---|---|---|---|---|---|")
    for w in wyniki:
        print(f"| {w['sekcja']} | {w['nazwa']} | {w['kanal'] or '–'} | {w['ile']} | "
              f"{w['najnowszy_h'] if w['najnowszy_h'] is not None else '–'} | {w['robots']} | {w['trafienia']} | {w['blad'] or 'OK'} |")
    ok = [w for w in wyniki if not w["blad"] and w["robots"] == "tak" and w["najnowszy_h"] is not None and w["najnowszy_h"] < 30 * 24]
    print(f"\nRazem {len(wyniki)} serwisów; kanał działa, świeży (< 30 dni) i robots.txt pozwala: {len(ok)}.")


if __name__ == "__main__":
    main()
