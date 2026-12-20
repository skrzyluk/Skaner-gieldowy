"""Nowe oceny Kontroli jakości (D77, pomiar P13 – ANALIZA 11.2): tworzenie wartości (ROIC wobec kosztu kapitału branży),
jakość zysku i rozwodnienie, bezpieczeństwo (pokrycie odsetek, dywidenda z FCF, Beneish M-Score), krótka sprzedaż (USA).

Dane z dwóch ostatnich rocznych sprawozdań Yahoo (`jakosc.lata_ze_sprawozdan`) i z Ticker.info. Brak pola to jawny stan
„brak danych”, nigdy zero. Banki i ubezpieczyciele: ROIC, rozliczenia memoriałowe, pokrycie odsetek i Beneish – nie dotyczy
(zysk operacyjny i przepływy liczone inaczej)."""
from datetime import datetime, timezone

ND = {"poziom": "nd", "tekst": "nie dotyczy"}
BRAK = {"poziom": None, "tekst": "brak danych"}
# Beneish M-Score: pola z obu lat
POLA_BENEISH = ["Accounts Receivable", "Total Revenue", "Cost Of Revenue", "Current Assets", "Net PPE", "Total Assets",
                "Depreciation And Amortization", "Selling General And Administration", "Current Liabilities", "Long Term Debt",
                "Net Income", "Operating Cash Flow"]


def _o(poziom: str, tekst: str) -> dict:
    return {"poziom": poziom, "tekst": tekst}


def _trzy(x: float, progi: tuple, teksty: tuple, nizej_lepiej: bool = True) -> dict:
    """Ocena progowa: progi (a, b); nizej_lepiej – x ≤ a dobry, ≤ b przeciętny, wyżej słaby (odwrotnie dla ≥)."""
    a, b = progi
    i = (0 if x <= a else 1 if x <= b else 2) if nizej_lepiej else (0 if x >= a else 1 if x >= b else 2)
    return _o(("dobry", "sredni", "slaby")[i], teksty[i])


def _poz(klucz, nazwa, wartosc, ocena, prog=None, dopisek=None) -> dict:
    """ocena False (wartość None przy ocenie progowej) – jawny brak danych."""
    return {"klucz": klucz, "nazwa": nazwa, "wartosc": wartosc, **(ocena if isinstance(ocena, dict) else BRAK),
            "prog": prog, "dopisek": dopisek}


def _dziel(a, b):
    return a / b if a is not None and b not in (None, 0) else None


def roic(t: dict, p: dict | None, fin: bool, wacc: float | None) -> list[dict]:
    """ROIC = EBIT × (1 − stopa podatku) / kapitał zainwestowany (średnia z początku i końca roku), w procentach."""
    if fin:
        return [_poz("roic", "ROIC", None, ND, dopisek="banki i ubezpieczyciele – zamiast tego ROE")]
    kz = [x for x in (t.get("Invested Capital"), (p or {}).get("Invested Capital")) if x is not None]
    ebit, podatek = t.get("EBIT"), t.get("Tax Rate For Calcs")
    x = _dziel(ebit * (1 - podatek), sum(kz) / len(kz)) if ebit is not None and podatek is not None and kz else None
    if x is not None and sum(kz) <= 0:
        return [_poz("roic", "ROIC", None, _o(None, "ujemny kapitał zainwestowany – bez oceny"))]
    x = None if x is None else x * 100
    if x is None or wacc is None:
        o = BRAK if x is None else _o(None, "bez kosztu kapitału branży – bez oceny")
        return [_poz("roic", "ROIC", x, o)]
    w = wacc * 100
    o = _o("dobry", "tworzy wartość") if x > w + 2 else _o("sredni", "na granicy") if x >= w else _o("slaby", "niszczy wartość")
    return [_poz("roic", "ROIC", x, o, dopisek=f"koszt kapitału branży {w:.1f}%".replace(".", ",")),
            _poz("nadwyzka", "Nadwyżka ROIC nad kosztem kapitału", x - w, _o(o["poziom"], o["tekst"]))]


