"""D48: raport pogłębionej analizy jako prosta strona HTML (makieta_raport.html). HTML składa kod: każdy tekst od modelu
i z sieci przechodzi przez html.escape, linki tylko http(s) – treść z sieci to dane, nie polecenia."""
import html
import re
import time

STYL = """body { max-width: 46rem; margin: 2rem auto; padding: 0 1rem; font: 16px/1.6 system-ui, "Segoe UI", sans-serif; color: #1a1a1a; background: #fff; }
h1 { font-size: 1.5rem; line-height: 1.3; margin-bottom: .25rem; }
h2 { font-size: 1.15rem; margin-top: 2rem; border-bottom: 1px solid #ddd; padding-bottom: .2rem; }
.meta { color: #555; font-size: .9rem; }
li { margin: .3rem 0; }
.zr { font-size: .9rem; }
.zr li { color: #333; }"""

PRZYPIS = re.compile(r"(\s*)\[(\d+(?:\s*[,;]\s*\d+)*)\]")  # [3] albo [3, 7]: numer artykułu z wejścia modelu
STANY = {"strona": "przeczytany ze strony", "bigdata": "z Bigdata.com", "siec": "przeczytany przez model z sieci"}
_NUMERY = r"(?:\s*\[\d+(?:\s*[,;]\s*\d+)*\])+"
KONIEC_FRAGMENTU = re.compile(rf'({_NUMERY}[.!?]|[.!?]["”)]?{_NUMERY})\s+')  # zdanie z przypisem: „popyt [3]. ” albo „popyt. [3] ”
BEZ_TRESCI = "nie udało się przeczytać treści żadnego artykułu"


def _e(t) -> str:
    return html.escape(str(t or ""))


def _akapity(t: str) -> str:
    """Każda linijka to akapit; kolejne linijki zaczynające się od „- ” albo „• ” to lista punktowana."""
    wynik, punkty = [], []
    for linia in (t or "").splitlines():
        linia = linia.strip()
        if linia.startswith(("- ", "• ")):
            punkty.append(f"<li>{_e(linia[2:].strip())}</li>")
            continue
        if punkty:
            wynik.append("<ul>" + "".join(punkty) + "</ul>")
            punkty = []
        if linia:
            wynik.append(f"<p>{_e(linia)}</p>")
    if punkty:
        wynik.append("<ul>" + "".join(punkty) + "</ul>")
    return "".join(wynik) or "<p>–</p>"


def _lista(x: list) -> str:
    return "<ul>" + "".join(f"<li>{_e(p)}</li>" for p in x) + "</ul>" if x else "<p>–</p>"


def _tylko_przeczytane(tekst: str, nieprzeczytane: set[int]) -> str:
    """D99: bez fragmentów opartych tylko na artykułach nieprzeczytanych (model ma ich nie pisać, kod pilnuje). Przypis obejmuje
    wszystkie zdania od poprzedniego przypisu; linijka z samymi nieprzeczytanymi źródłami znika w całości."""
    def bez_zrodla(t: str) -> bool:
        numery = {int(n) for m in PRZYPIS.finditer(t) for n in re.findall(r"\d+", m[2])}
        return bool(numery) and numery <= nieprzeczytane
    linie = []
    for linia in (tekst or "").splitlines():
        if bez_zrodla(linia):
            continue
        punkt = re.match(r"\s*(?:[-•] )?", linia)[0]
        linie.append(punkt + " ".join(f for f in KONIEC_FRAGMENTU.sub(r"\1\n", linia[len(punkt):]).split("\n") if not bez_zrodla(f)))
    return "\n".join(linie)


def _przypisy(tresc: str, przeczytane: dict[int, dict], ile: int) -> str:
    """D94, D98: [3] w treści (już po html.escape) -> link do artykułu; przeczytane: numer z wejścia modelu -> artykuł,
    w raporcie numer to pozycja na liście źródeł. Przypis do artykułu nieprzeczytanego znika, numer spoza wejścia (np. rok)
    zostaje tekstem."""
    pozycje = {n: k for k, n in enumerate(przeczytane, 1)}

    def link(n: int) -> str:
        if n in przeczytane:
            a = przeczytane[n]
            return _link(a, f"[{pozycje[n]}]", f'{a["wydawca"]}: {a.get("tytul_pl") or a["tytul"]}')
        return "" if 0 < n <= ile else f"[{n}]"

    def zamien(m) -> str:
        linki = " ".join(x for n in re.findall(r"\d+", m[2]) if (x := link(int(n))))
        return m[1] + linki if linki else ""
    return PRZYPIS.sub(zamien, tresc)


