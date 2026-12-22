"""Źródła branżowe (D35, pomiar P1: docs/ANALIZA.md, sekcja 3).
Przypisanie branż do spółek żyje w dane/branze_spolek.json (prywatne: zdradza skład portfela), np. {"przykładowy ticker.US": ["półprzewodniki"]};
spółka bez wpisu dostaje przypisanie automatyczne z branży Yahoo przy pierwszym skanie (D39), zapisane w tym samym pliku.
Serwisy, których nie wolno czytać automatycznie (robots.txt, ochrona przed robotami), skaner tylko podaje jako linki
do ręcznego sprawdzenia w przeglądarce użytkownika, na żądanie (D38). Wychodzi tylko nazwa spółki - z przeglądarki użytkownika."""
import json
import os
import threading
from datetime import date
from pathlib import Path
from urllib.parse import quote_plus

from ustawienia import AGENCJE

PLIK_BRANZ = "branze_spolek.json"
PLIK_TEMATOW = "tematy_spolek.json"  # {ticker: {nazwy: [...], tematy: [...]}} - filtr kanałów branżowych

# lista startowa bazy źródeł (D50): sekcja branżowa -> [(serwis, kanał RSS)]; serwisy, które przeszły pomiar P1 (ANALIZA 3.1).
# Aplikacja czyta źródła z bazy (dane/skaner.db), ta lista trafia tam tylko przy pierwszym uruchomieniu.
KANALY = {
    "półprzewodniki": [
        ("Semiconductor Engineering", "https://semiengineering.com/feed/"), ("EE Times", "https://www.eetimes.com/feed/"),
        ("Tom's Hardware", "https://www.tomshardware.com/feeds/all"), ("TechPowerUp", "https://www.techpowerup.com/rss/news"),
        ("ServeTheHome", "https://www.servethehome.com/feed/"), ("Chips and Cheese", "https://chipsandcheese.com/feed/"),
        ("SemiAnalysis", "https://newsletter.semianalysis.com/feed"),
        ("DigiTimes Asia", "https://www.digitimes.com/rss/daily.xml"), ("IEEE Spectrum", "https://spectrum.ieee.org/feeds/feed.rss"),
        ("TheElec", "https://www.thelec.net/rss/allArticle.xml"), ("BusinessKorea", "https://www.businesskorea.co.kr/rss/allArticle.xml"),
        ("Bits&Chips", "https://bits-chips.com/feed/"), ("Electronics Weekly", "https://www.electronicsweekly.com/feed/"),
    ],
    "oprogramowanie, AI, chmura": [
        ("TechCrunch", "https://techcrunch.com/feed/"), ("The Verge", "https://www.theverge.com/rss/index.xml"),
        ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index"), ("VentureBeat", "https://venturebeat.com/feed/"),
        ("SiliconANGLE", "https://siliconangle.com/feed/"), ("GeekWire", "https://www.geekwire.com/feed/"),
        ("Diginomica", "https://diginomica.com/feed"), ("CX Today", "https://www.cxtoday.com/feed/"),
        ("No Jitter", "https://www.nojitter.com/rss.xml"), ("Import AI", "https://importai.substack.com/feed"),
        ("Simon Willison", "https://simonwillison.net/atom/everything/"), ("Breaking Defense", "https://breakingdefense.com/feed/"),
        ("Defense One", "https://www.defenseone.com/rss/all/"),
    ],
    "centra danych i zasilanie": [
        ("Data Center Dynamics", "https://www.datacenterdynamics.com/en/rss/"),
        ("Data Center Frontier", "https://www.datacenterfrontier.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D"),
    ],
    "farmacja i ochrona zdrowia": [
        ("Fierce Healthcare", "https://www.fiercehealthcare.com/rss/xml"), ("Endpoints News", "https://endpts.com/feed/"),
        ("STAT", "https://www.statnews.com/feed/"), ("BioPharma Dive", "https://www.biopharmadive.com/feeds/news/"),
        ("Healthcare Dive", "https://www.healthcaredive.com/feeds/news/"), ("BioSpace", "https://www.biospace.com/index.rss"),
        ("FDA – komunikaty", "https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/press-releases/rss.xml"),
    ],
    "nieruchomości (REIT)": [
        ("Commercial Observer", "https://commercialobserver.com/feed/"), ("Bisnow", "https://www.bisnow.com/feed"),
    ],
    "energetyka i uran": [
        ("World Nuclear News", "https://www.world-nuclear-news.org/rss"), ("NucNet", "https://www.nucnet.org/feed"),
        ("ANS Nuclear Newswire", "https://www.ans.org/news/feed/"), ("Utility Dive", "https://www.utilitydive.com/feeds/news/"),
        ("Canary Media", "https://www.canarymedia.com/rss.rss"), ("POWER Magazine", "https://www.powermag.com/feed/"),
        ("Electrek", "https://electrek.co/feed/"), ("Mining.com", "https://www.mining.com/feed/"),
        ("Neutron Bytes", "https://neutronbytes.com/feed/"),
    ],
    "przemysł i dystrybucja": [
        ("IndustryWeek", "https://www.industryweek.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D"),
        ("Supply Chain Dive", "https://www.supplychaindive.com/feeds/news/"),
        ("Manufacturing Dive", "https://www.manufacturingdive.com/feeds/news/"),
        ("Facilities Dive", "https://www.facilitiesdive.com/feeds/news/"),
        ("EHS Today", "https://www.ehstoday.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D"),
        ("Electrical Wholesaling", "https://www.ewweb.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D"),
        ("Electronic Design", "https://www.electronicdesign.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D"),
    ],
    "banki i płatności": [
        ("Banking Dive", "https://www.bankingdive.com/feeds/news/"), ("Payments Dive", "https://www.paymentsdive.com/feeds/news/"),
        ("Finextra", "https://www.finextra.com/rss/headlines.aspx"),
    ],
    "edukacja": [
        ("EdSurge", "https://www.edsurge.com/articles_rss"), ("The PIE News", "https://thepienews.com/feed/"),
        ("ICEF Monitor", "https://monitor.icef.com/feed/"),
    ],
    "dobra luksusowe": [
        ("Luxury Daily", "https://www.luxurydaily.com/feed/"), ("WWD", "https://wwd.com/feed/"),
        ("Business of Fashion", "https://www.businessoffashion.com/arc/outboundfeeds/rss/"),
    ],
    "Chiny – gospodarka": [
        ("SCMP – gospodarka", "https://www.scmp.com/rss/92/feed"), ("Sixth Tone", "http://www.sixthtone.com/rss/index.xml"),
    ],
    "Polska – rynek": [
        ("Parkiet", "https://www.parkiet.com/rss_main"), ("PAP Biznes", "https://biznes.pap.pl/rss"),
        ("Money.pl", "https://www.money.pl/rss/rss.xml"), ("Business Insider Polska", "https://businessinsider.com.pl/.feed"),
        ("Comparic", "https://comparic.pl/feed/"),
    ],
    "Polska – ubezpieczenia": [
        ("Gazeta Ubezpieczeniowa", "https://gu.com.pl/feed/"), ("Polska Izba Ubezpieczeń", "https://piu.org.pl/feed/"),
    ],
    "Polska – budownictwo i infrastruktura": [
        ("Rynek Infrastruktury", "https://www.rynekinfrastruktury.pl/rss/rss.xml"), ("Inżynieria.com", "https://inzynieria.com/rss"),
        ("Rynek Kolejowy", "https://www.rynek-kolejowy.pl/rss/rss.xml"), ("WNP.pl", "https://www.wnp.pl/rss/serwis_rss.xml"),
    ],
    "Polska – IT i rynek pracy": [
        ("ITwiz", "https://itwiz.pl/feed/"), ("CRN Polska", "https://crn.pl/feed"), ("Telko.in", "https://www.telko.in/rss"),
        ("PulsHR", "https://www.pulshr.pl/rss/pulshr.xml"), ("HR Dive", "https://www.hrdive.com/feeds/news/"),
    ],
    "wyświetlacze OLED i elektronika drukowana": [
        ("OLED-Info", "https://www.oled-info.com/rss.xml"), ("Perovskite-Info", "https://www.perovskite-info.com/rss.xml"),
    ],
}

# D51: nowe branże i sektory - serwisy, które przeszły pomiar P2 (narzedzia/p2_branze.py, 2026-12-04): kanał działa,
# robots.txt pozwala, najnowszy wpis młodszy niż 30 dni
KANALY_P2 = {
    'ropa i gaz': [
        ('OilPrice.com', 'https://oilprice.com/rss/main'),
        ('Rigzone', 'https://www.rigzone.com/news/rss/rigzone_latest.aspx'),
        ('Offshore Energy', 'https://www.offshore-energy.biz/feed/'),
    ],
    'górnictwo i metale': [
        ('The Northern Miner', 'https://www.northernminer.com/feed/'),
        ('Mining.com', 'https://www.mining.com/feed/'),
    ],
    'chemia i materiały': [
        ('Packaging Dive', 'https://www.packagingdive.com/feeds/news/'),
        ('Construction Dive', 'https://www.constructiondive.com/feeds/news/'),
    ],
    'lotnictwo i obronność': [
        ('Breaking Defense', 'https://breakingdefense.com/feed/'),
        ('Defense One', 'https://www.defenseone.com/rss/all/'),
        ('Defense News', 'https://www.defensenews.com/arc/outboundfeeds/rss/?outputType=xml'),
        ('Simple Flying', 'https://simpleflying.com/feed/'),
        ('SpaceNews', 'https://spacenews.com/feed/'),
        ('Aerospace Global News', 'https://aerospaceglobalnews.com/feed/'),
        ('The War Zone', 'https://www.twz.com/feed'),
    ],
    'transport i logistyka': [
        ('FreightWaves', 'https://www.freightwaves.com/news/feed'),
        ('The Loadstar', 'https://theloadstar.com/feed/'),
        ('Splash247', 'https://splash247.com/feed/'),
        ('Supply Chain Dive', 'https://www.supplychaindive.com/feeds/news/'),
        ('Trucking Dive', 'https://www.truckingdive.com/feeds/news/'),
    ],
    'motoryzacja i pojazdy elektryczne': [
        ('InsideEVs', 'https://insideevs.com/rss/articles/all/'),
        ('electrive', 'https://www.electrive.com/feed/'),
        ('CleanTechnica', 'https://cleantechnica.com/feed/'),
        ('Electrek', 'https://electrek.co/feed/'),
        ('Teslarati', 'https://www.teslarati.com/feed/'),
    ],
    'handel detaliczny i e-commerce': [
        ('Retail Dive', 'https://www.retaildive.com/feeds/news/'),
        ('Modern Retail', 'https://www.modernretail.co/feed/'),
        ('Grocery Dive', 'https://www.grocerydive.com/feeds/news/'),
        ('Marketplace Pulse', 'https://www.marketplacepulse.com/articles/recent.atom'),
    ],
    'żywność i dobra codziennego użytku': [
        ('Food Dive', 'https://www.fooddive.com/feeds/news/'),
    ],
    'hotele, podróże i rozrywka': [
        ('Skift', 'https://skift.com/feed/'),
        ('Hotel Dive', 'https://www.hoteldive.com/feeds/news/'),
        ('Restaurant Dive', 'https://www.restaurantdive.com/feeds/news/'),
        ('CDC Gaming Reports', 'https://cdcgaming.com/feed/'),
    ],
    'media i telekomunikacja': [
        ('Mobile World Live', 'https://www.mobileworldlive.com/feed/'),
        ('Deadline', 'https://deadline.com/feed/'),
        ('The Hollywood Reporter', 'https://www.hollywoodreporter.com/feed/'),
        ('Telecompetitor', 'https://www.telecompetitor.com/feed/'),
        ('Digiday', 'https://digiday.com/feed/'),
    ],
    'gry wideo': [
        ('GamesIndustry.biz', 'https://www.gamesindustry.biz/feed'),
        ('Game Developer', 'https://www.gamedeveloper.com/rss.xml'),
        ('VGC', 'https://www.videogameschronicle.com/feed/'),
        ('PC Gamer', 'https://www.pcgamer.com/rss/'),
        ('Gry Online – newsy', 'https://www.gry-online.pl/rss/news.xml'),
    ],
    'cyberbezpieczeństwo': [
        ('The Record', 'https://therecord.media/feed'),
        ('BleepingComputer', 'https://www.bleepingcomputer.com/feed/'),
        ('SecurityWeek', 'https://www.securityweek.com/feed/'),
        ('Dark Reading', 'https://www.darkreading.com/rss.xml'),
        ('Cybersecurity Dive', 'https://www.cybersecuritydive.com/feeds/news/'),
    ],
    'wyroby medyczne': [
        ('MedTech Dive', 'https://www.medtechdive.com/feeds/news/'),
    ],
    'ubezpieczenia': [
        ('Insurance Journal', 'https://www.insurancejournal.com/rss/news/'),
        ('Artemis', 'https://www.artemis.bm/feed/'),
        ('Reinsurance News', 'https://www.reinsurancene.ws/feed/'),
    ],
    'zarządzanie aktywami i kryptowaluty': [
        ('The Block', 'https://www.theblock.co/rss.xml'),
        ('Ledger Insights', 'https://www.ledgerinsights.com/feed/'),
    ],
    'Polska – energetyka': [
        ('WysokieNapiecie.pl', 'https://wysokienapiecie.pl/feed/'),
        ('BiznesAlert', 'https://biznesalert.pl/feed/'),
    ],
    'Polska – banki i finanse': [
        ('Comparic.pl', 'https://comparic.pl/feed/'),
    ],
    'Polska – handel': [
        ('dlahandlu.pl', 'https://www.dlahandlu.pl/rss/nowoczesny.xml'),
        ('Retailnet.pl', 'https://retailnet.pl/feed/'),
    ],
}

# D82: polskie portale branżowe z pomiaru P16 (narzedzia/p16_portale_pl.py, 2026-12-09): kanał działa, robots.txt
# pozwala, najnowszy wpis młodszy niż 30 dni
KANALY_P16 = {
    "Polska – rynek": [
        ("Forsal", "https://forsal.pl/.feed"), ("Interia Biznes", "https://biznes.interia.pl/feed"),
        ("Wprost – biznes", "https://biznes.wprost.pl/rss"), ("Bizblog", "https://bizblog.spidersweb.pl/feed"),
    ],
    "Polska – ubezpieczenia": [("Rzecznik Finansowy", "https://rf.gov.pl/feed/")],
    "Polska – banki i finanse": [("Cashless.pl", "https://www.cashless.pl/rss")],
    "Polska – budownictwo i infrastruktura": [
        ("Inżynier Budownictwa", "https://inzynierbudownictwa.pl/feed/"),
        ("PropertyNews", "https://www.propertynews.pl/rss/najwazniejsze-informacje.xml"),
        ("Kurier Kolejowy", "https://kurier-kolejowy.pl/rss"),
    ],
    "Polska – IT i rynek pracy": [
        ("Antyweb", "https://antyweb.pl/feed/"), ("Spider's Web", "https://spidersweb.pl/feed"),
        ("Wirtualnemedia", "https://www.wirtualnemedia.pl/rss/aktualnosci"), ("Mamstartup", "https://mamstartup.pl/feed/"),
        ("Telepolis", "https://www.telepolis.pl/rss"), ("Kadry (Infor)", "https://kadry.infor.pl/.feed"),
        ("Brief", "https://brief.pl/feed/"),
    ],
    "wyświetlacze OLED i elektronika drukowana": [("Evertiq", "http://feeds2.feedburner.com/EvertiqPl/All")],
    "Polska – energetyka": [("Energetyka24", "https://energetyka24.com/feed/")],
    "Polska – obronność i cyberbezpieczeństwo": [
        ("Defence24", "https://defence24.pl/feed/"), ("CyberDefence24", "https://cyberdefence24.pl/feed/"),
        ("Zbiam", "https://zbiam.pl/feed/"), ("Sekurak", "https://sekurak.pl/feed/"),
    ],
}

