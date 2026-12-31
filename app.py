"""Skaner giełdowy: serwer FastAPI na 127.0.0.1 + okno aplikacji (pywebview) albo przeglądarka."""
import argparse
import os
import socket
import time
import webbrowser
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

import ai
import dziennik
import terminal
import ustawienia as ustawienia_
from baza import Baza
from odswiezanie import KontrolaZrodel, Odswiezacz, opis_bledu
from zrodla import branzowe, damodaran, finnhub, fmp, jakosc as jakosc_, konkurencja as konkurencja_, lokalne as lokalne_, portale as portale_, raporty as raporty_, roic, tresc as tresc_, \
    rekomendacje_gpw as rekomendacje_gpw_, wiadomosci as wiadomosci_, wlasciciele as wlasciciele_, yahoo
from zrodla.wycena import kurs_usd

import trasy.ai_spolki
import trasy.jakosc
import trasy.portfel
import trasy.spolka
import trasy.ustawienia
import trasy.wiadomosci
import trasy.zrodla
from trasy.wspolne import bez_nan, bez_ogonkow, do_analizy, poczatek_okresu, stary_kurs, trafienie, zmiana_okresu  # noqa: F401 - app.* w testach i narzędziach

WERSJA = "1.01"  # D129, D134: jedyne miejsce z numerem; zasady podnoszenia w docs/DOKUMENTACJA_TECHNICZNA.md
KATALOG = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = 8010  # CzatAI zajmuje 8000
# D138: skrypty tylko z plików aplikacji; style także z kodu (biblioteka wykresu dodaje własne)
CSP = "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
TRASY = (trasy.portfel, trasy.spolka, trasy.jakosc, trasy.wiadomosci, trasy.ai_spolki, trasy.zrodla, trasy.ustawienia)


# D30: źródło, przez które przechodzi każda funkcja pobierająca z `utworz` (nazwa z Ustawień albo reguła od argumentów).
# Nowa funkcja musi trafić tu albo do BEZ_BRAMKI – pilnuje tego test_kazda_funkcja_ma_bramke.
_YAHOO = ("pobierz_historie", "pobierz_profil", "pobierz_kalendarz", "pobierz_projekcje", "pobierz_fundamenty",
          "pobierz_porownanie", "pobierz_klasyfikacje", "pobierz_szukaj", "pobierz_jakosc", "pobierz_wlascicieli",
          "pobierz_insiderow_yahoo", "pobierz_spolki_gpw", "pobierz_kurs_waluty")
_DOSTAWCA_OCENY = lambda *a: ai.dostawca(ai.model_oceny())  # noqa: E731 - D105: Claude albo OpenAI, według wybranego modelu
ZRODLA_FUNKCJI: dict = {
    **dict.fromkeys(_YAHOO, "yahoo"),
    **dict.fromkeys(("pobierz_metryki", "pobierz_trend", "pobierz_insiderow"), "finnhub"),
    **dict.fromkeys(("pobierz_cel_fmp", "pobierz_dcf"), "fmp"),
    # konkurencja: notowania główne z listy Damodarana
    **dict.fromkeys(("pobierz_branze", "pobierz_wycene_branzy", "branza_zapasowa", "pobierz_konkurencje"), "damodaran"),
    "pobierz_zgloszenia": "sec",
    "pobierz_akcjonariat": "espi",
    "pobierz_nazwy_lokalne": "wikidata",
    **dict.fromkeys(("pobierz_raporty", "pobierz_historie_raportow"), lambda gielda, *a: "sec" if gielda == "US" else "espi"),
    "pobierz_tresc_raportu": lambda r, *a: "espi" if r.get("zrodlo") == raporty_.BANKIER else "sec",
    "pobierz_branzowe": "portale",
    **dict.fromkeys(("pobierz_rekomendacje_gpw", "pobierz_raporty_strefy"), "rekomendacje"),
    **dict.fromkeys(("szukaj_portali", "uloz_wydarzenia", "streszcz_raport", "podsumuj", "streszcz_rozmowe"), "claude"),
    "pobierz_rozmowe": "roic",  # D123
    **dict.fromkeys(("ocen", "uloz_watki", "opisz_serwisy", "przypisz_portale"), _DOSTAWCA_OCENY),
    "analizuj": lambda spolka, zakres, artykuly, model, folder: ai.dostawca(ai.MODELE_ANALIZY[model]),
}
BEZ_BRAMKI = {
    "pobierz": "kursy: przy wyłączonym Yahoo błąd dla każdego symbolu osobno (utworz)",
    "pobierz_wiadomosci": "bramka każdego kanału w zrodla/wiadomosci.py",
    "pobierz_tresci": "treść artykułów tylko dla analizy, która ma bramkę dostawcy AI",
    "kontroluj_portale": "kontrola kandydatów na portale na żądanie użytkownika",
    "opisy_portali": "strony główne kandydatów na portale na żądanie użytkownika",
    "sprawdz_klucz": "sprawdzenie klucza wpisanego przez użytkownika",
}

