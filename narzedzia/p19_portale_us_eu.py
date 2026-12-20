"""P19: portale branżowe z USA i Europy dla wszystkich sektorów i branż Yahoo (prośba użytkownika 2026-12-11: „sprawdź
internet głębiej w poszukiwaniu stron branżowych dla wszystkich sektorów i branż; rynek amerykański i europejski”).

Punkt wyjścia: 145 branż Yahoo w 11 sektorach (yfinance Sector) przypisane do sekcji regułami `branzowe.REGULY`;
26 branż bez sekcji, 9 sekcji z 1–3 portalami. Kandydaci z wyszukiwania w sieci (2026-12-11) i znanych serwisów
branżowych; serwisy w całości płatne pominięte. Metoda jak P16: kanał RSS (podany albo autodiscovery), liczba wpisów,
najnowszy wpis, robots.txt; 403 i ochrona przed robotami nie są obchodzone (D35). Serwisy już w bazie źródeł (ten sam
host) pomijane. Do serwisów wychodzą tylko zapytania o stronę główną, kanał i robots.txt.

Użycie:  .venv\\Scripts\\python.exe -m narzedzia.p19_portale_us_eu
Wynik: dane/p19/wynik.json i tabela na ekranie.
"""
import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import feedparser
import httpx

from narzedzia.p16_portale_pl import zmierz
from zrodla.wiadomosci import PRZEGLADARKA

DANE = Path(__file__).resolve().parent.parent / "dane"
D = "/feeds/news/"  # kanał serwisów Industry Dive