# D88: pomiar P19 (2026-12-11) – portale z USA i Europy; kanał działa, wpis z 30 dni, robots.txt pozwala
KANALY_P19 = {
    "budownictwo i maszyny": [
        ("Construction Equipment", "https://www.constructionequipment.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D"),
        ("Builder", "https://www.builderonline.com/feed/"),
        ("Pro Builder", "https://www.probuilder.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D"),
        ("The Fabricator", "https://www.thefabricator.com/metal_fabricating_news.rss"),
        ("Rental Equipment Register", "https://www.rermag.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D"),
        ("Global Construction Review", "https://www.globalconstructionreview.com/feed/"),
        ("Construction Enquirer", "https://www.constructionenquirer.com/feed/"),
        ("HeavyQuip Magazine", "https://www.heavyquipmag.com/feed/"),
        ("Machinery Trader UK", "https://www.machinerytrader.co.uk/blog/rss"),
        ("Construction Review Online", "https://constructionreviewonline.com/feed/"),
    ],
    "odpady, woda i środowisko": [
        ("Waste Dive", "https://www.wastedive.com/feeds/news/"),
        ("Waste360", "https://www.waste360.com/rss.xml"),
        ("Recycling Today", "https://www.recyclingtoday.com/rss/"),
        ("WaterWorld", "https://www.waterworld.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D"),
        ("Environment + Energy Leader", "https://www.environmentenergyleader.com/rss/articles"),
        ("letsrecycle.com", "https://www.letsrecycle.com/news/feed/"),
        ("Circular Online (CIWM)", "https://www.circularonline.co.uk/feed/"),
        ("Recycling Magazine", "https://www.recycling-magazine.com/rss.xml"),
        ("Smart Water Magazine", "https://smartwatermagazine.com/feed.xml"),
        ("Envirotec", "https://envirotecmagazine.com/feed/"),
    ],
    "rynek pracy i usługi dla firm": [
        ("Consulting.us", "https://www.consulting.us/rss/consultancy_rssfeed.xml"),
        ("Consultancy.eu", "https://www.consultancy.eu/rss/consultancy_rssfeed.xml"),
        ("Consultancy.uk", "https://www.consultancy.uk/rss/consultancy_rssfeed.xml"),
        ("Personnel Today", "https://www.personneltoday.com/feed/"),
    ],
    "giełdy i rynki kapitałowe": [
        ("Markets Media", "https://www.marketsmedia.com/feed/"),
        ("Traders Magazine", "https://www.tradersmagazine.com/feed/"),
        ("FinanceFeeds", "https://financefeeds.com/feed/"),
        ("Finance Magnates", "https://www.financemagnates.com/feed"),
        ("Global Custodian", "https://www.globalcustodian.com/feed/"),
        ("The Hedge Fund Journal", "https://thehedgefundjournal.com/feed/"),
    ],
    "kredyty hipoteczne i mieszkalnictwo": [
        ("HousingWire", "https://www.housingwire.com/feed/"),
        ("Mortgage Professional America", "https://www.mpamag.com/us/rss"),
        ("The Real Deal", "https://therealdeal.com/new-york/feed/"),
        ("Scotsman Guide", "https://www.scotsmanguide.com/feed/"),
        ("Mortgage Strategy", "https://www.mortgagestrategy.co.uk/feed/"),
        ("Mortgage Solutions", "https://www.mortgagesolutions.co.uk/feed/"),
    ],
    "elektronika użytkowa": [
        ("TWICE", "https://www.twice.com/feed"),
        ("CE Pro", "https://www.cepro.com/feed/"),
        ("9to5Mac", "https://9to5mac.com/feed/"),
        ("MacRumors", "https://feeds.macrumors.com/MacRumors-All"),
        ("AppleInsider", "https://appleinsider.com/rss/news"),
        ("9to5Google", "https://9to5google.com/feed/"),
        ("GSMArena", "https://www.gsmarena.com/rss-news-reviews.php3"),
        ("Notebookcheck", "https://www.notebookcheck.net/RSS-Feed-Notebook-Reviews.8156.0.html"),
        ("Channel Futures", "https://www.channeldive.com/feeds/news/"),
        ("Channelweb UK", "https://www.channelweb.co.uk/rss.xml"),
        ("IT Europa", "https://www.iteuropa.com/rss.xml"),
    ],
    "przyrządy naukowe i laboratoria": [
        ("R&D World", "https://www.rdworldonline.com/feed/"),
        ("Clinical Lab Products", "https://clpmag.com/feed/"),
    ],
    "papier i opakowania": [
        ("Packaging Europe", "https://www.packagingeurope.com/latest/rss/"),
        ("Packaging News", "https://www.packagingnews.co.uk/feed"),
    ],
    "dom, meble i AGD": [
        ("Home News Now", "https://homenewsnow.com/feed/"),
        ("Woodworking Network", "https://www.woodworkingnetwork.com/rss.xml"),
        ("Hardware Retailing", "https://hardwareretailing.com/feed/"),
        ("Remodeling", "https://www.jlconline.com/feed/"),
    ],
    "moda i tekstylia": [
        ("Sourcing Journal", "https://wwd.com/feed/rss/"),
        ("Textile World", "https://www.textileworld.com/feed/"),
        ("Innovation in Textiles", "https://innovationintextiles.com/feed/"),
        ("Ecotextile News", "https://www.ecotextile.com/feed/"),
        ("Footwear News", "https://wwd.com/feed/rss/"),
        ("Glossy", "https://www.glossy.co/feed/"),
        ("Apparel Resources", "https://apparelresources.com/feed/"),
    ],
    "rolnictwo i agrochemia": [
        ("Farm Progress", "https://www.farmprogress.com/rss.xml"),
        ("AgriBusiness Global", "https://www.agribusinessglobal.com/feed/"),
        ("AgFunderNews", "https://agfundernews.com/feed"),
        ("Agriland", "https://www.agriland.ie/feed/"),
        ("FreshPlaza", "https://www.freshplaza.com/rss.xml"),
    ],
    "hazard i zakłady": [
        ("iGaming Business", "https://igamingbusiness.com/feed/"),
        ("Gambling Insider", "https://www.gamblinginsider.com/feed"),
        ("Legal Sports Report", "https://www.legalsportsreport.com/feed/"),
        ("Yogonet", "https://www.yogonet.com/international/rss.xml"),
        ("Gambling News", "https://www.gamblingnews.com/feed/"),
    ],
    "wyroby medyczne": [
        ("MD+DI", "https://www.mddionline.com/rss.xml"),
        ("MedCity News", "https://medcitynews.com/feed/"),
    ],
    "górnictwo i metale": [
        ("International Mining", "https://im-mining.com/feed/"),
        ("Australian Mining", "https://www.australianmining.com.au/feed/"),
        ("Investing News Network – zasoby", "https://investingnews.com/feeds/feed.rss"),
        ("MetalMiner", "https://agmetalminer.com/feed/"),
        ("Eurometal", "https://eurometal.net/feed/"),
    ],
    "chemia i materiały": [
        ("Chemical Processing", "https://www.chemicalprocessing.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D"),
        ("Chemical Industry Digest", "https://chemindigest.com/feed/"),
        ("European Coatings", "https://www.european-coatings.com/feed/"),
    ],
    "nieruchomości (REIT)": [
        ("Multi-Housing News", "https://www.multihousingnews.com/feed/"),
        ("IPE Real Assets (z PropertyEU)", "https://realassets.ipe.com/7994.rss"),
        ("Property Industry Eye", "https://propertyindustryeye.com/feed/"),
    ],
    "banki i płatności": [
        ("PYMNTS", "https://www.pymnts.com/feed/"),
        ("Bank Automation News", "https://finainews.com/feed/"),
        ("Fintech Futures", "https://www.fintechfutures.com/rss.xml"),
        ("FF News", "https://ffnews.com/feed"),
        ("Sifted – fintech", "https://sifted.eu/sector/fintech/feed"),
        ("EBA (Europejski Urząd Nadzoru Bankowego) – komunikaty", "https://www.eba.europa.eu/rss.xml"),
        ("EBC – nadzór bankowy", "https://www.bankingsupervision.europa.eu/rss/press.html"),
    ],
    "żywność i dobra codziennego użytku": [
        ("Supermarket News", "https://www.supermarketnews.com/rss.xml"),
        ("Progressive Grocer", "https://progressivegrocer.com/rss"),
        ("Grocery Gazette", "https://www.grocerygazette.co.uk/feed/"),
        ("The Grocer", "https://www.thegrocer.co.uk/34272.rss"),
        ("ESM – European Supermarket Magazine", "https://www.esmmagazine.com/feed"),
        ("Beverage Industry", "https://www.bevindustry.com/rss/16"),
        ("Tobacco Reporter", "https://tobaccoreporter.com/feed/"),
        ("Cosmetics Business", "https://cosmeticsbusiness.com/rss"),
    ],
    "ubezpieczenia": [
        ("Insurance Business", "https://www.insurancebusinessmag.com/us/rss"),
        ("Carrier Management", "https://www.carriermanagement.com/feed/"),
        ("Coverager", "https://coverager.com/feed/"),
    ],
    "zarządzanie aktywami i kryptowaluty": [
        ("Funds Europe", "https://funds-europe.com/feed/"),
        ("IPE", "https://www.ipe.com/8126.rss"),
        ("Hedgeweek", "https://hedgeweek.com/feed/"),
        ("WealthManagement.com", "https://www.wealthmanagement.com/rss.xml"),
        ("Decrypt", "https://decrypt.co/feed"),
        ("Cointelegraph", "https://cointelegraph.com/rss"),
    ],
    "edukacja": [
        ("K-12 Dive", "https://www.k12dive.com/feeds/news/"),
        ("Higher Ed Dive", "https://www.highereddive.com/feeds/news/"),
        ("Inside Higher Ed", "https://www.insidehighered.com/rss.xml"),
        ("eSchool News", "https://www.eschoolnews.com/feed/"),
        ("Campus Technology", "https://campustechnology.com/rss"),
    ],
    "energetyka i uran": [
        ("pv magazine", "https://www.pv-magazine.com/feed/"),
        ("Clean Energy Wire", "https://www.cleanenergywire.org/rss.xml"),
        ("Energy Monitor", "https://www.energymonitor.ai/feed/"),
        ("Energy-Storage.news", "https://www.energy-storage.news/feed/"),
        ("Solar Power Portal", "https://www.solarpowerportal.co.uk/rss.xml"),
        ("reNEWS", "https://www.renews.biz/feed/"),
        ("Offshore Wind Biz", "https://www.offshorewind.biz/feed"),
        ("PV Tech", "https://www.pv-tech.org/feed/"),
        ("Euractiv – energia", "https://www.rapporteur.com/sections/eet/feed/"),
    ],
    "ropa i gaz": [
        ("Oil & Gas Journal", "https://www.ogj.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D"),
        ("Offshore Magazine", "https://www.offshore-mag.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D"),
        ("LNG Prime", "https://lngprime.com/feed/"),
    ],
    "motoryzacja i pojazdy elektryczne": [
        ("Car Dealer Magazine", "https://cardealermagazine.co.uk/feed"),
        ("AM-online", "https://www.am-online.com/rss.xml"),
        ("Fleet News", "https://www.fleetnews.co.uk/rss.xml"),
        ("CBT News", "https://www.cbtnews.com/feed/"),
        ("The Driven", "https://thedriven.io/feed/"),
    ],
    "transport i logistyka": [
        ("Railway Gazette", "https://www.railwaygazette.com/feed/"),
        ("AeroTime", "https://www.aerotime.aero/feed"),
        ("Leeham News", "https://leehamnews.com/feed/"),
        ("Air Cargo News", "https://www.aircargonews.net/feed/"),
        ("gCaptain", "https://gcaptain.com/feed/"),
        ("Hellenic Shipping News", "https://www.hellenicshippingnews.com/feed/"),
        ("Container News", "https://container-news.com/feed/"),
        ("Seatrade Maritime", "https://www.seatrade-maritime.com/rss.xml"),
        ("Transport Topics", "https://www.ttnews.com/rss.xml/"),
        ("Logistics Manager", "https://www.logisticsmanager.com/feed/"),
    ],
    "lotnictwo i obronność": [
        ("EDR Magazine (European Defence Review)", "https://www.edrmagazine.eu/feed"),
        ("European Security & Defence", "https://euro-sd.com/feed/"),
        ("Defence Industry Europe", "https://defence-industry.eu/feed/"),
        ("Naval News", "https://www.navalnews.com/feed/"),
        ("The Defense Post", "https://thedefensepost.com/feed/"),
        ("UK Defence Journal", "https://ukdefencejournal.org.uk/feed/"),
        ("European Spaceflight", "https://europeanspaceflight.com/feed/"),
        ("Aerospace Manufacturing and Design", "https://www.aerospacemanufacturinganddesign.com/rss/"),
    ],
    "media i telekomunikacja": [
        ("Light Reading", "https://www.lightreading.com/rss.xml"),
        ("TelecomTV", "https://www.telecomtv.com/content/news/rss.xml"),
        ("Fierce Network", "https://www.fierce-network.com/rss.xml"),
        ("Total Telecom", "https://totaltele.com/feed/"),
        ("Capacity Media", "http://capacityglobal.com/feed/"),
        ("Developing Telecoms", "https://developingtelecoms.com/?format=feed&type=rss"),
        ("Advanced Television", "https://www.advanced-television.com/feed/"),
        ("Variety", "https://variety.com/feed/rss/"),
        ("IndieWire", "https://www.indiewire.com/feed/rss/"),
        ("AdExchanger", "https://www.adexchanger.com/feed/"),
        ("Radio World", "https://www.radioworld.com/feed"),
    ],
    "gry wideo": [
        ("PocketGamer.biz", "https://www.pocketgamer.biz/index.rss"),
        ("Mobilegamer.biz", "https://mobilegamer.biz/feed/"),
        ("Esports Insider", "https://esportsinsider.com/feed"),
    ],
    "hotele, podróże i rozrywka": [
        ("TTG", "https://www.ttgmedia.com/rss.xml"),
        ("Hotel Management", "https://www.hotelmanagement.net/rss.xml"),
        ("Breaking Travel News", "https://feeds.feedburner.com/breakingtravelnews"),
        ("Cruise Industry News", "https://cruiseindustrynews.com/feed/"),
        ("Seatrade Cruise News", "https://www.seatrade-cruise.com/rss.xml"),
        ("Nation's Restaurant News", "https://www.nrn.com/rss.xml"),
        ("QSR Magazine", "https://www.qsrmagazine.com/feed/"),
        ("Restaurant Business", "https://www.restaurantbusinessonline.com/feed/"),
        ("Blooloop", "https://blooloop.com/feeds/feed.rss"),
        ("Athletech News", "https://athletechnews.com/feed/"),
    ],
    "handel detaliczny i e-commerce": [
        ("Retail Gazette", "https://www.retailgazette.co.uk/feed/"),
        ("Chain Store Age", "https://chainstoreage.com/rss"),
        ("Retail TouchPoints", "https://www.retailtouchpoints.com/feed/"),
        ("Internet Retailing", "https://internetretailing.net/feed/"),
        ("Ecommerce News Europe", "https://ecommercenews.eu/feed/"),
        ("Digital Commerce 360", "https://www.digitalcommerce360.com/feed/"),
        ("Convenience Store News", "https://csnews.com/rss"),
    ],
    "dobra luksusowe": [
        ("Rapaport", "https://rapaport.com/feed/"),
    ],
    "farmacja i ochrona zdrowia": [
        ("Fierce Pharma", "https://www.fiercepharma.com/rss.xml"),
        ("Fierce Biotech", "https://www.fiercebiotech.com/rss.xml"),
        ("Labiotech.eu", "https://www.labiotech.eu/feed/"),
        ("pharmaphorum", "https://pharmaphorum.com/rss.xml"),
        ("PharmaVoice", "https://www.pharmavoice.com/feeds/news/"),
        ("Managed Healthcare Executive", "https://www.managedhealthcareexecutive.com/rss.xml"),
        ("Pharmacy Times", "https://www.pharmacytimes.com/rss.xml"),
    ],
    "oprogramowanie, AI, chmura": [
        ("Silicon Republic", "https://www.siliconrepublic.com/feed"),
        ("Techzine Europe", "https://www.techzine.eu/feed/"),
        ("EU-Startups", "https://www.eu-startups.com/feed/"),
        ("UKTN", "https://www.uktech.news/feed"),
        ("CIO Dive", "https://www.ciodive.com/feeds/news/"),
        ("The New Stack", "https://thenewstack.io/blog/feed/"),
        ("Social Media Today", "https://www.socialmediatoday.com/feeds/news/"),
    ],
    "półprzewodniki": [
        ("eeNews Europe", "https://www.eenewseurope.com/feed/"),
        ("SemiWiki", "https://semiwiki.com/feed/"),
    ],
    "przemysł i dystrybucja": [
        ("Automation World", "https://www.automationworld.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D"),
        ("Engineering.com", "https://www.engineering.com/feed/"),
        ("The Robot Report", "https://www.therobotreport.com/feed/"),
        ("SecurityInfoWatch", "https://www.securityinfowatch.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D"),
    ],
    "cyberbezpieczeństwo": [
        ("Infosecurity Magazine", "https://www.infosecurity-magazine.com/rss/news/"),
        ("SC Media", "https://www.scworld.com/feed/topic/latest"),
        ("Help Net Security", "https://www.helpnetsecurity.com/feed/"),
    ],
}