# D135: nazwa funkcji z `utworz` w dzienniku; komplet pilnuje test_kazda_funkcja_ma_opis
OPISY_FUNKCJI = {
    "pobierz": "kursy", "pobierz_historie": "wykres", "pobierz_profil": "profil spółki", "pobierz_kalendarz": "kalendarz",
    "pobierz_projekcje": "projekcje", "pobierz_fundamenty": "fundamenty", "pobierz_porownanie": "porównanie z konkurencją",
    "pobierz_klasyfikacje": "sektor i branża", "pobierz_szukaj": "wyszukiwarka", "pobierz_jakosc": "kontrola jakości",
    "pobierz_wlascicieli": "właściciele", "pobierz_insiderow_yahoo": "transakcje insiderów", "pobierz_spolki_gpw": "lista spółek GPW",
    "pobierz_kurs_waluty": "kurs waluty", "pobierz_metryki": "metryki", "pobierz_trend": "trend rekomendacji",
    "pobierz_insiderow": "transakcje insiderów", "pobierz_cel_fmp": "cena docelowa", "pobierz_dcf": "wycena DCF",
    "pobierz_branze": "średnie branży", "pobierz_wycene_branzy": "wycena branży", "branza_zapasowa": "branża spółki",
    "pobierz_konkurencje": "konkurenci", "pobierz_zgloszenia": "zgłoszenia właścicieli", "pobierz_akcjonariat": "akcjonariat",
    "pobierz_nazwy_lokalne": "nazwy lokalne", "pobierz_raporty": "raporty", "pobierz_historie_raportow": "historia raportów",
    "pobierz_tresc_raportu": "treść raportu", "pobierz_branzowe": "artykuły z portali", "pobierz_rekomendacje_gpw": "rekomendacje biur",
    "pobierz_raporty_strefy": "raporty biur", "pobierz_rozmowe": "rozmowa o wynikach", "pobierz_wiadomosci": "wiadomości",
    "pobierz_tresci": "treść artykułów", "kontroluj_portale": "kontrola portali", "opisy_portali": "opisy portali",
    "sprawdz_klucz": "sprawdzenie klucza", "ocen": "ocena tytułów", "uloz_watki": "wątki", "opisz_serwisy": "opisy serwisów",
    "przypisz_portale": "branże portali", "szukaj_portali": "szukanie portali", "uloz_wydarzenia": "wydarzenia",
    "streszcz_raport": "streszczenie raportu", "streszcz_rozmowe": "streszczenie rozmowy", "podsumuj": "podsumowanie",
    "analizuj": "analiza treści",
}
# funkcja AI -> klucz z ai.nazwy_modeli(); pozostałe funkcje AI używają modelu oceny
_MODEL_FUNKCJI = {"szukaj_portali": "portale", "uloz_wydarzenia": "wydarzenia", "streszcz_raport": "raporty",
                  "streszcz_rozmowe": "raporty", "podsumuj": "podsumowania"}


def z_wpisem(nazwa: str, funkcja):
    """D135: każde wywołanie źródła albo AI z czasem trwania w dzienniku; błąd bez treści (D130)."""
    def g(*a, **k):
        zrodlo = ZRODLA_FUNKCJI.get(nazwa, "")
        zrodlo = zrodlo(*a) if callable(zrodlo) else zrodlo
        rodzaj = "ŹRÓDŁO"
        if zrodlo in ("claude", "openai"):
            model = f"analiza_{a[3]}" if nazwa == "analizuj" else _MODEL_FUNKCJI.get(nazwa, "ocena")
            rodzaj, zrodlo = "AI", ai.nazwy_modeli()[model].removeprefix("Claude ")
        co, od = f"{zrodlo:<13}{OPISY_FUNKCJI[nazwa]}" if zrodlo else OPISY_FUNKCJI[nazwa], time.monotonic()
        try:
            wynik = funkcja(*a, **k)
        except Exception as e:
            dziennik.wpis("BŁĄD", f"{co}: {opis_bledu(e)}", od)
            raise
        dziennik.wpis(rodzaj, co, od)
        return wynik
    return g