def jakosc_zysku(t: dict, p: dict | None, fin: bool) -> list[dict]:
    zn, fcf, ocf, akt = t.get("Net Income"), t.get("Free Cash Flow"), t.get("Operating Cash Flow"), t.get("Total Assets")
    wynik = []
    if fin:  # przepływy banku to głównie depozyty i kredyty – FCF nie mówi o jakości zysku
        wynik.append(_poz("fcf_zysk", "FCF / zysk netto", None, ND))
    elif zn is not None and zn <= 0:
        wynik.append(_poz("fcf_zysk", "FCF / zysk netto", None, _o(None, "strata – bez oceny")))
    else:
        x = _dziel(fcf, zn)
        wynik.append(_poz("fcf_zysk", "FCF / zysk netto", x,
                          x is not None and _trzy(x, (0.9, 0.6), ("zysk pokryty gotówką", "przeciętna", "zysk słabo pokryty gotówką"), False),
                          "dobry ≥ 0,9 · słaby < 0,6"))
    if fin:
        wynik.append(_poz("sloan", "Rozliczenia memoriałowe", None, ND))
    else:
        x = _dziel(zn - ocf, akt) if zn is not None and ocf is not None else None
        x = None if x is None else x * 100
        wynik.append(_poz("sloan", "Rozliczenia memoriałowe", x,
                          x is not None and _trzy(x, (5, 10), ("zysk z gotówki", "przeciętne", "zysk „papierowy”")),
                          "(zysk − przepływy operacyjne) / aktywa · słaby > 10%"))
    a0, a1 = t.get("Ordinary Shares Number"), (p or {}).get("Ordinary Shares Number")
    x = (a0 / a1 - 1) * 100 if a0 and a1 else None
    wynik.append(_poz("akcje", "Liczba akcji r/r", x,
                      x is not None and _trzy(x, (0, 2), ("bez rozwodnienia", "lekkie rozwodnienie", "rozwodnienie")), "słaby > +2% rocznie"))
    x = _dziel(t.get("Stock Based Compensation"), t.get("Total Revenue"))
    x = None if x is None else x * 100
    wynik.append(_poz("sbc", "Wynagrodzenia w akcjach (SBC)", x,
                      x is not None and _trzy(x, (3, 10), ("niskie", "umiarkowane", "wysokie")), "% przychodów · słaby > 10%"))
    return wynik


def beneish(t: dict, p: dict | None) -> float | None:
    """Beneish M-Score (8 składników, Beneish 1999); None, gdy brak któregoś pola albo dzielenie przez zero."""
    if not p or any(r.get(f) is None for r in (t, p) for f in POLA_BENEISH):
        return None
    try:
        dsri = (t["Accounts Receivable"] / t["Total Revenue"]) / (p["Accounts Receivable"] / p["Total Revenue"])
        mb = lambda r: (r["Total Revenue"] - r["Cost Of Revenue"]) / r["Total Revenue"]  # noqa: E731
        gmi = mb(p) / mb(t)
        jakosc_aktywow = lambda r: 1 - (r["Current Assets"] + r["Net PPE"]) / r["Total Assets"]  # noqa: E731
        aqi = jakosc_aktywow(t) / jakosc_aktywow(p)
        sgi = t["Total Revenue"] / p["Total Revenue"]
        amort = lambda r: r["Depreciation And Amortization"] / (r["Depreciation And Amortization"] + r["Net PPE"])  # noqa: E731
        depi = amort(p) / amort(t)
        sga = lambda r: r["Selling General And Administration"] / r["Total Revenue"]  # noqa: E731
        sgai = sga(t) / sga(p)
        lew = lambda r: (r["Current Liabilities"] + r["Long Term Debt"]) / r["Total Assets"]  # noqa: E731
        lvgi = lew(t) / lew(p)
        tata = (t["Net Income"] - t["Operating Cash Flow"]) / t["Total Assets"]
    except ZeroDivisionError:
        return None
    return -4.84 + 0.92 * dsri + 0.528 * gmi + 0.404 * aqi + 0.892 * sgi + 0.115 * depi - 0.172 * sgai + 4.679 * tata - 0.327 * lvgi


