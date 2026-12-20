"""P18: pomiar czytania treści w zbiorczej analizie (D85, D86) – ile artykułów model naprawdę przeczytał, ile zostało
„tylko z tytułu” i dlaczego, ile to trwa. Wcześniejsze raporty (D48): Bitcoin 5 z 7 i spółka z GPW 2 z 4 tylko z tytułu.

Wejście: artykuły z działającego serwera skanera (już ocenione przez AI), wybór app.do_analizy (D85, D91: pozostałe
wiadomości z 7 dni, najpierw zdarzenia od najwięcej wydawców, najwyżej 25). Treść: zrodla.tresc jak w aplikacji.
Model: prompt aplikacji (ai.PROMPT_ANALIZY; od P18b z D86: domena wydawcy i szukanie z site:). Warianty: sonnet (wysiłek
medium), opus (high). Do sieci wychodzą tylko tytuły artykułów i nazwy spółek.
Wynik: dane/p18b/{ticker}_{model}.json i .html (poza repozytorium; P18 z promptem próbnym – dane/p18).

Użycie:  .venv\\Scripts\\python.exe narzedzia\\p18_tresc.py 8011 <przykładowy ticker>.US:so <przykładowy ticker>.PL:so BTC.KR:so
"""
import json
import sys
import time
from collections import Counter
from pathlib import Path

import httpx

KORZEN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KORZEN))
import ai  # noqa: E402
import raport  # noqa: E402
from app import do_analizy  # noqa: E402
from zrodla import tresc  # noqa: E402

DANE = KORZEN / "dane"
P18 = DANE / "p18b"
MODELE = {"s": "sonnet", "o": "opus"}
NAZWY = {"AMD.US": "AMD", "PKO.PL": "PKO", "BTC.KR": "Bitcoin"}

def zmierz(port: int, ticker: str, model: str) -> dict:
    d = httpx.get(f"http://127.0.0.1:{port}/api/wiadomosci", params={"ticker": ticker}, timeout=120).json()
    artykuly = do_analizy([a for a in d["artykuly"] if not a["kanal"].startswith("Branżowe")], 7)[:25]  # zakres P18 sprzed D96
    start = time.time()
    z_trescia = tresc.pobierz_tresci(artykuly)
    pobieranie = time.time() - start
    start = time.time()
    blad, wynik = None, None
    try:
        wynik = ai.analiza({"nazwa": NAZWY.get(ticker, ticker), "symbol": ticker.split(".")[0]},
                           "Analiza treści: wiadomości z 7 dni", z_trescia, model, DANE / "claude")
    except Exception as e:  # noqa: BLE001 - pomiar: zapis błędu
        blad = f"{type(e).__name__}: {e}"[:300]
    czas = time.time() - start
    stany_skanera = Counter(a["stan"] for a in z_trescia)
    powody = Counter(a["powod"] for a in z_trescia if a["stan"] != "strona")
    stany_modelu = Counter(z["stan"] for z in (wynik or {}).get("zrodla", []))
    wynik_ = {"ticker": ticker, "model": model, "wysilek": ai.WYSILEK_ANALIZY[model], "artykulow": len(artykuly),
              "skaner": dict(stany_skanera), "powody": dict(powody), "model_stany": dict(stany_modelu),
              "pobieranie_s": round(pobieranie, 1), "analiza_s": round(czas, 1), "blad": blad,
              "tylko_tytul": [z["i"] for z in (wynik or {}).get("zrodla", [])
                                                                     if z["stan"] == "tytul"]}
    P18.mkdir(parents=True, exist_ok=True)
    (P18 / f"{ticker}_{model}.json").write_text(json.dumps({**wynik_, "wynik": wynik}, ensure_ascii=False, indent=1), encoding="utf-8")
    if wynik:
        html_, _ = raport.zloz("Analiza treści: wiadomości z 7 dni (P18b)", ticker, f"{ai.MODELE[f'analiza_{model}']}, "
                               f"wysiłek: {ai.WYSILEK_ANALIZY[model]}", int(time.time()), z_trescia, wynik)
        (P18 / f"{ticker}_{model}.html").write_text(html_, encoding="utf-8")
    return wynik_


if __name__ == "__main__":
    port = int(sys.argv[1])
    for arg in sys.argv[2:]:
        ticker, modele = arg.split(":")
        for m in modele:
            w = zmierz(port, ticker, MODELE[m])
            print(json.dumps({k: v for k, v in w.items() if k != "tylko_tytul"}, ensure_ascii=False), flush=True)
            for u in w["tylko_tytul"]:
                print("   tytuł:", u, flush=True)
