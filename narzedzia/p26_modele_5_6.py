"""P26: Sonnet 5.6 i Opus 5.6 (wydane 2026-12-21) obok Sonnet 5.5 i Opus 5.5 – czas, koszt, tury, błędy i wynik
na tym samym wejściu, przed decyzją o zmianie modeli w ai.py.

Skrypt podmienia ai._uruchom: każde wywołanie `claude -p` z modelem z PARY idzie dwa razy – na starym i nowym modelu,
z tymi samymi argumentami (prompt, schemat, wejście, wysiłek, narzędzia), kolejność na zmianę. Aplikacja dostaje wynik
starego modelu, więc baza wygląda jak po zwykłym użyciu. Zadania uruchamia przez API aplikacji (jak przyciski w oknie):
wydarzenia, streszczenie raportu i rozmowy o wynikach, podsumowanie dnia, analiza treści z 24 godz. (Sonnet i Opus),
szukanie portali w sieci. Haiku bez zmian (nadal najnowszy).

Wynik: dane/p26/NNN_zadanie.json (para: wejście, oba wyniki, czas, koszt) i dane/p26/podsumowanie.json – poza repozytorium.
Zużywa limit Claude Pro: każde zadanie liczy się podwójnie.

Użycie:  .venv\\Scripts\\python.exe narzedzia\\p26_modele_5_6.py <przykładowy ticker> [...] [--zadania wydarzenia,raport,...]
         .venv\\Scripts\\python.exe narzedzia\\p26_modele_5_6.py --proba   (sprawdzenie skryptu bez wywołań modelu)
"""
import itertools
import json
import sys
import tempfile
import threading
import time
from pathlib import Path

KORZEN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KORZEN))
import ai  # noqa: E402

DANE = KORZEN / "dane"
P26 = DANE / "p26"
H = {"host": "127.0.0.1:8010", "X-Skaner": "1"}  # bez X-Skaner aplikacja odrzuca POST (straż w app.py)
PARY = {"claude-sonnet-5-5": "claude-sonnet-5-6", "claude-opus-5-5": "claude-opus-5-6"}
ZADANIA = ("wydarzenia", "raport", "rozmowa", "podsumowanie", "analiza", "portale")
PROMPTY = {"wydarzenia": ai.PROMPT_WYDARZEN, "raport": ai.PROMPT_RAPORTU, "rozmowa": ai.PROMPT_ROZMOWY,
           "podsumowanie": ai.PROMPT_PODSUMOWANIA, "portale": ai.PROMPT_PORTALI, "analiza": ai.PROMPT_ANALIZY,
           "scalanie": ai.PROMPT_SCALANIA}

_uruchom = ai._uruchom  # noqa: SLF001
_licznik = itertools.count(1)
_blokada = threading.Lock()
pary: list[dict] = []


def _arg(polecenie: list[str], nazwa: str) -> str:
    return polecenie[polecenie.index(nazwa) + 1]


def _jeden(polecenie: list[str], model: str, wejscie: str, folder: Path, czas_max: int) -> tuple[dict, tuple | Exception]:
    i = polecenie.index("--model") + 1
    t0 = time.time()
    try:
        wynik = _uruchom([*polecenie[:i], model, *polecenie[i + 1:]], wejscie, folder, czas_max)
    except Exception as e:  # noqa: BLE001 - błąd jednego modelu nie przerywa pomiaru
        wynik = e
    zapis = {"model": model, "czas_s": round(time.time() - t0)}
    if isinstance(wynik, Exception):
        return {**zapis, "blad": f"{type(wynik).__name__}: {wynik}"[:300]}, wynik
    try:
        meta = json.loads(wynik[1])
    except json.JSONDecodeError:
        return {**zapis, "blad": f"kod {wynik[0]}: {wynik[1].strip()[:300]}"}, wynik
    uzycie = meta.get("usage") or {}
    return {**zapis, "koszt_usd": meta.get("total_cost_usd"), "tury": meta.get("num_turns"),
            "tokeny_wyj": uzycie.get("output_tokens"), "blad": meta.get("result") if meta.get("is_error") else None,
            "wynik": meta.get("structured_output")}, wynik