def utworz(folder_danych: Path, port: int = PORT, pobierz=yahoo.kursy, pobierz_historie=yahoo.historia,
           pobierz_profil=yahoo.profil, pobierz_metryki=finnhub.metryki,
           pobierz_wiadomosci=wiadomosci_.zbierz, pobierz_szukaj=yahoo.szukaj,
           pobierz_raporty=raporty_.zbierz, pobierz_kalendarz=yahoo.kalendarz, *, pobierz_projekcje=yahoo.projekcje,
           pobierz_trend=finnhub.rekomendacje, pobierz_cel_fmp=fmp.cel, pobierz_fundamenty=yahoo.fundamenty,
           pobierz_konkurencje=konkurencja_.konkurenci, pobierz_porownanie=yahoo.porownanie,
           pobierz_klasyfikacje=yahoo.klasyfikacja, ocen=ai.ocen, uloz_watki=ai.watki, szukaj_portali=ai.portale,
           kontroluj_portale=portale_.kontroluj_wszystkich, opisy_portali=portale_.opisy_wlasne, przypisz_portale=ai.branze_portali, opisz_serwisy=ai.opisz_serwisy,
           pobierz_branzowe=wiadomosci_.branzowe_spolek, pobierz_tresci=tresc_.pobierz_tresci, analizuj=ai.analiza,
           sprawdz_klucz=ustawienia_.sprawdz_klucz, pobierz_jakosc=jakosc_.dane_yahoo, pobierz_dcf=fmp.dcf,
           pobierz_branze=damodaran.benchmark, pobierz_wycene_branzy=damodaran.wycena, pobierz_wlascicieli=wlasciciele_.yahoo,
           pobierz_insiderow=wlasciciele_.insiderzy_finnhub, pobierz_insiderow_yahoo=wlasciciele_.insiderzy_yahoo,
           pobierz_zgloszenia=wlasciciele_.zgloszenia_sec, pobierz_akcjonariat=wlasciciele_.gpw,
           uloz_wydarzenia=ai.wydarzenia, streszcz_raport=ai.streszczenie_raportu, streszcz_rozmowe=ai.rozmowa_o_wynikach,
           pobierz_tresc_raportu=raporty_.tresc_raportu, podsumuj=ai.podsumowanie, pobierz_kurs_waluty=kurs_usd,
           pobierz_rekomendacje_gpw=rekomendacje_gpw_.bankier, pobierz_raporty_strefy=rekomendacje_gpw_.strefa,
           pobierz_spolki_gpw=yahoo.spolki_gpw, branza_zapasowa=damodaran.branza,
           pobierz_historie_raportow=raporty_.historia, pobierz_nazwy_lokalne=lokalne_.z_wikidata, pobierz_rozmowe=roic.rozmowa) -> FastAPI:
    app = FastAPI(title="Skaner giełdowy", version=WERSJA, docs_url=None, redoc_url=None, openapi_url=None)
    parametry = {n: v for n, v in locals().items() if n not in ("folder_danych", "port")}
    ustawienia_.FOLDER = folder_danych

    # D30: źródło wyłączone w Ustawieniach nie jest odpytywane; błąd niesie jawny stan „wyłączone w Ustawieniach”
    def brama(zasady, funkcja):
        zasady = [z if callable(z) else (lambda *a, z=z: z) for z in (zasady if isinstance(zasady, list) else [zasady])]

        def g(*a, **k):
            if any(z(*a) in ustawienia_.wylaczone(folder_danych) for z in zasady):
                raise LookupError(ustawienia_.WYLACZONE)
            return funkcja(*a, **k)
        return g
    zr = SimpleNamespace(**{n: brama(ZRODLA_FUNKCJI[n], z_wpisem(n, v)) if n in ZRODLA_FUNKCJI else z_wpisem(n, v) for n, v in parametry.items()})

    def pobierz(symbole):
        if "yahoo" in ustawienia_.wylaczone(folder_danych):
            return {s: LookupError(ustawienia_.WYLACZONE) for s in symbole}
        return zr.pobierz(symbole)
    baza = Baza(folder_danych / "skaner.db")
    ocena_ai = ai.KolejkaOceny(baza, folder_danych / "claude", zr.ocen, zr.uloz_watki)
    startowe = branzowe.startowe()
    baza.uzupelnij_serwisy(startowe)  # D50, D51: brakujące serwisy i branże z listy startowej
    baza.zamknij_kandydatow({portale_.host(s["adres"]) for s in startowe})  # D109
    baza.polacz_branze(branzowe.POLACZONE)  # D88
    branzowe.polacz_sekcje(folder_danych)
    kontrola_zrodel = KontrolaZrodel(baza, opisz=lambda lista: zr.opisz_serwisy(lista, folder_danych / "claude"))
    # D111: wspólny kontekst modułów tras; funkcje dopisane przez moduły (kt.wiadomosci, kt.nazwa_dla…) czytane przy wywołaniu
    kt = SimpleNamespace(folder=folder_danych, baza=baza, zr=zr, pobierz=pobierz, ocena_ai=ocena_ai, kontrola_zrodel=kontrola_zrodel)
    kt.odswiezacz = odswiezacz = Odswiezacz(baza, lambda: list(dict.fromkeys(x.ticker for x in kt.wszystkie())), pobierz)
    app.state.odswiezacz = odswiezacz
    app.state.kontrola_zrodel = kontrola_zrodel

    @app.middleware("http")
    async def straz_hosta(request: Request, wywolaj):
        """Host spoza listy (DNS rebinding) - 400; obcy Origin - 403; zmiana stanu bez X-Skaner - 403."""
        dozwolone = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if request.headers.get("host", "").lower() not in dozwolone:
            return JSONResponse({"detail": "Nieprawidłowy nagłówek Host."}, status_code=400)
        origin = request.headers.get("origin")
        if origin is not None and origin.lower() not in {f"http://{h}" for h in dozwolone}:
            return JSONResponse({"detail": "Żądanie z obcej strony zostało odrzucone."}, status_code=403)
        # GET z obcej strony (obrazek, fetch bez CORS) nie niesie Origin; przeglądarka podaje wtedy Sec-Fetch-Site
        if request.headers.get("sec-fetch-site") in ("cross-site", "same-site"):
            return JSONResponse({"detail": "Żądanie z obcej strony zostało odrzucone."}, status_code=403)
        if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-skaner") != "1":
            return JSONResponse({"detail": "Brak nagłówka X-Skaner - żądanie odrzucone."}, status_code=403)
        odpowiedz = await wywolaj(request)
        odpowiedz.headers.setdefault("Cache-Control", "no-cache")
        odpowiedz.headers.setdefault("X-Content-Type-Options", "nosniff")
        if not request.url.path.startswith("/makieta_"):  # makiety mają skrypty w treści strony i żadnych danych z sieci
            odpowiedz.headers.setdefault("Content-Security-Policy", CSP)
        return odpowiedz

    # D130: nieprzewidziany błąd trasy to odpowiedź JSON z powodem (interfejs ją pokazuje) i wpis w dzienniku
    @app.exception_handler(ustawienia_.BladUstawien)
    def blad_ustawien(request: Request, e: ustawienia_.BladUstawien):
        return JSONResponse({"detail": str(e)}, status_code=500)

    @app.exception_handler(Exception)
    def blad_nieprzewidziany(request: Request, e: Exception):
        dziennik.zapisz(f"{request.method} {request.url.path}", e)
        return JSONResponse({"detail": f"Błąd aplikacji ({type(e).__name__}). Szczegóły w pliku dane/dziennik.log."}, status_code=500)

    for modul in TRASY:
        modul.dodaj(app, kt)

    app.mount("/", StaticFiles(directory=KATALOG / "static", html=True), name="static")
    return app


