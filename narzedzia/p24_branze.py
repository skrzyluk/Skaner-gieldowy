"""Pomiar P24: czy branża z listy firm Damodarana (na dysku) zastąpi branżę Yahoo, gdy Yahoo jej nie poda.
Publiczne listy największych spółek każdej branży Yahoo (yf.Industry) -> spółka na liście Damodarana -> najczęstsza
branża Yahoo dla każdej z 94 branż Damodarana i zgodność sekcji skanera. Bez AI i bez spółek z portfela.
Użycie: .venv\\Scripts\\python.exe narzedzia\\p24_branze.py  (wynik: dane/p24/wynik.json)"""
import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yfinance as yf

sys.path.insert(0, str(Path(__file__).parent.parent))
from zrodla import branzowe, damodaran  # noqa: E402

DANE = Path(__file__).parent.parent / "dane"
SEKTORY = ("basic-materials", "communication-services", "consumer-cyclical", "consumer-defensive", "energy", "financial-services",
           "healthcare", "industrials", "real-estate", "technology", "utilities")


def spolki(klucz: str) -> list[tuple[str, str, str]]:
    try:
        b = yf.Industry(klucz)
        return [(s, str(w["name"]), b.name) for s, w in b.top_companies.iterrows()]
    except Exception as e:  # noqa: BLE001
        print("brak:", klucz, type(e).__name__)
        return []


if __name__ == "__main__":
    plik = DANE / "p24" / "spolki.json"
    plik.parent.mkdir(exist_ok=True)
    if not plik.exists():
        klucze = [k for s in SEKTORY for k in yf.Sector(s).industries.index]
        with ThreadPoolExecutor(6) as w:
            plik.write_text(json.dumps([x for lista in w.map(spolki, klucze) for x in lista], ensure_ascii=False), encoding="utf-8")
    probka = json.loads(plik.read_text(encoding="utf-8"))
    firmy = damodaran._firmy(DANE)
    po_symbolu = {f[2]: f for f in firmy if f[1] in damodaran.GIELDY["US"]}
    pary = [(f[3], yahoo) for s, _, yahoo in probka if (f := po_symbolu.get(s) or po_symbolu.get(s.replace("-", ".")))]
    licznik = defaultdict(Counter)
    for d, y in pary:
        licznik[d][y] += 1
    print(f"spółek {len(probka)}, na liście Damodarana {len(pary)}, branż Damodarana {len(licznik)} z {len({f[3] for f in firmy})}")
    for d in sorted({f[3] for f in firmy}):
        print(f"{d}: " + ", ".join(f"{y} {n}" for y, n in licznik[d].most_common(5)))
    mapa = getattr(branzowe, "BRANZE_DAMODARANA", None)
    if mapa:
        licz = Counter()
        for d, y in pary:
            a, b = (set(branzowe.klasyfikuj({"branza": x}, "US")) for x in (mapa[d], y))
            licz["identyczne" if a == b else "wspólna sekcja" if a & b else "inne sekcje"] += 1
        print(licz)
        (DANE / "p24" / "wynik.json").write_text(json.dumps(licz, ensure_ascii=False), encoding="utf-8")
