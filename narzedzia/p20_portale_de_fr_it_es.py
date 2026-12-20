"""P20: prasa branżowa po niemiecku, francusku, włosku i hiszpańsku dla sekcji portali branżowych (ograniczenie P19:
tylko serwisy anglojęzyczne; użytkownik zaakceptował pomiar 2026-12-11).

Kandydaci: znane tytuły prasy branżowej z Niemiec, Austrii i Szwajcarii (DE), Francji (FR), Włoch (IT), Hiszpanii
i Ameryki Łacińskiej (ES) – region to język serwisu – i wyszukiwanie w sieci (2026-12-11). Serwisy w całości płatne
pominięte. Metoda jak P19 (`p19_portale_us_eu.main`): kanał RSS (autodiscovery, potem typowe ścieżki, gdy robots.txt
pozwala), liczba wpisów, najnowszy wpis, robots.txt; 403 i ochrona przed robotami nie są obchodzone (D35). Serwisy już
w bazie źródeł (ten sam host) pomijane. Do serwisów wychodzą tylko zapytania o stronę główną, kanał i robots.txt.

Część 2 (`tresc`): czy skaner czyta treść artykułów z portali, które przechodzą – 3 najnowsze wpisy z kanału przez
`zrodla.tresc` jak w analizie treści (robots.txt, bez obchodzenia blokad). Sprawdza, które serwisy mają treść płatną
(D50: płatny = pomijany całkowicie).

Użycie:  .venv\\Scripts\\python.exe -m narzedzia.p20_portale_de_fr_it_es [tresc]
Wynik: dane/p20/wynik.json (część 2: dane/p20/tresc.json) i tabela na ekranie.
"""
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import feedparser
import httpx

from narzedzia.p19_portale_us_eu import DANE, main
from zrodla import tresc
from zrodla.wiadomosci import PRZEGLADARKA, tylko_publiczne