# sekcja -> [(serwis, strona, kanał RSS albo None = autodiscovery, region: US / EU / świat)]
KANDYDACI = {
    # ---------- nowe sekcje: branże Yahoo bez portali ----------
    "budownictwo i maszyny": [
        ("Equipment World", "https://www.equipmentworld.com/", None, "US"),
        ("For Construction Pros", "https://www.forconstructionpros.com/", None, "US"),
        ("Construction Equipment", "https://www.constructionequipment.com/", None, "US"),
        ("ENR", "https://www.enr.com/", None, "US"),
        ("Builder", "https://www.builderonline.com/", None, "US"),
        ("Pro Builder", "https://www.probuilder.com/", None, "US"),
        ("The Fabricator", "https://www.thefabricator.com/", None, "US"),
        ("Rental Equipment Register", "https://www.rermag.com/", None, "US"),
        ("Farm Equipment", "https://www.farm-equipment.com/", None, "US"),
        ("Construction Briefing (KHL: Construction Europe, International Construction)", "https://www.constructionbriefing.com/", None, "EU"),
        ("Global Construction Review", "https://www.globalconstructionreview.com/", None, "EU"),
        ("Construction Enquirer", "https://www.constructionenquirer.com/", None, "EU"),
        ("HeavyQuip Magazine", "https://www.heavyquipmag.com/", None, "EU"),
        ("Machinery Trader UK", "https://www.machinerytrader.co.uk/", "https://www.machinerytrader.co.uk/blog/rss", "EU"),
        ("Construction Review Online", "https://constructionreviewonline.com/", None, "świat"),
        ("International Rental News", "https://www.internationalrentalnews.com/", None, "EU"),
        ("Global Cement", "https://www.globalcement.com/", None, "EU"),
        ("World Cement", "https://www.worldcement.com/", None, "EU"),
    ],
    "odpady, woda i środowisko": [
        ("Waste Dive", "https://www.wastedive.com/", "https://www.wastedive.com" + D, "US"),
        ("Waste360", "https://www.waste360.com/", None, "US"),
        ("Recycling Today", "https://www.recyclingtoday.com/", None, "US"),
        ("WaterWorld", "https://www.waterworld.com/", None, "US"),
        ("Water Online", "https://www.wateronline.com/", None, "US"),
        ("Environment + Energy Leader", "https://www.environmentenergyleader.com/", None, "US"),
        ("letsrecycle.com", "https://www.letsrecycle.com/", None, "EU"),
        ("Circular Online (CIWM)", "https://www.circularonline.co.uk/", None, "EU"),
        ("Resource", "https://resource.co/", None, "EU"),
        ("Recycling Magazine", "https://www.recycling-magazine.com/", None, "EU"),
        ("Smart Water Magazine", "https://smartwatermagazine.com/", None, "EU"),
        ("BusinessGreen", "https://www.businessgreen.com/", None, "EU"),
        ("Envirotec", "https://envirotecmagazine.com/", None, "EU"),
    ],
    "rynek pracy i usługi dla firm": [
        ("Staffing Industry Analysts", "https://www.staffingindustry.com/", None, "świat"),
        ("Consulting.us", "https://www.consulting.us/", None, "US"),
        ("Consultancy.eu", "https://www.consultancy.eu/", None, "EU"),
        ("Consultancy.uk", "https://www.consultancy.uk/", None, "EU"),
        ("Recruiter", "https://www.recruiter.co.uk/", None, "EU"),
        ("Personnel Today", "https://www.personneltoday.com/", None, "EU"),
        ("Office Products International", "https://www.opi.net/", None, "EU"),
        ("SHRM – wiadomości", "https://www.shrm.org/", None, "US"),
    ],
    "giełdy i rynki kapitałowe": [
        ("The TRADE", "https://www.thetradenews.com/", None, "EU"),
        ("Markets Media", "https://www.marketsmedia.com/", None, "US"),
        ("Traders Magazine", "https://www.tradersmagazine.com/", None, "US"),
        ("FinanceFeeds", "https://financefeeds.com/", None, "świat"),
        ("Finance Magnates", "https://www.financemagnates.com/", None, "świat"),
        ("Global Custodian", "https://www.globalcustodian.com/", None, "EU"),
        ("Asset Servicing Times", "https://www.assetservicingtimes.com/", None, "EU"),
        ("The Hedge Fund Journal", "https://thehedgefundjournal.com/", None, "EU"),
        ("SPACInsider – blog", "https://www.spacinsider.com/", None, "US"),
    ],
    "kredyty hipoteczne i mieszkalnictwo": [
        ("HousingWire", "https://www.housingwire.com/", None, "US"),
        ("Mortgage Professional America", "https://www.mpamag.com/us", None, "US"),
        ("The Real Deal", "https://therealdeal.com/", None, "US"),
        ("Scotsman Guide", "https://www.scotsmanguide.com/", None, "US"),
        ("Mortgage Strategy", "https://www.mortgagestrategy.co.uk/", None, "EU"),
        ("Mortgage Solutions", "https://www.mortgagesolutions.co.uk/", None, "EU"),
    ],
    "elektronika użytkowa": [
        ("TWICE", "https://www.twice.com/", None, "US"),
        ("CE Pro", "https://www.cepro.com/", None, "US"),
        ("9to5Mac", "https://9to5mac.com/", None, "US"),
        ("MacRumors", "https://www.macrumors.com/", None, "US"),
        ("AppleInsider", "https://appleinsider.com/", None, "US"),
        ("9to5Google", "https://9to5google.com/", None, "US"),
        ("Android Authority", "https://www.androidauthority.com/", None, "US"),
        ("GSMArena", "https://www.gsmarena.com/", "https://www.gsmarena.com/rss-news-reviews.php3", "EU"),
        ("Notebookcheck", "https://www.notebookcheck.net/", None, "EU"),
        ("CRN", "https://www.crn.com/", None, "US"),
        ("Channel Futures", "https://www.channelfutures.com/", None, "US"),
        ("Channelweb UK", "https://www.channelweb.co.uk/", None, "EU"),
        ("IT Europa", "https://www.iteuropa.com/", None, "EU"),
    ],
    "przyrządy naukowe i laboratoria": [
        ("Lab Manager", "https://www.labmanager.com/", None, "US"),
        ("Technology Networks", "https://www.technologynetworks.com/", None, "EU"),
        ("The Analytical Scientist", "https://theanalyticalscientist.com/", None, "EU"),
        ("Chemistry World", "https://www.chemistryworld.com/", None, "EU"),
        ("R&D World", "https://www.rdworldonline.com/", None, "US"),
        ("SelectScience", "https://www.selectscience.net/", None, "EU"),
        ("Clinical Lab Products", "https://clpmag.com/", None, "US"),
        ("Drug Discovery World", "https://www.ddw-online.com/", None, "EU"),
    ],
    "papier i opakowania": [
        ("Packaging World", "https://www.packworld.com/", None, "US"),
        ("Packaging Europe", "https://packagingeurope.com/", None, "EU"),
        ("Packaging Insights", "https://www.packaginginsights.com/", None, "EU"),
        ("Packaging Gateway", "https://www.packaging-gateway.com/", None, "EU"),
        ("Packaging News", "https://www.packagingnews.co.uk/", None, "EU"),
        ("PaperAge", "https://www.paperage.com/", None, "US"),
        ("Paper Advance", "https://www.paperadvance.com/", None, "świat"),
        ("Pulp & Paper News", "https://www.pulpapernews.com/", None, "EU"),
        ("Pulp & Paper Canada", "https://www.pulpandpapercanada.com/", None, "US"),
        ("Lesprom", "https://www.lesprom.com/en/", None, "EU"),
    ],
    "dom, meble i AGD": [
        ("Home News Now", "https://homenewsnow.com/", None, "US"),
        ("Furniture Today", "https://www.furnituretoday.com/", None, "US"),
        ("Business of Home", "https://businessofhome.com/", None, "US"),
        ("Woodworking Network", "https://www.woodworkingnetwork.com/", None, "US"),
        ("Hardware Retailing", "https://www.hardwareretailing.com/", None, "US"),
        ("Remodeling", "https://www.remodeling.hw.net/", None, "US"),
        ("Furniture News", "https://www.furniturenews.net/", None, "EU"),
        ("DIY Week", "https://www.diyweek.net/", None, "EU"),
    ],
    "moda i tekstylia": [
        ("Sourcing Journal", "https://sourcingjournal.com/", None, "US"),
        ("Just Style", "https://www.just-style.com/", None, "EU"),
        ("Fibre2Fashion", "https://www.fibre2fashion.com/", None, "świat"),
        ("Textile World", "https://www.textileworld.com/", None, "US"),
        ("Innovation in Textiles", "https://www.innovationintextiles.com/", None, "EU"),
        ("Ecotextile News", "https://www.ecotextile.com/", None, "EU"),
        ("Footwear News", "https://footwearnews.com/", None, "US"),
        ("Glossy", "https://www.glossy.co/", None, "US"),
        ("Apparel Resources", "https://apparelresources.com/", None, "świat"),
    ],
    "rolnictwo i agrochemia": [
        ("AgWeb", "https://www.agweb.com/", None, "US"),
        ("Farm Progress", "https://www.farmprogress.com/", None, "US"),
        ("Agri-Pulse", "https://www.agri-pulse.com/", None, "US"),
        ("AgriBusiness Global", "https://www.agribusinessglobal.com/", None, "świat"),
        ("AgFunderNews", "https://agfundernews.com/", None, "świat"),
        ("World Grain", "https://www.world-grain.com/", None, "świat"),
        ("Agriland", "https://www.agriland.ie/", None, "EU"),
        ("Farmers Weekly", "https://www.fwi.co.uk/", None, "EU"),
        ("FreshPlaza", "https://www.freshplaza.com/", None, "EU"),
    ],
    "hazard i zakłady": [
        ("SBC News", "https://sbcnews.co.uk/", None, "EU"),
        ("iGaming Business", "https://igamingbusiness.com/", None, "EU"),
        ("Gambling Insider", "https://www.gamblinginsider.com/", None, "EU"),
        ("Casino.org – wiadomości", "https://www.casino.org/news/", None, "US"),
        ("Legal Sports Report", "https://www.legalsportsreport.com/", None, "US"),
        ("Global Gaming Business", "https://ggbnews.com/", None, "US"),
        ("Yogonet", "https://www.yogonet.com/international/", None, "świat"),
        ("Gambling News", "https://www.gamblingnews.com/", None, "świat"),
    ],
    # ---------- sekcje istniejące z 1–3 portalami ----------
    "wyroby medyczne": [
        ("MassDevice", "https://www.massdevice.com/", None, "US"),
        ("Medical Design & Outsourcing", "https://www.medicaldesignandoutsourcing.com/", None, "US"),
        ("MD+DI", "https://www.mddionline.com/", None, "US"),
        ("Medical Device Network", "https://www.medicaldevice-network.com/", None, "EU"),
        ("Medical Product Outsourcing", "https://www.mpo-mag.com/", None, "US"),
        ("Medgadget", "https://www.medgadget.com/", None, "US"),
        ("MedCity News", "https://medcitynews.com/", None, "US"),
        ("Medical Plastics News", "https://www.medicalplasticsnews.com/", None, "EU"),
    ],
    "górnictwo i metale": [
        ("Mining Weekly – Europa", "https://www.miningweekly.com/", "https://www.miningweekly.com/page/europe/feed", "EU"),
        ("Mining Technology", "https://www.mining-technology.com/", None, "EU"),
        ("Kitco News", "https://www.kitco.com/news/", None, "US"),
        ("International Mining", "https://im-mining.com/", None, "EU"),
        ("Mining Magazine", "https://www.miningmagazine.com/", None, "EU"),
        ("Australian Mining", "https://www.australianmining.com.au/", None, "świat"),
        ("Investing News Network – zasoby", "https://investingnews.com/", None, "US"),
        ("MetalMiner", "https://agmetalminer.com/", None, "US"),
        ("GMK Center (stal)", "https://gmk.center/en/", None, "EU"),
        ("Eurometal", "https://eurometal.net/", None, "EU"),
        ("SteelOrbis", "https://www.steelorbis.com/", None, "świat"),
        ("Aluminium Insider", "https://aluminiuminsider.com/", None, "świat"),
    ],
    "chemia i materiały": [
        ("C&EN", "https://cen.acs.org/", None, "US"),
        ("CHEManager International", "https://chemanager-online.com/en/", None, "EU"),
        ("Chemical Processing", "https://www.chemicalprocessing.com/", None, "US"),
        ("Specialty Chemicals Magazine", "https://www.specchemonline.com/", None, "EU"),
        ("Chemical Industry Digest", "https://chemindigest.com/", None, "świat"),
        ("Coatings World", "https://www.coatingsworld.com/", None, "US"),
        ("Plastics News Europe", "https://www.plasticsnewseurope.com/", None, "EU"),
        ("European Coatings", "https://www.european-coatings.com/", None, "EU"),
    ],
    "nieruchomości (REIT)": [
        ("The Real Deal", "https://therealdeal.com/", None, "US"),
        ("Connect CRE", "https://www.connectcre.com/", None, "US"),
        ("Nareit – REIT.com", "https://www.reit.com/news", None, "US"),
        ("Commercial Property Executive", "https://www.commercialsearch.com/news/", None, "US"),
        ("Multi-Housing News", "https://www.multihousingnews.com/", None, "US"),
        ("IPE Real Assets (z PropertyEU)", "https://realassets.ipe.com/", None, "EU"),
        ("Property Industry Eye", "https://propertyindustryeye.com/", None, "EU"),
        ("Mingtiandi", "https://www.mingtiandi.com/", None, "świat"),
    ],
    "banki i płatności": [
        ("PYMNTS", "https://www.pymnts.com/", None, "US"),
        ("The Paypers", "https://thepaypers.com/", None, "EU"),
        ("The Financial Brand", "https://thefinancialbrand.com/", None, "US"),
        ("Bank Automation News", "https://bankautomationnews.com/", None, "US"),
        ("Fintech Futures", "https://www.fintechfutures.com/", None, "EU"),
        ("FF News", "https://ffnews.com/", None, "EU"),
        ("Sifted – fintech", "https://sifted.eu/", "https://sifted.eu/sector/fintech/feed", "EU"),
        ("Banking Exchange", "https://www.bankingexchange.com/", None, "US"),
        ("EBA (Europejski Urząd Nadzoru Bankowego) – komunikaty", "https://www.eba.europa.eu/", None, "EU"),
        ("EBC – nadzór bankowy", "https://www.bankingsupervision.europa.eu/", "https://www.bankingsupervision.europa.eu/rss/press.html", "EU"),
    ],
    "żywność i dobra codziennego użytku": [
        ("Food Business News", "https://www.foodbusinessnews.net/", None, "US"),
        ("Just Food", "https://www.just-food.com/", None, "EU"),
        ("Just Drinks", "https://www.just-drinks.com/", None, "EU"),
        ("Supermarket News", "https://www.supermarketnews.com/", None, "US"),
        ("Progressive Grocer", "https://progressivegrocer.com/", None, "US"),
        ("Grocery Gazette", "https://www.grocerygazette.co.uk/", None, "EU"),
        ("The Grocer", "https://www.thegrocer.co.uk/", "https://www.thegrocer.co.uk/34272.rss", "EU"),
        ("ESM – European Supermarket Magazine", "https://www.esmmagazine.com/", None, "EU"),
        ("The Drinks Business", "https://www.thedrinksbusiness.com/", None, "EU"),
        ("The Spirits Business", "https://www.thespiritsbusiness.com/", None, "EU"),
        ("Brewbound", "https://www.brewbound.com/", None, "US"),
        ("Beverage Industry", "https://www.bevindustry.com/", "https://www.bevindustry.com/rss/16", "US"),
        ("Food Manufacture", "https://www.foodmanufacture.co.uk/", None, "EU"),
        ("Confectionery News", "https://www.confectionerynews.com/", None, "EU"),
        ("Tobacco Reporter", "https://tobaccoreporter.com/", None, "świat"),
        ("Cosmetics Business", "https://cosmeticsbusiness.com/", None, "EU"),
        ("Happi (Household & Personal Products)", "https://www.happi.com/", None, "US"),
        ("Global Cosmetic Industry", "https://www.gcimagazine.com/", None, "US"),
    ],
    "ubezpieczenia": [
        ("Insurance Business", "https://www.insurancebusinessmag.com/us/", None, "US"),
        ("Carrier Management", "https://www.carriermanagement.com/", None, "US"),
        ("PropertyCasualty360", "https://www.propertycasualty360.com/", None, "US"),
        ("InsuranceNewsNet", "https://insurancenewsnet.com/", None, "US"),
        ("ThinkAdvisor", "https://www.thinkadvisor.com/", None, "US"),
        ("Insurance Times", "https://www.insurancetimes.co.uk/", None, "EU"),
        ("Insurance Post", "https://www.postonline.co.uk/", None, "EU"),
        ("Insurance ERM", "https://www.insuranceerm.com/", None, "EU"),
        ("Coverager", "https://coverager.com/", None, "świat"),
    ],
    "zarządzanie aktywami i kryptowaluty": [
        ("Funds Europe", "https://funds-europe.com/", None, "EU"),
        ("ETF Stream", "https://www.etfstream.com/", None, "EU"),
        ("Investment Week", "https://www.investmentweek.co.uk/", None, "EU"),
        ("IPE", "https://www.ipe.com/", None, "EU"),
        ("ETF.com", "https://www.etf.com/", None, "US"),
        ("Institutional Investor", "https://www.institutionalinvestor.com/", None, "US"),
        ("Hedgeweek", "https://www.hedgeweek.com/", None, "EU"),
        ("PE Hub", "https://www.pehub.com/", None, "US"),
        ("WealthManagement.com", "https://www.wealthmanagement.com/", None, "US"),
        ("CoinDesk", "https://www.coindesk.com/", "https://www.coindesk.com/arc/outboundfeeds/rss/", "świat"),
        ("Decrypt", "https://decrypt.co/", None, "świat"),
        ("Cointelegraph", "https://cointelegraph.com/", "https://cointelegraph.com/rss", "świat"),
    ],
    "edukacja": [
        ("K-12 Dive", "https://www.k12dive.com/", "https://www.k12dive.com" + D, "US"),
        ("Higher Ed Dive", "https://www.highereddive.com/", "https://www.highereddive.com" + D, "US"),
        ("Inside Higher Ed", "https://www.insidehighered.com/", None, "US"),
        ("University World News", "https://www.universityworldnews.com/", None, "świat"),
        ("FE Week", "https://feweek.co.uk/", None, "EU"),
        ("Schools Week", "https://schoolsweek.co.uk/", None, "EU"),
        ("eSchool News", "https://www.eschoolnews.com/", None, "US"),
        ("Campus Technology", "https://campustechnology.com/", None, "US"),
    ],
    # ---------- sekcje z portalami głównie z USA: uzupełnienie europejskie ----------
    "energetyka i uran": [
        ("Renewables Now", "https://renewablesnow.com/", None, "EU"),
        ("pv magazine", "https://www.pv-magazine.com/", "https://www.pv-magazine.com/feed/", "EU"),
        ("Clean Energy Wire", "https://www.cleanenergywire.org/", None, "EU"),
        ("Energy Monitor", "https://www.energymonitor.ai/", None, "EU"),
        ("Current±", "https://www.current-news.co.uk/", None, "EU"),
        ("Energy-Storage.news", "https://www.energy-storage.news/", None, "świat"),
        ("Solar Power Portal", "https://www.solarpowerportal.co.uk/", None, "EU"),
        ("reNEWS", "https://renews.biz/", None, "EU"),
        ("Offshore Wind Biz", "https://www.offshorewind.biz/", None, "EU"),
        ("PV Tech", "https://www.pv-tech.org/", None, "świat"),
        ("H2 View", "https://www.h2-view.com/", None, "świat"),
        ("Euractiv – energia", "https://www.euractiv.com/sections/energy-environment/", None, "EU"),
    ],
    "ropa i gaz": [
        ("Offshore Technology", "https://www.offshore-technology.com/", None, "EU"),
        ("Energy Voice", "https://www.energyvoice.com/", None, "EU"),
        ("Oil & Gas Journal", "https://www.ogj.com/", None, "US"),
        ("World Oil", "https://www.worldoil.com/", None, "US"),
        ("Hart Energy", "https://www.hartenergy.com/", None, "US"),
        ("Offshore Magazine", "https://www.offshore-mag.com/", None, "US"),
        ("LNG Prime", "https://lngprime.com/", None, "świat"),
        ("Natural Gas World", "https://www.naturalgasworld.com/", None, "EU"),
    ],
    "motoryzacja i pojazdy elektryczne": [
        ("Just Auto", "https://www.just-auto.com/", None, "EU"),
        ("Autovista24", "https://autovista24.autovistagroup.com/", None, "EU"),
        ("Automotive World", "https://www.automotiveworld.com/", None, "świat"),
        ("Automotive Logistics", "https://www.automotivelogistics.media/", None, "EU"),
        ("Car Dealer Magazine", "https://cardealermagazine.co.uk/", None, "EU"),
        ("AM-online", "https://www.am-online.com/", None, "EU"),
        ("Fleet News", "https://www.fleetnews.co.uk/", None, "EU"),
        ("CBT News", "https://www.cbtnews.com/", None, "US"),
        ("Tire Business", "https://www.tirebusiness.com/", None, "US"),
        ("RV PRO", "https://rv-pro.com/", None, "US"),
        ("The Driven", "https://thedriven.io/", None, "świat"),
    ],
    "transport i logistyka": [
        ("Railway Gazette", "https://www.railwaygazette.com/", None, "EU"),
        ("Railway Technology", "https://www.railway-technology.com/", None, "EU"),
        ("Railway Age", "https://www.railwayage.com/", None, "US"),
        ("Progressive Railroading", "https://www.progressiverailroading.com/", None, "US"),
        ("AeroTime", "https://www.aerotime.aero/", None, "EU"),
        ("Leeham News", "https://leehamnews.com/", "https://leehamnews.com/feed/", "US"),
        ("ch-aviation – bezpłatne", "https://www.ch-aviation.com/", "https://www.ch-aviation.com/news/free/full/feed", "EU"),
        ("Airport Technology", "https://www.airport-technology.com/", None, "EU"),
        ("Air Cargo News", "https://www.aircargonews.net/", None, "EU"),
        ("gCaptain", "https://gcaptain.com/", None, "US"),
        ("Hellenic Shipping News", "https://www.hellenicshippingnews.com/", None, "EU"),
        ("Container News", "https://container-news.com/", None, "EU"),
        ("Seatrade Maritime", "https://www.seatrade-maritime.com/", None, "EU"),
        ("The Maritime Executive", "https://maritime-executive.com/", None, "US"),
        ("Riviera Maritime Media", "https://www.rivieramm.com/", None, "EU"),
        ("Ship Technology", "https://www.ship-technology.com/", None, "EU"),
        ("Port Technology", "https://www.porttechnology.org/", None, "EU"),
        ("Transport Topics", "https://www.ttnews.com/", None, "US"),
        ("Logistics Manager", "https://www.logisticsmanager.com/", None, "EU"),
        ("Logistics Business", "https://www.logisticsbusiness.com/", None, "EU"),
    ],
    "lotnictwo i obronność": [
        ("EDR Magazine (European Defence Review)", "https://www.edrmagazine.eu/", "https://www.edrmagazine.eu/feed", "EU"),
        ("European Security & Defence", "https://euro-sd.com/", "https://euro-sd.com/feed/", "EU"),
        ("Defence Industry Europe", "https://defence-industry.eu/", None, "EU"),
        ("Naval News", "https://www.navalnews.com/", None, "EU"),
        ("Army Recognition", "https://www.armyrecognition.com/", None, "EU"),
        ("The Defense Post", "https://thedefensepost.com/", None, "świat"),
        ("UK Defence Journal", "https://ukdefencejournal.org.uk/", None, "EU"),
        ("Aviation International News", "https://www.ainonline.com/", None, "US"),
        ("European Spaceflight", "https://europeanspaceflight.com/", None, "EU"),
        ("Aerospace Manufacturing and Design", "https://www.aerospacemanufacturinganddesign.com/", None, "US"),
    ],
    "media i telekomunikacja": [
        ("Light Reading", "https://www.lightreading.com/", None, "świat"),
        ("TelecomTV", "https://www.telecomtv.com/", None, "EU"),
        ("Fierce Network", "https://www.fierce-network.com/", None, "US"),
        ("RCR Wireless News", "https://www.rcrwireless.com/", None, "US"),
        ("Total Telecom", "https://totaltele.com/", None, "EU"),
        ("Capacity Media", "https://www.capacitymedia.com/", None, "EU"),
        ("Developing Telecoms", "https://developingtelecoms.com/", None, "świat"),
        ("Broadband TV News", "https://www.broadbandtvnews.com/", None, "EU"),
        ("Advanced Television", "https://advanced-television.com/", None, "EU"),
        ("Variety", "https://variety.com/", None, "US"),
        ("TheWrap", "https://www.thewrap.com/", None, "US"),
        ("IndieWire", "https://www.indiewire.com/", None, "US"),
        ("Press Gazette", "https://pressgazette.co.uk/", None, "EU"),
        ("MediaPost", "https://www.mediapost.com/", None, "US"),
        ("The Drum", "https://www.thedrum.com/", None, "EU"),
        ("AdExchanger", "https://www.adexchanger.com/", None, "US"),
        ("Campaign", "https://www.campaignlive.co.uk/", None, "EU"),
        ("Digital TV Europe", "https://www.digitaltveurope.com/", None, "EU"),
        ("Publishers Weekly", "https://www.publishersweekly.com/", None, "US"),
        ("Radio World", "https://www.radioworld.com/", None, "US"),
    ],
    "gry wideo": [
        ("PocketGamer.biz", "https://www.pocketgamer.biz/", None, "EU"),
        ("Mobilegamer.biz", "https://mobilegamer.biz/", None, "EU"),
        ("Insider Gaming", "https://insider-gaming.com/", None, "świat"),
        ("Esports Insider", "https://esportsinsider.com/", None, "EU"),
    ],
    "hotele, podróże i rozrywka": [
        ("PhocusWire", "https://www.phocuswire.com/", None, "świat"),
        ("Travel Weekly", "https://www.travelweekly.com/", None, "US"),
        ("TTG", "https://www.ttgmedia.com/", None, "EU"),
        ("Hospitality Net", "https://www.hospitalitynet.org/", None, "EU"),
        ("Hotel Management", "https://www.hotelmanagement.net/", None, "US"),
        ("Breaking Travel News", "https://www.breakingtravelnews.com/", None, "EU"),
        ("Business Travel News", "https://www.businesstravelnews.com/", None, "US"),
        ("Cruise Industry News", "https://cruiseindustrynews.com/", None, "świat"),
        ("Seatrade Cruise News", "https://www.seatrade-cruise.com/", None, "świat"),
        ("Nation's Restaurant News", "https://www.nrn.com/", None, "US"),
        ("QSR Magazine", "https://www.qsrmagazine.com/", None, "US"),
        ("Restaurant Business", "https://www.restaurantbusinessonline.com/", None, "US"),
        ("Big Hospitality", "https://www.bighospitality.co.uk/", None, "EU"),
        ("Blooloop", "https://blooloop.com/", None, "świat"),
        ("Athletech News", "https://athletechnews.com/", None, "US"),
    ],
    "handel detaliczny i e-commerce": [
        ("Retail Gazette", "https://www.retailgazette.co.uk/", None, "EU"),
        ("RetailDetail EU", "https://www.retaildetail.eu/", None, "EU"),
        ("Chain Store Age", "https://chainstoreage.com/", None, "US"),
        ("Retail TouchPoints", "https://www.retailtouchpoints.com/", None, "US"),
        ("Internet Retailing", "https://internetretailing.net/", None, "EU"),
        ("Ecommerce News Europe", "https://ecommercenews.eu/", None, "EU"),
        ("Digital Commerce 360", "https://www.digitalcommerce360.com/", None, "US"),
        ("Convenience Store News", "https://csnews.com/", None, "US"),
        ("Drug Store News", "https://drugstorenews.com/", None, "US"),
        ("Practical Ecommerce", "https://www.practicalecommerce.com/", None, "US"),
    ],
    "dobra luksusowe": [
        ("Jing Daily", "https://jingdaily.com/", None, "świat"),
        ("National Jeweler", "https://www.nationaljeweler.com/", None, "US"),
        ("JCK", "https://www.jckonline.com/", None, "US"),
        ("Rapaport", "https://rapaport.com/", None, "świat"),
        ("Professional Jeweller", "https://www.professionaljeweller.com/", None, "EU"),
    ],
    "farmacja i ochrona zdrowia": [
        ("Fierce Pharma", "https://www.fiercepharma.com/", None, "US"),
        ("Fierce Biotech", "https://www.fiercebiotech.com/", None, "US"),
        ("Labiotech.eu", "https://www.labiotech.eu/", None, "EU"),
        ("European Pharmaceutical Review", "https://www.europeanpharmaceuticalreview.com/", None, "EU"),
        ("Pharmaceutical Technology", "https://www.pharmaceutical-technology.com/", None, "EU"),
        ("pharmaphorum", "https://pharmaphorum.com/", None, "EU"),
        ("PharmaVoice", "https://www.pharmavoice.com/", "https://www.pharmavoice.com" + D, "US"),
        ("Outsourcing-Pharma", "https://www.outsourcing-pharma.com/", None, "EU"),
        ("BioPharma-Reporter", "https://www.biopharma-reporter.com/", None, "EU"),
        ("Becker's Hospital Review", "https://www.beckershospitalreview.com/", None, "US"),
        ("Managed Healthcare Executive", "https://www.managedhealthcareexecutive.com/", None, "US"),
        ("Healthcare IT News", "https://www.healthcareitnews.com/", None, "US"),
        ("Digital Health (UK)", "https://www.digitalhealth.net/", None, "EU"),
        ("Pharmacy Times", "https://www.pharmacytimes.com/", None, "US"),
        ("The Pharmaceutical Journal", "https://pharmaceutical-journal.com/", None, "EU"),
    ],
    "oprogramowanie, AI, chmura": [
        ("The Register", "https://www.theregister.com/", "https://www.theregister.com/headlines.atom", "EU"),
        ("Tech.eu", "https://tech.eu/", "https://tech.eu/feed/", "EU"),
        ("Sifted", "https://sifted.eu/", None, "EU"),
        ("Silicon Republic", "https://www.siliconrepublic.com/", None, "EU"),
        ("ComputerWeekly", "https://www.computerweekly.com/", None, "EU"),
        ("Techzine Europe", "https://www.techzine.eu/", None, "EU"),
        ("EU-Startups", "https://www.eu-startups.com/", None, "EU"),
        ("UKTN", "https://www.uktech.news/", None, "EU"),
        ("CIO Dive", "https://www.ciodive.com/", "https://www.ciodive.com" + D, "US"),
        ("InfoQ", "https://www.infoq.com/", None, "świat"),
        ("The New Stack", "https://thenewstack.io/", None, "US"),
        ("SDxCentral", "https://www.sdxcentral.com/", None, "US"),
        ("Search Engine Land", "https://searchengineland.com/", None, "US"),
        ("Social Media Today", "https://www.socialmediatoday.com/", "https://www.socialmediatoday.com" + D, "US"),
    ],
    "półprzewodniki": [
        ("eeNews Europe", "https://www.eenewseurope.com/", None, "EU"),
        ("Semiconductor Today", "https://www.semiconductor-today.com/", None, "EU"),
        ("SemiWiki", "https://semiwiki.com/", None, "świat"),
        ("Silicon Semiconductor", "https://siliconsemiconductor.net/", None, "EU"),
        ("Electronics360", "https://electronics360.globalspec.com/", None, "US"),
    ],
    "przemysł i dystrybucja": [
        ("Automation World", "https://www.automationworld.com/", None, "US"),
        ("Control Engineering", "https://www.controleng.com/", None, "US"),
        ("Industrial Distribution", "https://www.inddist.com/", None, "US"),
        ("The Engineer", "https://www.theengineer.co.uk/", None, "EU"),
        ("Engineering.com", "https://www.engineering.com/", None, "świat"),
        ("The Robot Report", "https://www.therobotreport.com/", None, "US"),
        ("Assembly Magazine", "https://www.assemblymag.com/", None, "US"),
        ("SecurityInfoWatch", "https://www.securityinfowatch.com/", None, "US"),
        ("IFSEC Global", "https://www.ifsecglobal.com/", None, "EU"),
        ("Security Systems News", "https://www.securitysystemsnews.com/", None, "US"),
        ("Process Engineering", "https://www.processengineering.co.uk/", None, "EU"),
    ],
    "cyberbezpieczeństwo": [
        ("Infosecurity Magazine", "https://www.infosecurity-magazine.com/", None, "EU"),
        ("SC Media", "https://www.scworld.com/", None, "US"),
        ("Help Net Security", "https://www.helpnetsecurity.com/", None, "EU"),
        ("CSO Online", "https://www.csoonline.com/", None, "US"),
    ],
}


