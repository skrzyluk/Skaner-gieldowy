"""Wydarzenia (D63), streszczenia raportów (D64), podsumowania (D65) i analiza treści (D48) – zadania AI w tle."""
import re
import threading
import time
from datetime import date

import httpx
from fastapi import Body, HTTPException
from fastapi.responses import FileResponse

import ai
import podsumowania as podsumowania_
import raport as raport_
import tickery
import ustawienia as ustawienia_
from zadania import Zadania
from zrodla import raporty as raporty_, roic, tresc as tresc_

from trasy.wspolne import OKRESY_ANALIZY, do_analizy, rozbij_lub_400


def dodaj(app, kt) -> None:
    folder_danych, baza, zr = kt.folder, kt.baza, kt.zr

    # ---------- D63: wydarzenia – Sonnet łączy artykuły z 7 dni w wydarzenia; wynik w bazie ----------
    ukladane = Zadania("wydarzenia", ai.opis_bledu)  # ticker -> sprawdzanie w sieci
    kolej_sonneta = threading.Lock()  # jedno wywołanie Sonneta naraz (limit Pro), także D64 i D65

    def ukladaj_wydarzenia(ticker: str, spolka: dict, zd: list[dict], siec: bool) -> None:
        with kolej_sonneta:
            wynik = zr.uloz_wydarzenia(zd, spolka, folder_danych / "claude", siec)
        baza.zapisz_wydarzenia(ticker, int(time.time()), ai.MODEL_WYDARZEN, siec, [z["zdarzenie"] for z in zd], wynik)

    def stan_wydarzen(ticker: str, siec: bool | None) -> dict:
        """siec None: przy otwarciu – ułożenie bez sieci tylko bez wcześniejszego wyniku albo gdy doszły nowe zdarzenia
        wartościowe i minęły 2 godz. (D63); True: „Sprawdź w sieci” – zawsze, o ile nic nie trwa."""
        d = kt.wiadomosci(ticker)
        spolka, teraz = d["spolka"], time.time()
        zd = ai.zdarzenia_spolki(d["artykuly"], teraz)
        zapis = baza.wydarzenia(ticker)
        nowe = [z["zdarzenie"] for z in zd if z["wartosciowy"] and z["zdarzenie"] not in set(zapis["zdarzenia"] if zapis else ())]
        czeka = d["ai"]["czeka"] or d["ai"]["watki"]  # Haiku jeszcze ocenia tytuły albo układa wątki
        blad = ukladane.blad(ticker, ai.PRZERWA_PO_BLEDZIE)
        if "claude" in ustawienia_.wylaczone(folder_danych):
            blad, czeka = ustawienia_.WYLACZONE, False
        elif not czeka and zd:
            auto = siec is None and not blad and (zapis is None or (nowe and teraz - zapis["czas"] >= 2 * 3600))
            if siec or auto:
                ukladane.start(ticker, ukladaj_wydarzenia, ticker, spolka, zd, bool(siec), wartosc=bool(siec))
        if not zd and d["ai"]["blad"] and not blad:
            blad = d["ai"]["blad"]
        trwa = ukladane.w_toku()
        w_toku = ticker in trwa and ("siec" if trwa[ticker] else "tytuly")
        return {"wydarzenia": zapis and zapis["wynik"], "czas": zapis and zapis["czas"], "siec": bool(zapis and zapis["siec"]),
                "model": ai.MODELE["wydarzenia"], "w_toku": w_toku or None, "ocena": bool(czeka), "czeka": d["ai"]["czeka"],
                "nowe": len(nowe) if zapis else 0, "nastepne": zapis and zapis["czas"] + 2 * 3600,
                "zdarzen": len(zd), "artykulow": sum(z["artykulow"] for z in zd), "blad": blad or None}

    @app.get("/api/wydarzenia")
    def wydarzenia(ticker: str):
        rozbij_lub_400(ticker)
        return stan_wydarzen(ticker, None)

    @app.post("/api/wydarzenia")
    def wydarzenia_siec(dane: dict = Body(...)):
        ticker = dane.get("ticker")
        if not isinstance(ticker, str):
            raise HTTPException(400, "Podaj ticker.")
        rozbij_lub_400(ticker)
        return stan_wydarzen(ticker, True)

    # ---------- D64: streszczenie raportu wynikowego (sam najnowszy, starsze na żądanie) i rozmowy o wynikach ----------
    streszczane = Zadania("streszczenie", ai.opis_bledu)  # (ticker, url, rodzaj)
    RODZAJE_STRESZCZEN = ("raport", "rozmowa")

    def streszczaj(ticker: str, raport: dict, rodzaj: str) -> None:
        spolka = {"nazwa": kt.nazwa_dla(ticker), "symbol": tickery.rozbij(ticker)[0]}
        if rodzaj == "raport":
            try:
                dokumenty = zr.pobierz_tresc_raportu(raport, ustawienia_.wczytaj(folder_danych).get("sec_user_agent"))
            except httpx.HTTPError as e:  # bez treści błędu httpx (adres, nagłówki)
                raise LookupError(f"nie udało się pobrać raportu z {raport['zrodlo']} ({type(e).__name__})") from e
            with kolej_sonneta:
                wynik = zr.streszcz_raport(spolka, raport, dokumenty, folder_danych / "claude")
        else:
            try:
                zapis = zr.pobierz_rozmowe(tickery.usa(ticker), ai.data_raportu(raport))
            except httpx.HTTPError as e:
                raise LookupError(f"nie udało się pobrać zapisu rozmowy z {roic.ZRODLO} ({type(e).__name__})") from e
            if zapis is None:
                wynik = {"znaleziono": False, "zrodlo": "", "serwis": roic.ZRODLO}
                baza.zapisz_streszczenie(ticker, raport["url"], rodzaj, int(time.time()), ai.MODEL_RAPORTOW, wynik)
                return
            with kolej_sonneta:
                wynik = zr.streszcz_rozmowe(spolka, raport, zapis, folder_danych / "claude")
        baza.zapisz_streszczenie(ticker, raport["url"], rodzaj, int(time.time()), ai.MODEL_RAPORTOW, wynik)

    def zacznij_streszczenie(ticker: str, raport: dict, rodzaj: str) -> None:
        streszczane.start((ticker, raport["url"], rodzaj), streszczaj, ticker, raport, rodzaj)

    def stan_streszczen(ticker: str) -> dict:
        """Najnowszy raport wynikowy streszczany sam, raz (po błędzie: nie wcześniej niż po przerwie); reszta na żądanie."""
        _, gielda = rozbij_lub_400(ticker)
        lista = [r for r in kt.raporty(ticker)["raporty"] if raporty_.streszczalny(r)]
        zapis, wyl = baza.streszczenia(ticker), ustawienia_.wylaczone(folder_danych)
        if lista and "claude" not in wyl and "raport" not in zapis.get(lista[0]["url"], {}):
            if not streszczane.blad((ticker, lista[0]["url"], "raport"), ai.PRZERWA_PO_BLEDZIE):
                zacznij_streszczenie(ticker, lista[0], "raport")
        adresy = {r["url"] for r in lista}
        w_toku = [(u, r) for (t_, u, r) in streszczane.w_toku() if t_ == ticker]
        return {"streszczalne": [r["url"] for r in lista], "rozmowa": gielda != "PL", "model": ai.MODELE["raporty"],
                "streszczenia": {u: v for u, v in zapis.items() if u in adresy},
                "w_toku": [{"url": u, "rodzaj": r} for u, r in w_toku],
                "bledy": [{"url": u, "rodzaj": r, "blad": b[0]} for (t_, u, r), b in streszczane.bledy().items() if t_ == ticker],
                "blad": ustawienia_.WYLACZONE if "claude" in wyl else None,
                "blad_rozmowy": ustawienia_.WYLACZONE if "claude" in wyl or "roic" in wyl else None}

    @app.get("/api/streszczenia")
    def streszczenia(ticker: str):
        return stan_streszczen(ticker)

    @app.post("/api/streszczenia")
    def streszczenie_start(dane: dict = Body(...)):
        """Na żądanie: „Streść” (starszy raport) albo „Streść rozmowę o wynikach” – tylko raport z listy skanera."""
        ticker, url, rodzaj = dane.get("ticker"), dane.get("url"), dane.get("rodzaj")
        if not isinstance(ticker, str) or rodzaj not in RODZAJE_STRESZCZEN:
            raise HTTPException(400, "Podaj ticker, adres raportu i rodzaj: raport albo rozmowa.")
        _, gielda = rozbij_lub_400(ticker)
        raport = next((r for r in kt.raporty(ticker)["raporty"] if r["url"] == url and raporty_.streszczalny(r)), None)
        if raport is None:
            raise HTTPException(400, "To nie jest komunikat o wynikach z listy raportów spółki.")
        if rodzaj == "rozmowa" and gielda == "PL":
            raise HTTPException(400, "Rozmowy o wynikach tylko dla spółek spoza GPW.")
        zacznij_streszczenie(ticker, raport, rodzaj)
        return stan_streszczen(ticker)

    # ---------- D65: podsumowania dnia, tygodnia i miesiąca z Wnioskami; dzień sam, reszta na żądanie ----------
    podsumowywane = Zadania("podsumowanie", ai.opis_bledu)  # (ticker, okres)

    def dane_podsumowania(ticker: str, okres: str, teraz: float) -> tuple[dict, list[str], dict, dict]:
        """(wejście dla AI, nazwy zdarzeń, info do zapisu, stan wiadomości): artykuły bieżące i z archiwum, wydarzenia,
        streszczenia raportów z okresu, kalendarz i zmiana kursu (liczy skaner)."""
        d = kt.wiadomosci(ticker)
        od = int(teraz - podsumowania_.OKRESY[okres])
        z_archiwum, archiwum_od = baza.archiwum(ticker, od)
        adresy = {a["url"] for a in d["artykuly"]}
        artykuly = d["artykuly"] + kt.z_ocenami(ticker, [a for a in z_archiwum if a["url"] not in adresy])[0]
        zd, wszystkich = podsumowania_.zdarzenia(artykuly, teraz, okres)
        try:
            lista_ir = kt.raporty(ticker)["raporty"]
        except Exception:  # noqa: BLE001 - podsumowanie bez raportów; lista ma własny stan w zakładce
            lista_ir = []
        zapis_st = baza.streszczenia(ticker)
        rap = [{"tytul": r["tytul"], "czas": r["czas"], "wynik": zapis_st[r["url"]]["raport"]["wynik"]} for r in lista_ir
               if r.get("czas") and r["czas"] >= od and "raport" in zapis_st.get(r["url"], {})]
        try:
            kal = kt.kalendarz(ticker)["nadchodzace"]
        except HTTPException:
            kal = []
        try:
            kurs = podsumowania_.kurs(kt.wykres(ticker, "1d", "3mo")["swiece"], okres, teraz)
        except HTTPException as e:
            kurs = {"blad": e.detail}
        waluta = (baza.notowania().get(ticker) or {}).get("waluta")
        we = podsumowania_.wejscie(d["spolka"], okres, teraz, zd, (baza.wydarzenia(ticker) or {}).get("wynik"), rap, kurs, waluta, kal)
        info = {"zdarzen": len(zd), "wszystkich": wszystkich, "artykulow": sum(z["artykulow"] for z in zd),
                "wydarzen": len(we["wydarzenia"]), "raporty": [r["tytul"] for r in rap], "kurs": {**kurs, "waluta": waluta},
                "kalendarz": bool(kal), "archiwum_od": archiwum_od}
        return we, [z["zdarzenie"] for z in zd], info, d

    def podsumowuj(ticker: str, okres: str, we: dict, nazwy: list[str], info: dict) -> None:
        with kolej_sonneta:
            wynik = zr.podsumuj(we, folder_danych / "claude")
        baza.zapisz_podsumowanie(ticker, okres, int(time.time()), ai.MODEL_PODSUMOWAN, nazwy, info, wynik)

    def stan_podsumowania(ticker: str, okres: str, na_zadanie: bool) -> dict:
        """Dzień: sam, gdy nie ma podsumowania z dziś albo doszły nowe zdarzenia wartościowe i minęły 2 godz.;
        tydzień i miesiąc: tylko na żądanie. Bez zdarzeń i raportów z okresu – bez wywołania (jawny stan)."""
        teraz = time.time()
        we, nazwy, info, d = dane_podsumowania(ticker, okres, teraz)
        zapis, klucz = baza.podsumowanie(ticker, okres), (ticker, okres)
        stare = set(zapis["zdarzenia"]) if zapis else set()
        nowe = [z for z in we["zdarzenia"] if z["zdarzenie"] not in stare] if zapis else []
        czeka = d["ai"]["czeka"] or d["ai"]["watki"]
        pusto = not we["zdarzenia"] and not we["raporty"]
        blad = podsumowywane.blad(klucz, None if na_zadanie else ai.PRZERWA_PO_BLEDZIE)
        if "claude" in ustawienia_.wylaczone(folder_danych):
            blad, czeka = ustawienia_.WYLACZONE, False
        elif not czeka and not pusto:
            dzis = date.today().isoformat()
            auto = okres == "d" and not blad and (zapis is None or date.fromtimestamp(zapis["czas"]).isoformat() != dzis
                                                   or (any(z["wartosciowy"] for z in nowe) and teraz - zapis["czas"] >= 2 * 3600))
            if (na_zadanie or auto) and klucz not in podsumowywane.w_toku():
                podsumowywane.zapomnij_blad(klucz)  # przed startem: szybki błąd nowego podsumowania nie może zniknąć
                if podsumowywane.start(klucz, podsumowuj, ticker, okres, we, nazwy, info):
                    blad = None
        w_toku = klucz in podsumowywane.w_toku()
        return {"okres": okres, "wynik": zapis and zapis["wynik"], "czas": zapis and zapis["czas"], "info": zapis and zapis["info"],
                "model": ai.MODELE["podsumowania"], "w_toku": w_toku, "ocena": bool(czeka), "czeka": d["ai"]["czeka"],
                "pusto": pusto, "nowe": len(nowe), "teraz": {k: info[k] for k in ("zdarzen", "wszystkich", "artykulow")},
                "archiwum_od": info["archiwum_od"], "sprawdzono": int(teraz), "blad": blad or None}

    @app.get("/api/podsumowania")
    def podsumowania(ticker: str, okres: str = "d"):
        rozbij_lub_400(ticker)
        if okres not in podsumowania_.OKRESY:
            raise HTTPException(400, "Okres: d, t albo m.")
        return stan_podsumowania(ticker, okres, False)

    @app.post("/api/podsumowania")
    def podsumowania_start(dane: dict = Body(...)):
        """„Podsumuj”: nowe podsumowanie okresu, o ile nic nie trwa i są dane."""
        ticker, okres = dane.get("ticker"), dane.get("okres")
        if not isinstance(ticker, str) or okres not in podsumowania_.OKRESY:
            raise HTTPException(400, "Podaj ticker i okres: d, t albo m.")
        rozbij_lub_400(ticker)
        return stan_podsumowania(ticker, okres, True)

    # ---------- D48: pogłębiona analiza treści na żądanie (model z ai.MODELE_ANALIZY), raport HTML w dane/raporty ----------
    folder_raportow = folder_danych / "raporty"
    analizowane = Zadania("analiza")  # (ticker, klucz) -> model; błąd zapisuje analizuj_w_tle w bazie (D99)

    def serwisy_platne() -> set[str]:
        return {tresc_.host(s["adres"]) for s in baza.serwisy() if s["platny"]}

    def analizuj_w_tle(ticker: str, klucz: str, model: str, artykuly: list[dict]) -> None:
        teraz, plik, blad = int(time.time()), None, None
        try:
            # D98: serwisy płatne nie trafiają do modelu ani do raportu
            z_trescia = [a for a in zr.pobierz_tresci(artykuly, serwisy_platne()) if a["stan"] != "pominiety"]
            if not z_trescia:
                raise LookupError(raport_.BEZ_TRESCI)
            tytul = f"Analiza treści: wiadomości {OKRESY_ANALIZY[int(klucz)]}"
            nazwa = kt.nazwa_dla(ticker)
            wynik = zr.analizuj({"nazwa": nazwa, "symbol": tickery.rozbij(ticker)[0]}, tytul, z_trescia, model, folder_danych / "claude")
            wysilek = {"medium": "średni", "high": "wysoki"}[ai.WYSILEK_ANALIZY[model]]
            html_, _ = raport_.zloz(tytul, f"{nazwa} ({ticker})", f"{ai.MODELE[f'analiza_{model}']}, wysiłek: {wysilek}", teraz,
                                    z_trescia, wynik)
            folder_raportow.mkdir(parents=True, exist_ok=True)
            plik = f"{re.sub(r'[^A-Za-z0-9]', '', ticker)}-{teraz}-{model}.html"
            (folder_raportow / plik).write_text(html_, encoding="utf-8")
        except Exception as e:  # noqa: BLE001 - jawny stan w interfejsie: typ błędu, bez treści
            blad = str(e) if isinstance(e, (LookupError, RuntimeError)) else type(e).__name__
        baza.zapisz_analize(ticker, klucz, model, teraz, plik, len(artykuly), blad)

    @app.post("/api/analiza")
    def analiza_start(dane: dict = Body(...)):
        ticker, model, okres = dane.get("ticker"), dane.get("model"), dane.get("okres")
        if not isinstance(ticker, str) or model not in ai.MODELE_ANALIZY or okres not in OKRESY_ANALIZY or isinstance(okres, bool):
            raise HTTPException(400, f"Podaj ticker, okres (1, 3, 7 albo 365) i model: {", ".join(ai.MODELE_ANALIZY)}.")
        rozbij_lub_400(ticker)
        klucz = str(okres)
        artykuly = do_analizy(kt.wiadomosci(ticker)["artykuly"], okres, serwisy_platne())
        if not artykuly:
            raise HTTPException(400, "Brak artykułów do analizy w tym zakresie.")
        if not analizowane.start((ticker, klucz), analizuj_w_tle, ticker, klucz, model, artykuly, wartosc=model):
            return {"w_toku": analizowane.w_toku().get((ticker, klucz), model)}
        return {"w_toku": model}

    @app.get("/api/analiza")
    def analiza_stan(ticker: str):
        w_toku = {k: m for (t, k), m in analizowane.w_toku().items() if t == ticker}
        ostatnie = {}
        for r in baza.analizy(ticker):  # najnowsza analiza dla zakresu, niezależnie od modelu
            # przed D96 klucz miał rodzaj („pozostale:7”) – starszy raport jest dostępny, dopóki nie ma nowego
            o = ostatnie.setdefault(r["klucz"].rpartition(":")[2], {**r, "raport": None})
            if r["plik"]:  # D99: ostatni udany raport zostaje obok błędu; jego czas jest w nazwie pliku
                czas = int(r["plik"].split("-")[-2])
                if not o["raport"] or czas > o["raport"]["czas"]:
                    o["raport"] = {"model": r["model"], "czas": czas, "url": f"/raporty/{r['plik']}"}
        return {"w_toku": w_toku, "ostatnie": ostatnie}

    @app.get("/raporty/{plik}")
    def raport_plik(plik: str):
        sciezka = folder_raportow / plik
        if not re.fullmatch(rf"[A-Za-z0-9]+-\d+-({'|'.join(ai.MODELE_ANALIZY)})\.html", plik) or not sciezka.exists():
            raise HTTPException(404, "Nie ma takiego raportu.")
        # druga linia obrony obok html.escape: raport nie uruchamia skryptów ani nie wczytuje zasobów
        return FileResponse(sciezka, media_type="text/html; charset=utf-8",
                            headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})