# sekcja -> [(serwis, strona, kanał RSS albo None = autodiscovery, język: DE / FR / IT / ES)]
KANDYDACI = {
    "półprzewodniki": [
        ("Elektroniknet", "https://www.elektroniknet.de/", None, "DE"),
        ("Elektronikpraxis", "https://www.elektronikpraxis.de/", None, "DE"),
        ("L'Embarqué", "https://www.lembarque.com/", None, "FR"),
        ("Electronique Eco", "https://www.electronique-eco.fr/", None, "FR"),
        ("Elettronica News", "https://www.elettronicanews.it/", None, "IT"),
        ("Elettronica Plus", "https://elettronica-plus.it/", None, "IT"),
        ("Revista Española de Electrónica", "https://www.redeweb.com/", None, "ES"),
    ],
    "oprogramowanie, AI, chmura": [
        ("heise online", "https://www.heise.de/", None, "DE"),
        ("Golem.de", "https://www.golem.de/", None, "DE"),
        ("t3n", "https://t3n.de/", None, "DE"),
        ("Computerwoche", "https://www.computerwoche.de/", None, "DE"),
        ("LeMagIT", "https://www.lemagit.fr/", None, "FR"),
        ("ZDNet France", "https://www.zdnet.fr/", None, "FR"),
        ("Silicon.fr", "https://www.silicon.fr/", None, "FR"),
        ("L'Usine Digitale", "https://www.usine-digitale.fr/", None, "FR"),
        ("ZeroUno", "https://www.zerounoweb.it/", None, "IT"),
        ("Data Manager", "https://www.datamanager.it/", None, "IT"),
        ("Computing España", "https://www.computing.es/", None, "ES"),
        ("Silicon España", "https://www.silicon.es/", None, "ES"),
    ],
    "cyberbezpieczeństwo": [
        ("Security-Insider", "https://www.security-insider.de/", None, "DE"),
        ("ZATAZ", "https://www.zataz.com/", None, "FR"),
        ("Red Hot Cyber", "https://www.redhotcyber.com/", None, "IT"),
        ("Cybersecurity360", "https://www.cybersecurity360.it/", None, "IT"),
        ("Una al día (Hispasec)", "https://unaaldia.hispasec.com/", None, "ES"),
        ("Red Seguridad", "https://www.redseguridad.com/", None, "ES"),
    ],
    "elektronika użytkowa": [
        ("ComputerBase", "https://www.computerbase.de/", None, "DE"),
        ("Caschys Blog", "https://stadt-bremerhaven.de/", None, "DE"),
        ("Les Numériques", "https://www.lesnumeriques.com/", None, "FR"),
        ("Frandroid", "https://www.frandroid.com/", None, "FR"),
        ("HDblog", "https://www.hdblog.it/", None, "IT"),
        ("Xataka", "https://www.xataka.com/", None, "ES"),
    ],
    "media i telekomunikacja": [
        ("DWDL.de", "https://www.dwdl.de/", None, "DE"),
        ("Meedia", "https://meedia.de/", None, "DE"),
        ("Teltarif", "https://www.teltarif.de/", None, "DE"),
        ("Stratégies", "https://www.strategies.fr/", None, "FR"),
        ("CB News", "https://www.cbnews.fr/", None, "FR"),
        ("DegroupNews", "https://www.degroupnews.com/", None, "FR"),
        ("Prima Comunicazione", "https://www.primaonline.it/", None, "IT"),
        ("Key4biz", "https://www.key4biz.it/", None, "IT"),
        ("Corriere Comunicazioni", "https://www.corrierecomunicazioni.it/", None, "IT"),
        ("Redes&Telecom", "https://www.redestelecom.es/", None, "ES"),
        ("PR Noticias", "https://www.prnoticias.com/", None, "ES"),
        ("Dircomfidencial", "https://www.dircomfidencial.com/", None, "ES"),
    ],
    "gry wideo": [
        ("GamesWirtschaft", "https://www.gameswirtschaft.de/", None, "DE"),
        ("AFJV", "https://www.afjv.com/", None, "FR"),
        ("Multiplayer.it", "https://multiplayer.it/", None, "IT"),
        ("3DJuegos", "https://www.3djuegos.com/", None, "ES"),
    ],
    "hotele, podróże i rozrywka": [
        ("fvw", "https://www.fvw.de/", None, "DE"),
        ("AHGZ", "https://www.ahgz.de/", None, "DE"),
        ("Tophotel", "https://www.tophotel.de/", None, "DE"),
        ("TourMaG", "https://www.tourmag.com/", None, "FR"),
        ("L'Echo Touristique", "https://www.lechotouristique.com/", None, "FR"),
        ("Hospitality ON", "https://hospitality-on.com/", None, "FR"),
        ("Travel Quotidiano", "https://www.travelquotidiano.com/", None, "IT"),
        ("TTG Italia", "https://www.ttgitalia.com/", None, "IT"),
        ("Hosteltur", "https://www.hosteltur.com/", None, "ES"),
        ("Preferente", "https://www.preferente.com/", None, "ES"),
        ("Tourinews", "https://www.tourinews.es/", None, "ES"),
    ],
    "transport i logistyka": [
        ("DVZ", "https://www.dvz.de/", None, "DE"),
        ("VerkehrsRundschau", "https://www.verkehrsrundschau.de/", None, "DE"),
        ("Logistik heute", "https://logistik-heute.de/", None, "DE"),
        ("Eurailpress", "https://www.eurailpress.de/", None, "DE"),
        ("Journal de la Marine Marchande", "https://www.journalmarinemarchande.eu/", None, "FR"),
        ("Voxlog", "https://www.voxlog.fr/", None, "FR"),
        ("Supply Chain Magazine", "https://www.supplychainmagazine.fr/", None, "FR"),
        ("Ville, Rail & Transports", "https://www.ville-rail-transports.com/", None, "FR"),
        ("Trasporto Europa", "https://www.trasportoeuropa.it/", None, "IT"),
        ("Shipping Italy", "https://www.shippingitaly.it/", None, "IT"),
        ("Ferrovie.info", "https://www.ferrovie.info/", None, "IT"),
        ("Cadena de Suministro", "https://www.cadenadesuministro.es/", None, "ES"),
        ("Diario del Puerto", "https://www.diariodelpuerto.com/", None, "ES"),
        ("Vía Libre", "https://www.vialibre-ffe.com/", None, "ES"),
    ],
    "lotnictwo i obronność": [
        ("aero.de", "https://www.aero.de/", None, "DE"),
        ("airliners.de", "https://www.airliners.de/", None, "DE"),
        ("Europäische Sicherheit & Technik", "https://esut.de/", None, "DE"),
        ("hartpunkt", "https://www.hartpunkt.de/", None, "DE"),
        ("Air & Cosmos", "https://air-cosmos.com/", None, "FR"),
        ("Air Journal", "https://www.air-journal.fr/", None, "FR"),
        ("Zone Militaire (Opex360)", "https://www.opex360.com/", None, "FR"),
        ("Meta-Defense", "https://meta-defense.fr/", None, "FR"),
        ("Analisi Difesa", "https://www.analisidifesa.it/", None, "IT"),
        ("Aviation Report", "https://www.aviation-report.com/", None, "IT"),
        ("Infodefensa", "https://www.infodefensa.com/", None, "ES"),
        ("Defensa.com", "https://www.defensa.com/", None, "ES"),
        ("Aviacionline", "https://www.aviacionline.com/", None, "ES"),
    ],
    "motoryzacja i pojazdy elektryczne": [
        ("Automobilwoche", "https://www.automobilwoche.de/", None, "DE"),
        ("Automobil Industrie", "https://www.automobil-industrie.vogel.de/", None, "DE"),
        ("electrive.net", "https://www.electrive.net/", None, "DE"),
        ("kfz-betrieb", "https://www.kfz-betrieb.vogel.de/", None, "DE"),
        ("Journal de l'Automobile", "https://journalauto.com/", None, "FR"),
        ("Automobile Propre", "https://www.automobile-propre.com/", None, "FR"),
        ("Autoactu", "https://www.autoactu.com/", None, "FR"),
        ("Interautonews", "https://www.interautonews.it/", None, "IT"),
        ("Vaielettrico", "https://www.vaielettrico.it/", None, "IT"),
        ("Autopos", "https://www.autopos.es/", None, "ES"),
        ("La Tribuna de Automoción", "https://www.latribunadeautomocion.es/", None, "ES"),
        ("Movilidad Eléctrica", "https://movilidadelectrica.com/", None, "ES"),
    ],
    "energetyka i uran": [
        ("pv magazine Deutschland", "https://www.pv-magazine.de/", None, "DE"),
        ("ZfK – Zeitung für kommunale Wirtschaft", "https://www.zfk.de/", None, "DE"),
        ("IWR", "https://www.iwr.de/", None, "DE"),
        ("Energie & Management", "https://www.energie-und-management.de/", None, "DE"),
        ("Révolution Énergétique", "https://www.revolution-energetique.com/", None, "FR"),
        ("Enerzine", "https://www.enerzine.com/", None, "FR"),
        ("Le Monde de l'Énergie", "https://www.lemondedelenergie.com/", None, "FR"),
        ("pv magazine France", "https://www.pv-magazine.fr/", None, "FR"),
        ("QualEnergia", "https://www.qualenergia.it/", None, "IT"),
        ("Rinnovabili.it", "https://www.rinnovabili.it/", None, "IT"),
        ("El Periódico de la Energía", "https://elperiodicodelaenergia.com/", None, "ES"),
        ("Energías Renovables", "https://www.energias-renovables.com/", None, "ES"),
        ("pv magazine España", "https://www.pv-magazine.es/", None, "ES"),
        ("Energy News", "https://www.energynews.es/", None, "ES"),
    ],
    "ropa i gaz": [
        ("Connaissance des Énergies", "https://www.connaissancedesenergies.org/", None, "FR"),
        ("Staffetta Quotidiana", "https://www.staffettaonline.com/", None, "IT"),
        ("Energía 16", "https://www.energia16.com/", None, "ES"),
    ],
    "centra danych i zasilanie": [
        ("DataCenter-Insider", "https://www.datacenter-insider.de/", None, "DE"),
        ("DCmag", "https://www.dcmag.fr/", None, "FR"),
        ("Data Center Market", "https://www.datacentermarket.es/", None, "ES"),
    ],
    "banki i płatności": [
        ("Der Bank-Blog", "https://www.der-bank-blog.de/", None, "DE"),
        ("Finance Magazin", "https://www.finance-magazin.de/", None, "DE"),
        ("Payment & Banking", "https://paymentandbanking.com/", None, "DE"),
        ("Finanz-Szene", "https://finanz-szene.de/", None, "DE"),
        ("Revue Banque", "https://www.revue-banque.fr/", None, "FR"),
        ("Finyear", "https://www.finyear.com/", None, "FR"),
        ("Bancaforte", "https://www.bancaforte.it/", None, "IT"),
        ("FIRSTonline", "https://www.firstonline.info/", None, "IT"),
        ("BeBeez", "https://bebeez.it/", None, "IT"),
        ("Banca 15", "https://www.banca15.com/", None, "ES"),
    ],
    "ubezpieczenia": [
        ("Versicherungsmonitor", "https://versicherungsmonitor.de/", None, "DE"),
        ("Versicherungswirtschaft heute", "https://versicherungswirtschaft-heute.de/", None, "DE"),
        ("AssCompact", "https://www.asscompact.de/", None, "DE"),
        ("L'Argus de l'assurance", "https://www.argusdelassurance.com/", None, "FR"),
        ("News Assurances Pro", "https://www.newsassurancespro.com/", None, "FR"),
        ("Insurance Trade", "https://www.insurancetrade.it/", None, "IT"),
        ("Intermedia Channel", "https://www.intermediachannel.it/", None, "IT"),
        ("Seguros News", "https://segurosnews.com/", None, "ES"),
        ("Inese", "https://www.inese.es/", None, "ES"),
    ],
    "zarządzanie aktywami i kryptowaluty": [
        ("DAS INVESTMENT", "https://www.dasinvestment.com/", None, "DE"),
        ("Fondsprofessionell", "https://www.fondsprofessionell.de/", None, "DE"),
        ("private banking magazin", "https://www.private-banking-magazin.de/", None, "DE"),
        ("BTC-Echo", "https://www.btc-echo.de/", None, "DE"),
        ("Journal du Coin", "https://journalducoin.com/", None, "FR"),
        ("Cryptoast", "https://cryptoast.fr/", None, "FR"),
        ("H24 Finance", "https://www.h24finance.com/", None, "FR"),
        ("Advisoronline", "https://www.advisoronline.it/", None, "IT"),
        ("Bluerating", "https://www.bluerating.com/", None, "IT"),
        ("The Cryptonomist", "https://cryptonomist.ch/", None, "IT"),
        ("FundsPeople", "https://fundspeople.com/es/", None, "ES"),
        ("Funds Society", "https://www.fundssociety.com/", None, "ES"),
        ("CriptoNoticias", "https://www.criptonoticias.com/", None, "ES"),
    ],
    "giełdy i rynki kapitałowe": [
        ("Option Finance", "https://www.optionfinance.fr/", None, "FR"),
        ("Soldionline", "https://www.soldionline.it/", None, "IT"),
        ("Estrategias de Inversión", "https://www.estrategiasdeinversion.com/", None, "ES"),
        ("Bolsamanía", "https://www.bolsamania.com/", None, "ES"),
    ],
    "kredyty hipoteczne i mieszkalnictwo": [
        ("Haufe Immobilien", "https://www.haufe.de/immobilien/", None, "DE"),
        ("Journal de l'Agence", "https://www.journaldelagence.com/", None, "FR"),
        ("idealista/news Italia", "https://www.idealista.it/news/", None, "IT"),
        ("Il Quotidiano Immobiliare", "https://www.ilquotidianoimmobiliare.com/", None, "IT"),
        ("idealista/news", "https://www.idealista.com/news/", None, "ES"),
        ("Brainsre", "https://brainsre.news/", None, "ES"),
    ],
    "nieruchomości (REIT)": [
        ("Immobilien Zeitung", "https://www.iz.de/", None, "DE"),
        ("Immobilienmanager", "https://www.immobilienmanager.de/", None, "DE"),
        ("Business Immo", "https://www.businessimmo.com/", None, "FR"),
        ("Monitor Immobiliare", "https://www.monitorimmobiliare.it/", None, "IT"),
        ("EjePrime", "https://www.ejeprime.com/", None, "ES"),
    ],
    "budownictwo i maszyny": [
        ("BauNetz", "https://www.baunetz.de/", None, "DE"),
        ("bi-medien (B_I baumagazin)", "https://www.bi-medien.de/", None, "DE"),
        ("Baublatt", "https://www.baublatt.ch/", None, "DE"),
        ("Le Moniteur", "https://www.lemoniteur.fr/", None, "FR"),
        ("Batiactu", "https://www.batiactu.com/", None, "FR"),
        ("Construction Cayola", "https://www.construction-cayola.com/", None, "FR"),
        ("Edilportale", "https://www.edilportale.com/", None, "IT"),
        ("Ingenio", "https://www.ingenio-web.it/", None, "IT"),
        ("Construible", "https://www.construible.es/", None, "ES"),
        ("Obras Urbanas", "https://www.obrasurbanas.es/", None, "ES"),
    ],
    "odpady, woda i środowisko": [
        ("320° Recycling", "https://320grad.de/", None, "DE"),
        ("Recyclingportal", "https://recyclingportal.eu/", None, "DE"),
        ("EUWID Recycling", "https://www.euwid-recycling.de/", None, "DE"),
        ("Environnement Magazine", "https://www.environnement-magazine.fr/", None, "FR"),
        ("Actu-Environnement", "https://www.actu-environnement.com/", None, "FR"),
        ("Recyclage Récupération", "https://www.recyclage-recuperation.fr/", None, "FR"),
        ("Ricicla.tv", "https://www.ricicla.tv/", None, "IT"),
        ("Greenreport", "https://greenreport.it/", None, "IT"),
        ("Eco dalle Città", "https://www.ecodallecitta.it/", None, "IT"),
        ("Residuos Profesional", "https://www.residuosprofesional.com/", None, "ES"),
        ("iAgua", "https://www.iagua.es/", None, "ES"),
        ("Retema", "https://www.retema.es/", None, "ES"),
    ],
    "rynek pracy i usługi dla firm": [
        ("Personalwirtschaft", "https://www.personalwirtschaft.de/", None, "DE"),
        ("Focus RH", "https://www.focusrh.com/", None, "FR"),
        ("Parlons RH", "https://www.parlonsrh.com/", None, "FR"),
        ("RRHH Digital", "https://www.rrhhdigital.com/", None, "ES"),
        ("Equipos y Talento", "https://www.equiposytalento.com/", None, "ES"),
    ],
    "przyrządy naukowe i laboratoria": [
        ("LaborPraxis", "https://www.laborpraxis.vogel.de/", None, "DE"),
        ("GIT Labor-Fachzeitschrift", "https://www.git-labor.de/", None, "DE"),
        ("Analytik News", "https://www.analytik-news.de/", None, "DE"),
    ],
    "papier i opakowania": [
        ("Packaging Journal", "https://packaging-journal.de/", None, "DE"),
        ("neue verpackung", "https://www.neue-verpackung.de/", None, "DE"),
        ("Verpackungsrundschau", "https://www.verpackungsrundschau.de/", None, "DE"),
        ("EUWID Papier und Zellstoff", "https://www.euwid-papier.de/", None, "DE"),
        ("Emballages Magazine", "https://www.emballagesmagazine.com/", None, "FR"),
        ("Italia Imballaggio", "https://www.italiaimballaggio.it/", None, "IT"),
        ("Infopack", "https://www.infopack.es/", None, "ES"),
    ],
    "dom, meble i AGD": [
        ("möbelkultur", "https://www.moebelkultur.de/", None, "DE"),
        ("Möbelmarkt", "https://www.moebelmarkt.de/", None, "DE"),
        ("Le Courrier du Meuble et de l'Habitat", "https://www.courrierdumeuble.fr/", None, "FR"),
        ("Pambianco Design", "https://design.pambianconews.com/", None, "IT"),
    ],
    "moda i tekstylia": [
        ("TextilWirtschaft", "https://www.textilwirtschaft.de/", None, "DE"),
        ("FashionUnited Deutschland", "https://fashionunited.de/", None, "DE"),
        ("FashionNetwork France", "https://fr.fashionnetwork.com/", None, "FR"),
        ("Journal du Textile", "https://www.journaldutextile.com/", None, "FR"),
        ("Pambianco News", "https://www.pambianconews.com/", None, "IT"),
        ("MFFashion", "https://www.mffashion.com/", None, "IT"),
        ("Modaes", "https://www.modaes.com/", None, "ES"),
        ("FashionUnited España", "https://fashionunited.es/", None, "ES"),
    ],
    "dobra luksusowe": [
        ("Journal du Luxe", "https://journalduluxe.fr/", None, "FR"),
        ("Luxury Tribune", "https://www.luxurytribune.com/", None, "FR"),
        ("Europa Star", "https://www.europastar.com/", None, "FR"),
        ("WatchTime.net", "https://www.watchtime.net/", None, "DE"),
    ],
    "handel detaliczny i e-commerce": [
        ("Der Handel", "https://www.derhandel.de/", None, "DE"),
        ("Internet World Business", "https://www.internetworld.de/", None, "DE"),
        ("etailment", "https://etailment.de/", None, "DE"),
        ("LSA", "https://www.lsa-conso.fr/", None, "FR"),
        ("Ecommerce Mag", "https://www.ecommercemag.fr/", None, "FR"),
        ("Journal du Net", "https://www.journaldunet.com/", None, "FR"),
        ("Distribuzione Moderna", "https://www.distribuzionemoderna.info/", None, "IT"),
        ("Mark Up", "https://www.mark-up.it/", None, "IT"),
        ("Distribución Actualidad", "https://www.distribucionactualidad.com/", None, "ES"),
        ("Ecommerce News", "https://ecommerce-news.es/", None, "ES"),
        ("Marketing4ecommerce", "https://marketing4ecommerce.net/", None, "ES"),
    ],
    "żywność i dobra codziennego użytku": [
        ("Lebensmittel Zeitung", "https://www.lebensmittelzeitung.net/", None, "DE"),
        ("Lebensmittelpraxis", "https://lebensmittelpraxis.de/", None, "DE"),
        ("Process Alimentaire", "https://www.processalimentaire.com/", None, "FR"),
        ("Linéaires", "https://www.lineaires.com/", None, "FR"),
        ("Vitisphere", "https://www.vitisphere.com/", None, "FR"),
        ("Alimentando", "https://www.alimentando.info/", None, "IT"),
        ("GDOWeek", "https://www.gdoweek.it/", None, "IT"),
        ("WineNews", "https://winenews.it/", None, "IT"),
        ("Foodretail", "https://www.foodretail.es/", None, "ES"),
        ("Financial Food", "https://financialfood.es/", None, "ES"),
    ],
    "rolnictwo i agrochemia": [
        ("agrarheute", "https://www.agrarheute.com/", None, "DE"),
        ("top agrar", "https://www.topagrar.com/", None, "DE"),
        ("Terre-net", "https://www.terre-net.fr/", None, "FR"),
        ("La France Agricole", "https://www.lafranceagricole.fr/", None, "FR"),
        ("AgroNotizie", "https://agronotizie.imagelinenetwork.com/", None, "IT"),
        ("Terra e Vita", "https://terraevita.edagricole.it/", None, "IT"),
        ("Agroinformación", "https://agroinformacion.com/", None, "ES"),
        ("Agrodigital", "https://www.agrodigital.com/", None, "ES"),
    ],
    "hazard i zakłady": [
        ("ISA-Guide", "https://www.isa-guide.de/", None, "DE"),
        ("Agimeg", "https://www.agimeg.it/", None, "IT"),
        ("GiocoNews", "https://www.gioconews.it/", None, "IT"),
        ("Jamma", "https://www.jamma.tv/", None, "IT"),
        ("Azarplus", "https://www.azarplus.com/", None, "ES"),
    ],
    "wyroby medyczne": [
        ("Medizin & Technik", "https://medizin-und-technik.industrie.de/", None, "DE"),
        ("Devicemed", "https://www.devicemed.de/", None, "DE"),
        ("DeviceMed France", "https://www.devicemed.fr/", None, "FR"),
    ],
    "farmacja i ochrona zdrowia": [
        ("Deutsches Ärzteblatt", "https://www.aerzteblatt.de/", None, "DE"),
        ("APOTHEKE ADHOC", "https://www.apotheke-adhoc.de/", None, "DE"),
        ("DAZ.online", "https://www.deutsche-apotheker-zeitung.de/", None, "DE"),
        ("transkript", "https://transkript.de/", None, "DE"),
        ("Le Quotidien du Médecin", "https://www.lequotidiendumedecin.fr/", None, "FR"),
        ("Pharmaceutiques", "https://www.pharmaceutiques.com/", None, "FR"),
        ("Quotidiano Sanità", "https://www.quotidianosanita.it/", None, "IT"),
        ("AboutPharma", "https://www.aboutpharma.com/", None, "IT"),
        ("PharmaStar", "https://www.pharmastar.it/", None, "IT"),
        ("Diariofarma", "https://www.diariofarma.com/", None, "ES"),
        ("Redacción Médica", "https://www.redaccionmedica.com/", None, "ES"),
        ("ConSalud", "https://www.consalud.es/", None, "ES"),
        ("PMFarma", "https://www.pmfarma.es/", None, "ES"),
    ],
    "chemia i materiały": [
        ("CHEMIE TECHNIK", "https://www.chemietechnik.de/", None, "DE"),
        ("CHEManager", "https://www.chemanager-online.com/", None, "DE"),
        ("Kunststoffe", "https://www.kunststoffe.de/", None, "DE"),
        ("K-Zeitung", "https://www.k-zeitung.de/", None, "DE"),
        ("Info Chimie Magazine", "https://www.infochimie.presse.fr/", None, "FR"),
        ("Polimerica", "https://www.polimerica.it/", None, "IT"),
        ("Plástico", "https://www.plastico.com/", None, "ES"),
    ],
    "górnictwo i metale": [
        ("Goldseiten", "https://www.goldseiten.de/", None, "DE"),
        ("Siderweb", "https://www.siderweb.com/", None, "IT"),
        ("Rumbo Minero", "https://www.rumbominero.com/", None, "ES"),
        ("Minería Chilena", "https://www.mch.cl/", None, "ES"),
    ],
    "przemysł i dystrybucja": [
        ("Produktion", "https://www.produktion.de/", None, "DE"),
        ("MM Maschinenmarkt", "https://www.maschinenmarkt.vogel.de/", None, "DE"),
        ("VDI nachrichten", "https://www.vdi-nachrichten.com/", None, "DE"),
        ("Industrieanzeiger", "https://industrieanzeiger.industrie.de/", None, "DE"),
        ("L'Usine Nouvelle", "https://www.usinenouvelle.com/", None, "FR"),
        ("Industrie & Technologies", "https://www.industrie-techno.com/", None, "FR"),
        ("Meccanica News", "https://www.meccanicanews.com/", None, "IT"),
        ("Industria Italiana", "https://www.industriaitaliana.it/", None, "IT"),
        ("Interempresas", "https://www.interempresas.net/", None, "ES"),
    ],
    "edukacja": [
        ("News4teachers", "https://www.news4teachers.de/", None, "DE"),
        ("Deutsches Schulportal", "https://deutsches-schulportal.de/", None, "DE"),
        ("Le Café pédagogique", "https://www.cafepedagogique.net/", None, "FR"),
        ("Orizzonte Scuola", "https://www.orizzontescuola.it/", None, "IT"),
        ("Tecnica della Scuola", "https://www.tecnicadellascuola.it/", None, "IT"),
        ("Magisterio", "https://www.magisnet.com/", None, "ES"),
        ("El Diario de la Educación", "https://eldiariodelaeducacion.com/", None, "ES"),
    ],
}



