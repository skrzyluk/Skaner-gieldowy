"""P0: pomiar źródeł danych dla spółek z portfela.

Dla każdej pozycji z najnowszego wyciągu XTB sprawdza, co zwraca każde źródło (kurs, historia,
wiadomości, kalendarz, cele analityków, fundamenty, raporty), jak świeże są dane i ile trwa zapytanie.
Wynik: dane/p0/wyniki.json i podsumowanie w konsoli (do docs/ANALIZA.md).

Użycie:  .venv\\Scripts\\python.exe narzedzia\\p0_zrodla.py <folder z wyciągami XTB>
Klucze (opcjonalne): zmienne FINNHUB_KEY, FMP_KEY. Adres dla SEC: dane/ustawienia.json, pole sec_user_agent.
Do serwisów wychodzą tylko tickery i nazwy spółek. Klucze nie trafiają do wyników ani na ekran.
"""
import calendar
import json
import os
import statistics
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote_plus

import feedparser
import httpx
import yfinance as yf
from bs4 import BeautifulSoup

KORZEN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KORZEN))
import portfel  # noqa: E402
import tickery  # noqa: E402

DANE = KORZEN / "dane"
PRZEGLADARKA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                              "(KHTML, like Gecko) Chrome/140.0 Safari/537.36"}
TERAZ = datetime.now(timezone.utc)

# kanały ogólne (nie per spółka): sprawdzamy, ile wpisów dotyczy spółek z portfela
KANALY_OGOLNE = {
    "Motley Fool": "https://www.fool.com/a/feeds/foolwatch?apikey=foolwatch-feed",
    "Investing.com": "https://www.investing.com/rss/news_25.rss",
    "MarketWatch": "https://feeds.content.dowjones.io/public/rss/mw_topstories",
    "Benzinga": "https://www.benzinga.com/feed",
    "Bankier.pl wiadomości": "https://www.bankier.pl/rss/wiadomosci.xml",
    "Bankier.pl ESPI (wszystkie spółki)": "https://www.bankier.pl/rss/espi.xml",
    "Strefa Inwestorów": "https://strefainwestorow.pl/rss.xml",
}


def wynik(ok, ile=0, najnowsze=None, uwagi="", czas=0.0):
    wiek = round((TERAZ - najnowsze).total_seconds() / 3600, 1) if najnowsze else None
    return {"ok": ok, "ile": ile, "najnowsze": najnowsze.isoformat() if najnowsze else None,
            "wiek_h": wiek, "uwagi": uwagi, "czas_s": round(czas, 2)}


def mierz(funkcja, *argumenty):
    """Uruchamia sprawdzenie; błąd zapisuje bez treści zapytania (adres może zawierać klucz)."""
    start = time.time()
    try:
        w = funkcja(*argumenty)
    except httpx.HTTPStatusError as e:
        w = wynik(False, uwagi=f"HTTP {e.response.status_code}")
    except Exception as e:  # noqa: BLE001 - pomiar ma zapisać każdy błąd i iść dalej
        w = wynik(False, uwagi=f"{type(e).__name__}: {str(e)[:120]}")
    w["czas_s"] = round(time.time() - start, 2)
    return w


def _data_wpisu(e):
    st = e.get("published_parsed") or e.get("updated_parsed")
    return datetime.fromtimestamp(calendar.timegm(st), timezone.utc) if st else None


def _pasuje(tekst, slowa):
    tekst = tekst.lower()
    return any(s.lower() in tekst for s in slowa if s)


# ---------- Yahoo Finance (yfinance) ----------

def yahoo_kurs(t):
    info = t.info
    cena, czas = info.get("regularMarketPrice"), info.get("regularMarketTime")
    if cena is None:
        return wynik(False, uwagi="brak regularMarketPrice")
    kiedy = datetime.fromtimestamp(czas, timezone.utc) if czas else None
    braki = [k for k in ("marketCap", "trailingPE", "sector", "dividendYield", "beta") if info.get(k) is None]
    return wynik(True, 1, kiedy, f"{info.get('currency')}; brak: {', '.join(braki) or '-'}")


def yahoo_historia(t):
    h = t.history(period="5y", interval="1d", auto_adjust=False)
    if h.empty:
        return wynik(False, uwagi="pusta historia")
    return wynik(True, len(h), h.index[-1].to_pydatetime().astimezone(timezone.utc), f"od {h.index[0].date()}")