SCIEZKI = ("feed/", "feed", "rss", "rss/", "rss.xml", "feed.xml", "atom.xml", "index.rss", "rss/news", "news/feed/",
           "feeds/all.rss.xml", "rss/all")


def sciezka_kanalu(strona: str) -> str | None:
    """Pierwsza typowa ścieżka, pod którą jest kanał z wpisami (zwykłe zapytanie, bez obchodzenia blokad)."""
    baza = strona if strona.endswith("/") else strona + "/"
    u = urlsplit(baza)
    with httpx.Client(headers=PRZEGLADARKA, follow_redirects=True, timeout=15) as k:
        rp = RobotFileParser()
        try:
            r = k.get(f"{u.scheme}://{u.netloc}/robots.txt")
            rp.parse(r.text.splitlines() if r.status_code < 400 else [])
        except httpx.HTTPError:
            return None
        for s in SCIEZKI:
            try:
                if not rp.can_fetch("*", baza + s):  # D35: ścieżki zakazanej w robots.txt nie otwieramy
                    continue
                r = k.get(baza + s)
            except httpx.HTTPError:
                continue
            if r.status_code == 200 and feedparser.parse(r.content).entries:
                return str(r.url)
    return None


def main(kandydaci: dict = KANDYDACI, folder: str = "p19"):
    """Kandydaci {sekcja: [(serwis, strona, kanał albo None, region)]} -> dane/{folder}/wynik.json i tabela na ekranie."""
    db = sqlite3.connect(DANE / "skaner.db")
    znane = {urlsplit(a).netloc.lower().removeprefix("www.") for (a,) in db.execute("SELECT adres FROM serwisy")}
    zadania, pominiete, widziane = [], [], set()
    for sekcja, lista in kandydaci.items():
        for nazwa, strona, kanal, region in lista:
            h = urlsplit(strona).netloc.lower().removeprefix("www.")
            if h in znane or h in widziane:
                pominiete.append((sekcja, nazwa, "już w bazie" if h in znane else "powtórka"))
                continue
            widziane.add(h)
            zadania.append((sekcja, nazwa, strona, kanal, region))
    start = time.time()
    with ThreadPoolExecutor(16) as pula:
        wyniki = list(pula.map(lambda z: {**zmierz(z[0], z[1], z[2], z[3], None), "strona": z[2], "region": z[4]}, zadania))
        # druga próba: strona nie ogłasza kanału w <link rel="alternate"> – typowe ścieżki kanałów
        bez = [i for i, w in enumerate(wyniki) if w["blad"] == "brak RSS na stronie"]
        for i, kanal in zip(bez, pula.map(lambda i: sciezka_kanalu(wyniki[i]["strona"]), bez)):
            if kanal:
                w = wyniki[i]
                wyniki[i] = {**zmierz(w["sekcja"], w["nazwa"], w["strona"], kanal, None), "strona": w["strona"],
                             "region": w["region"], "sciezka": True}
    (DANE / folder).mkdir(exist_ok=True)
    (DANE / folder / "wynik.json").write_text(json.dumps({"wyniki": wyniki, "pominiete": pominiete}, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
    print("| Sekcja | Serwis | Region | Kanał | Wpisów | Najnowszy (h) | robots.txt | Uwagi |")
    print("|---|---|---|---|---|---|---|---|")
    for w in wyniki:
        print(f"| {w['sekcja']} | {w['nazwa']} | {w['region']} | {w['kanal'] or '–'} | {w['ile']} | "
              f"{w['najnowszy_h'] if w['najnowszy_h'] is not None else '–'} | {w['robots']} | {w['blad'] or 'OK'} |")
    ok = [w for w in wyniki if not w["blad"] and w["robots"] == "tak" and w["najnowszy_h"] is not None and w["najnowszy_h"] < 30 * 24]
    print(f"\nKandydatów {len(wyniki)} (pominięte: {len(pominiete)}); kanał działa, świeży < 30 dni, robots.txt pozwala: {len(ok)}; "
          f"czas {time.time() - start:.0f} s.")


if __name__ == "__main__":
    main()
