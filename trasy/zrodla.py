"""Baza źródeł, szukanie portali branżowych (D50, D55) i pokrycie branżowe portfela (D47)."""
import threading
import time

from fastapi import Body, HTTPException

import ai
import tickery
import ustawienia as ustawienia_
from zadania import Zadania
from odswiezanie import CISZA_DO_ARCHIWUM, KONTROLA_CO, NIEUDANE_DO_ARCHIWUM
from zrodla import branzowe, lokalne, portale as portale_

from trasy.wspolne import rozbij_lub_400


def dodaj(app, kt) -> None:
    folder_danych, baza, zr, kontrola_zrodel = kt.folder, kt.baza, kt.zr, kt.kontrola_zrodel

    @app.get("/api/zrodla")
    def zrodla():
        """Baza źródeł (D50) i stan cotygodniowej kontroli."""
        serwisy = baza.serwisy()
        kontrole = [s["kontrola"] for s in serwisy if s["kontrola"]]
        return {"serwisy": serwisy, "kandydaci": baza.kandydaci(), "kontrola": {"ostatnia": kontrola_zrodel.ostatnia or max(kontrole, default=None),
                                                 "co_ile_dni": KONTROLA_CO // 86400, "nieudane_do_archiwum": NIEUDANE_DO_ARCHIWUM,
                                                 "cisza_do_archiwum_dni": CISZA_DO_ARCHIWUM // 86400}}

    # ---------- D55: szukanie portali branżowych dla spółki: w danych i przez Sonnet z siecią, kontrola w kodzie ----------
    szukane = Zadania("szukanie-portali")  # ticker -> sposób szukania; błąd zapisuje szukaj_w_tle w bazie

    def branze_szukania(ticker: str) -> tuple[list[str], dict]:
        _, gielda = rozbij_lub_400(ticker)
        try:
            b = kt.branze_dla(ticker, gielda)
        except Exception as e:  # noqa: BLE001 - jawny stan w interfejsie zamiast HTTP 500 (D106)
            raise HTTPException(502, kt.brak_branzy(e)) from None
        branze = b["branze"] or [x for x in [branzowe.branza_yahoo(b["auto"])] if x]
        if not branze:
            raise HTTPException(400, f"Nie da się ustalić branży spółki ({b['auto'] or 'brak danych z Yahoo'}).")
        return branze, b

    def z_branzami(lista: list[dict], branze: list[str], gielda: str) -> list[dict]:
        """D110: sekcja i opis kandydatów z danych według ich stron głównych; serwis ogólny do „Agencje i serwisy ogólne”,
        przy spółce z GPW do „Polska – rynek” (D13). Bez sekcji z listy = pominięty."""
        if not lista:
            return []
        sekcje = sorted({b for s in baza.serwisy() for b in s["branze"]} | set(branze) | {ustawienia_.AGENCJE})
        opisy = zr.opisy_portali([k["strona"] for k in lista])
        wynik = zr.przypisz_portale([(k["nazwa"], k["strona"], o) for k, o in zip(lista, opisy)], sekcje, folder_danych / "claude")
        ogolna = "Polska – rynek" if gielda == "PL" else ustawienia_.AGENCJE
        return [{**k, "branza": ogolna if (w := wynik[k["strona"]])[0] == ustawienia_.AGENCJE else w[0], "skad": f"{k['skad']} – {w[1]}"}
                for k in lista if k["strona"] in wynik]

    def szukaj_w_tle(ticker: str, sposob: str, branze: list[str]) -> None:
        blad, lista = None, []
        try:
            t = branzowe.tematy_spolki(folder_danych, ticker)
            nazwy = tuple(n for n in (t["nazwy"] or [lokalne.bez_formy_prawnej(kt.nazwa_dla(ticker))]) if len(n) >= 3)
            serwisy = baza.serwisy()
            byli = baza.kandydaci(None)
            pomin = {portale_.host(s["adres"]) for s in serwisy}
            if sposob == "dane":  # czekający z danych tej spółki są sprawdzani od nowa (D110)
                pomin |= {k["host"] for k in byli if k["stan"] != "nowy" or k["ticker"] != ticker or not k["skad"].startswith("w danych")}
                lista = portale_.z_danych(kt.wiadomosci(ticker)["artykuly"], pomin)
            else:
                pomin |= {k["host"] for k in byli if k["branza"] in branze}
                znane = sorted({s["nazwa"] for s in serwisy if set(branze) & set(s["branze"])} | {k["nazwa"] for k in byli if k["branza"] in branze})
                lista = zr.szukaj_portali({"nazwa": kt.nazwa_dla(ticker), "symbol": tickery.rozbij(ticker)[0]}, branze, znane,
                                       folder_danych / "claude")
            lista = list({portale_.host(k["strona"]): {**k, "host": portale_.host(k["strona"])} for k in lista
                          if portale_.host(k["strona"]) not in pomin}.values())
            if sposob == "dane":
                lista = z_branzami(lista, branze, tickery.rozbij(ticker)[1])
            lista = zr.kontroluj_portale(lista, nazwy, tuple(t["tematy"]))
            baza.zapisz_kandydatow(ticker, lista, int(time.time()))
        except Exception as e:  # noqa: BLE001 - jawny stan w interfejsie: typ błędu, bez treści
            blad = str(e) if isinstance(e, (LookupError, RuntimeError)) else type(e).__name__
        baza.zapisz_szukanie(ticker, sposob, int(time.time()), len(lista), blad)

    @app.get("/api/portale")
    def portale(ticker: str):
        branze, b = branze_szukania(ticker)
        return {"branza": branze[0], "nowa": not b["branze"], "auto": b["auto"], "w_toku": szukane.w_toku().get(ticker),
                "szukania": baza.szukania(ticker), "kandydaci": [k for k in baza.kandydaci() if k["ticker"] == ticker]}

    @app.post("/api/portale/szukaj")
    def portale_szukaj(dane: dict = Body(...)):
        ticker, sposob = dane.get("ticker"), dane.get("sposob")
        if not isinstance(ticker, str) or sposob not in ("dane", "siec"):
            raise HTTPException(400, "Podaj ticker i sposób: dane albo siec.")
        branze, _ = branze_szukania(ticker)
        if not szukane.start(ticker, szukaj_w_tle, ticker, sposob, branze, wartosc=sposob):
            return {"w_toku": szukane.w_toku().get(ticker, sposob)}
        return {"w_toku": sposob}

    @app.post("/api/portale/decyzja")
    def portale_decyzja(dane: dict = Body(...)):
        """Dodaj do bazy (tylko kandydat, który przeszedł kontrolę) albo odrzuć; odrzucony nie wraca w szukaniach."""
        id_, dodaj = dane.get("id"), dane.get("dodaj")
        if not isinstance(id_, int) or not isinstance(dodaj, bool):
            raise HTTPException(400, "Podaj id i dodaj: true/false.")
        k = next((x for x in baza.kandydaci() if x["id"] == id_), None)
        if not k:
            raise HTTPException(404, "Nie ma takiego kandydata do decyzji.")
        if dodaj and (k["blad"] or not k["kanal"]):
            raise HTTPException(400, "Kandydat nie przeszedł kontroli – nie można go dodać.")
        baza.zdecyduj_kandydat(id_, "dodany" if dodaj else "odrzucony")
        if dodaj:
            skad = "odkryty w danych" if k["skad"].startswith("w danych") else f"propozycja {ai.MODELE['portale']}"
            baza.uzupelnij_serwisy([{"nazwa": k["nazwa"], "adres": k["kanal"], "html": k["kanal"] == k["strona"], "branze": [k["branza"]],
                                     "platny": False, "skad": f"{skad} ({k['ticker']}), {time.strftime('%Y-%m-%d')}"}])
            branzowe.przypisz_nowa_branze(folder_danych, k["branza"])
            kt.newsy.zapomnij()  # wiadomości spółek z tej branży pobiorą nowy serwis przy następnym otwarciu
            kontrola_zrodel.opisz_w_tle()
        return {"ok": True}

    @app.post("/api/zrodla/przywroc")
    def przywroc(dane: dict = Body(...)):
        if not isinstance(dane.get("id"), int) or not baza.przywroc_serwis(dane["id"]):
            raise HTTPException(404, "Nie ma takiego serwisu w archiwum.")
        return {"ok": True}

    # ---------- D47: pokrycie branżowe spółek z portfela i artykuły serwisów dla portfela (Baza źródeł) ----------
    pokrycie = {"czas": None, "spolki": [], "serwisy": {}, "blad": None}
    blokada_pokrycia, liczone = threading.Lock(), Zadania("pokrycie")

    def licz_pokrycie() -> None:
        """Artykuły z portali branżowych z 7 dni dla każdej spółki z portfela, liczone jak w sekcji spółki:
        bez powtórzeń rekomendacji i bez artykułów, które według AI dotyczą innej spółki."""
        blad = None
        try:
            teraz, agencje_wyl = time.time(), "agencje" in ustawienia_.wylaczone(folder_danych)
            spolki = []
            for x in kt.pozycje_portfela():
                if x.kategoria != "STOCK":
                    continue
                try:
                    sekcje = kt.branze_dla(x.ticker, tickery.rozbij(x.ticker)[1])["branze"]
                except Exception:  # noqa: BLE001 - spółka bez branży: jawne 0 portali
                    sekcje = []
                t = branzowe.tematy_spolki(folder_danych, x.ticker)
                gielda = tickery.rozbij(x.ticker)[1]
                spolki.append({"ticker": x.ticker, "nazwa": x.nazwa, "branze": sekcje, "portale": kt.serwisy_spolki(sekcje, gielda != "PL"),
                               "serwisy": kt.serwisy_spolki(sekcje if agencje_wyl else kt.z_agencjami(sekcje, gielda), gielda != "PL"),
                               "nazwy": [*(t["nazwy"] or [x.nazwa]), *lokalne.wszystkie(lokalne.zapisane(folder_danych, x.ticker))],
                               "tematy": t["tematy"]})
            wyniki = zr.pobierz_branzowe(spolki)
            lista, serwisy = [], {}
            for x in spolki:
                w = wyniki[x["ticker"]]
                arts = [a for a in w["artykuly"] if not a.rekomendacja and (a.czas is None or teraz - a.czas <= 7 * 86400)]
                oceny = baza.oceny(x["ticker"], [a.tytul for a in arts])
                arts = [a for a in arts if a.temat or (oceny.get(a.tytul) or {}).get("dotyczy") != "inny"]  # temat nie wymienia spółki
                for a in arts:  # artykuł z kilku serwisów liczy się każdemu z nich
                    for s in {a.wydawca, *a.takze}:
                        serwisy.setdefault(s, set()).add(a.url)
                # pokrycie spółki (D47) to portale branżowe, bez agencji (D95)
                arts, portale = [a for a in arts if a.kanal != ustawienia_.AGENCJE], {s[1] for s in x["portale"]}
                lista.append({"ticker": x["ticker"], "nazwa": x["nazwa"], "branze": x["branze"], "portale": len(x["portale"]),
                              "artykuly": len(arts), "bledy": [b for b in w["bledy"] if b in portale]})
            with blokada_pokrycia:
                pokrycie.update(czas=int(teraz), spolki=lista, serwisy={k: len(v) for k, v in serwisy.items()})
        except Exception as e:  # noqa: BLE001 - jawny stan w interfejsie: typ błędu
            blad = str(e) if str(e) == ustawienia_.WYLACZONE else type(e).__name__
        with blokada_pokrycia:
            pokrycie.update(blad=blad)

    @app.get("/api/pokrycie")
    def pokrycie_spolek():
        """Wynik z pamięci; liczenie w tle przy pierwszym wejściu i gdy wynik starszy niż 30 min (jak wiadomości)."""
        with blokada_pokrycia:
            wynik = dict(pokrycie)
        if wynik["czas"] is None or time.time() - wynik["czas"] > 30 * 60:
            liczone.start("portfel", licz_pokrycie)  # nic nie robi, gdy liczenie już trwa
        return {**wynik, "w_toku": bool(liczone.w_toku()), "szukane": szukane.w_toku()}
