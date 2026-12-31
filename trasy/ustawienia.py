"""Ustawienia (D8, D10, D30): folder wyciągów, źródła, model oceny, klucze API (DPAPI), adres dla SEC."""
import os
from pathlib import Path

from fastapi import Body, HTTPException

import ai
import portfel as portfel_
import dziennik
import terminal
import ustawienia as ustawienia_


def dodaj(app, kt) -> None:
    folder_danych, baza, zr, ocena_ai = kt.folder, kt.baza, kt.zr, kt.ocena_ai

    # ---------- Ustawienia (D8, D10, D30): folder wyciągów, klucze API w DPAPI, adres dla SEC ----------
    @app.get("/api/ustawienia")
    def ustawienia_stan():
        u = ustawienia_.wczytaj(folder_danych)
        try:
            p = kt.portfel()
            wyciag = {"plik": p.plik.name, "stan_na": p.stan_na.isoformat() if p.stan_na else None, "pozycji": len(p.pozycje)}
        except (LookupError, OSError, ValueError) as e:
            wyciag = {"blad": str(e)}
        klucze = {n: {"nazwa": nazwa, "zmienna": zmienna, "skad": ustawienia_.klucz(n, folder_danych)[1],
                      "kontrola": u.get("kontrola_kluczy", {}).get(n)} for n, (nazwa, zmienna) in ustawienia_.KLUCZE.items()}
        wyl, sec = ustawienia_.wylaczone(folder_danych), ustawienia_.adres_sec(u.get("sec_user_agent"))
        czytane = [s["branze"] for s in baza.serwisy() if s["stan"] == "aktywny" and not s["platny"]]
        uwagi = {"finnhub": None if klucze["finnhub"]["skad"] else "brak klucza", "fmp": None if klucze["fmp"]["skad"] else "brak klucza",
                 "roic": None if klucze["roic"]["skad"] else "brak klucza",
                 "sec": None if sec else "brak adresu", "claude": None if ai.sciezka_claude() else "brak Claude Code (D7)",
                 "openai": None if "openai" in wyl else ai.stan_openai(),
                 "portale": f"{sum(b != [ustawienia_.AGENCJE] for b in czytane)} aktywnych w Bazie źródeł",
                 "agencje": f"{sum(ustawienia_.AGENCJE in b for b in czytane)} aktywnych w Bazie źródeł"}
        zrodla = [{"id": i, "nazwa": n, "co": co, "gieldy": g, "wymaga": w, "grupa": gr, "wlaczone": i not in wyl, "uwaga": uwagi.get(i)}
                  for i, n, co, g, w, gr in ustawienia_.ZRODLA]
        return {"folder_wyciagow": u.get("folder_wyciagow"), "wyciag": wyciag, "klucze": klucze, "sec": sec, "zrodla": zrodla,
                "model_oceny": ai.wybor_oceny(), "modele_oceny": {k: ai.nazwa_modelu(m) for k, m in ai.MODELE_OCENY.items()}}

    @app.post("/api/ustawienia/model_oceny")
    def ustawienia_model_oceny(dane: dict = Body(...)):
        if dane.get("model") not in ai.MODELE_OCENY:
            raise HTTPException(400, "Nieznany model.")
        ustawienia_.zmien(folder_danych, model_oceny=dane["model"])
        ocena_ai.wznow()
        return ustawienia_stan()

    @app.post("/api/ustawienia/zrodlo")
    def ustawienia_zrodlo(dane: dict = Body(...)):
        if dane.get("id") not in ustawienia_.ID_ZRODEL or not isinstance(dane.get("wlaczone"), bool):
            raise HTTPException(400, "Podaj źródło i stan.")
        wyl = ustawienia_.wylaczone(folder_danych)
        wyl = wyl - {dane["id"]} if dane["wlaczone"] else wyl | {dane["id"]}
        ustawienia_.zmien(folder_danych, wylaczone_zrodla=sorted(wyl) or None)
        return ustawienia_stan()

    @app.post("/api/ustawienia/wyciag")
    def ustawienia_wyciag(dane: dict = Body(...)):
        folder = dane.get("folder")
        if not isinstance(folder, str) or not folder.strip() or not Path(folder.strip()).is_dir():
            raise HTTPException(400, "Nie ma takiego folderu.")
        try:
            portfel_.wczytaj(portfel_.najnowszy_wyciag(folder.strip()))
        except (LookupError, OSError, ValueError) as e:
            raise HTTPException(400, f"Nie zapisano: {e}") from None
        ustawienia_.zmien(folder_danych, folder_wyciagow=folder.strip())
        kt.pamiec_portfela["klucz"] = None
        return ustawienia_stan()

    @app.post("/api/ustawienia/klucz")
    def ustawienia_klucz(dane: dict = Body(...)):
        """Zapisz i sprawdź; pusty klucz = sprawdź obecny (z Ustawień albo ze zmiennej). Klucz odrzucony przez serwis nie jest zapisywany."""
        nazwa, nowy = dane.get("nazwa"), (dane.get("klucz") or "").strip()
        if nazwa not in ustawienia_.KLUCZE or not isinstance(dane.get("klucz", ""), str) or len(nowy) > 200 or any(c.isspace() for c in nowy):
            raise HTTPException(400, "Podaj serwis i klucz bez spacji.")
        k = nowy or ustawienia_.klucz(nazwa, folder_danych)[0]
        if not k:
            raise HTTPException(400, "Wpisz klucz.")
        dziala, odrzucony, opis = zr.sprawdz_klucz(nazwa, k)
        if odrzucony and nowy:
            raise HTTPException(400, f"Nie zapisano: {opis}.")
        if nowy:
            ustawienia_.zapisz_klucz(folder_danych, nazwa, nowy)
        ustawienia_.zapisz_kontrole(folder_danych, nazwa, opis, dziala)
        return ustawienia_stan()

    @app.post("/api/ustawienia/klucz/usun")
    def ustawienia_klucz_usun(dane: dict = Body(...)):
        if dane.get("nazwa") not in ustawienia_.KLUCZE:
            raise HTTPException(400, "Nieznany serwis.")
        ustawienia_.zapisz_klucz(folder_danych, dane["nazwa"], None)
        ustawienia_.zmien(folder_danych, kontrola_kluczy={k: v for k, v in ustawienia_.wczytaj(folder_danych).get(
            "kontrola_kluczy", {}).items() if k != dane["nazwa"]} or None)
        return ustawienia_stan()

    @app.post("/api/ustawienia/logi")
    def ustawienia_logi():
        """D135: okno terminala z dziennikiem na tym komputerze."""
        terminal.logi(folder_danych / dziennik.PLIK)
        return {"ok": True}

    @app.post("/api/ustawienia/monitoring")
    def ustawienia_monitoring():
        """D137: ponowne otwarcie okna monitoringu, które startuje z aplikacją."""
        terminal.monitoring(folder_danych / dziennik.PLIK, os.getpid())
        return {"ok": True}

    @app.post("/api/ustawienia/sec")
    def ustawienia_sec(dane: dict = Body(...)):
        adres = (dane.get("adres") or "").strip() if isinstance(dane.get("adres"), str) else ""
        if not ustawienia_.WZOR_ADRESU.fullmatch(adres):
            raise HTTPException(400, "Podaj adres e-mail.")
        ustawienia_.zmien(folder_danych, sec_user_agent=f"SkanerGieldowy {adres}")
        return ustawienia_stan()