def _port_zajety(host: str, port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex((host, port)) == 0


def main():
    parser = argparse.ArgumentParser(description="Skaner giełdowy")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--przegladarka", action="store_true", help="przeglądarka zamiast okna aplikacji")
    parser.add_argument("--wersja", action="version", version=WERSJA)
    args = parser.parse_args()
    url = f"http://{HOST}:{args.port}/"
    if _port_zajety(HOST, args.port):
        print(f"Skaner giełdowy już działa: {url}")
        webbrowser.open(url)
        return
    dziennik.start(KATALOG / "dane", WERSJA)
    try:
        terminal.monitoring(KATALOG / "dane" / dziennik.PLIK, os.getpid())
    except OSError as e:  # bez podglądu aplikacja działa dalej
        dziennik.zapisz("Okno monitoringu", e)
    dziennik.wpis("START", f"wersja {WERSJA}, port {args.port}")
    app = utworz(KATALOG / "dane", args.port)
    app.state.odswiezacz.start()
    app.state.kontrola_zrodel.start()
    print(f"Skaner giełdowy: {url}")
    import okno
    try:
        if not args.przegladarka and okno.dostepne():
            print("Zamknij okno, żeby zakończyć aplikację.")
            okno.uruchom(app, HOST, args.port, url, KATALOG / "dane" / "okno")
            return
        import uvicorn
        webbrowser.open(url)
        uvicorn.run(app, host=HOST, port=args.port, log_level="warning")
    finally:
        ai.zakoncz()
        dziennik.wpis("KONIEC", "aplikacja zamknięta")


if __name__ == "__main__":
    main()
