"""Wiadomości spółki z kanałów, branże spółki i oceny AI tytułów (D13, D39, D42–D46)."""
import time

import ai
import dziennik
import podsumowania as podsumowania_
import tickery
import ustawienia as ustawienia_
from pamiec import Pamiec
from odswiezanie import opis_bledu
from zrodla import branzowe, lokalne, wiadomosci as wiadomosci_

from trasy.wspolne import OKRESY_ANALIZY, do_analizy, rozbij_lub_400


def dodaj(app, kt) -> None:
    folder_danych, baza, zr, ocena_ai = kt.folder, kt.baza, kt.zr, kt.ocena_ai

    newsy = Pamiec()  # ticker -> (artykuły, stany kanałów, spółka)

    def branze_dla(ticker: str, gielda: str) -> dict:
        """Sekcje branżowe spółki (D39); branże założone w bazie źródeł pod nazwą z Yahoo też pasują (D55).
        Zapas, gdy Yahoo nie poda branży: lista firm Damodarana (D106).
        Kryptowaluty mają stałą sekcję, pary walut żadnej (D84, D109)."""
        if r := tickery.rynek(ticker):
            return {"branze": [branzowe.KRYPTOWALUTY] if r == "KR" else [], "auto": None}
        znane = {b for s in baza.serwisy() for b in s["branze"]}

        def zapas():
            try:
                return zr.branza_zapasowa(folder_danych, gielda, tickery.rozbij(ticker)[0], kt.nazwa_dla(ticker))
            except Exception:  # noqa: BLE001 - lista niedostępna albo wyłączona: zostaje błąd Yahoo
                return None
        return branzowe.branze_spolki(folder_danych, ticker, gielda, lambda t: zr.pobierz_klasyfikacje(tickery.yahoo(t)), znane, zapas)

    def brak_branzy(e: Exception) -> str:
        return f"nie udało się ustalić branży (Yahoo Finance: {opis_bledu(e)}; Damodaran: brak spółki na liście)"

    def z_agencjami(sekcje: list[str], gielda: str) -> list[str]:
        """D95: agencje i serwisy ogólne dla spółek i kryptowalut; GPW ma „Polska – rynek” (D13), pary walut bez nazwy do szukania."""
        return sekcje if gielda in ("PL", "FX") else [*sekcje, ustawienia_.AGENCJE]

    def serwisy_spolki(sekcje: list[str], prasa_lokalna: bool) -> list[tuple]:
        """Portale sekcji; te z 13 krajów (D121) tylko tam, gdzie skaner szuka w prasie lokalnej (D117)."""
        return [s for s in baza.serwisy_dla(sekcje) if prasa_lokalna or s[2] not in branzowe.KRAJ_KANALU]

    @app.get("/api/wiadomosci")
    def wiadomosci(ticker: str, odswiez: bool = False):
        """Artykuły z kanałów właściwych dla giełdy (D13); odświeżane co 30 min (plan: wiadomości co 30 min),
        na żądanie od razu, z kanałami branżowymi (D87)."""

        def zbierz():
            symbol, gielda = rozbij_lub_400(ticker)
            try:  # branże spółki (D39); nieudany pierwszy skan = wiadomości bez kanałów branżowych, bez przerwania
                wpis = branze_dla(ticker, gielda)
            except Exception:  # noqa: BLE001
                wpis = {"branze": [], "auto": None}
            sekcje = wpis["branze"]
            # D117, D126: prasa 13 krajów dla każdej spółki; nie dla kryptowalut, walut i ETF-ów. Portale z 13 krajów poza GPW (D121)
            szukaj_lokalnie = not tickery.rynek(ticker) and not (wpis["auto"] or "").startswith("ETF")
            t, serwisy = branzowe.tematy_spolki(folder_danych, ticker), serwisy_spolki(
                z_agencjami(sekcje, gielda), szukaj_lokalnie and gielda != "PL")
            if odswiez:
                wiadomosci_.zapomnij(s[2] for s in serwisy)
            nazwa, nazwy_lokalne, blad_nazw = kt.nazwa_dla(ticker), {}, None
            if szukaj_lokalnie:
                try:
                    nazwy_lokalne = lokalne.nazwy_spolki(folder_danych, ticker, nazwa, zr.pobierz_nazwy_lokalne)
                except Exception as e:  # noqa: BLE001 - szukanie idzie dalej po nazwie łacińskiej, powód w stanach kanałów
                    blad_nazw = opis_bledu(e)
            nazwy = tuple(dict.fromkeys([*(t["nazwy"] or [lokalne.bez_formy_prawnej(nazwa)]), *lokalne.wszystkie(nazwy_lokalne)])) if nazwy_lokalne else tuple(t["nazwy"])
            artykuly, stany = zr.pobierz_wiadomosci(gielda, nazwa, symbol, tickery.yahoo(ticker), tickery.usa(ticker),
                                                    tuple(serwisy), nazwy, tuple(t["tematy"]),
                                                    *((nazwy_lokalne,) if szukaj_lokalnie else ()))
            for s in stany:  # błąd kanału to stan, nie wyjątek, więc z_wpisem go nie widzi
                if s.get("blad") and s["blad"] != ustawienia_.WYLACZONE:
                    dziennik.wpis("BŁĄD", f"{s['kanal']}: {s['blad']}")
            if blad_nazw:
                stany = [*stany, {"kanal": "Wikidata – nazwy lokalne", "ile": 0, "blad": blad_nazw}]
            baza.archiwizuj(ticker, artykuly, int(time.time()), podsumowania_.PRZECHOWYWANIE)  # D65: miesiąc potrzebuje 30 dni
            return artykuly, stany, {"nazwa": nazwa, "symbol": symbol, "branze": sekcje, "tematy": t["tematy"],
                                     **({"nazwy_lokalne": lokalne.wszystkie(nazwy_lokalne)} if nazwy_lokalne else {})}

        def trzymaj(w):  # zawiodły wszystkie kanały: następne otwarcie spróbuje ponownie (D100)
            return w[0] or not w[1] or any(not s["blad"] for s in w[1])
        # odświeżenie na żądanie: ujemna ważność; nieudane zostawia wcześniejszy zapis w pamięci
        pobrano, (artykuly, stany, spolka) = newsy.pobierz(ticker, -1 if odswiez else 30 * 60, zbierz, trzymaj)
        # stan AI także sprzed odczytu bazy: wynik zapisany w trakcie odczytu nie może wyglądać na koniec pracy
        czekalo, ukladal = ocena_ai.czeka(ticker), ocena_ai.uklada_watki(ticker)
        artykuly, oceny = z_ocenami(ticker, artykuly)
        # bez oceny albo z oceną sprzed D46 (bez wagi) - do Haiku; wydawca pomaga odróżnić szum (D46)
        # D125: najpierw kraj giełdy, potem USA i Europa, na końcu reszta świata
        ocena_ai.zglos(ticker, spolka, [a["tytul"] for a in sorted(artykuly, key=lambda a: a.get("grupa", 1)) if (oceny.get(a["tytul"]) or {}).get("waga") is None],
                       {a["tytul"]: a["wydawca"] for a in artykuly})
        return {"pobrano": int(pobrano), "artykuly": artykuly, "kanaly": stany, "spolka": spolka,
                "do_analizy": {o: len(do_analizy(artykuly, o)) for o in OKRESY_ANALIZY},  # D96: liczba na pasku „Pogłęb analizę treści”
                "ai": {"model": ai.model_oceny(), "gotowe": len(oceny), "czeka": ocena_ai.czeka(ticker) or czekalo,
                       "watki": ocena_ai.uklada_watki(ticker) or ukladal, "blad": ocena_ai.blad}}

    def z_ocenami(ticker: str, artykuly: list[dict]) -> tuple[list[dict], dict]:
        """AI (D42, D43, D37, D44, D46): tytuł po polsku, trafność, zdarzenie, wątek i waga z bazy; (artykuły, oceny)."""
        tytuly = [a["tytul"] for a in artykuly]
        pl = baza.tlumaczenia([t for t in tytuly if ai.wymaga_tlumaczenia(t)])
        oceny = baza.oceny(ticker, tytuly)
        watki = baza.watki(ticker, [o["zdarzenie"] for o in oceny.values()])
        return [{**a, "tytul_pl": (pl.get(a["tytul"]) or {}).get("pl"), "dotyczy": (o := oceny.get(a["tytul"]) or {}).get("dotyczy"),
                 "zdarzenie": o.get("zdarzenie"), "watek": watki.get(o.get("zdarzenie")),
                 "rekomendacja": a["rekomendacja"] or bool(o.get("rekomendacja")), "waga": o.get("waga"), "powod": o.get("powod"),
                 "kraj": lokalne.kraj_wydawcy(a)}
                for a in artykuly], oceny

    kt.branze_dla = branze_dla
    kt.brak_branzy = brak_branzy
    kt.z_agencjami = z_agencjami
    kt.serwisy_spolki = serwisy_spolki
    kt.wiadomosci = wiadomosci
    kt.z_ocenami = z_ocenami
    kt.newsy = newsy