def _podwojnie(polecenie: list[str], wejscie: str, folder: Path, czas_max: int) -> tuple[int, str]:
    stary = _arg(polecenie, "--model")
    if stary not in PARY:
        return _uruchom(polecenie, wejscie, folder, czas_max)
    n, prompt = next(_licznik), _arg(polecenie, "--system-prompt")
    zadanie = next((k for k, p in PROMPTY.items() if prompt.startswith(p)), "inne")
    if zadanie == "wydarzenia" and ai.DOPISEK_SIECI_WYDARZEN in prompt:
        zadanie = "wydarzenia_siec"
    kolejnosc = (stary, PARY[stary]) if n % 2 else (PARY[stary], stary)  # na zmianę: kolejność nie faworyzuje modelu
    wyniki = {m: _jeden(polecenie, m, wejscie, folder, czas_max) for m in kolejnosc}
    para = {"n": n, "zadanie": zadanie, "wysilek": _arg(polecenie, "--effort"), "pierwszy": kolejnosc[0], "znakow_wejscia": len(wejscie),
            "modele": [wyniki[stary][0], wyniki[PARY[stary]][0]], "wejscie": wejscie}
    with _blokada:
        pary.append(para)
        P26.mkdir(parents=True, exist_ok=True)
        (P26 / f"{n:03d}_{zadanie}.json").write_text(json.dumps(para, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"  {n:03d} {zadanie}: " + " | ".join(f"{m['model']} {m['czas_s']} s, {m.get('koszt_usd')} USD, tury {m.get('tury')}"
                                               f"{', BŁĄD ' + str(m['blad'])[:80] if m.get('blad') else ''}" for m in para["modele"]), flush=True)
    wynik = wyniki[stary][1]
    if isinstance(wynik, Exception):
        raise wynik
    return wynik


def podsumuj() -> list[dict]:
    """Średni czas, koszt i liczba błędów na zadanie i model."""
    grupy = {}
    for p in pary:
        for m in p["modele"]:
            grupy.setdefault((p["zadanie"], m["model"]), []).append(m)
    wynik = [{"zadanie": z, "model": m, "wywolan": len(xs), "bledow": sum(bool(x.get("blad")) for x in xs),
              "sredni_czas_s": round(sum(x["czas_s"] for x in xs) / len(xs)),
              "koszt_usd": round(sum(x.get("koszt_usd") or 0 for x in xs), 4)} for (z, m), xs in sorted(grupy.items())]
    (P26 / "podsumowanie.json").write_text(json.dumps(wynik, ensure_ascii=False, indent=1), encoding="utf-8")
    return wynik


def czekaj(k, sciezka: str, params: dict, gotowe, opis: str, max_s: int = 3600) -> dict:
    for _ in range(max_s // 10):
        d = k.get(sciezka, params=params, headers=H).json()
        if gotowe(d):
            return d
        time.sleep(10)
    print(f"  {opis}: przekroczony czas czekania", flush=True)
    return d


def wyslij(k, sciezka: str, json: dict):
    r = k.post(sciezka, json=json, headers=H)
    if r.status_code != 200:
        print(f"  {sciezka}: {r.status_code} {r.json().get('detail')}", flush=True)
    return r


def zmierz(k, ticker: str, zadania: set[str]) -> None:
    t = {"ticker": ticker}
    print(f"{ticker}: czekam na ocenę tytułów (Haiku)", flush=True)
    czekaj(k, "/api/wiadomosci", t, lambda d: not d["ai"]["czeka"] and not d["ai"]["watki"], "ocena tytułów", 1800)
    if "wydarzenia" in zadania:  # GET może ułożyć bez sieci (jak przy otwarciu), POST – „Sprawdź w sieci”
        czekaj(k, "/api/wydarzenia", t, lambda d: not d["w_toku"], "wydarzenia")
        wyslij(k, "/api/wydarzenia", json=t)
        czekaj(k, "/api/wydarzenia", t, lambda d: not d["w_toku"], "wydarzenia w sieci")
    st = k.get("/api/streszczenia", params=t, headers=H).json()
    for rodzaj in ("raport", "rozmowa"):
        if rodzaj in zadania and st["streszczalne"] and (rodzaj == "raport" or st["rozmowa"]):
            czekaj(k, "/api/streszczenia", t, lambda d: not d["w_toku"], "streszczenia")  # GET sam streszcza najnowszy raport
            wyslij(k, "/api/streszczenia", json={**t, "url": st["streszczalne"][0], "rodzaj": rodzaj})
            czekaj(k, "/api/streszczenia", t, lambda d: not d["w_toku"], rodzaj)
    if "podsumowanie" in zadania:
        wyslij(k, "/api/podsumowania", json={**t, "okres": "d"})
        czekaj(k, "/api/podsumowania", {**t, "okres": "d"}, lambda d: not d["w_toku"], "podsumowanie")
    if "analiza" in zadania:
        for model in ("sonnet", "opus"):
            r = wyslij(k, "/api/analiza", json={**t, "model": model, "okres": 1})
            if r.status_code != 200:
                continue
            czekaj(k, "/api/analiza", t, lambda d: not d.get("w_toku"), f"analiza {model}", 7200)
    if "portale" in zadania:
        wyslij(k, "/api/portale/szukaj", json={**t, "sposob": "siec"})
        czekaj(k, "/api/portale", t, lambda d: not d["w_toku"], "portale")


def proba() -> None:
    """Bez modelu: atrapa _uruchom; sprawdza podwojenie, zapis pary i zwrot wyniku starego modelu."""
    global _uruchom, P26
    wywolania = []

    def atrapa(polecenie, wejscie, folder, czas_max):
        model = _arg(polecenie, "--model")
        wywolania.append(model)
        return 0, json.dumps({"structured_output": {"model": model}, "total_cost_usd": 0.01, "num_turns": 1})

    _uruchom = atrapa
    ai.sciezka_claude = lambda: "claude"
    with tempfile.TemporaryDirectory() as tmp:
        P26 = Path(tmp)
        assert ai._wywolaj(P26 / "claude", "claude-sonnet-5-5", ai.PROMPT_PODSUMOWANIA, {}, "x") == {"model": "claude-sonnet-5-5"}  # noqa: SLF001
        assert ai._wywolaj(P26 / "claude", ai.MODEL_OCENY, ai.PROMPT_OCENY, {}, "x") == {"model": ai.MODEL_OCENY}  # noqa: SLF001
        assert wywolania == ["claude-sonnet-5-5", "claude-sonnet-5-6", ai.MODEL_OCENY], wywolania
        assert pary[0]["zadanie"] == "podsumowanie" and [m["wynik"]["model"] for m in pary[0]["modele"]] == ["claude-sonnet-5-5", "claude-sonnet-5-6"]
        assert (P26 / "001_podsumowanie.json").exists()
    print("OK: podwojenie tylko dla Sonneta i Opusa, aplikacja dostaje wynik 5.5")


def main():
    ai._uruchom = _podwojnie  # noqa: SLF001
    if "--proba" in sys.argv:
        return proba()
    argumenty = sys.argv[1:]
    zadania = set(ZADANIA)
    if "--zadania" in argumenty:
        i = argumenty.index("--zadania")
        zadania = set(argumenty[i + 1].split(","))
        del argumenty[i:i + 2]
        assert zadania <= set(ZADANIA), f"zadania: {', '.join(ZADANIA)}"
    from fastapi.testclient import TestClient

    import app as aplikacja
    import ustawienia
    if "claude" in ustawienia.wylaczone(DANE):
        sys.exit("Claude jest wyłączony w Ustawieniach – pomiar nie ma czego mierzyć.")
    with TestClient(aplikacja.utworz(DANE, 8010), base_url="http://127.0.0.1:8010") as k:
        for ticker in argumenty:
            zmierz(k, ticker, zadania)
    for w in podsumuj():
        print(json.dumps(w, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    sys.exit(main())
