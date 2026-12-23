"""P30: ile traci analiza treści (D48, D86) po wyłączeniu Bigdata.com.

Te same artykuły co w pomiarach z Bigdata.com: paczki zapisane przez P26 (dane/p26/NNN_analiza.json: gotowe wejście) i wybór
z P18c (dane/p18c/{ticker}_sonnet: adresy z raportu, artykuły z archiwum skanera, treść pobrana od nowa). Prompt i wywołanie
jak w aplikacji z Bigdata.com wyłączonym w Ustawieniach; same Ustawienia bez zmian. claude -p oddaje strumień zdarzeń,
więc widać, które strony model naprawdę otworzył, a nie tylko stan podany w odpowiedzi.
Wynik: dane/p30/ (poza repozytorium). Żadne wywołanie nie sięga do Bigdata.com.

Użycie:  .venv\\Scripts\\python.exe narzedzia\\p30_bez_bigdata.py sonnet:005 sonnet:006 opus:009 sonnet:<ticker z P18c>
"""
import json
import re
import sqlite3
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from pathlib import Path

KORZEN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KORZEN))
import ai  # noqa: E402
import tickery  # noqa: E402
import ustawienia  # noqa: E402
from zrodla import tresc  # noqa: E402

DANE = KORZEN / "dane"
P30 = DANE / "p30"
_watek = threading.local()
_uruchom = ai._uruchom  # noqa: SLF001


def _strumien(polecenie: list[str], wejscie: str, folder: Path, czas_max: int) -> tuple[int, str]:
    """Jak ai._uruchom, ale zapisuje użycie narzędzi; aplikacji oddaje ostatnie zdarzenie (to samo co --output-format json)."""
    assert "--strict-mcp-config" in polecenie and "bigdata" not in polecenie[polecenie.index("--allowedTools") + 1].lower()
    i = polecenie.index("--output-format") + 1
    kod, wyjscie = _uruchom([*polecenie[:i], "stream-json", "--verbose", *polecenie[i + 1:]], wejscie, folder, czas_max)
    zdarzenia = []
    for linia in wyjscie.splitlines():
        try:
            zdarzenia.append(json.loads(linia))
        except json.JSONDecodeError:
            continue
    narzedzia, bledy = {}, set()
    for z in zdarzenia:
        for c in (z.get("message") or {}).get("content") or []:
            if isinstance(c, dict) and c.get("type") == "tool_use":
                narzedzia[c["id"]] = {"nazwa": c["name"], **{k: c["input"].get(k) for k in ("url", "query") if c["input"].get(k)}}
            elif isinstance(c, dict) and c.get("type") == "tool_result":
                narzedzia.get(c["tool_use_id"], {})["wynik"] = str(c.get("content"))[:300]
                if c.get("is_error"):
                    bledy.add(c["tool_use_id"])
    _watek.narzedzia = [{**n, "blad": i in bledy} for i, n in narzedzia.items()]
    koniec = next((z for z in reversed(zdarzenia) if z.get("type") == "result"), {})
    _watek.meta = {"koszt_usd": koniec.get("total_cost_usd"), "tury": koniec.get("num_turns")}
    return kod, json.dumps(koniec) if koniec else wyjscie


def z_p26(nr: str) -> tuple[dict, str, list[dict], int, dict]:
    d = json.loads((DANE / "p26" / f"{nr}_analiza.json").read_text(encoding="utf-8"))
    w, poprzedni = json.loads(d["wejscie"]), d["modele"][1]  # drugi wpis: model 5.6
    artykuly = [{"tytul": a["tytul"], "wydawca": a["wydawca"], "strona": f"https://{a['domena']}" if a["domena"] else None, "url": a["adres"],
                 "czas": time.mktime(time.strptime(a["data"], "%Y-%m-%d %H:%M")) if a["data"] else None, "stan": a["stan"],
                 "tekst": a.get("tekst"), "powod": a.get("powod")} for a in w["artykuly"]]
    return w["spolka"], w["zakres"], artykuly, w["artykuly"][0]["i"], {
        "czas_s": poprzedni["czas_s"], "koszt_usd": poprzedni["koszt_usd"], "tury": poprzedni["tury"], "zrodla": poprzedni["wynik"]["zrodla"]}


