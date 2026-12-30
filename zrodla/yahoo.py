"""Kursy z Yahoo Finance (yfinance). Wychodzi tylko symbol Yahoo."""
import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import pandas as pd
import yfinance as yf

ZRODLO = "Yahoo Finance"


@dataclass(frozen=True)
class Notowanie:
    cena: float
    zmiana_proc: float | None
    waluta: str | None
    czas: int            # regularMarketTime, sekundy UTC: czas ostatniej transakcji
    stan_rynku: str | None  # marketState: REGULAR, PRE, POST, CLOSED…


def z_info(info: dict) -> Notowanie | None:
    """Notowanie z odpowiedzi Ticker.info; None, gdy Yahoo nie podało ceny albo czasu."""
    cena, czas = info.get("regularMarketPrice"), info.get("regularMarketTime")
    if cena is None or not czas:
        return None
    return Notowanie(float(cena), info.get("regularMarketChangePercent"), info.get("currency"),
                     int(czas), info.get("marketState"))


# D27: interwał świecy -> (interwał Yahoo, najdłuższy zakres w dniach, na jaki Yahoo pozwala)
INTERWALY = {"1m": ("1m", 7), "5m": ("5m", 60), "15m": ("15m", 60), "30m": ("30m", 60),
             "1h": ("1h", 730), "4h": ("1h", 730), "1d": ("1d", None), "1wk": ("1wk", None), "1mo": ("1mo", None)}
ZAKRESY = {"1d": 1, "5d": 5, "1mo": 31, "3mo": 92, "6mo": 183, "ytd": 366, "1y": 366, "2y": 731, "5y": 1827, "max": None}
DZIENNE = {"1d", "1wk", "1mo"}


def dozwolone(interwal: str, zakres: str) -> bool:
    if interwal not in INTERWALY or zakres not in ZAKRESY:
        return False
    limit, dni = INTERWALY[interwal][1], ZAKRESY[zakres]
    return limit is None or (dni is not None and dni <= limit)


def historia(symbol: str, interwal: str, zakres: str) -> list[dict]:
    """Świece OHLC; czas t: sekundy UTC (śródsesyjne) albo 'RRRR-MM-DD' (dzienne i dłuższe)."""
    if not dozwolone(interwal, zakres):
        raise ValueError(f"Yahoo nie udostępnia świec {interwal} dla zakresu {zakres}")
    dzienne = interwal in DZIENNE
    df = yf.Ticker(symbol).history(period=zakres, interval=INTERWALY[interwal][0], prepost=not dzienne,
                                   auto_adjust=False, actions=False)
    if df.empty:
        return []
    if interwal == "1d":
        df = _napraw_dzienne(symbol, df)[0]
    elif dzienne and _zamrozone(df).any():  # D69: tydzień i miesiąc z naprawionych świec dziennych
        d, ile = _napraw_dzienne(symbol, yf.Ticker(symbol).history(period=zakres, interval="1d", auto_adjust=False,
                                                                     actions=False))
        if ile:
            df = d.resample("W-MON" if interwal == "1wk" else "MS", label="left", closed="left").agg(SKLADANIE).dropna()
    if interwal == "4h":
        # świece 4 godz. składane z godzinowych, liczone od północy czasu giełdy
        df = df.resample("4h", origin="start_day").agg(SKLADANIE).dropna()
    df = df.dropna(subset=["Open", "High", "Low", "Close"])
    return [{"t": i.strftime("%Y-%m-%d") if dzienne else int(i.timestamp()),
             "o": float(r.Open), "h": float(r.High), "l": float(r.Low), "c": float(r.Close),
             "v": float(r.Volume) if r.Volume == r.Volume else None}
            for i, r in df.iterrows()]


SKLADANIE = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
GODZINOWE_DNI = 729  # Yahoo daje świece godzinowe najwyżej 730 dni wstecz


def _zamrozone(df: pd.DataFrame) -> pd.Series:
    """Świece bez obrotu z jedną ceną – Yahoo powtarza ostatnią cenę (P9: spółka z GPW 14.10–04.12.2026, GPW 05–06.10.2026)."""
    return (df["Volume"].fillna(0) == 0) & (df["Open"] == df["High"]) & (df["High"] == df["Low"]) & (df["Low"] == df["Close"])