def _kiedy(czas: int | None, fmt: str = "%d.%m %H:%M") -> str:
    return time.strftime(fmt, time.localtime(czas)) if czas else ""


def zloz(tytul: str, spolka: str, model: str, czas: int, artykuly: list[dict], wynik: dict) -> tuple[str, dict]:
    """-> (HTML raportu, liczniki stanów źródeł). D98: w raporcie są tylko artykuły, których treść została przeczytana."""
    od_modelu = {z["i"]: z["stan"] for z in wynik.get("zrodla", []) if isinstance(z.get("i"), int)}  # numery jak w ai.analiza
    stany = {i: od_modelu.get(i) or a["stan"] for i, a in enumerate(artykuly, 1)}
    przeczytane = {i: a for i, a in enumerate(artykuly, 1) if stany[i] in STANY}
    if not przeczytane:
        raise LookupError(BEZ_TRESCI)
    ile = {k: sum(stany[i] == k for i in przeczytane) for k in STANY}
    czasy = sorted(a["czas"] for a in przeczytane.values() if a.get("czas"))
    dni = list(dict.fromkeys(_kiedy(c, "%d.%m") for c in (czasy[0], czasy[-1]))) if czasy else []
    okres = " z " + "–".join(dni) if dni else ""
    opis = ", ".join(f"{n}: {ile[k]}" for k, n in (("strona", "ze stron"), ("bigdata", "z Bigdata.com"), ("siec", "z sieci przez model")) if ile[k])
    nieprzeczytane = stany.keys() - przeczytane.keys()

    def tekst(pole: str) -> str:
        return _tylko_przeczytane(wynik.get(pole, ""), nieprzeczytane)

    def lista(pole: str) -> list[str]:
        return [t for p in wynik.get(pole, []) if (t := _tylko_przeczytane(p, nieprzeczytane))]
    zrodla = "".join(
        f'<li>{_link(a)} – {_e(a["wydawca"])}{", " + _kiedy(a.get("czas")) if a.get("czas") else ""} · {STANY[stany[i]]}</li>'
        for i, a in przeczytane.items())
    metoda = f" · metoda: {_e(wynik['metoda'])}" if wynik.get("metoda") else ""
    wnioski = _przypisy(f"""<h2>Najważniejsze wnioski</h2>
{_lista(lista("wnioski"))}
<h2>Co nowego</h2>
{_akapity(tekst("co_nowego"))}
<h2>Wpływ na biznes</h2>
{_akapity(tekst("wplyw"))}
<h2>Ryzyka</h2>
{_lista(lista("ryzyka"))}
<h2>Rozbieżności między źródłami</h2>
{_akapity(tekst("rozbieznosci") or "Brak istotnych rozbieżności.")}""", przeczytane, len(artykuly))
    tresc = f"""<!DOCTYPE html>
<html lang="pl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(tytul)} – {_e(spolka)}</title>
<style>
{STYL}
</style>
</head>
<body>
<h1>{_e(tytul)}</h1>
<p class="meta">{_e(spolka)} · model: {_e(model)}{metoda} · {_kiedy(czas, '%d.%m.%Y %H:%M')} · artykuły{okres}: {len(przeczytane)} ({_e(opis)}).<br>
Analiza AI na podstawie treści artykułów – nie jest rekomendacją.</p>
{wnioski}
<h2>Źródła</h2>
<ol class="zr">{zrodla}</ol>
</body>
</html>
"""
    return tresc, ile


def _link(a: dict, tekst: str | None = None, dymek: str = "") -> str:
    tekst = _e(tekst or a.get("tytul_pl") or a["tytul"])
    if not str(a["url"]).startswith(("https://", "http://")):
        return tekst
    title = f' title="{_e(dymek)}"' if dymek else ""
    return f'<a href="{_e(a["url"])}" target="_blank" rel="noopener noreferrer"{title}>{tekst}</a>'
