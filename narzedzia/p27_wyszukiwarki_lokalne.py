"""P27: Google News i Bing News w 13 krajach (D117, D118) – 10 spółek z rzędu, jak przy przeglądaniu listy.

Dla każdej spółki z listy stałej (nie z portfela): nazwy z Wikidata, potem zbieranie jak w aplikacji. Mierzone: czas,
błędy (zwłaszcza HTTP 429), tytuły na kraj i wyszukiwarkę po deduplikacji. Tytuły zapisane do przejrzenia trafności.

Użycie:  .venv\\Scripts\\python.exe -m narzedzia.p27_wyszukiwarki_lokalne
Wynik: dane/p27/wynik.json i tabela na ekranie.
"""
import json
import time
from collections import Counter
from pathlib import Path

from zrodla import lokalne, wiadomosci

FOLDER = Path(__file__).resolve().parent.parent / "dane" / "p27"
SPOLKI = [("INTC.US", "Intel"), ("AMD.US", "Advanced Micro Devices"), ("F.US", "Ford Motor"), ("BA.US", "Boeing"), ("XOM.US", "Exxon Mobil"),
          ("NKE.US", "Nike"), ("BAS.DE", "BASF"), ("VOW3.DE", "Volkswagen"), ("CVS.US", "CVS Health"), ("SBUX.US", "Starbucks")]


def main() -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    wynik = []
    for ticker, nazwa in SPOLKI:
        t0 = time.time()
        try:
            nazwy = lokalne.nazwy_spolki(FOLDER, ticker, nazwa, lokalne.z_wikidata)
        except Exception as e:  # noqa: BLE001 - wynik pomiaru
            nazwy = {}
            print(f"  {ticker}: Wikidata {e!r}"[:120])
        t1 = time.time()
        # giełda spoza listy: z kanałów głównych tylko dwa kanały Google News
        artykuly, stany = wiadomosci.zbierz("-", nazwa, ticker.split(".")[0], None, None, (), (), (), nazwy)
        lok = [a for a in artykuly if a["kraj"]]
        w = {"ticker": ticker, "nazwy": nazwy, "czas_nazw": round(t1 - t0, 1), "czas": round(time.time() - t1, 1), "stany": stany,
             "kraje": Counter(a["kraj"] for a in lok), "kanaly": Counter(a["kanal"] for a in lok),
             "artykuly": [{k: a[k] for k in ("kraj", "kanal", "tytul", "wydawca", "strona", "czas")} for a in lok]}
        wynik.append(w)
        print(f"{ticker:8} nazwy {len(nazwy)} jęz. {w['czas_nazw']:4} s | {w['czas']:4} s | {len(lok):3} | "
              + " ".join(f"{k}{w['kraje'].get(k, 0)}" for k in lokalne.KRAJE)
              + " | " + "; ".join(f"{s['kanal'][:6]} {s['ile']} {s['blad'] or ''}" for s in stany))
    (FOLDER / "wynik.json").write_text(json.dumps(wynik, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