def napraw_zamrozone(dzienne: pd.DataFrame, godzinowe: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """D69: zamrożone świece dzienne zastąpione świecami złożonymi z godzinowych z obrotem z tego samego dnia giełdy
    (pomiar: na zdrowych dniach zamknięcie zgodne co do grosza). Dzień bez godzinowych z obrotem – brak transakcji
    (np. mało płynny ETF) – zostaje jak u Yahoo. Zwraca (świece, ile naprawiono)."""
    maska = _zamrozone(dzienne)
    g = godzinowe.dropna(subset=["Open", "High", "Low", "Close"])
    g = g[g["Volume"] > 0]
    if not maska.any() or g.empty:
        return dzienne, 0
    dni = g.groupby(g.index.date).agg(SKLADANIE)
    wynik, ile, kol = dzienne.copy(), 0, list(SKLADANIE)
    for i in dzienne.index[maska]:
        if i.date() in dni.index:
            wynik.loc[i, kol] = dni.loc[i.date(), kol].to_numpy()
            ile += 1
    return wynik, ile


def _napraw_dzienne(symbol: str, dzienne: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    maska = _zamrozone(dzienne)
    if not maska.any():
        return dzienne, 0
    od = max(dzienne.index[maska].min(), pd.Timestamp.now(tz=dzienne.index.tz) - pd.Timedelta(days=GODZINOWE_DNI))
    godzinowe = yf.Ticker(symbol).history(start=od.strftime("%Y-%m-%d"), interval="1h", auto_adjust=False, actions=False)
    return napraw_zamrozone(dzienne, godzinowe)


def _proc(x, mnoznik=100):
    return None if x is None else x * mnoznik


def klasyfikacja(symbol: str) -> dict:
    """Typ instrumentu, sektor, branża i kraj - do przypisania sekcji branżowych (D39); kapitalizacja w walucie notowań
    - do mapy portfela (D78)."""
    i = yf.Ticker(symbol).info
    return {"typ": i.get("quoteType"), "sektor": i.get("sector"), "branza": i.get("industry"), "kraj": i.get("country"),
            "kapitalizacja": i.get("marketCap"), "waluta": i.get("currency")}


def profil(symbol: str) -> dict:
    """Wskaźniki strony spółki. Jednostki Yahoo (pomiar 2026-12-03): dividendYield już w %, reszta ułamki.
    Wolumen i zmienność liczone z historii dziennej, bo averageDailyVolume10Day bywa 0 (np. na GPW)."""
    t = yf.Ticker(symbol)
    i = t.info
    cena = i.get("regularMarketPrice")
    h = _napraw_dzienne(symbol, t.history(period="3mo", interval="1d", auto_adjust=False, actions=False))[0]  # D69
    zwroty = (h["Close"] / h["Close"].shift(1)).dropna().tail(30)
    zmiennosc = float((zwroty.apply(math.log).std() * math.sqrt(252)) * 100) if len(zwroty) >= 20 else None
    wolumen = h["Volume"].tail(10)
    rozklad = None
    try:
        r = t.recommendations
        if r is not None and not r.empty:
            w = r[r["period"] == "0m"]
            if not w.empty:
                rozklad = {k: int(w.iloc[0][k]) for k in ("strongBuy", "buy", "hold", "sell", "strongSell")}
    except Exception:  # noqa: BLE001 - brak rekomendacji to jawny brak w interfejsie
        pass
    eps = []
    try:
        e = t.earnings_history
        if e is not None and not e.empty:
            eps = [{"kwartal": idx.strftime("%Y-%m-%d"), "oczekiwany": row.get("epsEstimate"),
                    "rzeczywisty": row.get("epsActual"), "niespodzianka_proc": _proc(row.get("surprisePercent"))}
                   for idx, row in e.tail(4).iterrows()]
    except Exception:  # noqa: BLE001
        pass
    cel = i.get("targetMeanPrice")
    dlug, gotowka = i.get("totalDebt"), i.get("totalCash")
    return {
        "nazwa": i.get("longName") or i.get("shortName"), "sektor": i.get("sector"), "branza": i.get("industry"),
        "waluta": i.get("currency"), "cena": cena,
        "karty": {"kapitalizacja": i.get("marketCap"), "cz_ttm": i.get("trailingPE"),
                  "dywidenda_proc": i.get("dividendYield"), "wyplata_proc": _proc(i.get("payoutRatio"))},
        "statystyki": {"zmiana_1r_proc": _proc(i.get("52WeekChange")),
                       "wolumen_10d": float(wolumen.mean()) if len(wolumen) and wolumen.sum() > 0 else None,
                       "beta": i.get("beta"), "zmiennosc_30d_proc": zmiennosc,
                       "od_szczytu_proc": (cena / i["fiftyTwoWeekHigh"] - 1) * 100 if cena and i.get("fiftyTwoWeekHigh") else None},
        "wskazniki": {"cs": i.get("priceToSalesTrailing12Months"), "roe_proc": _proc(i.get("returnOnEquity")),
                      "marza_netto_proc": _proc(i.get("profitMargins")),
                      "dlug_netto": dlug - gotowka if dlug is not None and gotowka is not None else None,
                      "waluta_sprawozdan": i.get("financialCurrency")},
        "konsensus": {"cel_sredni": cel, "cel_min": i.get("targetLowPrice"), "cel_max": i.get("targetHighPrice"),
                      "liczba": i.get("numberOfAnalystOpinions"), "rekomendacja": i.get("recommendationKey"),
                      "rozklad": rozklad,
                      # potencjał w walucie notowania (zasada w CLAUDE.md); cel Yahoo jest w walucie kursu
                      "potencjal_proc": (cel / cena - 1) * 100 if cel and cena else None},
        "eps": eps,
    }


def _liczba(x):
    return None if x is None or x != x else float(x)  # x != x: NaN z pandas


def _data(x) -> str | None:
    return x.isoformat() if hasattr(x, "isoformat") else None


def kalendarz(symbol: str) -> dict:
    """Wyniki (daty z konsensusem EPS) i dywidendy. Daty dywidend z historii to dni ex-dywidendy;
    kwoty na akcję w walucie notowania, skorygowane przez Yahoo o splity."""
    t = yf.Ticker(symbol)
    i, k = t.info, t.calendar or {}
    try:
        ed = t.earnings_dates
    except Exception:  # noqa: BLE001 - Yahoo bywa bez dat wyników (np. ETF): jawny brak w interfejsie
        ed = None
    wyniki, strefa = [], i.get("exchangeTimezoneName") or "America/New_York"  # D107: dzień w czasie giełdy (Yahoo podaje nowojorski: wyniki spółki z GPW 18.11 zamiast 19.11)
    if ed is not None and not ed.empty:
        for idx, row in ed.sort_index().iterrows():
            wyniki.append({"czas": int(idx.timestamp()), "data": idx.tz_convert(strefa).strftime("%Y-%m-%d"),
                           "godzina_ny": idx.tz_convert("America/New_York").strftime("%H:%M"),
                           "eps_oczekiwany": _liczba(row.get("EPS Estimate")), "eps_rzeczywisty": _liczba(row.get("Reported EPS")),
                           "niespodzianka_proc": _liczba(row.get("Surprise(%)"))})
    d = t.dividends
    dywidendy = [] if d is None else [{"czas": int(idx.timestamp()), "data": idx.strftime("%Y-%m-%d"), "kwota": float(v)}
                                      for idx, v in d.items()]
    return {"waluta": i.get("currency"), "wyniki": wyniki, "dywidendy": dywidendy,
            "nastepne_wyniki": {"daty": [_data(x) for x in k.get("Earnings Date") or []],
                                "szacowana": i.get("isEarningsDateEstimate"),
                                "eps_sr": _liczba(k.get("Earnings Average")), "eps_min": _liczba(k.get("Earnings Low")),
                                "eps_max": _liczba(k.get("Earnings High")), "przychody_sr": _liczba(k.get("Revenue Average"))},
            "dywidenda": {"ex": _data(k.get("Ex-Dividend Date")), "wyplata": _data(k.get("Dividend Date")),
                          "stopa_proc": i.get("dividendYield"), "wyplata_z_zysku_proc": _proc(i.get("payoutRatio"))}}


# D33: wiersze sprawozdań Yahoo -> nazwy w interfejsie (brak wiersza = jawny brak, np. banki nie mają zysku brutto)
RZIS = [("Przychody", "Total Revenue"), ("Zysk brutto", "Gross Profit"), ("Zysk operacyjny", "Operating Income"),
        ("EBITDA", "EBITDA"), ("Zysk netto", "Net Income"), ("EPS rozwodniony", "Diluted EPS")]
BILANS = [("Aktywa razem", "Total Assets"), ("Zobowiązania razem", "Total Liabilities Net Minority Interest"),
          ("Kapitał własny", "Stockholders Equity"), ("Gotówka", "Cash And Cash Equivalents"), ("Dług", "Total Debt"),
          ("Dług netto", "Net Debt"), ("Liczba akcji", "Ordinary Shares Number")]
PRZEPLYWY = [("Przepływy operacyjne", "Operating Cash Flow"), ("Nakłady inwestycyjne (capex)", "Capital Expenditure"),
             ("Wolny przepływ (FCF)", "Free Cash Flow"), ("Wypłacone dywidendy", "Cash Dividends Paid"),
             ("Skup akcji", "Repurchase Of Capital Stock")]


def rzis(df):
    """Rachunek wyników z wierszem Total Revenue. Yahoo od 2026-12-08 podaje tylko Operating Revenue – w spółkach
    niefinansowych ta sama kwota (P13: np. NKE – jak dawne Total Revenue)."""
    if df is not None and "Total Revenue" not in df.index and "Operating Revenue" in df.index:
        df = df.copy()
        df.loc["Total Revenue"] = df.loc["Operating Revenue"]
    return df


def tabela_sprawozdania(df, wiersze: list, okresy: int = 6) -> dict:
    """Wybrane wiersze sprawozdania Yahoo (kolumny = okresy, od najnowszego); okresy bez żadnej wartości pomijane."""
    if df is None or df.empty:
        return {"okresy": [], "wiersze": []}
    df = df.iloc[:, :okresy]
    wart = {n: [_liczba(v) for v in df.loc[k]] if k in df.index else [None] * df.shape[1] for n, k in wiersze}
    if "Dług netto" in wart and all(v is None for v in wart["Dług netto"]):  # Yahoo nie zawsze podaje: dług - gotówka
        wart["Dług netto"] = [d - g if d is not None and g is not None else None for d, g in zip(wart["Dług"], wart["Gotówka"])]
    if "Przychody" in wart:
        for nazwa, licznik in (("Marża brutto", "Zysk brutto"), ("Marża operacyjna", "Zysk operacyjny"), ("Marża netto", "Zysk netto")):
            wart[nazwa] = [z / p * 100 if z is not None and p else None for z, p in zip(wart[licznik], wart["Przychody"])]
    zostaw = [j for j in range(df.shape[1]) if any(w[j] is not None for w in wart.values())]
    return {"okresy": [df.columns[j].strftime("%Y-%m-%d") for j in zostaw],
            "wiersze": [{"nazwa": n, "wartosci": [w[j] for j in zostaw]} for n, w in wart.items()]}


def fundamenty(symbol: str) -> dict:
    t = yf.Ticker(symbol)
    return {"waluta": t.info.get("financialCurrency"),
            "roczne": {"rzis": tabela_sprawozdania(rzis(t.income_stmt), RZIS), "bilans": tabela_sprawozdania(t.balance_sheet, BILANS),
                       "przeplywy": tabela_sprawozdania(t.cashflow, PRZEPLYWY)},
            "kwartalne": {"rzis": tabela_sprawozdania(rzis(t.quarterly_income_stmt), RZIS),
                          "bilans": tabela_sprawozdania(t.quarterly_balance_sheet, BILANS),
                          "przeplywy": tabela_sprawozdania(t.quarterly_cashflow, PRZEPLYWY)}}


OKRESY_PROGNOZ = (("0q", "Bieżący kwartał"), ("+1q", "Następny kwartał"), ("0y", "Bieżący rok obrotowy"), ("+1y", "Następny rok obrotowy"))


def _wiersz(df, okres, pole):
    try:
        return _liczba(df.loc[okres, pole])
    except (KeyError, AttributeError, TypeError):
        return None


def projekcje(symbol: str, teraz=None) -> dict:
    """Cel analityków, rozkład rekomendacji (4 mies.), zmiany rekomendacji z 6 mies., prognozy EPS i przychodów, rewizje EPS."""
    import pandas as pd
    t = yf.Ticker(symbol)
    i = t.info
    cena, c = i.get("regularMarketPrice"), t.analyst_price_targets or {}
    rozklad = []
    try:
        r = t.recommendations
        if r is not None and not r.empty:
            rozklad = [{"okres": x["period"], **{k: int(x[k]) for k in ("strongBuy", "buy", "hold", "sell", "strongSell")}}
                       for _, x in r.iterrows()]
    except Exception:  # noqa: BLE001 - jawny brak w interfejsie
        pass
    zmiany, cele = [], []
    try:
        ud = t.upgrades_downgrades
        if ud is not None and not ud.empty:
            # D128: cele instytucji z roku (6 mies. wykresu + 6 mies. ważności celu), od najstarszego, w skali z dnia wydania
            rok = ud[ud.index >= (teraz or pd.Timestamp.now()) - pd.Timedelta(days=366)].sort_index()
            cele = [[idx.strftime("%Y-%m-%d"), x.get("Firm"), _liczba(x.get("currentPriceTarget"))]
                    for idx, x in rok.iterrows() if _liczba(x.get("currentPriceTarget"))]
            od = (teraz or pd.Timestamp.now()) - pd.Timedelta(days=183)
            for idx, x in ud[ud.index >= od].head(20).iterrows():
                zmiany.append({"data": idx.strftime("%Y-%m-%d"), "firma": x.get("Firm"), "akcja": x.get("Action"),
                               "z": x.get("FromGrade") or None, "na": x.get("ToGrade") or None,
                               "cel": _liczba(x.get("currentPriceTarget")) or None, "cel_poprz": _liczba(x.get("priorPriceTarget")) or None})
    except Exception:  # noqa: BLE001
        pass
    ee, re_, et = t.earnings_estimate, t.revenue_estimate, t.eps_trend
    prognozy = [{"okres": k, "nazwa": n,
                 "eps": {p: _wiersz(ee, k, p) for p in ("avg", "low", "high", "numberOfAnalysts", "yearAgoEps")},
                 "eps_wzrost_proc": _proc(_wiersz(ee, k, "growth")),
                 # Yahoo wpisuje 0 zamiast braku prognozy przychodów (np. na GPW) - zero to tu brak danych
                 "przychody": {p: _wiersz(re_, k, p) or None for p in ("avg", "low", "high", "numberOfAnalysts", "yearAgoRevenue")},
                 "przychody_wzrost_proc": _proc(_wiersz(re_, k, "growth")),
                 "rewizja": {p: _wiersz(et, k, p) for p in ("current", "30daysAgo", "90daysAgo")}} for k, n in OKRESY_PROGNOZ]
    waluta_prognoz = None
    if ee is not None and not ee.empty and "currency" in ee.columns:
        waluta_prognoz = ee["currency"].dropna().iloc[0] if not ee["currency"].dropna().empty else None
    try:  # D128: do przeliczenia zapisanej historii celu po podziale akcji
        podzialy = [[dzien.strftime("%Y-%m-%d"), float(r)] for dzien, r in t.splits.items() if r > 0]
    except Exception:  # noqa: BLE001 - None = nie wiadomo, interfejs to pisze
        podzialy = None
    sredni = _liczba(c.get("mean"))
    return {"waluta": i.get("currency"), "cena": cena, "waluta_prognoz": waluta_prognoz or i.get("financialCurrency"),
            "cel": {"sredni": sredni, "mediana": _liczba(c.get("median")), "min": _liczba(c.get("low")), "max": _liczba(c.get("high")),
                    "liczba": i.get("numberOfAnalystOpinions"), "rekomendacja": i.get("recommendationKey"),
                    "potencjal_proc": (sredni / cena - 1) * 100 if sredni and cena else None},
            "rozklad": rozklad, "zmiany": zmiany, "prognozy": prognozy, "podzialy": podzialy, "cele_instytucji": cele}


def porownanie(symbole: list[str], watki: int = 8) -> list[dict]:
    """Wskaźniki spółek konkurencyjnych z Ticker.info; błąd jednej spółki to jej jawny brak, nie przerwanie reszty."""
    def jedna(s):
        try:
            i = yf.Ticker(s).info
        except Exception as e:  # noqa: BLE001
            return {"symbol": s, "blad": type(e).__name__}
        cena, cel = i.get("regularMarketPrice"), i.get("targetMeanPrice")
        return {"symbol": s, "nazwa": i.get("longName") or i.get("shortName"), "waluta": i.get("currency"),
                "kapitalizacja": i.get("marketCap"), "cz": i.get("trailingPE"), "cs": i.get("priceToSalesTrailing12Months"),
                "marza_netto_proc": _proc(i.get("profitMargins")), "roe_proc": _proc(i.get("returnOnEquity")),
                "zmiana_1r_proc": _proc(i.get("52WeekChange")), "dywidenda_proc": i.get("dividendYield"),
                "potencjal_proc": (cel / cena - 1) * 100 if cel and cena else None, "blad": None}
    with ThreadPoolExecutor(watki) as pula:
        return list(pula.map(jedna, symbole))


def szukaj(fraza: str) -> list[dict]:
    """Podpowiedzi Yahoo Search: akcje i ETF; wychodzi tylko wpisana fraza (ticker albo nazwa)."""
    wynik = []
    for q in yf.Search(fraza, max_results=10, news_count=0).quotes:
        if q.get("quoteType") not in ("EQUITY", "ETF") or not q.get("symbol"):
            continue
        wynik.append({"symbol": q["symbol"], "nazwa": q.get("longname") or q.get("shortname") or q["symbol"],
                      "gielda": q.get("exchDisp") or q.get("exchange"), "gielda_yahoo": q.get("exchange"),
                      "kategoria": "ETF" if q["quoteType"] == "ETF" else "STOCK"})
    return wynik


def spolki_gpw() -> list[dict]:
    """D83: wszystkie spółki z giełdy WSE ze screenera Yahoo (P17: 733 spółki, 3 zapytania) – symbol i nazwa.
    Yahoo Search gubi część spółek z GPW; ta lista jest przeszukiwana lokalnie."""
    wynik, od = [], 0
    while True:
        r = yf.screen(yf.EquityQuery("eq", ["exchange", "WSE"]), size=250, offset=od,
                      sortField="intradaymarketcap", sortAsc=False)
        q = r.get("quotes") or []
        wynik += [{"symbol": x["symbol"], "nazwa": x.get("longName") or x.get("shortName") or x["symbol"]}
                  for x in q if x.get("symbol")]
        od += len(q)
        if not q or od >= (r.get("total") or 0):
            return wynik


def statystyki_ze_swiec(swiece: list[dict], dni_w_roku: int) -> dict:
    """D84: statystyki kryptowaluty albo pary walut ze świec dziennych z roku: zmiana roczna, zmienność z 30 notowań
    przeliczona na rok (kryptowaluty – 365 dni notowań), odległość od szczytu i zakres 52 tyg."""
    s = [x for x in swiece if x.get("c")]
    if not s:
        return {"zmiana_1r_proc": None, "zmiennosc_30d_proc": None, "od_szczytu_proc": None, "min_52t": None, "max_52t": None}
    c = [x["c"] for x in s]
    zwroty = [math.log(c[i] / c[i - 1]) for i in range(max(1, len(c) - 30), len(c))]
    zmiennosc = None
    if len(zwroty) >= 20:
        sr = sum(zwroty) / len(zwroty)
        zmiennosc = math.sqrt(sum((z - sr) ** 2 for z in zwroty) / (len(zwroty) - 1)) * math.sqrt(dni_w_roku) * 100
    szczyt, dolek = max(x.get("h") or x["c"] for x in s), min(x.get("l") or x["c"] for x in s)
    return {"zmiana_1r_proc": (c[-1] / c[0] - 1) * 100, "zmiennosc_30d_proc": zmiennosc,
            "od_szczytu_proc": (c[-1] / szczyt - 1) * 100, "min_52t": dolek, "max_52t": szczyt}


def kurs(symbol: str) -> Notowanie | None:
    return z_info(yf.Ticker(symbol).info)


def kursy(symbole: list[str], watki: int = 8) -> dict[str, Notowanie | Exception | None]:
    """Równolegle; błąd jednego symbolu nie przerywa reszty (wraca jako wyjątek w słowniku)."""
    def jeden(s):
        try:
            return kurs(s)
        except Exception as e:  # noqa: BLE001 - sieć, limit, zmiana API: pokazujemy jako brak danych
            return e
    with ThreadPoolExecutor(watki) as pula:
        return dict(zip(symbole, pula.map(jeden, symbole)))