def yahoo_wiadomosci(t):
    wpisy = t.news or []
    daty = []
    for n in wpisy:
        c = n.get("content", n)
        d = c.get("pubDate") or c.get("providerPublishTime")
        if isinstance(d, str):
            daty.append(datetime.fromisoformat(d.replace("Z", "+00:00")))
        elif isinstance(d, (int, float)):
            daty.append(datetime.fromtimestamp(d, timezone.utc))
    return wynik(bool(wpisy), len(wpisy), max(daty) if daty else None)


def yahoo_kalendarz(t):
    k = t.calendar or {}
    wyniki = k.get("Earnings Date") or []
    return wynik(bool(k), len(k), None, f"wyniki: {', '.join(str(d) for d in wyniki) or 'brak'}; "
                                        f"dywidenda ex: {k.get('Ex-Dividend Date', 'brak')}")


def yahoo_cele(t):
    c = t.analyst_price_targets or {}
    if not c.get("mean"):
        return wynik(False, uwagi="brak celów")
    r = t.recommendations
    ile = 0 if r is None or r.empty else int(r.iloc[0][["strongBuy", "buy", "hold", "sell", "strongSell"]].sum())
    return wynik(True, ile, None, f"cel średni {c.get('mean')}, rekomendacji w bieżącym mies.: {ile}")


def yahoo_fundamenty(t):
    roczne, kwart = t.income_stmt, t.quarterly_income_stmt
    lat = 0 if roczne is None else roczne.shape[1]
    kw = 0 if kwart is None else kwart.shape[1]
    return wynik(lat > 0, lat, None, f"lat: {lat}, kwartałów: {kw}")


def yahoo_dywidendy(t):
    d = t.dividends
    if d is None or d.empty:
        return wynik(True, 0, None, "brak wypłat w historii")
    return wynik(True, len(d), d.index[-1].to_pydatetime().astimezone(timezone.utc))


# ---------- RSS per spółka ----------

def rss(klient, url, slowa=()):
    r = klient.get(url)
    r.raise_for_status()
    f = feedparser.parse(r.content)
    if not f.entries:
        return wynik(False, uwagi="kanał pusty")
    daty = [d for d in map(_data_wpisu, f.entries) if d]
    trafne = sum(_pasuje(e.get("title", "") + " " + e.get("summary", ""), slowa) for e in f.entries) if slowa else None
    dzien = sum(1 for d in daty if TERAZ - d < timedelta(days=1))
    uwagi = f"z 24 h: {dzien}" + (f"; o spółce: {trafne}/{len(f.entries)}" if slowa else "")
    return wynik(True, len(f.entries), max(daty) if daty else None, uwagi)


# ---------- SEC EDGAR ----------

def edgar_cik(klient):
    r = klient.get("https://www.sec.gov/files/company_tickers.json")
    r.raise_for_status()
    return {v["ticker"].upper(): int(v["cik_str"]) for v in r.json().values()}


def edgar_raporty(klient, cik):
    time.sleep(0.15)  # limit SEC: 10 zapytań/s
    r = klient.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
    r.raise_for_status()
    ost = r.json()["filings"]["recent"]
    formy, daty = ost["form"], ost["filingDate"]
    od = (TERAZ - timedelta(days=90)).date().isoformat()
    w90 = [(f, d) for f, d in zip(formy, daty) if d >= od]
    licznik = {}
    for f, _ in w90:
        licznik[f] = licznik.get(f, 0) + 1
    najn = datetime.fromisoformat(daty[0]).replace(tzinfo=timezone.utc) if daty else None
    top = ", ".join(f"{f}×{n}" for f, n in sorted(licznik.items(), key=lambda x: -x[1])[:6])
    return wynik(True, len(w90), najn, f"90 dni: {top}")


# ---------- ESPI/EBI przez Bankier.pl ----------

def bankier_espi(klient, symbol):
    r = klient.get(f"https://www.bankier.pl/gielda/notowania/akcje/{symbol}/komunikaty")
    r.raise_for_status()
    s = BeautifulSoup(r.text, "html.parser")
    linki = {a["href"] for a in s.find_all("a", href=True) if "/wiadomosc/" in a["href"]}
    return wynik(bool(linki), len(linki), None, f"symbol Bankiera: {symbol}")


# ---------- Finnhub, FMP (darmowe klucze) ----------

def finnhub(klient, klucz, sciezka, **param):
    time.sleep(1.1)  # darmowy plan: 60 zapytań/min
    r = klient.get(f"https://finnhub.io/api/v1/{sciezka}", params=param, headers={"X-Finnhub-Token": klucz})
    r.raise_for_status()
    return r.json()