def przechodzace() -> list[dict]:
    """Portale z dane/p20/wynik.json z działającym kanałem, wpisem z 30 dni i zgodą robots.txt."""
    w = json.loads((DANE / "p20" / "wynik.json").read_text(encoding="utf-8"))["wyniki"]
    return [x for x in w if not x["blad"] and x["robots"] == "tak" and x["najnowszy_h"] is not None and x["najnowszy_h"] < 720]


def czytelnosc(portal: dict, ile: int = 3) -> dict:
    with httpx.Client(headers=PRZEGLADARKA, follow_redirects=True, timeout=20, event_hooks={"request": [tylko_publiczne]}) as k:
        try:
            wpisy = feedparser.parse(k.get(portal["kanal"]).content).entries[:ile]
        except httpx.HTTPError as e:
            return {**portal, "stany": {type(e).__name__: 1}, "powody": {}}
    arts = tresc.pobierz_tresci([{"url": e.get("link", "")} for e in wpisy])
    return {**portal, "stany": dict(Counter(a["stan"] for a in arts)),
            "powody": dict(Counter(a["powod"] for a in arts if a["stan"] != "strona"))}


if __name__ == "__main__":
    if sys.argv[1:] == ["tresc"]:
        with ThreadPoolExecutor(8) as pula:
            wyniki = list(pula.map(czytelnosc, przechodzace()))
        (DANE / "p20" / "tresc.json").write_text(json.dumps(wyniki, ensure_ascii=False, indent=1), encoding="utf-8")
        for w in wyniki:
            if w["stany"].get("strona", 0) < 3:
                print(f"{w['sekcja']} | {w['nazwa']} | {w['stany']} | {w['powody']}")
        print("czytelne 3/3:", sum(w["stany"].get("strona", 0) == 3 for w in wyniki), "z", len(wyniki))
    else:
        main(KANDYDACI, "p20")