def bezpieczenstwo(t: dict, p: dict | None, fin: bool, bez_dywidendy: bool) -> list[dict]:
    wynik = []
    ebit, ods = t.get("EBIT"), t.get("Interest Expense")
    if fin:
        wynik.append(_poz("odsetki", "Pokrycie odsetek", None, ND))
    elif not ods and (t.get("Net Interest Income") or 0) > 0:  # Yahoo nie podaje kosztu odsetek, gdy przychody odsetkowe go przewyższają
        wynik.append(_poz("odsetki", "Pokrycie odsetek", None, _o("dobry", "odsetki netto dodatnie")))
    elif ebit is not None and ebit <= 0 and ods:
        wynik.append(_poz("odsetki", "Pokrycie odsetek", ebit / ods, _o("slaby", "zysk operacyjny ujemny"), "EBIT / odsetki · słaby < 3×"))
    else:
        x = _dziel(ebit, ods)
        wynik.append(_poz("odsetki", "Pokrycie odsetek", x,
                          x is not None and _trzy(x, (8, 3), ("bezpieczne", "przeciętne", "zagrożone"), False), "EBIT / odsetki · słaby < 3×"))
    dyw, fcf, nazwa = t.get("Cash Dividends Paid"), t.get("Free Cash Flow"), "Dywidenda z wolnych przepływów"
    if fin:
        wynik.append(_poz("dywidenda", nazwa, None, ND))
    elif not dyw:  # Yahoo pomija wiersz, gdy spółka nie płaci – potwierdzenie w info (brak stopy dywidendy)
        wynik.append(_poz("dywidenda", nazwa, None, _o("nd", "nie wypłaca") if bez_dywidendy else BRAK))
    elif fcf is None:
        wynik.append(_poz("dywidenda", nazwa, None, BRAK))
    elif fcf <= 0:
        wynik.append(_poz("dywidenda", nazwa, None, _o("slaby", "wypłata przy ujemnym FCF")))
    else:
        x = abs(dyw) / fcf * 100
        wynik.append(_poz("dywidenda", nazwa, x, _trzy(x, (60, 100), ("pokryta z zapasem", "na granicy", "ponad FCF")),
                          "wypłacone dywidendy / FCF · słaby > 100%"))
    if fin:
        wynik.append(_poz("beneish", "Beneish M-Score", None, ND))
    else:
        x = beneish(t, p)
        wynik.append(_poz("beneish", "Beneish M-Score", x,
                          x is not None and _trzy(x, (-2.22, -1.78), ("niskie ryzyko upiększania", "do obserwacji", "ryzyko upiększania wyników")),
                          "8 składników z 2 lat · słaby > −1,78"))
    return wynik


def krotka_sprzedaz(info: dict, usa: bool) -> dict:
    """Krótka sprzedaż z Yahoo (tylko USA, dane co 2 tygodnie): {pozycje, data} albo {blad}."""
    if not usa:
        return {"blad": "Yahoo Finance podaje krótką sprzedaż tylko dla spółek z USA"}
    proc, dni, data = info.get("shortPercentOfFloat"), info.get("shortRatio"), info.get("dateShortInterest")
    if proc is None and dni is None:
        return {"blad": "Yahoo Finance nie podaje krótkiej sprzedaży tej spółki"}
    proc = None if proc is None else proc * 100
    return {"data": datetime.fromtimestamp(data, timezone.utc).strftime("%Y-%m-%d") if data else None,
            "pozycje": [_poz("krotka", "Akcje w krótkiej sprzedaży", proc,
                             proc is not None and _trzy(proc, (3, 10), ("niska", "podwyższona", "wysoka")), "% akcji w obrocie · słaby > 10%"),
                        _poz("krotka_dni", "Dni na pokrycie", dni,
                             dni is not None and _trzy(dni, (3, 7), ("krótko", "przeciętnie", "długo")), "krótka sprzedaż / średni dzienny obrót")]}


def policz(lata: list[dict], info: dict, fin: bool, usa: bool, wacc: float | None) -> dict:
    if not lata:
        return {"blad": "brak sprawozdań rocznych w Yahoo"}
    t, p = lata[0], lata[1] if len(lata) > 1 else None
    sekcje = {"tworzenie": roic(t, p, fin, wacc), "zysk": jakosc_zysku(t, p, fin), "bezpieczenstwo": bezpieczenstwo(t, p, fin, not info.get("dividendRate"))}
    oceny = [x["poziom"] for s in sekcje.values() for x in s if x["klucz"] != "nadwyzka"]
    licz = {k: oceny.count(k) for k in ("dobry", "sredni", "slaby", "nd")}
    return {**sekcje, "okres": t["okres"], "krotka": krotka_sprzedaz(info, usa), "licznik": licz}