# D93: pomiar P20 (2026-12-11) – prasa branżowa po niemiecku, francusku, włosku i hiszpańsku; kanał działa, wpis z 30 dni,
# robots.txt pozwala; Der Handel pominięty – ten sam kanał co etailment; bez oznaczenia „płatny” (26 portali daje
# skanerowi tylko zajawkę – analiza nie obchodzi blokad)
KANALY_P20 = {
    "półprzewodniki": [
        ("Elektronikpraxis", "https://www.elektronikpraxis.de/rss/news.xml"),
        ("Elettronica News", "https://www.elettronicanews.it/feed/"),
        ("Elettronica Plus", "https://elettronica-plus.it/feed/"),
        ("Revista Española de Electrónica", "https://www.redeweb.com/feed/"),
    ],
    "oprogramowanie, AI, chmura": [
        ("t3n", "https://t3n.de/rss.xml"),
        ("ZDNet France", "https://www.zdnet.fr/feed"),
        ("Silicon.fr", "https://www.silicon.fr/feed"),
        ("ZeroUno", "https://www.zerounoweb.it/feed/"),
        ("Data Manager", "https://www.datamanager.it/feed/"),
        ("Computing España", "https://www.computing.es/feed/"),
        ("Silicon España", "https://www.silicon.es/feed"),
    ],
    "cyberbezpieczeństwo": [
        ("Security-Insider", "https://www.security-insider.de/rss/news.xml"),
        ("ZATAZ", "https://www.zataz.com/feed/"),
        ("Cybersecurity360", "https://www.cybersecurity360.it/feed/"),
        ("Red Seguridad", "https://www.redseguridad.com/feed/"),
    ],
    "elektronika użytkowa": [
        ("ComputerBase", "https://www.computerbase.de/rss/news.xml"),
        ("Caschys Blog", "https://stadt-bremerhaven.de/feed/"),
        ("Les Numériques", "https://www.lesnumeriques.com/rss.xml"),
        ("Frandroid", "https://www.frandroid.com/feed"),
        ("HDblog", "https://www.hdblog.it/feed/"),
        ("Xataka", "https://www.xataka.com/feedburner.xml"),
    ],
    "media i telekomunikacja": [
        ("Teltarif", "https://www.teltarif.de/feed/news/20.rss2"),
        ("CB News", "https://www.cbnews.fr/rss.xml"),
        ("DegroupNews", "https://www.degrouptest.com/rss.xml"),
        ("Key4biz", "https://www.key4biz.it/feed/"),
        ("Corriere Comunicazioni", "https://www.corrierecomunicazioni.it/feed/"),
        ("Redes&Telecom", "https://www.redestelecom.es/feed/"),
        ("PR Noticias", "https://prnoticias.com/feed/"),
        ("Dircomfidencial", "https://dircomfidencial.com/feed/"),
    ],
    "gry wideo": [
        ("GamesWirtschaft", "https://www.gameswirtschaft.de/feed/"),
        ("Multiplayer.it", "https://multiplayer.it/feed/rss/homepage/"),
        ("3DJuegos", "https://www.3djuegos.com/feedburner.xml"),
    ],
    "hotele, podróże i rozrywka": [
        ("fvw", "https://www.fvw.de/news/feed/"),
        ("AHGZ", "https://www.ahgz.de/news/feed/"),
        ("Tophotel", "https://www.tophotel.de/feed/"),
        ("TourMaG", "https://www.tourmag.com/xml/syndication.rss"),
        ("L'Echo Touristique", "https://www.lechotouristique.com/feed"),
        ("Hospitality ON", "https://hospitality-on.com/fr/rss.xml"),
        ("Hosteltur", "https://www.hosteltur.com/feed"),
    ],
    "transport i logistyka": [
        ("Logistik heute", "https://logistik-heute.de/rss.xml"),
        ("Voxlog", "https://www.voxlog.fr/rss.php"),
        ("Supply Chain Magazine", "https://supplychainmagazine.fr/feed/"),
        ("Ville, Rail & Transports", "https://www.ville-rail-transports.com/feed/"),
        ("Trasporto Europa", "https://www.trasportoeuropa.it/feed/"),
        ("Shipping Italy", "https://www.shippingitaly.it/feed/"),
        ("Ferrovie.info", "https://www.ferrovie.info/?format=feed&type=rss"),
        ("Cadena de Suministro", "https://www.cadenadesuministro.es/uploads/feeds/feed_cadena-de-suministro_es.xml"),
    ],
    "lotnictwo i obronność": [
        ("airliners.de", "https://www.airliners.de/rss/nachrichten.xml"),
        ("Europäische Sicherheit & Technik", "https://esut.de/feed/"),
        ("hartpunkt", "https://www.hartpunkt.de/feed/"),
        ("Zone Militaire (Opex360)", "https://www.opex360.com/feed/"),
        ("Analisi Difesa", "https://www.analisidifesa.it/feed/"),
        ("Infodefensa", "https://www.infodefensa.com/feed/all"),
        ("Defensa.com", "https://www.defensa.com/rss/"),
        ("Aviacionline", "https://www.aviacionline.com/atom.xml"),
    ],
    "motoryzacja i pojazdy elektryczne": [
        ("Automobil Industrie", "https://www.automobil-industrie.vogel.de/rss/news.xml"),
        ("electrive.net", "https://www.electrive.net/feed/"),
        ("kfz-betrieb", "https://www.kfz-betrieb.vogel.de/rss/news.xml"),
        ("Journal de l'Automobile", "https://journalauto.com/feed/"),
        ("Automobile Propre", "https://www.bevolt.com/feed/rss/"),
        ("Vaielettrico", "https://www.vaielettrico.it/feed/"),
        ("Autopos", "https://autopos.es/feed/"),
        ("La Tribuna de Automoción", "https://www.latribunadeautomocion.es/feed/"),
        ("Movilidad Eléctrica", "https://movilidadelectrica.com/feed/"),
    ],
    "energetyka i uran": [
        ("pv magazine Deutschland", "https://www.pv-magazine.de/feed/"),
        ("Révolution Énergétique", "https://www.revolution-energetique.com/feed/"),
        ("Enerzine", "https://www.enerzine.com/feed"),
        ("Le Monde de l'Énergie", "https://www.lemondedelenergie.com/feed/"),
        ("pv magazine France", "https://www.pv-magazine.fr/feed/"),
        ("QualEnergia", "https://www.qualenergia.it/feed/"),
        ("El Periódico de la Energía", "https://elperiodicodelaenergia.com/feed/"),
        ("pv magazine España", "https://www.pv-magazine.es/feed/"),
        ("Energy News", "https://www.energynews.es/feed/"),
    ],
    "ropa i gaz": [
        ("Connaissance des Énergies", "https://www.connaissancedesenergies.org/rss.xml"),
        ("Staffetta Quotidiana", "https://www.staffettaonline.com/RSS/RSS_Home.xml"),
    ],
    "centra danych i zasilanie": [
        ("DataCenter-Insider", "https://www.datacenter-insider.de/rss/news.xml"),
        ("DCmag", "https://dcmag.fr/feed/"),
        ("Data Center Market", "https://www.datacentermarket.es/feed/"),
    ],
    "banki i płatności": [
        ("Der Bank-Blog", "https://www.der-bank-blog.de/feed/"),
        ("Finance Magazin", "https://www.finance-magazin.de/feed/"),
        ("Payment & Banking", "https://paymentandbanking.com/payment/rss/"),
        ("Revue Banque", "https://www.revue-banque.fr/feed/"),
        ("Finyear", "https://finyear.com/feed"),
        ("FIRSTonline", "https://www.firstonline.info/feed/"),
        ("BeBeez", "https://bebeez.it/feed/"),
    ],
    "ubezpieczenia": [
        ("Versicherungsmonitor", "https://versicherungsmonitor.de/feed/"),
        ("Versicherungswirtschaft heute", "https://versicherungswirtschaft-heute.de/feed/"),
        ("Intermedia Channel", "https://www.intermediachannel.it/feed/"),
    ],
    "zarządzanie aktywami i kryptowaluty": [
        ("BTC-Echo", "https://www.btc-echo.de/feed/"),
        ("Journal du Coin", "https://journalducoin.com/feed/"),
        ("Cryptoast", "https://cryptoast.fr/feed/"),
        ("Bluerating", "https://www.bluerating.com/feed"),
        ("The Cryptonomist", "https://cryptonomist.ch/feed/"),
        ("FundsPeople", "https://fundspeople.com/es/feed/"),
        ("CriptoNoticias", "https://www.criptonoticias.com/feed/"),
    ],
    "giełdy i rynki kapitałowe": [
        ("Soldionline", "https://www.soldionline.it/feed/"),
        ("Estrategias de Inversión", "https://www.estrategiasdeinversion.com/rss/rssnoticias.xml"),
        ("Bolsamanía", "https://www.bolsamania.com/rss/generarRss2.php"),
    ],
    "kredyty hipoteczne i mieszkalnictwo": [
        ("Journal de l'Agence", "https://www.journaldelagence.com/feed"),
        ("Brainsre", "https://brainsre.news/feed/"),
    ],
    "nieruchomości (REIT)": [
        ("Immobilien Zeitung", "https://www.iz.de/news/feed/"),
        ("Immobilienmanager", "https://www.immobilienmanager.de/rss"),
        ("EjePrime", "https://www.ejeprime.com/rss.xml"),
    ],
    "budownictwo i maszyny": [
        ("BauNetz", "https://www.baunetz.de/meldungen/rss.xml"),
        ("Batiactu", "https://www.batiactu.com/accueil.rss"),
        ("Edilportale", "https://www.edilportale.com/rss.xml"),
        ("Construible", "https://www.construible.es/feed"),
    ],
    "odpady, woda i środowisko": [
        ("320° Recycling", "https://320grad.de/feed/"),
        ("Recyclingportal", "https://recyclingportal.eu/feed"),
        ("Actu-Environnement", "https://www.actu-environnement.com/ae/news/archives/rss.php4"),
        ("Recyclage Récupération", "https://www.recyclage-recuperation.fr/feed/"),
        ("Greenreport", "https://www.greenreport.it/?format=feed&type=rss"),
        ("Eco dalle Città", "https://www.ecodallecitta.it/feed/"),
        ("Residuos Profesional", "https://www.residuosprofesional.com/feed/"),
        ("iAgua", "https://www.iagua.es/feed.xml"),
        ("Retema", "https://www.retema.es/rss.xml"),
    ],
    "rynek pracy i usługi dla firm": [
        ("Personalwirtschaft", "https://www.personalwirtschaft.de/feed/"),
        ("Focus RH", "https://www.focusrh.com/rss.xml"),
        ("Parlons RH", "https://www.parlonsrh.com/feed/"),
    ],
    "przyrządy naukowe i laboratoria": [
        ("LaborPraxis", "https://www.laborpraxis.vogel.de/rss/news.xml"),
    ],
    "papier i opakowania": [
        ("Packaging Journal", "https://packaging-journal.de/feed/"),
    ],
    "dom, meble i AGD": [
        ("möbelkultur", "https://www.moebelkultur.de/feed/"),
        ("Pambianco Design", "https://design.pambianconews.com/feed/"),
    ],
    "moda i tekstylia": [
        ("TextilWirtschaft", "https://www.textilwirtschaft.de/feed"),
        ("Journal du Textile", "https://www.journaldutextile.com/feed"),
        ("Pambianco News", "https://www.pambianconews.com/feed/"),
        ("Modaes", "https://www.modaes.com/rss.xml"),
    ],
    "dobra luksusowe": [
        ("WatchTime.net", "https://www.watchtime.net/feed/rss"),
    ],
    "handel detaliczny i e-commerce": [
        ("Internet World Business", "https://www.wuv.de/feed/rss"),
        ("etailment", "https://www.etailment.de/feed.xml"),
        ("Ecommerce Mag", "https://www.ecommercemag.fr/feed"),
        ("Journal du Net", "https://www.journaldunet.com/rss/"),
        ("Distribuzione Moderna", "https://distribuzionemoderna.info/notizia-del-giorno?format=feed&type=rss"),
        ("Mark Up", "https://www.mark-up.it/feed/"),
        ("Distribución Actualidad", "https://distribucionactualidad.com/feed/"),
        ("Ecommerce News", "https://ecommerce-news.es/feed/"),
    ],
    "żywność i dobra codziennego użytku": [
        ("Lebensmittel Zeitung", "https://www.lebensmittelzeitung.net/news/feed/"),
        ("Lebensmittelpraxis", "https://lebensmittelpraxis.de/?format=feed&type=rss"),
        ("Alimentando", "https://www.alimentando.info/feed/"),
        ("GDOWeek", "https://www.gdoweek.it/feed/"),
        ("Foodretail", "https://www.foodretail.es/rss.xml"),
        ("Financial Food", "https://financialfood.es/feed/"),
    ],
    "rolnictwo i agrochemia": [
        ("agrarheute", "https://www.agrarheute.com/news.xml"),
        ("Terre-net", "https://www.terre-net.fr/rss"),
        ("La France Agricole", "https://www.lafranceagricole.fr/rss"),
        ("Terra e Vita", "https://terraevita.edagricole.it/feed/"),
        ("Agroinformación", "https://agroinformacion.com/feed/"),
    ],
    "hazard i zakłady": [
        ("ISA-Guide", "https://www.isa-guide.de/feed/"),
        ("Agimeg", "https://www.agimeg.it/feed/"),
        ("Jamma", "https://www.jamma.it/feed"),
    ],
    "wyroby medyczne": [
        ("Medizin & Technik", "https://medizin-und-technik.industrie.de/feed/"),
        ("Devicemed", "https://www.devicemed.de/rss/news.xml"),
        ("DeviceMed France", "https://www.devicemed.fr/feed"),
    ],
    "farmacja i ochrona zdrowia": [
        ("Deutsches Ärzteblatt", "https://www.aerzteblatt.de/rss/news"),
        ("Le Quotidien du Médecin", "https://www.lequotidiendumedecin.fr/rss.xml"),
        ("Quotidiano Sanità", "https://www.quotidianosanita.it/feed/"),
        ("Diariofarma", "https://diariofarma.com/feed"),
        ("Redacción Médica", "https://www.redaccionmedica.com/rss/"),
        ("ConSalud", "https://www.consalud.es/feed/"),
    ],
    "chemia i materiały": [
        ("K-Zeitung", "https://k-zeitung.de/rss.xml?q=/rss.xml"),
        ("Plástico", "https://www.plastico.com/rss"),
    ],
    "górnictwo i metale": [
        ("Siderweb", "https://www.siderweb.com/articoli/feedRSS"),
        ("Minería Chilena", "https://www.mch.cl/feed/"),
    ],
    "przemysł i dystrybucja": [
        ("MM Maschinenmarkt", "https://www.maschinenmarkt.vogel.de/rss/news.xml"),
        ("VDI nachrichten", "https://www.vdi-nachrichten.com/feed/"),
        ("Industrieanzeiger", "https://industrieanzeiger.industrie.de/feed/"),
        ("Interempresas", "https://www.interempresas.net/rss"),
    ],
    "edukacja": [
        ("Le Café pédagogique", "https://www.cafepedagogique.net/feed/"),
        ("Tecnica della Scuola", "https://www.tecnicadellascuola.it/feed"),
        ("Magisterio", "https://www.magisnet.com/feed/"),
        ("El Diario de la Educación", "https://eldiariodelaeducacion.com/feed/"),
    ],
}

