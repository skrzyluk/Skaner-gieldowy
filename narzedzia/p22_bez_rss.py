"""P22: portale odrzucone w P2, P16, P19 i P20 z powodem „brak RSS na stronie” i kandydaci D55 bez RSS – ponowna kontrola
kodem aplikacji (`zrodla.portale.kontroluj`, D102): RSS pod typowym adresem albo lista artykułów z datami ze strony.
Bez AI i bez nazw spółek. Wynik: dane/p22/wynik.json; na ekran tylko portale, które przeszły.

Użycie:  .venv\\Scripts\\python.exe -m narzedzia.p22_bez_rss
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from baza import Baza
from zrodla import portale

DANE = Path(__file__).resolve().parent.parent / "dane"
POLSKIE = [  # P16 i P2 (ANALIZA 3.4 i 14): brak RSS na stronie
    ("Polska – rynek", "Obserwator Finansowy", "https://www.obserwatorfinansowy.pl/"),
    ("Polska – rynek", "Inwestycje.pl", "https://inwestycje.pl/"),
    ("Polska – rynek", "Bankier.pl – giełda", "https://www.bankier.pl/gielda/wiadomosci/"),
    ("Polska – ubezpieczenia", "Bankier.pl – ubezpieczenia", "https://www.bankier.pl/ubezpieczenia/"),
    ("Polska – budownictwo i infrastruktura", "Muratorplus", "https://www.muratorplus.pl/"),
    ("Polska – budownictwo i infrastruktura", "Eurobuild CEE", "https://eurobuildcee.com/"),
    ("Polska – IT i rynek pracy", "HRpolska", "https://hrpolska.pl/"),
    ("Polska – obronność i cyberbezpieczeństwo", "Altair Agencja Lotnicza", "https://www.altair.com.pl/"),
    ("chemia i materiały", "Chemia i Biznes", "https://www.chemiaibiznes.com.pl/"),
]


def lista() -> list[dict]:
    wynik = [{"sekcja": s, "nazwa": n, "strona": u} for s, n, u in POLSKIE]
    for p in ("p19", "p20"):
        for x in json.loads((DANE / p / "wynik.json").read_text(encoding="utf-8"))["wyniki"]:
            if x["blad"] == "brak RSS na stronie":
                wynik.append({k: x[k] for k in ("sekcja", "nazwa", "strona")})
    wynik += [{"sekcja": k["branza"], "nazwa": k["nazwa"], "strona": k["strona"]}
              for k in Baza(DANE / "skaner.db").kandydaci() if not k["kanal"]]
    return list({portale.host(x["strona"]) + x["sekcja"]: x for x in wynik}.values())


def jeden(x: dict) -> dict:
    t = time.time()
    w = portale.kontroluj({**x, "kanal": None}, (), ())
    w["czas_s"] = round(time.time() - t, 1)
    w["sposob"] = None if w["blad"] else "strona" if w["kanal"] == w["strona"] else "RSS"
    return w


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    with ThreadPoolExecutor(12) as pula:
        wyniki = list(pula.map(jeden, lista()))
    (DANE / "p22").mkdir(exist_ok=True)
    (DANE / "p22" / "wynik.json").write_text(json.dumps(wyniki, ensure_ascii=False, indent=1), encoding="utf-8")
    dobre = [w for w in wyniki if w["ok"]]
    for w in sorted(dobre, key=lambda w: (w["sekcja"], w["nazwa"])):
        print(f"{w['sekcja']} | {w['nazwa']} | {w['sposob']} | {w['kanal']} | {w['ile']} | {(time.time() - w['najnowszy']) / 86400:.1f} d | {w['czas_s']} s")
    print(f"przeszło {len(dobre)} z {len(wyniki)}")


if __name__ == "__main__":
    main()
