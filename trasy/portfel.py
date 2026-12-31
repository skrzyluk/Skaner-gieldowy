"""Portfel, obserwowane i przeglądane, stan kursów, mapa portfela, wyszukiwarka (D23, D78, D83, D97)."""
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path

from fastapi import Body, HTTPException

import ai
import gieldy
import portfel as portfel_
import tickery
import ustawienia as ustawienia_
from pamiec import Pamiec
from odswiezanie import opis_bledu, opis_kursu
from zrodla import yahoo
from zrodla.wycena import MNIEJSZE

from trasy.wspolne import stary_kurs, bez_ogonkow, trafienie, poczatek_okresu, zmiana_okresu, czesc, WZOR_TICKERA, OKRESY_MAPY, MAX_PRZEGLADANYCH, \
    WAZNOSC_STANU_RYNKU


def dodaj(app, kt) -> None:
    folder_danych, baza, zr, pobierz, odswiezacz = kt.folder, kt.baza, kt.zr, kt.pobierz, kt.odswiezacz

    pamiec = {"klucz": None, "portfel": None}

    def portfel() -> portfel_.Portfel:
        """Najnowszy wyciąg z folderu z ustawień; ponowny odczyt tylko po zmianie pliku."""
        folder = ustawienia_.wczytaj(folder_danych).get("folder_wyciagow")
        if not folder:
            raise LookupError("Nie wskazano folderu z wyciągami XTB (ustawienie folder_wyciagow).")
        plik = portfel_.najnowszy_wyciag(folder)
        klucz = (plik, plik.stat().st_mtime)
        if pamiec["klucz"] != klucz:
            pamiec["portfel"], pamiec["klucz"] = portfel_.wczytaj(plik), klucz
        return pamiec["portfel"]

    # D23, D97: spółki spoza portfela - obserwowane i przeglądane (z wyszukiwarki, najwyżej MAX_PRZEGLADANYCH ostatnich)
    plik_obserwowanych, plik_przegladanych = folder_danych / "obserwowane.json", folder_danych / "przegladane.json"

    BLEDY_LISTY = (OSError, ValueError, KeyError, TypeError)  # plik uszkodzony, np. po zaniku prądu

    def wczytaj_spolki(plik: Path) -> dict[str, portfel_.Pozycja]:
        if not plik.exists():
            return {}
        return {x["ticker"]: portfel_.Pozycja(x["ticker"], x["nazwa"], x.get("kategoria", "STOCK"))
                for x in json.loads(plik.read_text(encoding="utf-8"))}

    def zapisz_spolki(plik: Path, d: dict) -> None:
        tymczasowy = plik.with_suffix(".json.tmp")  # awaria w trakcie zapisu nie zostawi pustej listy
        tymczasowy.write_text(json.dumps([vars(x) for x in d.values()], ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tymczasowy, plik)

    def obserwowane() -> tuple[dict[str, portfel_.Pozycja], str | None]:
        """(spółki, błąd odczytu); przy błędzie lista jest pusta i nie wolno jej zapisać – skasowałaby spółki użytkownika."""
        try:
            return wczytaj_spolki(plik_obserwowanych), None
        except BLEDY_LISTY:
            return {}, "Lista obserwowanych nieczytelna (dane/obserwowane.json) – zapis wstrzymany do naprawy albo usunięcia pliku."

    try:
        przegladane = wczytaj_spolki(plik_przegladanych)  # od najdawniej otwartej
    except BLEDY_LISTY:
        przegladane = {}

    def pozycje_portfela() -> list[portfel_.Pozycja]:
        try:
            return portfel().pozycje
        except (LookupError, OSError, ValueError):
            return []

    # D84: kryptowaluty i pary walut – stała lista, zawsze w panelu
    rynki = [portfel_.Pozycja(t, n, "KRYPTO" if t.endswith(".KR") else "WALUTA") for t, (n, _, _) in tickery.INSTRUMENTY.items()]

    def wszystkie() -> list[portfel_.Pozycja]:
        return pozycje_portfela() + list(obserwowane()[0].values()) + list(przegladane.values()) + rynki

    def nazwa_dla(ticker: str) -> str:
        return next((x.nazwa for x in wszystkie() if x.ticker == ticker), ticker.rpartition(".")[0])

    @app.get("/api/stan")
    def stan():
        teraz = time.time()
        notowania = baza.notowania()
        wynik = {"teraz": int(teraz), "odswiezanie": {"ostatnie": odswiezacz.ostatnie and int(odswiezacz.ostatnie),
                                                      "trwa": odswiezacz.trwa},
                 "portfel": None, "blad_portfela": None, "wersja": app.version, "modele": ai.nazwy_modeli()}
        try:
            p = portfel()
        except (LookupError, OSError, ValueError) as e:
            wynik["blad_portfela"] = str(e)
            p = None
        stany_yahoo = {}

        def opis(poz: portfel_.Pozycja) -> dict:
            symbol, _, przyrostek = poz.ticker.rpartition(".")
            g = gieldy.Z_XTB.get(przyrostek) or (przyrostek.lower() if tickery.rynek(poz.ticker) else None)
            n = notowania.get(poz.ticker)
            # D61: pozycja z giełdy spoza mapowania zostaje na liście z jawnym brakiem danych
            brak = None if przyrostek in tickery.GIELDY or g else f"giełda {przyrostek} nieobsługiwana"
            kurs = None
            if n and n["cena"] is not None:
                kurs = {k: n[k] for k in ("cena", "zmiana_proc", "waluta", "czas", "stan_rynku")}
                kurs["stary"] = stary_kurs(n, teraz)
                if n["stan_rynku"] and teraz - n["pobrano"] < WAZNOSC_STANU_RYNKU:
                    stany_yahoo.setdefault(g, n["stan_rynku"])
            return {"ticker": poz.ticker, "symbol": symbol, "nazwa": poz.nazwa,
                    "kategoria": poz.kategoria, "gielda": g, "kurs": kurs, "akcje": poz.akcje,
                    "zrodlo": n["zrodlo"] if n else yahoo.ZRODLO,
                    "pobrano": n["pobrano"] if n else None, "blad": n["blad"] if n else brak}

        if p:
            # tylko nazwa pliku: pełna ścieżka do prywatnego folderu nie jest potrzebna w interfejsie
            wynik["portfel"] = {"plik": p.plik.name, "stan_na": p.stan_na.isoformat() if p.stan_na else None,
                                "pozycje": [opis(x) for x in p.pozycje]}
        w_portfelu = {x.ticker for x in (p.pozycje if p else [])}
        obs, wynik["blad_obserwowanych"] = obserwowane()
        wynik["obserwowane"] = [opis(x) for t, x in obs.items() if t not in w_portfelu]
        wynik["przegladane"] = [opis(x) for t, x in przegladane.items() if t not in w_portfelu and t not in obs]
        chwila = datetime.fromtimestamp(teraz, timezone.utc)
        wynik["rynki"] = [opis(x) for x in rynki]  # D84
        wynik["sesja_walut"] = gieldy.w_sesji_xtb("FX", chwila)
        wynik["zegary"] = [gieldy.zegar(gieldy.GIELDY[g], chwila, stany_yahoo.get(g)) for g in gieldy.ZEGARY]
        return wynik

    @app.get("/api/mapa")
    def mapa(okres: str = "d"):
        """Mapa portfela (D78): wszystkie pozycje wyciągu XTB. Kurs i zmiana z bazy notowań, sektor i kapitalizacja z Yahoo
        (pamięć 6 godz.), wartość pozycji przeliczona na USD kursem walut z Yahoo (pamięć 1 godz.). Pozycja bez wartości
        zostaje na liście z powodem w `blad`. Okres inny niż dzień (D79): zmiana ze świec dziennych z 2 lat (pamięć
        15 min, wspólna z wykresem) w `okres`, brak w `blad_okresu`."""
        if okres not in OKRESY_MAPY:
            raise HTTPException(400, "Nieznany okres.")
        od = None if okres == "d" else poczatek_okresu(okres, date.today()).isoformat()
        try:
            p = portfel()
        except (LookupError, OSError, ValueError) as e:
            raise HTTPException(404, f"Brak portfela: {e}") from e
        teraz, notowania = time.time(), baza.notowania()

        def fx(waluta: str) -> float:
            glowna = {"GBp": "GBP", "ILA": "ILS", "ZAc": "ZAR"}.get(waluta, waluta)
            kurs = kt.z_pamieci("fx", glowna, 3600, lambda: {"kurs": zr.pobierz_kurs_waluty(glowna)})["kurs"]
            return kurs / 100 if waluta in MNIEJSZE else kurs

        def jedna(poz: portfel_.Pozycja) -> dict:
            symbol = poz.ticker.rpartition(".")[0]
            n = notowania.get(poz.ticker) or {}
            cena, waluta = n.get("cena"), n.get("waluta")
            w = {"ticker": poz.ticker, "symbol": symbol, "nazwa": poz.nazwa, "kategoria": poz.kategoria, "sektor": None,
                 "cena": cena, "waluta": waluta, "zmiana_proc": n.get("zmiana_proc"),
                 "stary": bool(n) and cena is not None and stary_kurs(n, teraz),
                 "wartosc_usd": None, "kapitalizacja_usd": None, "blad": None, "blad_kap": None,
                 "okres": None, "blad_okresu": None}
            ys = tickery.yahoo(poz.ticker)
            if od and ys:
                try:
                    w["okres"] = zmiana_okresu(kt.swiece_z_pamieci(ys, "1d", "2y")[1], od, cena)
                    w["blad_okresu"] = None if w["okres"] else f"brak świec z {yahoo.ZRODLO}"
                except Exception as e:  # noqa: BLE001 - jawny brak zmiany tej pozycji
                    w["blad_okresu"] = f"brak świec z {yahoo.ZRODLO} ({opis_bledu(e)})"
            elif od:
                w["blad_okresu"] = "brak symbolu Yahoo"
            k = czesc(lambda: kt.z_pamieci("klasyfikacja", poz.ticker, 6 * 3600, lambda: zr.pobierz_klasyfikacje(ys)), yahoo.ZRODLO)                 if ys else {"dane": None, "blad": "brak symbolu Yahoo"}
            k = k["dane"] or {}
            w["sektor"] = k.get("sektor")
            if cena is None:
                w["blad"] = f"brak kursu z {yahoo.ZRODLO}" + (f" ({n['blad']})" if n.get("blad") else "")
            elif not poz.akcje:
                w["blad"] = "brak liczby akcji w wyciągu"
            else:
                try:
                    w["wartosc_usd"] = cena * poz.akcje * fx(waluta)
                except Exception:  # noqa: BLE001 - brak kursu walut to jawny brak wartości tej pozycji
                    w["blad"] = f"brak kursu {waluta}/USD z {yahoo.ZRODLO}"
            kap, wk = k.get("kapitalizacja"), k.get("waluta")
            if not kap or not wk:
                w["blad_kap"] = "ETF bez kapitalizacji" if poz.kategoria == "ETF" else f"brak kapitalizacji z {yahoo.ZRODLO}"
            elif wk in MNIEJSZE:
                w["blad_kap"] = f"kapitalizacja dla notowań w {wk} nieobsługiwana"  # jednostka Yahoo niepewna (jak w wycenie)
            else:
                try:
                    w["kapitalizacja_usd"] = kap * fx(wk)
                except Exception:  # noqa: BLE001
                    w["blad_kap"] = f"brak kursu {wk}/USD z {yahoo.ZRODLO}"
            return w

        with ThreadPoolExecutor(8) as pula:
            pozycje = list(pula.map(jedna, p.pozycje))
        return {"pozycje": pozycje, "stan_na": p.stan_na.isoformat() if p.stan_na else None,
                "zrodlo": yahoo.ZRODLO, "pobrano": int(teraz), "okres": okres, "od": od}

    lista_gpw = Pamiec()  # D83: spółki z GPW ze screenera Yahoo, pamięć 24 godz.

    def spolki_gpw() -> list[dict]:
        return lista_gpw.pobierz("GPW", 24 * 3600, lambda: [
            {**x, "klucz": (bez_ogonkow(x["symbol"].removesuffix(".WA")), bez_ogonkow(x["nazwa"]))} for x in zr.pobierz_spolki_gpw()])[1]

    @app.get("/api/szukaj")
    def szukaj(q: str):
        """D83, D84: najpierw kryptowaluty i waluty ze stałej listy i spółki z GPW z listy skanera (bez wielkości liter
        i polskich znaków), potem Yahoo Search bez powtórzeń. Do Yahoo wychodzi tylko fraza."""
        fraza = q.strip()[:60]
        if len(fraza) < 1:
            return {"wyniki": []}
        f = bez_ogonkow(fraza)
        wyniki, blad_gpw, blad_yahoo = [], None, None
        for t, (nazwa, _, _) in tickery.INSTRUMENTY.items():
            symbol = t.rpartition(".")[0]
            if trafienie(f, bez_ogonkow(symbol), bez_ogonkow(nazwa)) is not None:
                wyniki.append({"symbol": symbol, "nazwa": nazwa, "gielda": "kryptowaluty" if t.endswith(".KR") else "waluty",
                               "kategoria": "KRYPTO" if t.endswith(".KR") else "WALUTA", "ticker": t})
        try:
            gpw = sorted(((r, x) for x in spolki_gpw() if (r := trafienie(f, *x["klucz"])) is not None), key=lambda p: p[0])
            wyniki += [{"symbol": x["symbol"].removesuffix(".WA"), "nazwa": x["nazwa"], "gielda": "GPW", "kategoria": "STOCK",
                        "ticker": tickery.z_yahoo(x["symbol"])} for _, x in gpw[:8]]
        except Exception as e:  # noqa: BLE001 - jawny dopisek, wyszukiwarka działa dalej z Yahoo Search
            blad_gpw = f"lista spółek z GPW niedostępna: {opis_bledu(e)}"
        try:
            z_yahoo = zr.pobierz_szukaj(fraza)
        except Exception as e:  # noqa: BLE001
            if not wyniki:
                raise HTTPException(502, f"Brak danych z {yahoo.ZRODLO}: {opis_bledu(e)}") from e
            z_yahoo, blad_yahoo = [], f"brak podpowiedzi z {yahoo.ZRODLO}: {opis_bledu(e)}"
        znane = {w["ticker"] for w in wyniki}
        for w in z_yahoo:
            w["ticker"] = tickery.z_yahoo(w["symbol"], w.pop("gielda_yahoo", None))
            if w["ticker"] is None or w["ticker"] not in znane:
                wyniki.append(w)
        return {"wyniki": wyniki, "blad_gpw": blad_gpw, "blad_yahoo": blad_yahoo}

    def sprawdz(dane: dict) -> portfel_.Pozycja:
        """Granica zaufania: ticker w formacie XTB z obsługiwanej giełdy, nazwa jako krótki tekst."""
        ticker, nazwa = str(dane.get("ticker", "")), str(dane.get("nazwa", "")).strip()[:120]
        if not WZOR_TICKERA.fullmatch(ticker) or ticker.rpartition(".")[2] not in tickery.GIELDY:
            raise HTTPException(400, "Nieprawidłowy symbol.")
        kategoria = "ETF" if dane.get("kategoria") == "ETF" else "STOCK"
        return portfel_.Pozycja(ticker, nazwa or tickery.rozbij(ticker)[0], kategoria)

    @app.post("/api/otworz")
    def otworz(dane: dict = Body(...)):
        """Spółka spoza portfela: kurs pobierany od razu, zostaje na liście Przeglądane (D97); ponad limit wypada
        najdawniej otwarta."""
        poz = sprawdz(dane)
        nowa = poz.ticker not in {x.ticker for x in wszystkie()}
        if nowa or poz.ticker in przegladane:
            przegladane[poz.ticker] = przegladane.pop(poz.ticker, poz)
            while len(przegladane) > MAX_PRZEGLADANYCH:
                przegladane.pop(next(iter(przegladane)))
            zapisz_spolki(plik_przegladanych, przegladane)
        if nowa:
            symbol = tickery.yahoo(poz.ticker)
            wynik = pobierz([symbol]).get(symbol)
            baza.zapisz(poz.ticker, yahoo.ZRODLO, None if isinstance(wynik, Exception) else wynik,
                        opis_kursu(wynik) if isinstance(wynik, Exception) else (None if wynik else "Yahoo nie podało ceny"))
        return {"ticker": poz.ticker}

    @app.post("/api/obserwowane")
    def obserwuj(dane: dict = Body(...)):
        poz = sprawdz(dane)
        obs, blad = obserwowane()
        if blad:
            raise HTTPException(409, blad)
        if dane.get("usun"):
            obs.pop(poz.ticker, None)
        else:
            obs[poz.ticker] = przegladane.pop(poz.ticker, poz)
        zapisz_spolki(plik_obserwowanych, obs)  # najpierw nowa lista: awaria między zapisami nie zgubi spółki
        zapisz_spolki(plik_przegladanych, przegladane)
        return {"ok": True}

    @app.post("/api/odswiez")
    def odswiez():
        odswiezacz.teraz()
        return {"ok": True}

    kt.nazwa_dla = nazwa_dla
    kt.wszystkie = wszystkie
    kt.pozycje_portfela = pozycje_portfela
    kt.portfel = portfel
    kt.pamiec_portfela = pamiec