# D95: pomiar P21 (2026-12-14) – agencje i ogólne serwisy biznesowe; kanał działa, wpis z 7 dni, robots.txt pozwala, serwer
# wpuszcza skaner, który czyta treść co najmniej 1 z 3 artykułów. Reuters i AP odmawiają robotom – tylko przez Google News
# (wiadomosci.zbierz). PAP Biznes: treść chroniona przed robotami, tytuły tak.
KANALY_P21 = {
    AGENCJE: [
        ("NBC News Business", "https://feeds.nbcnews.com/nbcnews/public/business"),
        ("CNBC Top News", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
        ("CNBC Business", "https://www.cnbc.com/id/10001147/device/rss/rss.html"),
        ("CNBC Technology", "https://www.cnbc.com/id/19854910/device/rss/rss.html"),
        ("CNBC Earnings", "https://www.cnbc.com/id/15839135/device/rss/rss.html"),
        ("CBS News MoneyWatch", "https://www.cbsnews.com/latest/rss/moneywatch"),
        ("ABC News Business", "https://abcnews.go.com/abcnews/businessheadlines"),
        ("PBS NewsHour Economy", "https://www.pbs.org/newshour/feeds/rss/economy"),
        ("UPI Business", "https://rss.upi.com/news/business_news.rss"),
        ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
        ("BBC Technology", "https://feeds.bbci.co.uk/news/technology/rss.xml"),
        ("The Independent Business", "https://www.independent.co.uk/news/business/rss"),
        ("Deutsche Welle Business", "https://rss.dw.com/rdf/rss-en-bus"),
        ("Politico Europe", "https://www.politico.eu/feed/"),
        ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
        ("Channel NewsAsia Business", "https://www.channelnewsasia.com/api/v1/rss-outbound-feed?_format=xml&category=6936"),
        ("The Straits Times Business", "https://www.straitstimes.com/news/business/rss.xml"),
        ("Los Angeles Times Business", "https://www.latimes.com/business/rss2.0.xml"),
        ("Fortune", "https://fortune.com/feed/"),
        ("Quartz", "https://qz.com/rss"),
        ("Investing.com Stock Market News", "https://www.investing.com/rss/news_25.rss"),
        ("Kiplinger", "https://www.kiplinger.com/feed/all"),
        ("Semafor", "https://www.semafor.com/rss.xml"),
        ("PR Newswire", "https://www.prnewswire.com/rss/news-releases-list.rss"),
        ("ANSA Economia", "https://www.ansa.it/sito/notizie/economia/economia_rss.xml"),
        ("tagesschau Wirtschaft", "https://www.tagesschau.de/wirtschaft/index~rss2.xml"),
        ("n-tv Wirtschaft", "https://www.n-tv.de/wirtschaft/rss"),
        ("franceinfo Économie", "https://www.franceinfo.fr/economie.rss"),
        ("PAP Biznes", "https://biznes.pap.pl/rss"),
    ],
    "Polska – rynek": [
        ("TVN24 Biznes", "https://tvn24.pl/biznes.xml"),
        ("Polsat News Biznes", "https://www.polsatnews.pl/rss/biznes.xml"),
        ("RMF24 Ekonomia", "https://www.rmf24.pl/ekonomia/feed"),
        ("Dziennik Gazeta Prawna", "https://www.gazetaprawna.pl/.feed"),
        ("Forbes Polska", "https://forbes.pl/.feed"),
        ("300Gospodarka", "https://300gospodarka.pl/feed"),
        ("Next Gazeta", "https://next.gazeta.pl/pub/rss/rssnext.xml"),
        ("Obserwator Gospodarczy", "https://obserwatorgospodarczy.pl/feed/"),
    ],
}

# serwisy bez RSS (pomiar P1, ANALIZA 3.3): lista artykułów ze strony HTML, tytuł i data ze strony artykułu
TRENDFORCE = "https://www.trendforce.com/news/"
STRONY_HTML = {
    # kanał RSS TrendForce stoi od 01.07.2026 mimo odpowiedzi 200 (kontrola D50); strony z listą artykułów są aktualne
    "półprzewodniki": [("TrendForce", TRENDFORCE), ("TrendForce – komunikaty", "https://www.trendforce.com/presscenter/news")],
    "nieruchomości (REIT)": [("GlobeSt", "https://www.globest.com/")],
    "przemysł i dystrybucja": [("OH&S Online", "https://ohsonline.com/")],
    "dobra luksusowe": [("FashionNetwork", "https://ww.fashionnetwork.com/")],
    "Chiny – gospodarka": [("Caixin Global", "https://www.caixinglobal.com/")],
    "Polska – rynek": [("Puls Biznesu", "https://www.pb.pl/")],
    "Polska – budownictwo i infrastruktura": [("Builder", "https://www.builderpolska.pl/")],
}
# kandydaci HTML z P2 po pomiarze 2026-12-05 (ANALIZA 3.4): lista artykułów i daty ze strony, wpis z ostatnich 2 dni
STRONY_HTML_P2 = {
    "ropa i gaz": [("Natural Gas Intelligence", "https://www.naturalgasintel.com/")],
    "żywność i dobra codziennego użytku": [("Food Navigator", "https://www.foodnavigator.com/"),
                                           ("Beverage Daily", "https://www.beveragedaily.com/")],
    "zarządzanie aktywami i kryptowaluty": [("InvestmentNews", "https://www.investmentnews.com/")],
    "Polska – energetyka": [("Gramwzielone.pl", "https://www.gramwzielone.pl/")],
    "Polska – handel": [("wiadomoscihandlowe.pl", "https://www.wiadomoscihandlowe.pl/")],
}
SKAD_HTML_P2 = "pomiar P2 (strona HTML), 2026-12-05"

# branża -> [(serwis, szablon adresu wyszukiwania z {q}, powód ręcznego sprawdzania)]
# serwisy, których skaner nie czyta (D35: robots.txt zabrania - The Next Platform, Blocks & Files, The Register;
# HTTP 403 dla robotów - HPCwire, Fierce Pharma, Fierce Biotech); w interfejsie opis serwisu zamiast powodu
OPISY_RECZNYCH = {
    "The Next Platform": "Pogłębione analizy centrów danych, superkomputerów i akceleratorów AI: procesory, GPU, pamięci, "
                         "sieci; strategie dostawców sprzętu i chmury, ich produkty i pozycja rynkowa.",
    "Blocks & Files": "Wiadomości o pamięci masowej: dyski SSD i HDD, pamięć flash NAND, macierze, kopie zapasowe "
                      "i przechowywanie danych w chmurze; wyniki i strategie producentów.",
    "The Register": "Brytyjski serwis o branży IT: centra danych, oprogramowanie, chmura, bezpieczeństwo, półprzewodniki "
                    "i polityka technologiczna; szybkie wiadomości z ostrym komentarzem.",
    "HPCwire": "Obliczenia wysokiej wydajności: superkomputery, akceleratory AI, procesory, sieci i oprogramowanie "
               "naukowe; zamówienia, premiery i wyniki producentów oraz ośrodków badawczych.",
    "Fierce Pharma": "Branża farmaceutyczna: sprzedaż i marketing leków, ceny, produkcja, decyzje FDA, spory "
                     "patentowe, fuzje i zmiany w zarządach.",
    "Fierce Biotech": "Biotechnologia: wyniki badań klinicznych, finansowanie spółek, umowy licencyjne, decyzje "
                      "regulatorów i zmiany w zarządach.",
}
RECZNE = {
    "półprzewodniki": [
        ("The Next Platform", "https://www.nextplatform.com/?s={q}"),
        ("Blocks & Files", "https://blocksandfiles.com/?s={q}"),
        ("The Register", "https://search.theregister.com/?q={q}"),
        ("HPCwire", "https://www.hpcwire.com/?s={q}"),
    ],
    "oprogramowanie dla firm i chmura": [
        ("The Next Platform", "https://www.nextplatform.com/?s={q}"),
        ("The Register", "https://search.theregister.com/?q={q}"),
        ("HPCwire", "https://www.hpcwire.com/?s={q}"),
    ],
    # wyszukiwarka Fierce nie ma stałego adresu - wyszukiwanie w obrębie serwisu przez Google, z ostatniego miesiąca
    "farmacja i biotechnologia": [
        ("Fierce Pharma", "https://www.google.com/search?q=site%3Afiercepharma.com+{q}&tbs=qdr:m"),
        ("Fierce Biotech", "https://www.google.com/search?q=site%3Afiercebiotech.com+{q}&tbs=qdr:m"),
    ],
}


# przypisanie automatyczne przy pierwszym skanie spółki (D39): branża Yahoo (początek nazwy) -> sekcje branżowe;
# sekcje węższe po podziale D102, każda ze 145 branż Yahoo ma co najmniej jedną (D88); pierwsza pasująca jest główna.
# Cyberbezpieczeństwo, centra danych i obsługa klienta bez reguły (Yahoo nie ma takich branż) - przypisywane ręcznie
REGULY = [
    (("Semiconductor",), ["półprzewodniki"]),
    (("Semiconductors", "Computer Hardware"), ["komputery, serwery i pamięci"]),
    (("Oil & Gas",), ["ropa i gaz"]),
    (("Gold", "Silver", "Copper", "Steel", "Aluminum", "Other Industrial Metals", "Other Precious Metals",
      "Coking Coal", "Thermal Coal"), ["górnictwo i metale"]),
    (("Chemicals", "Specialty Chemicals", "Agricultural Inputs"), ["chemia i tworzywa"]),
    (("Paper", "Packaging", "Lumber"), ["papier i opakowania"]),
    (("Aerospace & Defense",), ["obronność", "lotnictwo cywilne", "kosmos"]),
    (("Airlines", "Airports"), ["lotnictwo cywilne"]),
    (("Trucking", "Integrated Freight"), ["transport drogowy i logistyka"]),
    (("Railroads",), ["kolej"]),
    (("Marine Shipping",), ["żegluga i porty"]),
    (("Auto Manufacturers", "Auto Parts", "Recreational Vehicles"), ["producenci samochodów i części"]),
    (("Auto Manufacturers",), ["samochody elektryczne i baterie"]),
    (("Auto Parts", "Auto & Truck Dealerships"), ["dealerzy, serwis i floty"]),
    (("Internet Retail",), ["e-commerce"]),
    (("Discount Stores", "Grocery Stores", "Food Distribution"), ["supermarkety i handel spożywczy"]),
    (("Discount Stores", "Specialty Retail", "Department Stores", "Home Improvement Retail", "Apparel Retail"), ["sieci sklepów"]),
    (("Packaged Foods", "Beverages", "Confectioners", "Farm Products", "Food Distribution"), ["żywność i napoje"]),
    (("Household & Personal Products",), ["kosmetyki i artykuły domowe"]),
    (("Tobacco",), ["tytoń"]),
    (("Lodging", "Resorts & Casinos", "Travel Services"), ["hotele i podróże"]),
    (("Restaurants",), ["restauracje"]),
    (("Leisure",), ["sport i rekreacja"]),
    (("Gambling", "Resorts & Casinos"), ["hazard i zakłady"]),
    (("Telecom Services", "Communication Equipment"), ["telekomunikacja"]),
    (("Entertainment", "Broadcasting"), ["film, telewizja i streaming"]),
    (("Publishing", "Advertising Agencies"), ["reklama i wydawcy"]),
    (("Electronic Gaming & Multimedia",), ["gry wideo"]),
    (("Medical Devices", "Medical Instruments"), ["wyroby medyczne"]),
    (("Drug Manufacturers", "Biotechnology", "Diagnostics", "Pharmaceutical Retailers"), ["farmacja i biotechnologia"]),
    (("Healthcare Plans", "Medical", "Health Information"), ["szpitale i opieka zdrowotna"]),
    (("Pharmaceutical Retailers",), ["sieci sklepów"]),
    (("Scientific & Technical Instruments", "Diagnostics & Research"), ["przyrządy naukowe i laboratoria"]),
    (("Insurance",), ["ubezpieczenia"]),
    (("Asset Management",), ["zarządzanie aktywami"]),
    (("Software", "Information Technology Services", "Communication Equipment"), ["oprogramowanie dla firm i chmura"]),
    (("Internet Content", "Internet Retail"), ["internet, platformy i startupy"]),
    (("Software", "Internet Content"), ["sztuczna inteligencja"]),
    (("Consumer Electronics",), ["elektronika użytkowa"]),
    (("Electronics & Computer Distribution",), ["dystrybucja IT"]),
    (("Mortgage Finance", "REIT - Mortgage"), ["kredyty hipoteczne i mieszkalnictwo"]),
    (("REIT", "Real Estate"), ["nieruchomości (REIT)"]),
    (("Utilities - Regulated Water",), ["woda i wodociągi"]),
    (("Solar", "Utilities - Renewable"), ["OZE i magazyny energii"]),
    (("Utilities - Regulated Electric", "Utilities - Regulated Gas", "Utilities - Diversified", "Utilities - Independent",
      "Utilities - Renewable"), ["elektroenergetyka i sieci"]),
    (("Uranium", "Utilities - Independent", "Utilities - Renewable"), ["energetyka jądrowa i uran"]),
    (("Electrical Equipment", "Electronic Components"), ["elektrotechnika i komponenty"]),
    (("Specialty Industrial Machinery", "Conglomerates", "Electrical Equipment"), ["przemysł i automatyka"]),
    (("Industrial Distribution",), ["dystrybucja przemysłowa"]),
    (("Security & Protection",), ["BHP i ochrona obiektów"]),
    (("Staffing", "Consulting Services", "Business Equipment", "Personal Services", "Specialty Business Services"),
     ["rynek pracy i usługi dla firm"]),
    (("Engineering & Construction", "Building Products", "Building Materials", "Residential Construction",
      "Infrastructure Operations"), ["budownictwo"]),
    (("Farm & Heavy Construction Machinery", "Metal Fabrication", "Tools & Accessories", "Rental & Leasing"),
     ["maszyny i sprzęt ciężki"]),
    (("Residential Construction",), ["kredyty hipoteczne i mieszkalnictwo"]),
    (("Waste Management", "Pollution & Treatment Controls"), ["odpady i recykling", "środowisko i regulacje"]),
    (("Banks",), ["banki"]),
    (("Banks", "Credit Services"), ["płatności i fintech"]),
    (("Financial Data", "Capital Markets", "Financial Conglomerates", "Shell Companies"), ["giełdy i rynki kapitałowe"]),
    (("Credit Services", "Capital Markets"), ["banki"]),
    (("Financial Data", "Capital Markets"), ["kryptowaluty"]),
    (("Education",), ["edukacja"]),
    (("Furnishings", "Home Improvement Retail"), ["dom, meble i AGD"]),
    (("Luxury Goods",), ["dobra luksusowe"]),
    (("Footwear",), ["obuwie i sport"]),
    (("Apparel", "Footwear"), ["odzież i marki modowe"]),
    (("Textile", "Apparel Manufacturing"), ["tekstylia i szycie"]),
    (("Agricultural Inputs", "Farm Products", "Farm & Heavy Construction Machinery"), ["rolnictwo i agrochemia"]),
]
# tylko dla GPW: sekcje polskie według branży Yahoo
REGULY_PL = [
    (("Insurance",), ["Polska – ubezpieczenia"]),
    (("Utilities", "Oil & Gas"), ["Polska – energetyka"]),
    (("Banks", "Credit Services", "Capital Markets"), ["Polska – banki i finanse"]),
    (("Discount Stores", "Specialty Retail", "Grocery Stores", "Department Stores", "Apparel Retail", "Internet Retail"),
     ["Polska – handel"]),
    (("Engineering & Construction", "Building", "Infrastructure"), ["Polska – budownictwo i infrastruktura"]),
    (("Software", "Information Technology", "Communication Equipment", "Internet Content"), ["Polska – technologie i IT"]),
    (("Staffing",), ["Polska – rynek pracy"]),
    (("Publishing", "Advertising Agencies", "Broadcasting"), ["Polska – media i reklama"]),
    (("Aerospace & Defense",), ["Polska – obronność i cyberbezpieczeństwo"]),
]
# D106: branża z listy firm Damodarana -> najczęstsza odpowiadająca jej branża Yahoo (pomiar P24, narzedzia/p24_branze.py)
BRANZE_DAMODARANA = {
    "Advertising": "Advertising Agencies", "Aerospace/Defense": "Aerospace & Defense", "Air Transport": "Airlines",
    "Apparel": "Apparel Manufacturing", "Auto & Truck": "Auto Manufacturers", "Auto Parts": "Auto Parts",
    "Bank (Money Center)": "Banks - Diversified", "Banks (Regional)": "Banks - Regional",
    "Beverage (Alcoholic)": "Beverages - Brewers", "Beverage (Soft)": "Beverages - Non-Alcoholic", "Broadcasting": "Broadcasting",
    "Brokerage & Investment Banking": "Capital Markets", "Building Materials": "Building Products & Equipment",
    "Business & Consumer Services": "Specialty Business Services", "Cable TV": "Telecom Services",
    "Chemical (Basic)": "Chemicals", "Chemical (Diversified)": "Chemicals", "Chemical (Specialty)": "Specialty Chemicals",
    "Coal & Related Energy": "Thermal Coal", "Computer Services": "Information Technology Services",
    "Computers/Peripherals": "Computer Hardware", "Construction Supplies": "Building Materials", "Diversified": "Conglomerates",
    "Drugs (Biotechnology)": "Biotechnology", "Drugs (Pharmaceutical)": "Drug Manufacturers - Specialty & Generic",
    "Education": "Education & Training Services", "Electrical Equipment": "Electrical Equipment & Parts",
    "Electronics (Consumer & Office)": "Consumer Electronics", "Electronics (General)": "Electronic Components",
    "Engineering/Construction": "Engineering & Construction", "Entertainment": "Entertainment",
    "Environmental & Waste Services": "Waste Management", "Farming/Agriculture": "Farm Products",
    "Financial Svcs. (Non-bank & Insurance)": "Credit Services", "Food Processing": "Packaged Foods",
    "Food Wholesalers": "Food Distribution", "Furn/Home Furnishings": "Furnishings, Fixtures & Appliances",
    "Green & Renewable Energy": "Utilities - Renewable", "Healthcare Products": "Medical Devices",
    "Healthcare Support Services": "Medical Care Facilities", "Heathcare Information and Technology": "Health Information Services",
    "Homebuilding": "Residential Construction", "Hospitals/Healthcare Facilities": "Medical Care Facilities",
    "Hotel/Gaming": "Resorts & Casinos", "Household Products": "Household & Personal Products",
    "Information Services": "Information Technology Services", "Insurance (General)": "Insurance Brokers",
    "Insurance (Life)": "Insurance - Life", "Insurance (Prop/Cas.)": "Insurance - Property & Casualty",
    "Investments & Asset Management": "Asset Management", "Machinery": "Specialty Industrial Machinery",
    "Metals & Mining": "Other Industrial Metals & Mining", "Office Equipment & Services": "Business Equipment & Supplies",
    "Oil/Gas (Integrated)": "Oil & Gas Integrated", "Oil/Gas (Production and Exploration)": "Oil & Gas E&P",
    "Oil/Gas Distribution": "Oil & Gas Midstream", "Oilfield Svcs/Equip.": "Oil & Gas Equipment & Services",
    "Packaging & Container": "Packaging & Containers", "Paper/Forest Products": "Paper & Paper Products",
    "Power": "Utilities - Regulated Electric", "Precious Metals": "Gold", "Publishing & Newspapers": "Publishing",
    "R.E.I.T.": "REIT - Diversified", "Real Estate (Development)": "Real Estate - Development",
    "Real Estate (General/Diversified)": "Real Estate - Diversified", "Real Estate (Operations & Services)": "Real Estate Services",
    "Recreation": "Leisure", "Reinsurance": "Insurance - Reinsurance", "Restaurant/Dining": "Restaurants",
    "Retail (Automotive)": "Auto & Truck Dealerships", "Retail (Building Supply)": "Home Improvement Retail",
    "Retail (Distributors)": "Industrial Distribution", "Retail (General)": "Discount Stores",
    "Retail (Grocery and Food)": "Grocery Stores", "Retail (REITs)": "REIT - Retail", "Retail (Special Lines)": "Specialty Retail",
    "Rubber& Tires": "Auto Parts", "Semiconductor": "Semiconductors", "Semiconductor Equip": "Semiconductor Equipment & Materials",
    "Shipbuilding & Marine": "Marine Shipping", "Shoe": "Footwear & Accessories",
    "Software (Entertainment)": "Internet Content & Information", "Software (Internet)": "Software - Infrastructure",
    "Software (System & Application)": "Software - Application", "Steel": "Steel", "Telecom (Wireless)": "Telecom Services",
    "Telecom. Equipment": "Communication Equipment", "Telecom. Services": "Telecom Services", "Tobacco": "Tobacco",
    "Transportation": "Integrated Freight & Logistics", "Transportation (Railroads)": "Railroads", "Trucking": "Trucking",
    "Utility (General)": "Utilities - Regulated Electric", "Utility (Water)": "Utilities - Regulated Water",
}
BEZ_BRANZY = "Yahoo: ? / ?"  # zapis sprzed D106: Yahoo nie podało branży - ustalana ponownie
_blokada = threading.Lock()


def wczytaj_mape(folder_danych: Path) -> dict:
    """Przypisania spółek z dane/branze_spolek.json; brak pliku = pusta mapa."""
    plik = folder_danych / PLIK_BRANZ
    return json.loads(plik.read_text(encoding="utf-8")) if plik.exists() else {}


def zapisz_mape(folder_danych: Path, mapa: dict) -> None:
    """Przez plik tymczasowy: awaria w trakcie zapisu nie zostawi uciętego pliku z ręcznymi wpisami użytkownika."""
    tymczasowy = folder_danych / f"{PLIK_BRANZ}.tmp"
    tymczasowy.write_text(json.dumps(mapa, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tymczasowy, folder_danych / PLIK_BRANZ)


def klasyfikuj(info: dict, gielda: str) -> list[str]:
    """Sekcje branżowe z sektora, branży i kraju Yahoo; pusta lista = żadna sekcja nie pasuje (jawny stan)."""
    branza, wynik = info.get("branza") or "", []
    for prefiksy, sekcje in REGULY + (REGULY_PL if gielda == "PL" else []):
        if branza.startswith(prefiksy):
            wynik += [x for x in sekcje if x not in wynik]
    if gielda == "PL":
        wynik.append("Polska – rynek")
    if info.get("kraj") in ("China", "Hong Kong"):
        wynik.append("Chiny – gospodarka")
    return wynik


def branze_spolki(folder_danych: Path, ticker: str, gielda: str, pobierz_klasyfikacje, znane=(), zapas=lambda: None) -> dict:
    """-> {branze, auto, blad}. Wpis z pliku (ręczny: lista, automatyczny: słownik z opisem) albo przypisanie przy
    pierwszym skanie zapisane do pliku, żeby użytkownik mógł je poprawić. `zapas` (D106): branża z listy Damodarana, gdy
    Yahoo nie odpowiada (wtedy bez zapisu - następny skan znów zapyta dokładniejsze Yahoo) albo nie zna branży."""
    with _blokada:
        wpis = wczytaj_mape(folder_danych).get(ticker)
    if isinstance(wpis, list):
        return {"branze": wpis, "auto": None, "blad": None}
    if wpis is None or wpis["auto"] == BEZ_BRANZY:
        info, blad_yahoo = {}, None
        try:
            info = pobierz_klasyfikacje(ticker)
        except Exception as e:  # noqa: BLE001 - zgłaszany niżej, gdy zapas też nie zna spółki
            blad_yahoo = e
        z_zapasu = zapas() if not info.get("branza") and info.get("typ") in (None, "EQUITY") else None
        if blad_yahoo and not z_zapasu:
            raise blad_yahoo
        if info.get("typ") == "ETF":
            wpis = {"branze": [], "auto": "ETF – Yahoo nie podaje branży"}
        elif z_zapasu:
            wpis = {"branze": klasyfikuj({**info, "branza": BRANZE_DAMODARANA.get(z_zapasu)}, gielda), "auto": f"Damodaran: {z_zapasu}"}
        else:
            wpis = {"branze": klasyfikuj(info, gielda),
                    "auto": f"Yahoo: {info.get('sektor') or '?'} / {info.get('branza') or '?'}"}
            if not wpis["branze"] and info.get("branza") in znane:  # D55: branża założona w bazie źródeł pod nazwą z Yahoo
                wpis["branze"] = [info["branza"]]
        wpis["data"] = date.today().isoformat()
        if not blad_yahoo and wpis["auto"] != BEZ_BRANZY:
            with _blokada:
                mapa = wczytaj_mape(folder_danych)
                mapa[ticker] = wpis
                zapisz_mape(folder_danych, mapa)
    blad = None if wpis["branze"] else f"brak pasującej sekcji branżowej ({wpis['auto']}); przypisz ręcznie w dane/{PLIK_BRANZ}"
    return {"branze": wpis["branze"], "auto": wpis["auto"], "blad": blad}


def branza_yahoo(auto: str | None) -> str | None:
    """„Yahoo: Industrials / Waste Management” -> „Waste Management”; brak albo ETF -> None."""
    b = (auto or "").split(" / ")[-1].strip() if (auto or "").startswith("Yahoo:") else ""
    return b if b and b != "?" else None


def przypisz_nowa_branze(folder_danych: Path, branza: str) -> list[str]:
    """D55: nowa sekcja o nazwie branży z Yahoo trafia do spółek, które mają tę branżę i dotąd żadnej sekcji.
    Ręczne wpisy (listy) zostają bez zmian. Zwraca tickery, którym dopisano sekcję."""
    with _blokada:
        mapa = wczytaj_mape(folder_danych)
        zmienione = [t for t, w in mapa.items() if isinstance(w, dict) and not w["branze"] and branza_yahoo(w.get("auto")) == branza]
        for t in zmienione:
            mapa[t]["branze"] = [branza]
        if zmienione:
            zapisz_mape(folder_danych, mapa)
    return zmienione


def tematy_spolki(folder_danych: Path, ticker: str) -> dict:
    """Nazwy (np. pełna nazwa, gdy jej pierwsze słowo jest zbyt ogólne) i tematy spółki; brak wpisu = puste listy."""
    plik = folder_danych / PLIK_TEMATOW
    wpis = json.loads(plik.read_text(encoding="utf-8")).get(ticker, {}) if plik.exists() else {}
    return {"nazwy": wpis.get("nazwy", []), "tematy": wpis.get("tematy", [])}


def do_sprawdzenia(nazwa: str, branze: list[str]) -> list[dict]:
    """Linki do ręcznego sprawdzenia w przeglądarce: jeden na serwis, także gdy serwis należy do kilku branż spółki."""
    wynik, byly = [], set()
    for b in branze:
        for serwis, szablon in RECZNE.get(b, []):
            if serwis not in byly:
                byly.add(serwis)
                wynik.append({"serwis": serwis, "url": szablon.format(q=quote_plus(nazwa)), "opis": OPISY_RECZNYCH[serwis], "branza": b})
    return wynik


SKAD_STARTOWE = "pomiar P1, 2026-12-03"
SKAD_P2 = "pomiar P2, 2026-12-04"
SKAD_P16 = "pomiar P16, 2026-12-09"
SKAD_P19 = "pomiar P19, 2026-12-11"
SKAD_P20 = "pomiar P20, 2026-12-11"
SKAD_P21 = "pomiar P21, 2026-12-14"
SKAD_P22 = "pomiar P22, 2026-12-15"
SKAD_P28 = "pomiar P28, 2026-12-22"
SKAD_D109 = "wskazany przez użytkownika, 2026-12-16"
PLATNE = {"DigiTimes Asia": "treść płatna (pomiar D48, 2026-12-04)"}  # D50: płatne pomijane całkowicie


# P22 (ANALIZA 20, D102): portale bez zgłoszonego kanału RSS, odrzucone w P2, P16, P19 i P20; sekcje już po podziale
KANALY_P22 = {
    "dystrybucja przemysłowa": [
        ("Industrial Supply Magazine", "https://www.industrialsupplymagazine.com/rss"),
    ],
    "obuwie i sport": [
        ("Sneaker Freaker", "https://www.sneakerfreaker.com/rss.xml"),
    ],
}
STRONY_HTML_P22 = {
    "OZE i magazyny energii": [
        ("Energías Renovables", "https://www.energias-renovables.com/"),
    ],
    "Polska – rynek pracy": [
        ("HRpolska", "https://hrpolska.pl/"),
    ],
    "banki": [
        ("Banking Exchange", "https://www.bankingexchange.com/"),
        ("The Financial Brand", "https://thefinancialbrand.com/"),
    ],
    "budownictwo": [
        ("Baublatt", "https://www.baublatt.ch/"),
        ("ENR", "https://www.enr.com/"),
    ],
    "chemia i tworzywa": [
        ("C&EN", "https://cen.acs.org/"),
        ("CHEMIE TECHNIK", "https://www.chemietechnik.de/"),
        ("CHEManager", "https://www.chemanager-online.com/"),
        ("Polimerica", "https://www.polimerica.it/"),
    ],
    "dobra luksusowe": [
        ("Luxury Tribune", "https://www.luxurytribune.com/"),
    ],
    "dom, meble i AGD": [
        ("DIY Week", "https://www.diyweek.net/"),
        ("Furniture News", "https://www.furniturenews.net/"),
    ],
    "farmacja i biotechnologia": [
        ("DAZ.online", "https://www.deutsche-apotheker-zeitung.de/"),
    ],
    "giełdy i rynki kapitałowe": [
        ("The TRADE", "https://www.thetradenews.com/"),
    ],
    "górnictwo i metale": [
        ("Mining Magazine", "https://www.miningmagazine.com/"),
    ],
    "hazard i zakłady": [
        ("Global Gaming Business", "https://ggbnews.com/"),
    ],
    "hotele i podróże": [
        ("Big Hospitality", "https://www.bighospitality.co.uk/"),
        ("Business Travel News", "https://www.businesstravelnews.com/"),
        ("Tourinews", "https://www.tourinews.es/"),
    ],
    "internet, platformy i startupy": [
        ("heise online", "https://www.heise.de/"),
    ],
    "kredyty hipoteczne i mieszkalnictwo": [
        ("Haufe Immobilien", "https://www.haufe.de/immobilien/"),
    ],
    "obuwie i sport": [
        ("World Footwear", "https://www.worldfootwear.com/"),
    ],
    "odpady i recykling": [
        ("EUWID Recycling", "https://www.euwid-recycling.de/"),
    ],
    "odzież i marki modowe": [
        ("FashionNetwork France", "https://fr.fashionnetwork.com/"),
    ],
    "oprogramowanie dla firm i chmura": [
        ("ComputerWeekly", "https://www.computerweekly.com/"),
        ("LeMagIT", "https://www.lemagit.fr/"),
        ("heise online", "https://www.heise.de/"),
    ],
    "papier i opakowania": [
        ("EUWID Papier und Zellstoff", "https://www.euwid-papier.de/"),
        ("neue verpackung", "https://www.neue-verpackung.de/"),
    ],
    "producenci samochodów i części": [
        ("Automotive Logistics", "https://www.automotivelogistics.media/"),
    ],
    "przemysł i automatyka": [
        ("Assembly Magazine", "https://www.assemblymag.com/"),
        ("Control Engineering", "https://www.controleng.com/"),
        ("Produktion", "https://www.produktion.de/"),
    ],
    "przyrządy naukowe i laboratoria": [
        ("Lab Manager", "https://www.labmanager.com/"),
    ],
    "płatności i fintech": [
        ("The Financial Brand", "https://thefinancialbrand.com/"),
    ],
    "reklama i wydawcy": [
        ("Campaign", "https://www.campaignlive.co.uk/"),
        ("Stratégies", "https://www.strategies.fr/"),
        ("The Drum", "https://www.thedrum.com/"),
    ],
    "restauracje": [
        ("Big Hospitality", "https://www.bighospitality.co.uk/"),
    ],
    "rolnictwo i agrochemia": [
        ("Agri-Pulse", "https://www.agri-pulse.com/"),
        ("AgroNotizie", "https://agronotizie.imagelinenetwork.com/"),
        ("Agrodigital", "https://www.agrodigital.com/"),
        ("Farmers Weekly", "https://www.fwi.co.uk/"),
        ("World Grain", "https://www.world-grain.com/"),
    ],
    "ropa i gaz": [
        ("World Oil", "https://www.worldoil.com/"),
    ],
    "rynek pracy i usługi dla firm": [
        ("American Laundry News", "https://americanlaundrynews.com/"),
        ("RRHH Digital", "https://www.rrhhdigital.com/"),
    ],
    "supermarkety i handel spożywczy": [
        ("Linéaires", "https://www.lineaires.com/"),
    ],
    "transport drogowy i logistyka": [
        ("Automotive Logistics", "https://www.automotivelogistics.media/"),
        ("VerkehrsRundschau", "https://www.verkehrsrundschau.de/"),
    ],
    "ubezpieczenia": [
        ("PropertyCasualty360", "https://www.propertycasualty360.com/"),
        ("ThinkAdvisor", "https://www.thinkadvisor.com/"),
    ],
    "zarządzanie aktywami": [
        ("ThinkAdvisor", "https://www.thinkadvisor.com/"),
        ("Investment Week", "https://www.investmentweek.co.uk/"),
    ],
    "środowisko i regulacje": [
        ("BusinessGreen", "https://www.businessgreen.com/"),
        ("Environnement Magazine", "https://www.environnement-magazine.fr/"),
    ],
    "żegluga i porty": [
        ("Diario del Puerto", "https://www.diariodelpuerto.com/"),
        ("Riviera Maritime Media", "https://www.rivieramm.com/"),
        ("The Maritime Executive", "https://maritime-executive.com/"),
    ],
    "żywność i napoje": [
        ("Confectionery News", "https://www.confectionerynews.com/"),
        ("Food Business News", "https://www.foodbusinessnews.net/"),
        ("Food Manufacture", "https://www.foodmanufacture.co.uk/"),
        ("WineNews", "https://winenews.it/"),
    ],
}


# D102: duże sekcje z pomiarów (klucze KANALY*, STRONY_HTML*) podzielone na węższe; portal o kilku tematach jest w kilku.
# Sekcja docelowa -> nazwy serwisów z sekcji dzielonych (także dodanych przez użytkownika, D55); pozostałe sekcje bez zmian
DZIELONE = (
    "przemysł i dystrybucja", "oprogramowanie, AI, chmura", "energetyka i uran", "media i telekomunikacja",
    "lotnictwo i obronność", "transport i logistyka", "półprzewodniki", "elektronika użytkowa",
    "farmacja i ochrona zdrowia", "hotele, podróże i rozrywka", "motoryzacja i pojazdy elektryczne",
    "handel detaliczny i e-commerce", "żywność i dobra codziennego użytku", "odpady, woda i środowisko",
    "banki i płatności", "zarządzanie aktywami i kryptowaluty", "moda i tekstylia", "budownictwo i maszyny",
    "chemia i materiały", "Polska – IT i rynek pracy",
)
PODZIAL = {
    "przemysł i automatyka": (
        "Automation World", "Engineering.com", "Industrieanzeiger", "IndustryWeek", "Interempresas",
        "MM Maschinenmarkt", "Manufacturing Dive", "The Robot Report", "VDI nachrichten",
    ),
    "dystrybucja przemysłowa": (
        "Distribution Strategy Group", "Electrical Wholesaling", "IndustryWeek", "Supply Chain Dive",
    ),
    "elektrotechnika i komponenty": (
        "Electronic Design", "Electrical Wholesaling", "EE Times", "Electronics Weekly", "Elektronikpraxis",
        "Elettronica News", "Elettronica Plus", "Revista Española de Electrónica", "eeNews Europe",
    ),
    "BHP i ochrona obiektów": (
        "EHS Today", "Facilities Dive", "ISHN (Industrial Safety & Hygiene News)", "OH&S Online", "SecurityInfoWatch",
    ),
    "rynek pracy i usługi dla firm": (
        "Facilities Dive", "HR Dive", "ISSA",
    ),
    "sztuczna inteligencja": (
        "Ars Technica", "Import AI", "Simon Willison", "SiliconANGLE", "TechCrunch", "The New Stack", "VentureBeat",
    ),
    "oprogramowanie dla firm i chmura": (
        "CIO Dive", "CX Today", "Computing España", "Data Manager", "Diginomica", "Silicon España", "Silicon.fr", "SiliconANGLE",
        "Techzine Europe", "The New Stack", "VentureBeat", "ZDNet France", "ZeroUno",
    ),
    "obsługa klienta i komunikacja firmowa": (
        "CX Today", "No Jitter",
    ),
    "internet, platformy i startupy": (
        "Ars Technica", "EU-Startups", "GeekWire", "Silicon Republic", "Social Media Today", "TechCrunch", "The Verge",
        "UKTN", "t3n",
    ),
    "energetyka jądrowa i uran": (
        "ANS Nuclear Newswire", "Mining.com", "Neutron Bytes", "NucNet", "World Nuclear News",
    ),
    "OZE i magazyny energii": (
        "Canary Media", "Clean Energy Wire", "Electrek", "Energy Monitor", "Energy News", "Energy-Storage.news",
        "Offshore Wind Biz", "PV Tech", "QualEnergia", "Révolution Énergétique", "Solar Power Portal", "pv magazine",
        "pv magazine Deutschland", "pv magazine España", "pv magazine France", "reNEWS",
    ),
    "elektroenergetyka i sieci": (
        "Canary Media", "Clean Energy Wire", "El Periódico de la Energía", "Energy Monitor", "Enerzine",
        "Euractiv – energia", "Le Monde de l'Énergie", "POWER Magazine", "Révolution Énergétique", "Utility Dive",
    ),
    "telekomunikacja": (
        "Capacity Media", "Corriere Comunicazioni", "DegroupNews", "Developing Telecoms", "Fierce Network", "Key4biz",
        "Light Reading", "Mobile World Live", "Redes&Telecom", "TelecomTV", "Telecompetitor", "Teltarif",
        "Total Telecom",
    ),
    "film, telewizja i streaming": (
        "Advanced Television", "Deadline", "IndieWire", "Radio World", "The Hollywood Reporter", "Variety",
    ),
    "reklama i wydawcy": (
        "AdExchanger", "CB News", "Digiday", "Dircomfidencial", "PR Noticias", "Social Media Today",
    ),
    "obronność": (
        "Analisi Difesa", "Breaking Defense", "Defence Industry Europe", "Defensa.com", "Defense News", "Defense One",
        "EDR Magazine (European Defence Review)", "European Security & Defence", "Europäische Sicherheit & Technik",
        "Infodefensa", "Naval News", "The Defense Post", "The War Zone", "UK Defence Journal",
        "Zone Militaire (Opex360)", "hartpunkt",
    ),
    "kosmos": (
        "Aerospace Global News", "European Spaceflight", "SpaceNews",
    ),
    "lotnictwo cywilne": (
        "AeroTime", "Aerospace Global News", "Aerospace Manufacturing and Design", "Air Cargo News", "Aviacionline",
        "Leeham News", "Simple Flying", "airliners.de",
    ),
    "transport drogowy i logistyka": (
        "Air Cargo News", "Cadena de Suministro", "FreightWaves", "Logistics Manager", "Logistik heute",
        "Supply Chain Dive", "Supply Chain Magazine", "The Loadstar", "Transport Topics", "Trasporto Europa",
        "Trucking Dive", "Voxlog",
    ),
    "kolej": (
        "Ferrovie.info", "FreightWaves", "Railway Gazette", "Ville, Rail & Transports",
    ),
    "żegluga i porty": (
        "Container News", "Hellenic Shipping News", "Seatrade Maritime", "Shipping Italy", "Splash247", "The Loadstar",
        "gCaptain",
    ),
    "półprzewodniki": (
        "Bits&Chips", "BusinessKorea", "Chips and Cheese", "DigiTimes Asia", "EE Times", "Electronics Weekly",
        "Elettronica News", "Elettronica Plus",
        "IEEE Spectrum", "SemiAnalysis", "SemiWiki", "Semiconductor Engineering", "TechPowerUp", "TheElec",
        "Tom's Hardware", "TrendForce", "TrendForce – komunikaty", "eeNews Europe",
    ),
    "komputery, serwery i pamięci": (
        "Chips and Cheese", "ComputerBase", "DigiTimes Asia", "Notebookcheck", "ServeTheHome", "TechPowerUp",
        "Tom's Hardware", "TrendForce", "TrendForce – komunikaty",
    ),
    "elektronika użytkowa": (
        "9to5Google", "9to5Mac", "AppleInsider", "CE Pro", "Caschys Blog", "Frandroid", "GSMArena", "HDblog",
        "Les Numériques", "MacRumors", "Notebookcheck", "TWICE", "The Verge", "Xataka",
    ),
    "dystrybucja IT": (
        "Channel Futures", "Channelweb UK", "IT Europa",
    ),
    "farmacja i biotechnologia": (
        "BioPharma Dive", "BioSpace", "Diariofarma", "Endpoints News", "FDA – komunikaty", "Fierce Biotech",
        "Fierce Pharma", "Labiotech.eu", "PharmaTimes", "PharmaVoice", "Pharmacy Times", "STAT", "pharmaphorum",
    ),
    "szpitale i opieka zdrowotna": (
        "ConSalud", "Deutsches Ärzteblatt", "Fierce Healthcare", "Healthcare Dive", "Le Quotidien du Médecin",
        "Managed Healthcare Executive", "Quotidiano Sanità", "Redacción Médica", "STAT",
    ),
    "hotele i podróże": (
        "Breaking Travel News", "Cruise Industry News", "Hospitality ON", "Hosteltur", "Hotel Dive", "Hotel Management",
        "L'Echo Touristique", "Seatrade Cruise News", "Skift", "TTG", "Tophotel", "TourMaG", "fvw",
    ),
    "restauracje": (
        "AHGZ", "Nation's Restaurant News", "QSR Magazine", "Restaurant Business", "Restaurant Dive",
    ),
    "sport i rekreacja": (
        "Athletech News", "Blooloop",
    ),
    "hazard i zakłady": (
        "CDC Gaming Reports",
    ),
    "samochody elektryczne i baterie": (
        "Automobile Propre", "CleanTechnica", "Electrek", "InsideEVs", "Movilidad Eléctrica", "Teslarati", "The Driven",
        "Vaielettrico", "electrive", "electrive.net",
    ),
    "producenci samochodów i części": (
        "AM-online", "Automobil Industrie", "Autopos", "Journal de l'Automobile", "La Tribuna de Automoción",
    ),
    "dealerzy, serwis i floty": (
        "AM-online", "Autopos", "CBT News", "Car Dealer Magazine", "Fleet News", "Journal de l'Automobile",
        "kfz-betrieb",
    ),
    "e-commerce": (
        "Digital Commerce 360", "Ecommerce Mag", "Ecommerce News", "Ecommerce News Europe", "Internet Retailing",
        "Internet World Business", "Journal du Net", "Marketplace Pulse", "Modern Retail", "etailment",
    ),
    "sieci sklepów": (
        "Chain Store Age", "Distribución Actualidad", "Distribuzione Moderna", "Mark Up", "Modern Retail",
        "Retail Dive", "Retail Gazette", "Retail TouchPoints",
    ),
    "supermarkety i handel spożywczy": (
        "Alimentando", "Convenience Store News", "Distribuzione Moderna", "ESM – European Supermarket Magazine",
        "Foodretail", "GDOWeek", "Grocery Dive", "Grocery Gazette", "Lebensmittel Zeitung", "Lebensmittelpraxis",
        "Progressive Grocer", "Supermarket News", "The Grocer",
    ),
    "żywność i napoje": (
        "Alimentando", "Beverage Daily", "Beverage Industry", "Financial Food", "Food Dive", "Food Navigator",
        "Lebensmittel Zeitung", "The Grocer",
    ),
    "kosmetyki i artykuły domowe": (
        "Cosmetics Business", "ESM – European Supermarket Magazine", "Progressive Grocer", "Supermarket News",
        "The Grocer",
    ),
    "tytoń": (
        "Convenience Store News", "Tobacco Reporter",
    ),
    "odpady i recykling": (
        "320° Recycling", "Circular Online (CIWM)", "Envirotec", "Recyclage Récupération", "Recycling Magazine",
        "Recycling Today", "Recyclingportal", "Residuos Profesional", "Waste Dive", "Waste360", "letsrecycle.com",
    ),
    "woda i wodociągi": (
        "Envirotec", "Smart Water Magazine", "WaterWorld", "iAgua",
    ),
    "środowisko i regulacje": (
        "Actu-Environnement", "Eco dalle Città", "Environment + Energy Leader", "Greenreport", "Retema",
    ),
    "banki": (
        "Bank Automation News", "Banking Dive", "BeBeez", "Der Bank-Blog",
        "EBA (Europejski Urząd Nadzoru Bankowego) – komunikaty", "EBC – nadzór bankowy", "FIRSTonline",
        "Finance Magazin", "Revue Banque",
    ),
    "płatności i fintech": (
        "Bank Automation News", "FF News", "Finance Magazin", "Finextra", "Fintech Futures", "Finyear", "PYMNTS",
        "Payment & Banking", "Payments Dive", "Sifted – fintech",
    ),
    "zarządzanie aktywami": (
        "BeBeez", "Bluerating", "Funds Europe", "FundsPeople", "Hedgeweek", "IPE", "InvestmentNews",
        "WealthManagement.com",
    ),
    "kryptowaluty": (
        "BTC-Echo", "Cointelegraph", "CriptoNoticias", "Cryptoast", "Decrypt", "Finyear", "Journal du Coin",
        "Ledger Insights", "The Block", "The Cryptonomist",
    ),
    "odzież i marki modowe": (
        "FashionUnited", "Glossy", "Journal du Textile", "Modaes", "Pambianco News", "Sourcing Journal",
        "TextilWirtschaft",
    ),
    "obuwie i sport": (
        "FDRA (Footwear Distributors and Retailers of America)", "Footwear Magazine", "Footy Headlines", "Running Insight",
        "SGB Media", "Sneaker News",
    ),
    "tekstylia i szycie": (
        "Apparel Resources", "Ecotextile News", "Innovation in Textiles", "Journal du Textile", "Sourcing Journal",
        "Textile World",
    ),
    "budownictwo": (
        "Batiactu", "BauNetz", "Builder", "Construction Dive", "Construction Enquirer", "Construction Review Online",
        "Construible", "Edilportale", "Global Construction Review", "Pro Builder",
    ),
    "maszyny i sprzęt ciężki": (
        "Construction Equipment", "HeavyQuip Magazine", "Machinery Trader UK", "Rental Equipment Register",
        "The Fabricator",
    ),
    "chemia i tworzywa": (
        "Chemical Industry Digest", "Chemical Processing", "European Coatings", "K-Zeitung", "Plástico",
    ),
    "papier i opakowania": (
        "Packaging Dive",
    ),
    "Polska – technologie i IT": (
        "Antyweb", "CRN Polska", "ITwiz", "Mamstartup", "Spider's Web", "Telepolis", "Telko.in",
    ),
    "Polska – rynek pracy": (
        "HR Dive", "Kadry (Infor)", "PulsHR",
    ),
    "Polska – media i reklama": (
        "Brief", "Wirtualnemedia",
    ),
}

# D109: TokenPost czekał na decyzję przy spółce z półprzewodników; /rss wysyła brotli, którego httpx tu nie czyta, więc lista ze strony
KRYPTOWALUTY = "kryptowaluty"  # także sekcja kryptowalut z listy D84
STRONY_HTML_D109 = {KRYPTOWALUTY: [("TokenPost", "https://www.tokenpost.com/")]}


def podziel(sekcje: list[str], serwis: str) -> list[str]:
    """Sekcje serwisu po podziale D102; serwis spoza PODZIAL zostaje w dawnej sekcji (pilnuje tego test)."""
    nowe = [s for s, serwisy in PODZIAL.items() if serwis in serwisy] if set(sekcje) & set(DZIELONE) else []
    return list(dict.fromkeys([s for s in sekcje if s not in DZIELONE or not nowe] + nowe))


# P28 (ANALIZA 26, D121): prasa z 13 krajów; kraj daje plakietkę przy artykule i strefę czasową
KANALY_P28 = {
    "CN": {
        AGENCJE: [
            ("中新网 财经", "https://www.chinanews.com.cn/rss/finance.xml"),
            ("钛媒体", "https://www.tmtpost.com/rss.xml"),
        ],
        "internet, platformy i startupy": [
            ("TechNode", "https://technode.com/feed/"),
            ("Pandaily", "https://pandaily.com/feed/"),
        ],
        "elektronika użytkowa": [
            ("IT之家", "https://www.ithome.com/rss/"),
            ("cnBeta", "https://www.cnbeta.com.tw/backend.php"),
            ("爱范儿", "https://www.ifanr.com/feed"),
        ],
        "komputery, serwery i pamięci": [
            ("超能网", "https://www.expreview.com/rss.php"),
        ],
        "sztuczna inteligencja": [
            ("量子位", "https://www.qbitai.com/feed"),
            ("雷峰网", "https://www.leiphone.com/feed"),
        ],
        "samochody elektryczne i baterie": [
            ("CnEVPost", "https://cnevpost.com/feed/"),
            ("CarNewsChina", "https://carnewschina.com/feed/"),
        ],
        "OZE i magazyny energii": [
            ("pv magazine 中国", "https://www.pv-magazine-china.com/feed/"),
        ],
    },
    "TW": {
        AGENCJE: [
            ("中央社 財經", "https://feeds.feedburner.com/rsscna/finance"),
            ("自由財經", "https://news.ltn.com.tw/rss/business.xml"),
            ("經濟日報", "https://money.udn.com/rssfeed/news/1001/5591?ch=money"),
            ("科技新報 財經", "https://finance.technews.tw/feed/"),
            ("鉅亨網", "https://news.cnyes.com/rss/v1/news/category/headline"),
        ],
        "internet, platformy i startupy": [
            ("INSIDE", "https://www.inside.com.tw/feed/rss"),
        ],
        "półprzewodniki": [
            ("科技新報", "https://technews.tw/feed/"),
            ("電子工程專輯", "https://www.eettaiwan.com/feed/"),
            ("EDN Taiwan", "https://www.edntaiwan.com/feed/"),
        ],
        "elektronika użytkowa": [
            ("mashdigi", "https://mashdigi.com/feed/"),
        ],
        "komputery, serwery i pamięci": [
            ("電腦王", "https://feeds.feedburner.com/techbang/daily"),
            ("XFastest", "https://news.xfastest.com/feed/"),
        ],
    },
    "KR": {
        AGENCJE: [
            ("연합뉴스 경제", "https://www.yna.co.kr/rss/economy.xml"),
            ("매일경제", "https://www.mk.co.kr/rss/30100041/"),
            ("조선비즈", "https://biz.chosun.com/arc/outboundfeeds/rss/?outputType=xml"),
            ("아시아경제", "https://www.asiae.co.kr/rss/economy.htm"),
        ],
        "półprzewodniki": [
            ("전자신문", "http://rss.etnews.com/Section901.xml"),
            ("디일렉", "https://www.thelec.kr/rss/allArticle.xml"),
        ],
        "elektronika użytkowa": [
            ("ZDNet Korea", "https://feeds.feedburner.com/zdkorea"),
        ],
        "telekomunikacja": [
            ("디지털데일리", "https://www.ddaily.co.kr/rss.xml"),
        ],
        "sztuczna inteligencja": [
            ("AI타임스", "https://www.aitimes.com/rss/allArticle.xml"),
            ("인공지능신문", "https://www.aitimes.kr/rss/allArticle.xml"),
        ],
        "przemysł i automatyka": [
            ("로봇신문", "https://www.irobotnews.com/rss/allArticle.xml"),
        ],
        "producenci samochodów i części": [
            ("오토헤럴드", "https://www.autoherald.co.kr/rss/allArticle.xml"),
            ("오토데일리", "https://www.autodaily.co.kr/rss/allArticle.xml"),
        ],
        "elektroenergetyka i sieci": [
            ("전기신문", "https://www.electimes.com/rss/allArticle.xml"),
        ],
        "ropa i gaz": [
            ("투데이에너지", "https://www.todayenergy.kr/rss/allArticle.xml"),
            ("에너지신문", "https://www.energy-news.co.kr/rss/allArticle.xml"),
        ],
        "górnictwo i metale": [
            ("철강금속신문", "https://www.snmnews.com/rss/allArticle.xml"),
            ("페로타임즈", "https://www.ferrotimes.com/rss/allArticle.xml"),
        ],
        "żegluga i porty": [
            ("한국해운신문", "https://www.maritimepress.co.kr/rss/allArticle.xml"),
            ("쉬핑뉴스넷", "https://www.shippingnewsnet.com/rss/allArticle.xml"),
        ],
        "transport drogowy i logistyka": [
            ("물류신문", "https://www.klnews.co.kr/rss/allArticle.xml"),
        ],
        "farmacja i biotechnologia": [
            ("히트뉴스", "http://www.hitnews.co.kr/rss/allArticle.xml"),
            ("의학신문", "http://www.bosa.co.kr/rss/allArticle.xml"),
        ],
        "żywność i napoje": [
            ("식품음료신문", "https://www.thinkfood.co.kr/rss/allArticle.xml"),
        ],
        "kosmetyki i artykuły domowe": [
            ("장업신문", "https://www.jangup.com/rss/allArticle.xml"),
        ],
        "ubezpieczenia": [
            ("보험매일", "https://www.fins.co.kr/rss/allArticle.xml"),
        ],
    },
    "JP": {
        AGENCJE: [
            ("東洋経済オンライン", "https://toyokeizai.net/list/feed/rss"),
            ("ITmedia ビジネス", "https://rss.itmedia.co.jp/rss/2.0/business.xml"),
            ("ダイヤモンド・オンライン", "https://diamond.jp/list/feed/rss/dol"),
        ],
        "półprzewodniki": [
            ("EE Times Japan", "https://rss.itmedia.co.jp/rss/2.0/eetimes.xml"),
        ],
        "elektrotechnika i komponenty": [
            ("EDN Japan", "https://rss.itmedia.co.jp/rss/2.0/edn.xml"),
            ("電波新聞デジタル", "https://dempa-digital.com/feed"),
        ],
        "komputery, serwery i pamięci": [
            ("PC Watch", "https://pc.watch.impress.co.jp/data/rss/1.0/pcw/feed.rdf"),
        ],
        "producenci samochodów i części": [
            ("Car Watch", "https://car.watch.impress.co.jp/data/rss/1.0/car/feed.rdf"),
            ("レスポンス", "https://response.jp/rss/index.rdf"),
        ],
        "żegluga i porty": [
            ("海事プレス", "https://www.kaijipress.com/feed/"),
        ],
        "lotnictwo cywilne": [
            ("Aviation Wire", "https://www.aviationwire.jp/feed"),
        ],
        "farmacja i biotechnologia": [
            ("薬事日報", "https://www.yakuji.co.jp/feed"),
        ],
        "gry wideo": [
            ("4Gamer", "https://www.4gamer.net/rss/index.xml"),
        ],
        "oprogramowanie dla firm i chmura": [
            ("クラウド Watch", "https://cloud.watch.impress.co.jp/data/rss/1.0/clw/feed.rdf"),
        ],
        "przemysł i automatyka": [
            ("MONOist", "https://rss.itmedia.co.jp/rss/2.0/monoist.xml"),
        ],
        "telekomunikacja": [
            ("ケータイ Watch", "https://k-tai.watch.impress.co.jp/data/rss/1.0/ktw/feed.rdf"),
        ],
        "e-commerce": [
            ("ネットショップ担当者フォーラム", "https://netshop.impress.co.jp/rss.xml"),
        ],
        "supermarkety i handel spożywczy": [
            ("流通ニュース", "https://www.ryutsuu.biz/feed"),
        ],
        "transport drogowy i logistyka": [
            ("LNEWS", "https://www.lnews.jp/feed"),
        ],
        "hotele i podróże": [
            ("トラベルボイス", "https://www.travelvoice.jp/feed"),
        ],
        "żywność i napoje": [
            ("食品新聞", "https://shokuhin.net/feed/"),
        ],
        "płatności i fintech": [
            ("ペイメントナビ", "https://paymentnavi.com/feed"),
        ],
        "odzież i marki modowe": [
            ("WWDJAPAN", "https://www.wwdjapan.com/feed"),
            ("FASHIONSNAP", "https://www.fashionsnap.com/rss.xml"),
        ],
        "ropa i gaz": [
            ("gasエネルギー新聞", "https://www.gas-enenews.co.jp/feed/"),
        ],
    },
    "IN": {
        AGENCJE: [
            ("The Economic Times", "https://economictimes.indiatimes.com/rssfeedsdefault.cms"),
            ("Mint – Companies", "https://www.livemint.com/rss/companies"),
            ("Business Standard", "https://www.business-standard.com/rss/companies-101.rss"),
            ("BusinessLine", "https://www.thehindubusinessline.com/companies/feeder/default.rss"),
            ("अमर उजाला – बिज़नेस", "https://www.amarujala.com/rss/business.xml"),
            ("दैनिक भास्कर – बिज़नेस", "https://www.bhaskar.com/rss-v1--category-1051.xml"),
        ],
        "telekomunikacja": [
            ("ETTelecom", "https://telecom.economictimes.indiatimes.com/rss/topstories"),
        ],
        "producenci samochodów i części": [
            ("RushLane", "https://www.rushlane.com/feed"),
            ("Autocar Professional", "https://www.autocarpro.in/rssfeeds/all"),
        ],
        "elektroenergetyka i sieci": [
            ("ETEnergyWorld", "https://energy.economictimes.indiatimes.com/rss/topstories"),
        ],
        "żegluga i porty": [
            ("Maritime Gateway", "https://www.maritimegateway.com/feed/"),
        ],
        "transport drogowy i logistyka": [
            ("ETInfra", "https://infra.economictimes.indiatimes.com/rss/topstories"),
        ],
        "farmacja i biotechnologia": [
            ("ETPharma", "https://pharma.economictimes.indiatimes.com/rss/topstories"),
            ("Express Pharma", "https://www.expresspharma.in/feed/"),
        ],
        "chemia i tworzywa": [
            ("Indian Chemical News", "https://www.indianchemicalnews.com/feed/"),
        ],
        "sieci sklepów": [
            ("ETRetail", "https://retail.economictimes.indiatimes.com/rss/topstories"),
        ],
        "banki": [
            ("ETBFSI", "https://bfsi.economictimes.indiatimes.com/rss/topstories"),
        ],
        "oprogramowanie dla firm i chmura": [
            ("ETCIO", "https://cio.economictimes.indiatimes.com/rss/topstories"),
        ],
        "internet, platformy i startupy": [
            ("Inc42", "https://inc42.com/feed/"),
            ("MediaNama", "https://www.medianama.com/feed/"),
        ],
        "OZE i magazyny energii": [
            ("Mercom India", "https://www.mercomindia.com/feed"),
            ("pv magazine India", "https://www.pv-magazine-india.com/feed/"),
        ],
        "elektrotechnika i komponenty": [
            ("ELE Times", "https://www.eletimes.com/feed"),
            ("Electronics For You", "https://www.electronicsforu.com/feed"),
        ],
    },
    "TH": {
        AGENCJE: [
            ("Bangkok Post – Business", "https://www.bangkokpost.com/rss/data/business.xml"),
            ("ประชาชาติธุรกิจ", "https://www.prachachat.net/feed"),
            ("ข่าวหุ้นธุรกิจ", "https://www.kaohoon.com/feed"),
            ("อินโฟเควสท์", "https://www.infoquest.co.th/feed"),
            ("THE STANDARD", "https://thestandard.co/feed/"),
        ],
        "elektronika użytkowa": [
            ("Blognone", "https://www.blognone.com/atom.xml"),
        ],
        "producenci samochodów i części": [
            ("Autolife Thailand", "https://www.autolifethailand.tv/feed/"),
            ("Headlight Magazine", "https://www.headlightmag.com/feed/"),
        ],
        "elektroenergetyka i sieci": [
            ("Energy News Center", "https://www.energynewscenter.com/feed/"),
        ],
        "internet, platformy i startupy": [
            ("Techsauce", "https://techsauce.co/feed"),
        ],
        "reklama i wydawcy": [
            ("Marketeer", "https://marketeeronline.co/feed"),
            ("Marketing Oops!", "https://www.marketingoops.com/feed/"),
        ],
    },
    "ID": {
        AGENCJE: [
            ("CNBC Indonesia", "https://www.cnbcindonesia.com/rss"),
            ("ANTARA – Ekonomi", "https://www.antaranews.com/rss/ekonomi.xml"),
            ("CNN Indonesia – Ekonomi", "https://www.cnnindonesia.com/ekonomi/rss"),
            ("Tempo – Bisnis", "https://rss.tempo.co/bisnis"),
            ("Republika – Ekonomi", "https://www.republika.co.id/rss/ekonomi/"),
            ("IDX Channel", "https://www.idxchannel.com/rss"),
            ("Katadata", "https://katadata.co.id/rss"),
        ],
        "ropa i gaz": [
            ("Dunia Energi", "https://www.dunia-energi.com/feed/"),
            ("Ruang Energi", "https://www.ruangenergi.com/feed/"),
        ],
        "górnictwo i metale": [
            ("Majalah TAMBANG", "https://www.tambang.co.id/feed"),
        ],
        "rolnictwo i agrochemia": [
            ("InfoSAWIT", "https://www.infosawit.com/feed/"),
        ],
    },
    "MY": {
        AGENCJE: [
            ("Malay Mail – Money", "https://www.malaymail.com/feed/rss/money"),
            ("Free Malaysia Today – Business", "https://www.freemalaysiatoday.com/category/category/business/feed/"),
            ("BusinessToday Malaysia", "https://www.businesstoday.com.my/feed/"),
        ],
        "telekomunikacja": [
            ("Malaysian Wireless", "https://www.malaysianwireless.com/feed/"),
        ],
        "producenci samochodów i części": [
            ("Paul Tan's Automotive News", "https://paultan.org/feed/"),
            ("DSF.my", "https://dsf.my/feed/"),
        ],
        "elektronika użytkowa": [
            ("SoyaCincau", "https://soyacincau.com/feed/"),
            ("Amanz", "https://amanz.my/feed/"),
        ],
        "internet, platformy i startupy": [
            ("Digital News Asia", "https://www.digitalnewsasia.com/rss.xml"),
        ],
    },
    "VN": {
        AGENCJE: [
            ("CafeF", "https://cafef.vn/doanh-nghiep.rss"),
            ("VnExpress – Kinh doanh", "https://vnexpress.net/rss/kinh-doanh.rss"),
            ("Vietstock", "https://vietstock.vn/830/chung-khoan/co-phieu.rss"),
            ("Thanh Niên – Kinh tế", "https://thanhnien.vn/rss/kinh-te.rss"),
            ("VietnamPlus – Kinh tế", "https://www.vietnamplus.vn/rss/kinhte-311.rss"),
            ("Dân trí – Kinh doanh", "https://dantri.com.vn/rss/kinh-doanh.rss"),
            ("Việt Nam News – Economy", "https://vietnamnews.vn/rss/economy.rss"),
        ],
        "elektroenergetyka i sieci": [
            ("Năng lượng Việt Nam", "https://nangluongvietnam.vn/rss_feed/"),
        ],
        "transport drogowy i logistyka": [
            ("Vietnam Logistics Review", "https://vlr.vn/rss/news"),
        ],
    },
    "SA": {
        AGENCJE: [
            ("الشرق الأوسط – اقتصاد", "https://aawsat.com/feed/economy"),
        ],
        "ropa i gaz": [
            ("الطاقة", "https://attaqa.net/feed/"),
        ],
        "elektronika użytkowa": [
            ("عالم التقنية", "https://www.tech-wd.com/wd/feed/"),
        ],
    },
    "AE": {
        AGENCJE: [
            ("The National – Business", "https://www.thenationalnews.com/arc/outboundfeeds/rss/category/business/?outputType=xml"),
            ("Arabian Business", "https://www.arabianbusiness.com/feed"),
            ("Gulf Business", "https://gulfbusiness.com/feed/"),
            ("Economy Middle East", "https://economymiddleeast.com/feed/"),
        ],
        "ropa i gaz": [
            ("Oil & Gas Middle East", "https://www.oilandgasmiddleeast.com/feed"),
        ],
        "elektronika użytkowa": [
            ("البوابة التقنية", "https://aitnews.com/feed/"),
        ],
        "budownictwo": [
            ("Construction Week", "https://www.constructionweekonline.com/feed"),
        ],
        "woda i wodociągi": [
            ("Utilities Middle East", "https://www.utilities-me.com/feed"),
        ],
        "transport drogowy i logistyka": [
            ("Logistics Middle East", "https://www.logisticsmiddleeast.com/feed"),
        ],
        "hotele i podróże": [
            ("Hotelier Middle East", "https://www.hoteliermiddleeast.com/feed"),
        ],
        "lotnictwo cywilne": [
            ("Aviation Business Middle East", "https://www.aviationbusinessme.com/feed"),
        ],
        "sieci sklepów": [
            ("Images RetailME", "https://www.imagesretailme.com/feed/"),
        ],
        "oprogramowanie dla firm i chmura": [
            ("TahawulTech", "https://www.tahawultech.com/feed/"),
        ],
    },
    "AU": {
        AGENCJE: [
            ("SMH – Business", "https://www.smh.com.au/rss/business.xml"),
            ("ABC News – Business", "https://www.abc.net.au/news/feed/51892/rss.xml"),
            ("Small Caps", "https://smallcaps.com.au/feed/"),
        ],
        "rolnictwo i agrochemia": [
            ("Beef Central", "https://www.beefcentral.com/feed/"),
        ],
        "producenci samochodów i części": [
            ("CarExpert", "https://www.carexpert.com.au/feed"),
        ],
        "transport drogowy i logistyka": [
            ("MHD Supply Chain", "https://mhdsupplychain.com.au/feed/"),
            ("Prime Mover Magazine", "https://primemovermag.com.au/feed/"),
        ],
        "lotnictwo cywilne": [
            ("Australian Aviation", "https://australianaviation.com.au/feed/"),
        ],
        "sieci sklepów": [
            ("Inside Retail", "https://insideretail.com.au/feed"),
        ],
        "oprogramowanie dla firm i chmura": [
            ("iTnews", "https://www.itnews.com.au/RSS/rss.ashx"),
        ],
        "OZE i magazyny energii": [
            ("RenewEconomy", "https://reneweconomy.com.au/feed/"),
            ("pv magazine Australia", "https://www.pv-magazine-australia.com/feed/"),
        ],
        "elektroenergetyka i sieci": [
            ("Energy Source & Distribution", "https://esdnews.com.au/feed/"),
            ("Utility Magazine", "https://utilitymagazine.com.au/feed/"),
        ],
        "przemysł i automatyka": [
            ("Manufacturers' Monthly", "https://www.manmonthly.com.au/feed/"),
        ],
        "kolej": [
            ("Rail Express", "https://www.railexpress.com.au/feed/"),
        ],
        "żywność i napoje": [
            ("Food & Beverage Industry News", "https://foodmag.com.au/feed/"),
        ],
        "odpady i recykling": [
            ("Waste Management Review", "https://wastemanagementreview.com.au/feed/"),
        ],
    },
    "ZA": {
        AGENCJE: [
            ("Moneyweb", "https://www.moneyweb.co.za/feed/"),
            ("Daily Maverick", "https://www.dailymaverick.co.za/dmrss/"),
            ("Cape Business News", "https://www.cbn.co.za/feed/"),
        ],
        "telekomunikacja": [
            ("TechCentral", "https://techcentral.co.za/feed/"),
        ],
        "rolnictwo i agrochemia": [
            ("Farmer's Weekly", "https://www.farmersweekly.co.za/feed/"),
        ],
        "elektronika użytkowa": [
            ("Gadget", "https://gadget.co.za/feed/"),
        ],
        "internet, platformy i startupy": [
            ("Ventureburn", "https://ventureburn.com/feed/"),
        ],
        "transport drogowy i logistyka": [
            ("Freight News", "https://freightnews.co.za/functions/rssFeed"),
        ],
        "oprogramowanie dla firm i chmura": [
            ("ITWeb", "https://www.itweb.co.za/rss"),
        ],
        "elektroenergetyka i sieci": [
            ("ESI Africa", "https://www.esi-africa.com/feed/"),
        ],
        "obronność": [
            ("defenceWeb", "https://www.defenceweb.co.za/feed/"),
        ],
    },
}
KRAJ_KANALU = {adres: kraj for kraj, sekcje in KANALY_P28.items() for lista in sekcje.values() for _, adres in lista}


def startowe() -> list[dict]:
    """Serwisy z KANALY i STRONY_HTML dla bazy źródeł (D50); ten sam adres w kilku branżach = jeden serwis."""
    wynik = {}
    for html, lista, skad in ((False, KANALY, SKAD_STARTOWE), (True, STRONY_HTML, SKAD_STARTOWE), (False, KANALY_P2, SKAD_P2),
                              (True, STRONY_HTML_P2, SKAD_HTML_P2), (False, KANALY_P16, SKAD_P16),
                              (False, KANALY_P19, SKAD_P19), (False, KANALY_P20, SKAD_P20),
                              (False, KANALY_P21, SKAD_P21), (False, KANALY_P22, SKAD_P22), (True, STRONY_HTML_P22, SKAD_P22),
                              (True, STRONY_HTML_D109, SKAD_D109), *((False, k, SKAD_P28) for k in KANALY_P28.values())):
        for sekcja, serwisy in lista.items():
            for nazwa, adres in serwisy:
                s = wynik.setdefault(adres, {"nazwa": nazwa, "adres": adres, "html": html, "branze": [], "skad": skad,
                                             "platny": nazwa in PLATNE, "powod": PLATNE.get(nazwa)})
                if sekcja not in s["branze"]:
                    s["branze"].append(sekcja)
    return [{**s, "branze": podziel(s["branze"], s["nazwa"])} for s in wynik.values()]


POLACZONE = {"Footwear & Accessories": "obuwie i sport"}  # D88, D102: sekcja założona w D55 pod nazwą Yahoo -> nowa sekcja


def polacz_sekcje(folder_danych: Path) -> list[str]:
    """D88: sekcje z POLACZONE zamienione na nowe w przypisaniach spółek (ręcznych i automatycznych), bez powtórek.
    Zwraca tickery, którym zmieniono wpis; po pierwszym uruchomieniu nie zmienia nic."""
    with _blokada:
        mapa, zmienione = wczytaj_mape(folder_danych), []
        for t, w in mapa.items():
            stare = w if isinstance(w, list) else w["branze"]
            if not any(x in POLACZONE for x in stare):
                continue
            nowe = list(dict.fromkeys(POLACZONE.get(x, x) for x in stare))
            if isinstance(w, list):
                mapa[t] = nowe
            else:
                w["branze"] = nowe
            zmienione.append(t)
        if zmienione:
            zapisz_mape(folder_danych, mapa)
    return zmienione