def z_p18c(ticker: str) -> tuple[dict, str, list[dict], int, dict]:
    html = (DANE / "p18c" / f"{ticker}_sonnet.html").read_text(encoding="utf-8")
    adresy = [unescape(u) for u in re.findall(r'<li><a href="([^"]+)"', html[html.index('<ol class="zr">'):])]
    with sqlite3.connect(f"{(DANE / 'skaner.db').as_uri()}?mode=ro", uri=True) as c:
        archiwum = {u: json.loads(a) for u, a in c.execute("SELECT url, artykul FROM archiwum WHERE ticker = ?", (ticker,))}
    brak = [u for u in adresy if u not in archiwum]
    if brak:
        sys.exit(f"{len(brak)} z {len(adresy)} artykułów nie ma już w archiwum")
    d = json.loads((DANE / "p18c" / f"{ticker}_sonnet.json").read_text(encoding="utf-8"))
    nazwa = tickery.INSTRUMENTY[ticker][0] if ticker in tickery.INSTRUMENTY else ticker
    return {"nazwa": nazwa, "symbol": ticker.split(".")[0]}, "Analiza treści: wiadomości z 7 dni", \
        tresc.pobierz_tresci([archiwum[u] for u in adresy]), 1, {
            "czas_s": d["analiza_s"], "koszt_usd": None, "tury": None,
            "zrodla": [{**z, "i": z["i"] + 1} for z in d["wynik"]["zrodla"]]}  # P18c numerował od 0


def zmierz(arg: str) -> None:
    model, _, skad = arg.partition(":")
    spolka, zakres, artykuly, od, przedtem = z_p26(skad) if skad.isdigit() else z_p18c(skad)
    t0 = time.time()
    try:
        wynik, blad = ai._analiza_paczki(spolka, zakres, artykuly, od, model, DANE / "claude"), None  # noqa: SLF001
    except Exception as e:  # noqa: BLE001 - pomiar: zapis błędu
        wynik, blad = {"zrodla": []}, f"{type(e).__name__}: {e}"[:300]
    stan, dawny = ({z["i"]: z["stan"] for z in zr} for zr in (wynik["zrodla"], przedtem["zrodla"]))
    narzedzia = getattr(_watek, "narzedzia", [])
    otwarte = [n["url"] for n in narzedzia if n["nazwa"] == "WebFetch" and not n["blad"]]
    zapis = {"arg": arg, "blad": blad, "czas_s": round(time.time() - t0), **getattr(_watek, "meta", {}), "przedtem": przedtem,
             "narzedzia": narzedzia, "artykuly": [{"i": i, "tytul": a["tytul"], "domena": ai.domena_wydawcy(a), "skaner": a["stan"],
                                                  "powod": a.get("powod"), "przedtem": dawny.get(i), "teraz": stan.get(i)}
                                                 for i, a in enumerate(artykuly, od)], "wynik": wynik}
    P30.mkdir(parents=True, exist_ok=True)
    (P30 / f"{arg.replace(':', '_')}.json").write_text(json.dumps(zapis, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: zapis.get(k) for k in ("arg", "blad", "czas_s", "koszt_usd", "tury")} | {
        "skaner": Counter(a["stan"] for a in artykuly), "przedtem": Counter(dawny.values()), "teraz": Counter(stan.values()),
        "WebSearch": sum(n["nazwa"] == "WebSearch" for n in narzedzia), "WebFetch": len(otwarte),
        "WebFetch_bledy": sum(n["nazwa"] == "WebFetch" and n["blad"] for n in narzedzia)}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ustawienia.FOLDER = DANE
    ustawienia.wylaczone = lambda folder=None: {"bigdata"}
    ai._uruchom = _strumien  # noqa: SLF001
    with ThreadPoolExecutor(3) as pula:  # tyle naraz, co aplikacja (D96)
        list(pula.map(zmierz, sys.argv[1:]))
