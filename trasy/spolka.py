"""Strona spółki: wykres, profil, raporty IR, kalendarz, zdarzenia z reakcją kursu, projekcje, fundamenty, konkurencja."""
import math
import time
from datetime import date, datetime, timedelta, timezone
from statistics import mean

from fastapi import HTTPException

import gieldy
import kalendarz as kalendarz_
import reakcje
import tickery
import ustawienia as ustawienia_
from pamiec import Pamiec
from odswiezanie import opis_bledu
from zrodla import branzowe, finnhub, fmp, konkurencja as konkurencja_, raporty as raporty_, rekomendacje_gpw as rekomendacje_gpw_, yahoo

from trasy.wspolne import bez_nan, rozbij_lub_400, symbol_yahoo, czesc, drugie_zrodlo


MIN_INSTYTUCJI = 3  # D128: mniej celów niż 3 to nie średnia


def _dzielnik(dzien: str, podzialy: list) -> float:
    return math.prod(r for d, r in podzialy if d > dzien)


def po_podzialach(historia: list[dict], podzialy: list) -> list[dict]:
    """Punkty zapisane przed podziałem akcji w dzisiejszej skali (D128); baza trzyma wartości z dnia zapisu.
    shortcut: zakłada, że cel zapisany przed podziałem był w skali sprzed podziału; Yahoo czasem przelicza cele z opóźnieniem."""
    return [{**h, **{p: h[p] / _dzielnik(h["dzien"], podzialy) for p in ("kurs", "cel", "cel_min", "cel_max") if h[p] is not None}}
            for h in historia]


def cel_z_instytucji(cele: list, podzialy: list, swiece: list[dict], do: str | None) -> list[dict]:
    """Średni cel na każdą sesję przed dniem `do`: najnowszy cel każdej instytucji z 183 dni (D128). `cele` od najstarszego."""
    cele = [(d, firma, cel / _dzielnik(d, podzialy)) for d, firma, cel in cele]
    wynik = []
    for s in swiece:
        if do and s["t"] >= do:
            break
        od = (date.fromisoformat(s["t"]) - timedelta(days=183)).isoformat()
        ostatnie = {firma: cel for d, firma, cel in cele if od < d <= s["t"]}
        if len(ostatnie) >= MIN_INSTYTUCJI:
            wynik.append({"dzien": s["t"], "kurs": s["c"], "cel": mean(ostatnie.values())})
    return wynik


