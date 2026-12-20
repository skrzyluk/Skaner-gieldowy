"""Kontrola jakości i właściciele (etap 5b, D60, D62, D72, D77)."""
import time

import tickery
import ustawienia as ustawienia_
from zrodla import damodaran, finnhub, jakosc as jakosc_, raporty as raporty_, yahoo

from trasy.wspolne import rozbij_lub_400, symbol_yahoo, czesc, przejsciowy


def dodaj(app, kt) -> None:
    folder_danych, zr = kt.folder, kt.zr

    @app.get("/api/jakosc")
    def jakosc(ticker: str):
        """Kontrola jakości (D60, D62): Piotroski F, Altman Z i wskaźniki z Yahoo, ocena względem średniej branży
        Damodarana (zapas: progi ogólne), wartość godziwa: DCF i mnożniki skanera (D72), DCF z FMP (USA), jakość zysku,
        bezpieczeństwo i krótka sprzedaż (D77). Pamięć 6 godz."""
        symbol, (xtb, gielda) = symbol_yahoo(ticker), rozbij_lub_400(ticker)
        brak_etf = {"etf": True, "blad": "ETF nie jest spółką – nie ma własnych sprawozdań", "zrodlo": yahoo.ZRODLO}
        if kt.etf(ticker):
            return {**brak_etf, "pobrano": int(time.time())}
        usa = tickery.usa(ticker)

        def dane():
            d = zr.pobierz_jakosc(symbol)
            if d["info"].get("quoteType") == "ETF":
                return brak_etf
            info = d["info"]
            nazwa = info.get("longName") or info.get("shortName") or kt.nazwa_dla(ticker)
            branza = czesc(zr.pobierz_branze, damodaran.ZRODLO, folder_danych, gielda, xtb, nazwa)
            wycena_branzy = czesc(zr.pobierz_wycene_branzy, damodaran.ZRODLO, folder_danych, gielda, xtb, nazwa)
            dcf = czesc(zr.pobierz_dcf, "Financial Modeling Prep", usa) if usa else {
                "zrodlo": "Financial Modeling Prep", "dane": None,
                "blad": "plan darmowy FMP obejmuje tylko spółki z USA"}
            return jakosc_.policz(d, branza, dcf, wycena_branzy, bool(usa))
        def trzymaj(w):
            return not any(przejsciowy(b) for b in (w.get("blad_branzy"), (w.get("dcf") or {}).get("blad"),
                                                    (w.get("wycena") or {}).get("blad_branzy"), (w.get("wycena") or {}).get("blad_mnoznikow"),
                                                    (w.get("altman") or {}).get("blad")))
        return {"zrodlo": yahoo.ZRODLO, **kt.z_pamieci("jakosc", ticker, 6 * 3600, dane, trzymaj)}

    @app.get("/api/wlasciciele")
    def wlasciciele(ticker: str):
        """Właściciele (D60): struktura i najwięksi inwestorzy z Yahoo; USA – insiderzy z Finnhub (zapas: Yahoo)
        i zgłoszenia 13D/13G z SEC; GPW – akcjonariusze i komunikaty z Bankier.pl. Każda sekcja ma własny stan. Pamięć 6 godz."""
        symbol, (xtb, gielda) = symbol_yahoo(ticker), rozbij_lub_400(ticker)
        if kt.etf(ticker):
            return {"etf": True, "blad": "ETF nie ma akcjonariatu spółki", "pobrano": int(time.time())}
        usa = tickery.usa(ticker)

        def dane():
            brak = {"zrodlo": None, "dane": None, "blad": "brak źródła dla tej giełdy"}
            w = {"etf": False, "yahoo": czesc(zr.pobierz_wlascicieli, yahoo.ZRODLO, symbol), "insiderzy": brak,
                 "zgloszenia": brak, "gpw": None}
            if gielda == "PL":  # GPW: zawiadomienia o akcjonariacie i transakcje osób z zarządu są w komunikatach ESPI
                w.update(insiderzy=None, zgloszenia=None, gpw=czesc(zr.pobierz_akcjonariat, raporty_.BANKIER, xtb))
            elif usa:
                ua = ustawienia_.wczytaj(folder_danych).get("sec_user_agent")
                w["zgloszenia"] = czesc(zr.pobierz_zgloszenia, raporty_.SEC, usa, ua) if ua else {
                    "zrodlo": raporty_.SEC, "dane": None, "blad": "brak adresu kontaktowego dla SEC – wpisz go w Ustawieniach"}
                if (w["zgloszenia"]["dane"] or {}).get("zagraniczny"):
                    w["insiderzy"] = {"zrodlo": raporty_.SEC, "dane": None, "blad": "emitent zagraniczny nie składa Form 4 w SEC"}
                else:
                    w["insiderzy"] = czesc(zr.pobierz_insiderow, finnhub.ZRODLO, usa)
                    if w["insiderzy"]["blad"]:
                        zapas = czesc(zr.pobierz_insiderow_yahoo, yahoo.ZRODLO, symbol)
                        w["insiderzy"] = zapas if not zapas["blad"] else w["insiderzy"]
            return w
        return kt.z_pamieci("wlasciciele", ticker, 6 * 3600, dane,
                         lambda w: not any(przejsciowy((w.get(k) or {}).get("blad")) for k in ("yahoo", "insiderzy", "zgloszenia", "gpw")))