def finnhub_zestaw(klient, klucz, sym):
    od, do = (TERAZ - timedelta(days=7)).date().isoformat(), TERAZ.date().isoformat()
    out = {}
    out["Finnhub kurs"] = mierz(lambda: (lambda q: wynik(bool(q.get("c")), 1, datetime.fromtimestamp(q["t"], timezone.utc) if q.get("t") else None))(finnhub(klient, klucz, "quote", symbol=sym)))
    out["Finnhub wiadomości 7 dni"] = mierz(lambda: (lambda n: wynik(bool(n), len(n), datetime.fromtimestamp(max(x["datetime"] for x in n), timezone.utc) if n else None, "źródła: " + ", ".join(sorted({x.get("source", "?") for x in n})[:8])))(finnhub(klient, klucz, "company-news", symbol=sym, **{"from": od, "to": do})))
    out["Finnhub rekomendacje"] = mierz(lambda: (lambda r: wynik(bool(r), len(r), None, f"ostatni okres: {r[0]['period']}" if r else ""))(finnhub(klient, klucz, "stock/recommendation", symbol=sym)))
    out["Finnhub niespodzianki EPS"] = mierz(lambda: (lambda r: wynik(bool(r), len(r)))(finnhub(klient, klucz, "stock/earnings", symbol=sym)))
    out["Finnhub insiderzy"] = mierz(lambda: (lambda r: wynik(bool(r.get("data")), len(r.get("data", []))))(finnhub(klient, klucz, "stock/insider-transactions", symbol=sym)))
    out["Finnhub konkurencja"] = mierz(lambda: (lambda r: wynik(bool(r), len(r), None, ", ".join(r[:6])))(finnhub(klient, klucz, "stock/peers", symbol=sym)))
    return out


def fmp(klient, klucz, sciezka, **param):
    r = klient.get(f"https://financialmodelingprep.com/stable/{sciezka}", params={**param, "apikey": klucz})
    if r.status_code in (401, 402, 403):
        return {"_blad": f"HTTP {r.status_code} (plan płatny?)"}
    r.raise_for_status()
    return r.json()


def _fmp_wynik(odp, uwagi=""):
    if isinstance(odp, dict) and "_blad" in odp:
        return wynik(False, uwagi=odp["_blad"])
    if isinstance(odp, dict) and odp.get("Error Message"):
        return wynik(False, uwagi=odp["Error Message"][:100])
    return wynik(bool(odp), len(odp) if isinstance(odp, list) else 1, None, uwagi)


def fmp_zestaw(klient, klucz, sym):
    return {
        "FMP profil": mierz(lambda: _fmp_wynik(fmp(klient, klucz, "profile", symbol=sym))),
        "FMP cel konsensus": mierz(lambda: _fmp_wynik(fmp(klient, klucz, "price-target-consensus", symbol=sym))),
        "FMP wskaźniki TTM": mierz(lambda: _fmp_wynik(fmp(klient, klucz, "ratios-ttm", symbol=sym))),
        "FMP rachunek wyników roczny": mierz(lambda: _fmp_wynik(fmp(klient, klucz, "income-statement", symbol=sym, period="annual", limit=5))),
    }


# ---------- przebieg ----------

