"""P31: wiadomości o spółkach z giełd europejskich – nazwa bez formy prawnej i wydania krajowe Google News i Bing News.

Dla każdej spółki (giełda XTB, nazwa z Yahoo, krótka nazwa) i wydania liczy wpisy z 7 dni z nazwą spółki w tytule albo opisie:
zapytanie obecne (pełna nazwa + słowo giełdowe) i krótka nazwa ze słowem giełdowym oraz bez niego. Bez modelu AI.
Wynik: dane/p31/wynik.json (poza repozytorium). Do sieci wychodzą tylko nazwy spółek.

Użycie:  .venv\\Scripts\\python.exe narzedzia\\p31_kraj_notowania.py "DE|Pełna nazwa AG|Nazwa" …
"""
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote_plus

KORZEN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KORZEN))
from zrodla import wiadomosci as w  # noqa: E402
from zrodla.lokalne import ZACHOD  # noqa: E402

P31 = KORZEN / "dane" / "p31"
GIELDA_KRAJ = {"UK": "GB"}
DUZE = ("US", "GB", "DE", "FR", "IT", "ES")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    P31.mkdir(parents=True, exist_ok=True)
    zadania = []
    for nr, arg in enumerate(sys.argv[1:], 1):
        gielda, pelna, krotka = arg.split("|")
        dom = GIELDA_KRAJ.get(gielda, gielda)
        for kraj in dict.fromkeys((dom, *DUZE)):
            zadania += [(nr, dom, kraj, wariant, zapytanie, w.slowa_kluczowe(krotka, "")) for wariant, zapytanie in (
                ("obecne", f'"{pelna}" {ZACHOD[kraj][3]}'), ("krótka + giełda", f'"{krotka}" {ZACHOD[kraj][3]}'), ("krótka", f'"{krotka}"'))
                if kraj == dom or wariant != "obecne"]
            zadania.append((nr, dom, kraj, "Bing", f'"{krotka}"', w.slowa_kluczowe(krotka, "")))
    with w.nowy_klient() as klient:
        def pobierz(z):
            nr, dom, kraj, wariant, zapytanie, slowa = z
            try:
                if wariant == "Bing":
                    lista = w._bing(klient, f"https://www.bing.com/news/search?q={quote_plus(zapytanie)}&format=rss&{ZACHOD[kraj][2]}", "x", slowa)  # noqa: SLF001
                else:
                    lista = w._rss(klient, f"https://news.google.com/rss/search?q={quote_plus(zapytanie)}+when:7d&{ZACHOD[kraj][1]}", "x", None, slowa)  # noqa: SLF001
                return [*z[:4], [(a.tytul, a.wydawca, a.strona, a.czas) for a in lista], None]
            except Exception as e:  # noqa: BLE001 - pomiar: błąd do wyniku
                return [*z[:4], [], f"{type(e).__name__} {getattr(getattr(e, 'response', None), 'status_code', '')}"]
        with ThreadPoolExecutor(4) as pula:
            wyniki = list(pula.map(pobierz, zadania))
    (P31 / "wynik.json").write_text(json.dumps(wyniki, ensure_ascii=False, indent=1), encoding="utf-8")
    for nr in sorted({x[0] for x in wyniki}):
        moje = [x for x in wyniki if x[0] == nr]
        print(f"\nspółka {nr} (kraj {moje[0][1]})")
        for kraj in dict.fromkeys(x[2] for x in moje):
            print(f"  {kraj}: " + ", ".join(f"{x[3]} {len(x[4])}{' ' + x[5] if x[5] else ''}" for x in moje if x[2] == kraj))
        tytuly = {w._klucz_tytulu(t[0]) for x in moje if x[3] == "krótka" for t in x[4]}  # noqa: SLF001
        print("  razem różnych tytułów (krótka, wszystkie wydania):", len(tytuly))
    print("\nbłędy:", Counter(x[5] for x in wyniki if x[5]))


if __name__ == "__main__":
    t0 = time.time()
    main()
    print(round(time.time() - t0), "s")
