"""P2 (D51): pomiar kandydatów na źródła dla nowych branż i sektorów - ta sama metoda co P1 (narzedzia/p1_branzowe.py):
kanał RSS (podany albo znaleziony na stronie), liczba wpisów, najnowszy wpis, robots.txt. Bez spółek z portfela.
Uruchomienie: .venv\\Scripts\\python.exe -m narzedzia.p2_branze > wynik.md"""
from concurrent.futures import ThreadPoolExecutor

from narzedzia.p1_branzowe import zmierz

KANDYDACI = {
    "ropa i gaz": [
        ("OilPrice.com", "https://oilprice.com/", "https://oilprice.com/rss/main"),
        ("Rigzone", "https://www.rigzone.com/", "https://www.rigzone.com/news/rss/rigzone_latest.aspx"),
        ("Offshore Technology", "https://www.offshore-technology.com/", "https://www.offshore-technology.com/feed/"),
        ("Energy Voice", "https://www.energyvoice.com/", "https://www.energyvoice.com/feed/"),
        ("Offshore Energy", "https://www.offshore-energy.biz/", "https://www.offshore-energy.biz/feed/"),
        ("Natural Gas Intelligence", "https://www.naturalgasintel.com/", None),
    ],
    "górnictwo i metale": [
        ("Mining Technology", "https://www.mining-technology.com/", "https://www.mining-technology.com/feed/"),
        ("The Northern Miner", "https://www.northernminer.com/", "https://www.northernminer.com/feed/"),
        ("Mining Weekly", "https://www.miningweekly.com/", None),
        ("Kitco News", "https://www.kitco.com/news/", None),
        ("Mining.com", "https://www.mining.com/", "https://www.mining.com/feed/"),
    ],
    "chemia i materiały": [
        ("Chemistry World", "https://www.chemistryworld.com/", None),
        ("C&EN", "https://cen.acs.org/", "https://cen.acs.org/content/cen/rss/latestnews.xml"),
        ("Plastics News", "https://www.plasticsnews.com/", None),
        ("Packaging Dive", "https://www.packagingdive.com/", "https://www.packagingdive.com/feeds/news/"),
        ("Construction Dive", "https://www.constructiondive.com/", "https://www.constructiondive.com/feeds/news/"),
    ],
    "lotnictwo i obronność": [
        ("Breaking Defense", "https://breakingdefense.com/", "https://breakingdefense.com/feed/"),
        ("Defense One", "https://www.defenseone.com/", "https://www.defenseone.com/rss/all/"),
        ("Defense News", "https://www.defensenews.com/", "https://www.defensenews.com/arc/outboundfeeds/rss/?outputType=xml"),
        ("Simple Flying", "https://simpleflying.com/", "https://simpleflying.com/feed/"),
        ("SpaceNews", "https://spacenews.com/", "https://spacenews.com/feed/"),
        ("Aerospace Global News", "https://aerospaceglobalnews.com/", "https://aerospaceglobalnews.com/feed/"),
        ("The War Zone", "https://www.twz.com/", "https://www.twz.com/feed"),
    ],
    "transport i logistyka": [
        ("FreightWaves", "https://www.freightwaves.com/", "https://www.freightwaves.com/news/feed"),
        ("The Loadstar", "https://theloadstar.com/", "https://theloadstar.com/feed/"),
        ("Splash247", "https://splash247.com/", "https://splash247.com/feed/"),
        ("Railway Age", "https://www.railwayage.com/", "https://www.railwayage.com/feed/"),
        ("Supply Chain Dive", "https://www.supplychaindive.com/", "https://www.supplychaindive.com/feeds/news/"),
        ("Trucking Dive", "https://www.truckingdive.com/", "https://www.truckingdive.com/feeds/news/"),
    ],
    "motoryzacja i pojazdy elektryczne": [
        ("InsideEVs", "https://insideevs.com/", "https://insideevs.com/rss/articles/all/"),
        ("electrive", "https://www.electrive.com/", "https://www.electrive.com/feed/"),
        ("CleanTechnica", "https://cleantechnica.com/", "https://cleantechnica.com/feed/"),
        ("Electrek", "https://electrek.co/", "https://electrek.co/feed/"),
        ("Teslarati", "https://www.teslarati.com/", "https://www.teslarati.com/feed/"),
        ("Autoblog", "https://www.autoblog.com/", None),
    ],
    "handel detaliczny i e-commerce": [
        ("Retail Dive", "https://www.retaildive.com/", "https://www.retaildive.com/feeds/news/"),
        ("Modern Retail", "https://www.modernretail.co/", "https://www.modernretail.co/feed/"),
        ("Retail Gazette", "https://www.retailgazette.co.uk/", "https://www.retailgazette.co.uk/feed/"),
        ("Grocery Dive", "https://www.grocerydive.com/", "https://www.grocerydive.com/feeds/news/"),
        ("Marketplace Pulse", "https://www.marketplacepulse.com/", None),
    ],
    "żywność i dobra codziennego użytku": [
        ("Food Dive", "https://www.fooddive.com/", "https://www.fooddive.com/feeds/news/"),
        ("Just Food", "https://www.just-food.com/", "https://www.just-food.com/feed/"),
        ("Food Navigator", "https://www.foodnavigator.com/", None),
        ("Beverage Daily", "https://www.beveragedaily.com/", None),
        ("CosmeticsDesign", "https://www.cosmeticsdesign.com/", None),
    ],
    "hotele, podróże i rozrywka": [
        ("Skift", "https://skift.com/", "https://skift.com/feed/"),
        ("Hotel Dive", "https://www.hoteldive.com/", "https://www.hoteldive.com/feeds/news/"),
        ("PhocusWire", "https://www.phocuswire.com/", None),
        ("Restaurant Dive", "https://www.restaurantdive.com/", "https://www.restaurantdive.com/feeds/news/"),
        ("CDC Gaming Reports", "https://cdcgaming.com/", "https://cdcgaming.com/feed/"),
    ],
    "media i telekomunikacja": [
        ("Light Reading", "https://www.lightreading.com/", None),
        ("Mobile World Live", "https://www.mobileworldlive.com/", "https://www.mobileworldlive.com/feed/"),
        ("Deadline", "https://deadline.com/", "https://deadline.com/feed/"),
        ("The Hollywood Reporter", "https://www.hollywoodreporter.com/", "https://www.hollywoodreporter.com/feed/"),
        ("Telecompetitor", "https://www.telecompetitor.com/", "https://www.telecompetitor.com/feed/"),
        ("Digiday", "https://digiday.com/", "https://digiday.com/feed/"),
    ],
    "gry wideo": [
        ("GamesIndustry.biz", "https://www.gamesindustry.biz/", "https://www.gamesindustry.biz/feed"),
        ("Game Developer", "https://www.gamedeveloper.com/", "https://www.gamedeveloper.com/rss.xml"),
        ("VGC", "https://www.videogameschronicle.com/", "https://www.videogameschronicle.com/feed/"),
        ("PC Gamer", "https://www.pcgamer.com/", "https://www.pcgamer.com/rss/"),
        ("Gry Online – newsy", "https://www.gry-online.pl/", None),
    ],
    "cyberbezpieczeństwo": [
        ("The Record", "https://therecord.media/", "https://therecord.media/feed"),
        ("BleepingComputer", "https://www.bleepingcomputer.com/", "https://www.bleepingcomputer.com/feed/"),
        ("SecurityWeek", "https://www.securityweek.com/", "https://www.securityweek.com/feed/"),
        ("Dark Reading", "https://www.darkreading.com/", "https://www.darkreading.com/rss.xml"),
        ("Cybersecurity Dive", "https://www.cybersecuritydive.com/", "https://www.cybersecuritydive.com/feeds/news/"),
    ],
    "wyroby medyczne": [
        ("MedTech Dive", "https://www.medtechdive.com/", "https://www.medtechdive.com/feeds/news/"),
        ("MassDevice", "https://www.massdevice.com/", "https://www.massdevice.com/feed/"),
        ("Medical Device Network", "https://www.medicaldevice-network.com/", "https://www.medicaldevice-network.com/feed/"),
    ],
    "ubezpieczenia": [
        ("Insurance Journal", "https://www.insurancejournal.com/", "https://www.insurancejournal.com/rss/news/"),
        ("Artemis", "https://www.artemis.bm/", "https://www.artemis.bm/feed/"),
        ("Reinsurance News", "https://www.reinsurancene.ws/", "https://www.reinsurancene.ws/feed/"),
        ("Insurance Business", "https://www.insurancebusinessmag.com/", None),
    ],
    "zarządzanie aktywami i kryptowaluty": [
        ("InvestmentNews", "https://www.investmentnews.com/", None),
        ("CoinDesk", "https://www.coindesk.com/", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
        ("The Block", "https://www.theblock.co/", "https://www.theblock.co/rss.xml"),
        ("Ledger Insights", "https://www.ledgerinsights.com/", "https://www.ledgerinsights.com/feed/"),
    ],
    "Polska – energetyka": [
        ("WysokieNapiecie.pl", "https://wysokienapiecie.pl/", "https://wysokienapiecie.pl/feed/"),
        ("BiznesAlert", "https://biznesalert.pl/", "https://biznesalert.pl/feed/"),
        ("Gramwzielone.pl", "https://www.gramwzielone.pl/", None),
        ("CIRE.pl", "https://www.cire.pl/", None),
    ],
    "Polska – banki i finanse": [
        ("Bank.pl", "https://bank.pl/", "https://bank.pl/feed/"),
        ("Obserwator Finansowy", "https://www.obserwatorfinansowy.pl/", "https://www.obserwatorfinansowy.pl/feed/"),
        ("Comparic.pl", "https://comparic.pl/", "https://comparic.pl/feed/"),
    ],
    "Polska – handel": [
        ("wiadomoscihandlowe.pl", "https://www.wiadomoscihandlowe.pl/", None),
        ("dlahandlu.pl", "https://www.dlahandlu.pl/", None),
        ("Retailnet.pl", "https://www.retailnet.pl/", None),
    ],
}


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