def dodaj(app, kt) -> None:
    folder_danych, baza, zr = kt.folder, kt.baza, kt.zr

    wykresy = Pamiec()  # (symbol, interwał, zakres) -> świece

    def swiece_z_pamieci(symbol: str, interwal: str, zakres: str) -> tuple[float, list]:
        """Świece z pamięci (dzienne 15 min, śródsesyjne 1 min); wyjątek źródła przechodzi do wołającego."""
        return wykresy.pobierz((symbol, interwal, zakres), 15 * 60 if interwal in yahoo.DZIENNE else 60,
                               lambda: zr.pobierz_historie(symbol, interwal, zakres))

    @app.get("/api/wykres")
    def wykres(ticker: str, interwal: str = "1h", zakres: str = "5d"):
        symbol = symbol_yahoo(ticker)
        if not yahoo.dozwolone(interwal, zakres):
            raise HTTPException(400, f"Yahoo nie udostępnia świec {interwal} dla zakresu {zakres}")
        try:
            pobrano, swiece = swiece_z_pamieci(symbol, interwal, zakres)
        except Exception as e:  # noqa: BLE001 - sieć, limit Yahoo: jawny brak danych w interfejsie
            raise HTTPException(502, f"Brak danych z {yahoo.ZRODLO}: {opis_bledu(e)}") from e
        return {"zrodlo": yahoo.ZRODLO, "pobrano": int(pobrano), "symbol": symbol, "interwal": interwal,
                "zakres": zakres, "swiece": swiece}

    profile = Pamiec()  # ticker -> profil z Yahoo i wzrost EPS z Finnhub

    @app.get("/api/spolka")
    def spolka(ticker: str):
        symbol = symbol_yahoo(ticker)
        if tickery.rynek(ticker):  # D84: bez profilu spółki – statystyki ze świec dziennych z roku
            try:
                pobrano, swiece = swiece_z_pamieci(symbol, "1d", "1y")
            except Exception as e:  # noqa: BLE001
                raise HTTPException(502, f"Brak danych z {yahoo.ZRODLO}: {opis_bledu(e)}") from e
            return {"rynek": True, "statystyki": yahoo.statystyki_ze_swiec(swiece, 365 if ticker.endswith(".KR") else 252),
                    "zrodlo": yahoo.ZRODLO, "pobrano": int(pobrano)}

        def pobierz_profil():
            try:
                dane = zr.pobierz_profil(symbol)
            except Exception as e:  # noqa: BLE001
                raise HTTPException(502, f"Brak danych z {yahoo.ZRODLO}: {opis_bledu(e)}") from e
            eps = {"wartosc_proc": None, "zrodlo": finnhub.ZRODLO, "blad": None}
            usa = tickery.usa(ticker)
            if not usa:
                eps["blad"] = "Finnhub: tylko spółki z USA"
            else:
                try:
                    eps["wartosc_proc"] = zr.pobierz_metryki(usa).get("epsGrowth5Y")
                    if eps["wartosc_proc"] is None:
                        eps["blad"] = "Finnhub nie podał wartości"
                except Exception as e:  # noqa: BLE001 - tylko typ błędu: komunikat httpx mógłby zawierać adres
                    eps["blad"] = f"błąd: {type(e).__name__}"
            dane["karty"]["eps_wzrost_5l"] = eps
            dane = bez_nan(dane)
            k, cena = dane.get("konsensus") or {}, dane.get("cena")
            if k.get("cel_sredni") and cena:  # D128: brak celu albo kursu = brak punktu, nie wartość zastępcza
                baza.zapisz_cel(ticker, date.today().isoformat(), cena, k["cel_sredni"], k.get("cel_min"), k.get("cel_max"),
                                k.get("liczba"), dane.get("waluta"))
            return dane
        pobrano, dane = profile.pobierz(ticker, 15 * 60, pobierz_profil)
        return {**dane, "zrodlo": yahoo.ZRODLO, "pobrano": int(pobrano)}

    raporty_ir = Pamiec()  # ticker -> lista raportów

    @app.get("/api/raporty")
    def raporty(ticker: str):
        """Raporty IR (D29): SEC EDGAR dla USA, ESPI/EBI z Bankier.pl dla GPW; odświeżane co 30 min. Błąd nie trafia do pamięci."""
        symbol, gielda = rozbij_lub_400(ticker)
        try:
            pobrano, wynik = raporty_ir.pobierz(ticker, 30 * 60, lambda: zr.pobierz_raporty(
                gielda, symbol, tickery.usa(ticker), ustawienia_.wczytaj(folder_danych).get("sec_user_agent")))
        except Exception as e:  # noqa: BLE001 - jawny brak danych; bez treści błędu httpx (adres, nagłówki)
            return {"zrodlo": raporty_.SEC if gielda == "US" else raporty_.BANKIER, "raporty": [], "pobrano": int(time.time()),
                    "blad": str(e) if isinstance(e, LookupError) else f"błąd: {type(e).__name__}"}
        return {**wynik, "pobrano": int(pobrano)}

    kalendarze = Pamiec()  # ticker -> dane Yahoo

    @app.get("/api/kalendarz")
    def kalendarz(ticker: str):
        """Wyniki i dywidendy z Yahoo (D29), odświeżane co godzinę; „nadchodzące” liczone przy każdym żądaniu od dzisiejszej daty."""
        _, gielda = rozbij_lub_400(ticker)
        symbol = tickery.yahoo(ticker)
        if not symbol:
            raise HTTPException(404, f"Brak symbolu Yahoo dla {ticker}")
        try:
            pobrano, dane = kalendarze.pobierz(ticker, 3600, lambda: bez_nan(zr.pobierz_kalendarz(symbol)))
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, f"Brak danych z {yahoo.ZRODLO}: {opis_bledu(e)}") from e
        dzis = date.today()
        return {**dane, "nadchodzace": kalendarz_.nadchodzace(dane, dzis, gielda == "US"),
                "podsumowanie": kalendarz_.dywidendy(dane["dywidendy"], dzis), "zrodlo": yahoo.ZRODLO, "pobrano": int(pobrano)}

    zdarzenia_kursu = Pamiec()  # ticker -> wynik bez braków

    @app.get("/api/zdarzenia")
    def zdarzenia(ticker: str):
        """Wyniki, ważne raporty i dni ex-dywidendy z reakcją kursu (D107). Pamięć 30 min; wynik z brakami nie trafia do pamięci."""
        symbol_xtb, gielda = rozbij_lub_400(ticker)
        symbol = symbol_yahoo(ticker)
        if gielda not in gieldy.Z_XTB:
            raise HTTPException(400, "Zdarzenia są tylko dla spółek i ETF-ów.")  # D84: kryptowaluty i waluty

        def policz():
            bledy = []

            def pobrane(zrodlo, f, brak):
                try:
                    return f()
                except HTTPException as e:  # kalendarz: gotowy opis
                    bledy.append(str(e.detail))
                except Exception as e:  # noqa: BLE001 - jawny brak w interfejsie, bez treści błędu sieci
                    bledy.append(f"Brak danych z {zrodlo}: {str(e) if isinstance(e, LookupError) else opis_bledu(e)}")
                return brak
            kal = pobrane(yahoo.ZRODLO, lambda: kalendarz(ticker), None)
            swiece = pobrane(yahoo.ZRODLO, lambda: swiece_z_pamieci(symbol, "1d", "max")[1], [])
            lista = pobrane(raporty_.SEC if gielda == "US" else raporty_.BANKIER, lambda: zr.pobierz_historie_raportow(
                gielda, symbol_xtb, tickery.usa(ticker), ustawienia_.wczytaj(folder_danych).get("sec_user_agent")), [])
            return {"zdarzenia": reakcje.zdarzenia(kal, lista, swiece, gieldy.GIELDY[gieldy.Z_XTB[gielda]], datetime.now(timezone.utc))
                    if swiece else [], "bledy": list(dict.fromkeys(bledy))}
        return zdarzenia_kursu.pobierz(ticker, 30 * 60, policz, trzymaj=lambda w: not w["bledy"])[1]

    pamiec_5 = Pamiec()  # (rodzaj, ticker) -> dane

    def z_pamieci(rodzaj: str, ticker: str, waznosc: int, pobierz_dane, trzymaj=lambda dane: True):
        def dane():
            try:
                return bez_nan(pobierz_dane())
            except Exception as e:  # noqa: BLE001
                raise HTTPException(502, f"Brak danych z {yahoo.ZRODLO}: {opis_bledu(e)}") from e
        pobrano, d = pamiec_5.pobierz((rodzaj, ticker), waznosc, dane, trzymaj)
        return {**d, "pobrano": int(pobrano)}

    def etf(ticker: str) -> bool:
        return next((x.kategoria for x in kt.wszystkie() if x.ticker == ticker), "STOCK") == "ETF"

    @app.get("/api/projekcje")
    def projekcje(ticker: str):
        """Cele i prognozy analityków (D33): Yahoo dla wszystkich giełd; USA dodatkowo trend Finnhub i cel FMP (D18). Pamięć 1 godz."""
        symbol, usa = symbol_yahoo(ticker), tickery.usa(ticker)

        def dane():
            d = zr.pobierz_projekcje(symbol)
            d["finnhub"] = drugie_zrodlo(zr.pobierz_trend, usa, finnhub.ZRODLO)
            d["fmp"] = drugie_zrodlo(zr.pobierz_cel_fmp, usa, fmp.ZRODLO)
            return d
        d = z_pamieci("projekcje", ticker, 3600, dane)
        # historia spoza pamięci: punkt z dzisiejszego otwarcia spółki ma być widoczny od razu
        podzialy, od = d.get("podzialy"), (date.today() - timedelta(days=183)).isoformat()
        historia = [h for h in po_podzialach(baza.historia_celu(ticker, d.get("waluta")), podzialy or []) if h["dzien"] >= od]
        kurs = czesc(lambda: swiece_z_pamieci(symbol, "1d", "6mo")[1], yahoo.ZRODLO)
        swiece = kurs["dane"] or []
        # nieznane podziały: cele mogłyby być w innej skali niż kurs, więc bez wyliczeń
        wyliczona = [] if podzialy is None else cel_z_instytucji(d.get("cele_instytucji") or [], podzialy, swiece,
                                                                 historia[0]["dzien"] if historia else None)
        return {**{k: v for k, v in d.items() if k != "cele_instytucji"}, "zrodlo": yahoo.ZRODLO, "historia": historia,
                "historia_wyliczona": wyliczona, "historia_kursu": {"blad": kurs["blad"], "dane": [[s["t"], s["c"]] for s in swiece]}}

    def z_pamieci_lub_blad(rodzaj: str, klucz: str, waznosc: int, funkcja, zrodlo: str) -> dict:
        """Sekcja z pamięci; błąd źródła jawny i nie trzymany w pamięci (następne otwarcie spróbuje ponownie)."""
        pobrano, w = pamiec_5.pobierz((rodzaj, klucz), waznosc, lambda: czesc(funkcja, zrodlo), lambda w: not w["blad"])
        return {**w, "pobrano": int(pobrano)}

    @app.get("/api/rekomendacje_gpw")
    def rekomendacje_gpw(ticker: str):
        """Rekomendacje biur maklerskich dla GPW (D80, D81): Bankier.pl, link do raportu ze Strefy Inwestorów. Pamięć 6 godz."""
        symbol, gielda = rozbij_lub_400(ticker)
        if gielda != "PL":
            raise HTTPException(400, "Rekomendacje biur maklerskich z Bankier.pl tylko dla spółek z GPW.")
        b = z_pamieci_lub_blad("rekomendacje_gpw", symbol, 6 * 3600, lambda: zr.pobierz_rekomendacje_gpw(symbol), rekomendacje_gpw_.BANKIER)
        s = z_pamieci_lub_blad("raporty_strefy", "", 6 * 3600, zr.pobierz_raporty_strefy, rekomendacje_gpw_.STREFA)
        lista = rekomendacje_gpw_.polacz([dict(r) for r in b["dane"] or []], (s["dane"] or {}).get(symbol, []))
        return {"zrodlo": b["zrodlo"], "rekomendacje": lista, "blad": b["blad"], "pobrano": b["pobrano"],
                "url": rekomendacje_gpw_.URL_BANKIER.format(symbol=symbol), "raporty": {"zrodlo": s["zrodlo"], "blad": s["blad"]}}

    @app.get("/api/fundamenty")
    def fundamenty(ticker: str):
        """Sprawozdania z Yahoo (D33): do 5 lat i 6 kwartałów, w walucie sprawozdań. Pamięć 6 godz."""
        symbol = symbol_yahoo(ticker)
        return {**z_pamieci("fundamenty", ticker, 6 * 3600, lambda: zr.pobierz_fundamenty(symbol)), "zrodlo": yahoo.ZRODLO}

    @app.get("/api/szukaj_szerzej")
    def szukaj_szerzej(ticker: str):
        """Na żądanie (D38): serwisy branżowe do ręcznego sprawdzenia w przeglądarce użytkownika - skaner ich nie czyta."""
        _, gielda = rozbij_lub_400(ticker)
        try:
            b = kt.branze_dla(ticker, gielda)
        except Exception as e:  # noqa: BLE001 - nieudany pierwszy skan nie trafia do pliku: następne otwarcie spróbuje ponownie
            return {"branze": [], "auto": None, "reczne": [], "blad": kt.brak_branzy(e)}
        return {**b, "reczne": branzowe.do_sprawdzenia(kt.nazwa_dla(ticker), b["branze"])}

    @app.get("/api/konkurencja")
    def konkurencja(ticker: str):
        """Konkurenci z wyszukiwarki spółek Yahoo w branży spółki, USA i Europa, notowania główne według Damodarana,
        od największej kapitalizacji (D73, D74); wskaźniki z Yahoo (D33). Pamięć 6 godz."""
        _, gielda = rozbij_lub_400(ticker)
        if gielda not in konkurencja_.NAZWY_GIELD:
            return {"spolki": [], "pobrano": int(time.time()), "blad": "brak źródła konkurencji dla tej giełdy"}

        def dane():
            lista = czesc(zr.pobierz_konkurencje, konkurencja_.ZRODLO, folder_danych, symbol_yahoo(ticker), gielda)
            blad = lista["blad"]
            if blad == ustawienia_.WYLACZONE:
                return {"spolki": [], "blad": f"Damodaran (lista notowań głównych) – {blad}"}
            if blad:
                return {"spolki": [], "blad": f"brak danych z {konkurencja_.ZRODLO} ({blad})" if blad.startswith("błąd") else blad}
            spolki = lista["dane"]["spolki"]
            wyniki = zr.pobierz_porownanie([x["symbol"] for x in spolki])
            return {"spolki": [{**w, "ticker": x["ticker"] or ticker, "gielda": x["gielda"]} for x, w in zip(spolki, wyniki)],
                    "branza": lista["dane"]["branza"], "blad": None}
        # błędu źródła nie trzymamy w pamięci: następne otwarcie spróbuje ponownie
        return {**z_pamieci("konkurencja", ticker, 6 * 3600, dane, lambda w: not w["blad"]), "zrodlo": konkurencja_.ZRODLO}

    kt.swiece_z_pamieci = swiece_z_pamieci
    kt.z_pamieci = z_pamieci
    kt.etf = etf
    kt.kalendarz = kalendarz
    kt.raporty = raporty
    kt.wykres = wykres
