"""Kalendarz spółki i podsumowanie dywidend z danych Yahoo (zrodla/yahoo.kalendarz). Bez sieci - testowane w Skaner-testy."""
from datetime import date, timedelta


def pora_wynikow(godzina_ny: str | None) -> str | None:
    """USA: publikacja przed otwarciem albo po zamknięciu sesji (czas nowojorski z Yahoo; 00:00 = godzina nieznana)."""
    if not godzina_ny or godzina_ny == "00:00":
        return None
    if godzina_ny < "09:30":
        return "przed sesją"
    return "po sesji" if godzina_ny >= "16:00" else None


def nadchodzace(dane: dict, dzis: date, usa: bool) -> list[dict]:
    """Zdarzenia od dziś: najbliższe wyniki (z konsensusem), dzień ex-dywidendy, wypłata dywidendy."""
    d0, z = dzis.isoformat(), []
    nw = dane["nastepne_wyniki"]
    daty = [d for d in nw["daty"] if d]
    if not daty:  # zapas: przyszła data z listy wyników bez wyniku rzeczywistego
        daty = [w["data"] for w in dane["wyniki"] if w["data"] >= d0 and w["eps_rzeczywisty"] is None][:1]
    if daty and daty[-1] >= d0:
        w = next((w for w in dane["wyniki"] if w["data"] == daty[0]), None)
        z.append({"rodzaj": "wyniki", "data": daty[0], "data_do": daty[-1] if len(daty) > 1 else None,
                  "szacowana": bool(nw["szacowana"]), "pora": pora_wynikow(w["godzina_ny"]) if usa and w else None,
                  "eps_sr": nw["eps_sr"] if nw["eps_sr"] is not None else (w or {}).get("eps_oczekiwany"),
                  "eps_min": nw["eps_min"], "eps_max": nw["eps_max"], "przychody_sr": nw["przychody_sr"]})
    dyw = dane["dywidenda"]
    kwota = next((x["kwota"] for x in dane["dywidendy"] if x["data"] == dyw["ex"]), None)
    if dyw["ex"] and dyw["ex"] >= d0:
        z.append({"rodzaj": "dywidenda_ex", "data": dyw["ex"], "kwota": kwota})
    if dyw["wyplata"] and dyw["wyplata"] >= d0:
        z.append({"rodzaj": "dywidenda_wyplata", "data": dyw["wyplata"], "kwota": kwota})
    return sorted(z, key=lambda x: x["data"])


def dywidendy(lista: list[dict], dzis: date) -> dict:
    """Sumy roczne (10 lat), wzrost 5 lat z pełnych lat (CAGR), suma z 12 miesięcy, 12 ostatnich wypłat."""
    lista = [x for x in lista if x["kwota"] is not None]  # NaN z Yahoo (po bez_nan: None) nie wchodzi do sum
    lata: dict[int, list] = {}
    for x in lista:
        s = lata.setdefault(int(x["data"][:4]), [0.0, 0])
        s[0] += x["kwota"]
        s[1] += 1
    roczne = []
    for r in sorted(lata, reverse=True)[:10]:
        poprz = lata.get(r - 1)
        roczne.append({"rok": r, "suma": lata[r][0], "ile": lata[r][1], "w_toku": r == dzis.year,
                       "zmiana_proc": (lata[r][0] / poprz[0] - 1) * 100 if poprz and poprz[0] and r != dzis.year else None})
    a, b = lata.get(dzis.year - 1, [0])[0], lata.get(dzis.year - 6, [0])[0]
    od = (dzis - timedelta(days=365)).isoformat()
    return {"roczne": roczne, "cagr_5l_proc": ((a / b) ** 0.2 - 1) * 100 if a > 0 and b > 0 else None,
            "suma_12m": sum(x["kwota"] for x in lista if x["data"] > od) if lista else None,
            "ostatnie": lista[-12:][::-1]}