def sprawdz_pozycje(poz, klient, klient_sec, cik, finnhub_klucz, fmp_klucz):
    sym_y, sym_us = tickery.yahoo(poz.ticker), tickery.usa(poz.ticker)
    symbol, gielda = tickery.rozbij(poz.ticker)
    slowa = (poz.nazwa, symbol)
    out = {}
    if sym_y:
        t = yf.Ticker(sym_y)
        for nazwa, f in [("Yahoo kurs", yahoo_kurs), ("Yahoo historia 5 lat", yahoo_historia),
                         ("Yahoo wiadomości", yahoo_wiadomosci), ("Yahoo kalendarz", yahoo_kalendarz),
                         ("Yahoo cele i rekomendacje", yahoo_cele), ("Yahoo fundamenty", yahoo_fundamenty),
                         ("Yahoo dywidendy", yahoo_dywidendy)]:
            out[nazwa] = mierz(f, t)
        out["Yahoo RSS"] = mierz(rss, klient, f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={sym_y}&region=US&lang=en-US", slowa)
    q_en = quote_plus(f'"{poz.nazwa}" {symbol} stock')
    out["Google News EN"] = mierz(rss, klient, f"https://news.google.com/rss/search?q={q_en}+when:7d&hl=en-US&gl=US&ceid=US:en", slowa)
    if gielda == "PL":
        q_pl = quote_plus(f'"{poz.nazwa}" akcje')
        out["Google News PL"] = mierz(rss, klient, f"https://news.google.com/rss/search?q={q_pl}+when:7d&hl=pl&gl=PL&ceid=PL:pl", slowa)
        out["Bankier ESPI/EBI"] = mierz(bankier_espi, klient, symbol)
    if sym_us:
        out["Seeking Alpha RSS"] = mierz(rss, klient, f"https://seekingalpha.com/api/sa/combined/{sym_us}.xml", slowa)
        out["Nasdaq RSS"] = mierz(rss, klient, f"https://www.nasdaq.com/feed/rssoutbound?symbol={sym_us}", slowa)
        if klient_sec:
            c = cik.get(sym_us)
            out["SEC EDGAR"] = mierz(edgar_raporty, klient_sec, c) if c else wynik(False, uwagi="brak CIK (spółka nie składa raportów w SEC?)")
        if finnhub_klucz:
            out.update(finnhub_zestaw(klient, finnhub_klucz, sym_us))
        if fmp_klucz:
            out.update(fmp_zestaw(klient, fmp_klucz, sym_us))
    return out


def podsumowanie(wyniki):
    gieldy = sorted({tickery.rozbij(t)[1] for t in wyniki})
    zrodla = []
    for w in wyniki.values():
        for z in w:
            if z not in zrodla:
                zrodla.append(z)
    print("\n| Źródło | " + " | ".join(gieldy) + " | mediana wieku [h] | mediana czasu [s] |")
    print("|---|" + "---|" * len(gieldy) + "---|---|")
    for z in zrodla:
        kom, wieki, czasy = [], [], []
        for g in gieldy:
            dot = [w[z] for t, w in wyniki.items() if tickery.rozbij(t)[1] == g and z in w]
            kom.append(f"{sum(d['ok'] for d in dot)}/{len(dot)}" if dot else "–")
            wieki += [d["wiek_h"] for d in dot if d["ok"] and d["wiek_h"] is not None]
            czasy += [d["czas_s"] for d in dot]
        mw = f"{statistics.median(wieki):.1f}" if wieki else "–"
        print(f"| {z} | " + " | ".join(kom) + f" | {mw} | {statistics.median(czasy):.2f} |")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    p = portfel.wczytaj(portfel.najnowszy_wyciag(sys.argv[1]))
    print(f"Wyciąg z {p.stan_na}, pozycji: {len(p.pozycje)}")
    ustawienia_plik = DANE / "ustawienia.json"
    ustawienia = json.loads(ustawienia_plik.read_text(encoding="utf-8")) if ustawienia_plik.exists() else {}
    ua_sec = ustawienia.get("sec_user_agent")
    finnhub_klucz, fmp_klucz = os.environ.get("FINNHUB_KEY"), os.environ.get("FMP_KEY")
    print(f"SEC EDGAR: {'tak' if ua_sec else 'brak sec_user_agent'}; Finnhub: {'tak' if finnhub_klucz else 'brak klucza'}; "
          f"FMP: {'tak' if fmp_klucz else 'brak klucza'}")

    wyniki, ogolne = {}, {}
    with httpx.Client(headers=PRZEGLADARKA, follow_redirects=True, timeout=25) as klient, \
         httpx.Client(headers={"User-Agent": ua_sec or ""}, timeout=25) as klient_sec:
        cik = edgar_cik(klient_sec) if ua_sec else {}
        for nazwa, url in KANALY_OGOLNE.items():
            slowa = [x for poz in p.pozycje for x in (poz.nazwa, tickery.rozbij(poz.ticker)[0]) if len(x) > 2]
            ogolne[nazwa] = mierz(rss, klient, url, slowa)
        for i, poz in enumerate(p.pozycje, 1):
            print(f"[{i}/{len(p.pozycje)}] {poz.ticker}", flush=True)
            wyniki[poz.ticker] = sprawdz_pozycje(poz, klient, klient_sec if ua_sec else None, cik, finnhub_klucz, fmp_klucz)

    (DANE / "p0").mkdir(parents=True, exist_ok=True)
    plik = DANE / "p0" / f"wyniki_{TERAZ:%Y%m%d_%H%M}.json"
    plik.write_text(json.dumps({"czas": TERAZ.isoformat(), "ogolne": ogolne, "spolki": wyniki},
                               ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nZapisano {plik}")
    print("\nKanały ogólne:")
    for n, w in ogolne.items():
        print(f"  {n}: ok={w['ok']} wpisów={w['ile']} wiek={w['wiek_h']} h; {w['uwagi']}")
    podsumowanie(wyniki)


if __name__ == "__main__":
    main()
