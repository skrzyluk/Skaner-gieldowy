"""P29: czy darmowy plan ROIC.ai zastąpi Bigdata.com jako źródło zapisu rozmowy o wynikach (D64).

Dla spółek z USA z najnowszego wyciągu: czy ROIC zna symbol, ile rozmów udostępnia, czy oddaje tekst (surowy i redagowany),
ile ma znaków i o ile dni data rozmowy różni się od komunikatu o wynikach z listy raportów skanera. Bez modelu AI.
Klucz z Ustawień; nie jest wypisywany. Do ROIC wychodzą tylko symbole giełdowe.
Wynik: dane/p29/ (poza repozytorium); na ekranie spółki tylko jako numery (D113).

Użycie:  .venv\\Scripts\\python.exe narzedzia\\p29_roic.py [ile spółek, domyślnie 8]
"""
import json
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

import httpx

KORZEN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KORZEN))
import portfel  # noqa: E402
import tickery  # noqa: E402
import ustawienia  # noqa: E402
from zrodla import raporty  # noqa: E402

DANE = KORZEN / "dane"
P29 = DANE / "p29"
API = "https://api.roic.ai/v3.0.0"
ODSTEP = 12.5  # s między zapytaniami: plan darmowy, 5 na minutę
GIELDY_USA = ("NASDAQ", "NYSE", "AMEX")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    P29.mkdir(parents=True, exist_ok=True)
    u = ustawienia.wczytaj(DANE)
    pozycje = portfel.wczytaj(portfel.najnowszy_wyciag(u["folder_wyciagow"])).pozycje
    spolki = [p for p in pozycje if p.kategoria == "STOCK" and tickery.usa(p.ticker)]
    spolki = spolki[:int(sys.argv[1]) if len(sys.argv) > 1 else 8]
    klucz = ustawienia.klucz("roic", DANE)[0]
    if not klucz:
        sys.exit("Brak klucza ROIC.ai w Ustawieniach.")
    ostatnie = [0.0]
    with httpx.Client(headers={"Authorization": f"Bearer {klucz}"}, timeout=30) as k:
        def get(sciezka: str, **param) -> tuple[int, dict]:
            time.sleep(max(0.0, ostatnie[0] + ODSTEP - time.time()))
            r = k.get(f"{API}/{sciezka}", params=param)
            ostatnie[0] = time.time()
            try:
                return r.status_code, r.json()
            except ValueError:
                return r.status_code, {}

        wyniki = []
        for nr, p in enumerate(spolki, 1):
            symbol = tickery.usa(p.ticker).replace("-", ".")
            w = {"nr": nr, "ticker": p.ticker}
            kod, d = get("tickers/search", query=symbol, search_by="symbol", limit=50)
            trafione = [t for t in d.get("data", []) if t["symbol"] in {f"{g}:{symbol}" for g in GIELDY_USA}]
            w |= {"http_szukania": kod, "symbol_roic": trafione[0]["symbol"] if trafione else None}
            if trafione:
                kod, d = get("company-events", identifier=w["symbol_roic"], content="transcript", limit=5)
                zd = d.get("data", [])
                w |= {"http_listy": kod, "rozmowy": [{x: z.get(x) for x in ("fiscal_year", "fiscal_quarter", "period_end_date", "release_date", "transcripts")}
                                                     for z in zd], "blad": None if kod == 200 else str(d)[:300]}
                if not zd:  # spółka notowana głównie poza USA: rozmowy mogą być przy notowaniu głównym
                    w["notowanie_glowne"] = trafione[0].get("primary_symbol")
                for t in (zd[0]["transcripts"] if zd else []):
                    rodzaj = {"raw": "raw", "edited": "edited"}[t["type"]]
                    kod, d = get(f"documents/transcripts/{t['id']}/{rodzaj}")
                    (P29 / f"{nr}_{rodzaj}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
                    w[rodzaj] = {"http": kod, "znakow": len(d.get("text") or json.dumps(d, ensure_ascii=False)), "pola": sorted(d)}
            try:
                lista = [r for r in raporty.zbierz("US", p.ticker.rpartition(".")[0], tickery.usa(p.ticker), u.get("sec_user_agent"))["raporty"]
                         if raporty.streszczalny(r)]
                w["raporty"] = [datetime.fromtimestamp(r["czas"], timezone.utc).date().isoformat() for r in lista if r["czas"]]
            except Exception as e:  # noqa: BLE001
                w["raporty"], w["blad_sec"] = [], type(e).__name__
            w["roznica_dni"] = [min((abs((date.fromisoformat(z["release_date"]) - date.fromisoformat(x)).days) for x in w["raporty"]), default=None)
                                if z.get("release_date") else None for z in w.get("rozmowy", [])]
            wyniki.append(w)
            print(json.dumps({"nr": nr, "znany": bool(trafione), "rozmow": len(w.get("rozmowy", [])), "raw": w.get("raw"), "edited": w.get("edited"),
                              "raportow_SEC": len(w["raporty"]), "roznica_dni": w["roznica_dni"], "blad": w.get("blad"),
                              "http": [w.get("http_szukania"), w.get("http_listy")]}, ensure_ascii=False), flush=True)
    (P29 / "wynik.json").write_text(json.dumps(wyniki, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
