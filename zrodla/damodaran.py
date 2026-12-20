"""Średnie branżowe Aswatha Damodarana (NYU Stern) do ocen w Kontroli jakości (D62, pomiar P6 – ANALIZA 4.5).

Zbiory darmowe, aktualizowane co styczeń: lista firm z branżą i regionem (indname.xls) oraz średnie ważone branż
w regionach: marże, ROE, dług do kapitału. Pliki trzymane w dane/damodaran/; ponowne pobranie najwyżej raz na 7 dni
i tylko gdy serwer ma nowszą wersję (If-Modified-Since). Wychodzą tylko adresy plików – bez danych spółek ani portfela.
Spółka po tickerze na swojej giełdzie; gdy brak (emitent zagraniczny w USA, inny symbol) – po nazwie z Yahoo,
tylko przy jednym trafieniu (P6: samo dopasowanie po symbolu dało 2 złe spółki na 4)."""
import json
import re
import threading
import time
from email.utils import formatdate
from pathlib import Path

import httpx
import xlrd

ZRODLO = "Damodaran (NYU Stern)"
ADRES = "https://pages.stern.nyu.edu/~adamodar/pc/datasets/"
NAGLOWEK = {"User-Agent": "SkanerGieldowy"}
CO_ILE = 7 * 86400

# giełda XTB -> przedrostki giełd w indname.xls (Capital IQ); P6 i lista giełd „Developed Europe”
GIELDY = {"US": ("NasdaqGS", "NasdaqGM", "NasdaqCM", "NYSE", "NYSEAM", "NYSEArca", "BATS", "OTCPK"),
          "PL": ("WSE",), "FR": ("ENXTPA",), "UK": ("LSE", "AIM"), "DE": ("XTRA", "DB"), "NL": ("ENXTAM",),
          "ES": ("BME",), "IT": ("BIT",), "CH": ("SWX",), "DK": ("CPSE",), "SE": ("OM", "NGM"), "NO": ("OB",),
          "FI": ("HLSE",), "BE": ("ENXTBR",), "PT": ("ENXTLS",), "CZ": ("SEP",)}
# region Damodarana (Broad Group) -> (przyrostek plików średnich, nazwa w interfejsie)
REGIONY = {"United States": ("", "USA"), "Developed Europe": ("Europe", "Europa"),
           "Emerging Markets": ("emerg", "rynki wschodzące"), "Japan": ("Japan", "Japonia"),
           "Australia, NZ and Canada": ("Rest", "Kanada, Australia i Nowa Zelandia")}
# plik -> {nagłówek kolumny: nasza nazwa}; przy powtórzonym nagłówku liczy się pierwsza kolumna
KOLUMNY = {"margin": {"Gross Margin": "brutto", "Pre-tax Unadjusted Operating Margin": "operacyjna", "Net Margin": "netto"},
           "roe": {"ROE (unadjusted)": "roe"},
           "dbtfund": {"Book Debt to Capital": "dlug_do_kapitalu"},
           # wycena (D72, P11): C/Z zagregowane (średnie proste zniekształcają spółki z C/Z ponad 100), EV/EBITDA firm z dodatnią EBITDA
           "pe": {"Aggregate Mkt Cap/ Trailing Net Income (only money making firms)": "cz", "Expected growth - next 5 years": "wzrost5"},
           "vebitda": {"EV/EBITDA": "ev_ebitda"},
           "pbv": {"PBV": "cwk"},
           "wacc": {"Cost of Capital": "wacc"}}
BENCHMARK = ("margin", "roe", "dbtfund")
WYCENA = ("pe", "vebitda", "pbv", "wacc")
PLIKI_USA = {"pe": "pedata", "pbv": "pbvdata"}  # nazwy nieregularne: pedata.xls, ale peEurope.xls (P11)
XLS = bytes.fromhex("d0cf11e0")  # nagłówek pliku Excel 97–2003; serwer potrafi oddać stronę 404 z kodem 200 (P11)

_blokada = threading.Lock()
_pamiec: dict = {}


def pobierz_plik(folder: Path, nazwa: str, klient=httpx) -> Path:
    """Plik z dane/damodaran/; pobierany, gdy go brak albo minęło 7 dni i serwer ma nowszy. Błąd sieci przy istniejącym
    pliku: zostaje stary (data zbioru i tak jest pokazywana)."""
    sciezka = folder / "damodaran" / nazwa
    if sciezka.exists() and time.time() - sciezka.stat().st_mtime < CO_ILE:
        return sciezka
    naglowki = dict(NAGLOWEK)
    if sciezka.exists():
        naglowki["If-Modified-Since"] = formatdate(sciezka.stat().st_mtime, usegmt=True)
    try:
        r = klient.get(ADRES + nazwa, headers=naglowki, timeout=120, follow_redirects=True)
        if r.status_code == 304:
            sciezka.touch()
            return sciezka
        r.raise_for_status()
        if not r.content.startswith(XLS):
            raise httpx.DecodingError("odpowiedź to nie plik XLS")
    except httpx.HTTPError as e:
        if sciezka.exists():
            return sciezka
        raise LookupError(f"brak danych z {ZRODLO}: {type(e).__name__}") from None
    sciezka.parent.mkdir(exist_ok=True)
    tymczasowy = sciezka.with_suffix(".tmp")
    tymczasowy.write_bytes(r.content)
    tymczasowy.replace(sciezka)
    return sciezka


def _bez_gieldy(nazwa: str) -> str:
    return re.sub(r"\s*\([^()]*:[^()]*\)\s*$", "", nazwa)  # „Nazwa N.V. (ENXTAM:przykładowy ticker)” -> „Nazwa N.V.”


def klucz_nazwy(nazwa: str) -> str:
    """Pierwsze 3 słowa nazwy, małe litery, bez interpunkcji: „Taiwan Semiconductor Manufacturing Company” -> taiwan semiconductor manufacturing."""
    return " ".join(re.sub(r"[^a-z0-9 ]", "", _bez_gieldy(nazwa).lower().replace("&", " ")).split()[:3])


def firmy_z_xls(sciezka: Path) -> list[list[str]]:
    """indname.xls -> [nazwa, giełda, symbol, branża, region] (arkusz „By geography”)."""
    sh = xlrd.open_workbook(sciezka, on_demand=True).sheet_by_name("By geography")
    wynik = []
    for r in range(1, sh.nrows):
        nazwa, gt, branza = (str(x) for x in sh.row_values(r, 0, 3))
        gielda, _, symbol = gt.partition(":")
        wynik.append([_bez_gieldy(nazwa), gielda, symbol, branza, str(sh.cell_value(r, 6))])
    return wynik


def znajdz(firmy: list[list[str]], gielda_xtb: str, symbol: str, nazwa: str | None) -> dict | None:
    """Spółka na liście Damodarana: po symbolu na jej giełdzie, w zapasie po nazwie (jedno trafienie)."""
    prefiksy = GIELDY.get(gielda_xtb, ())
    symbole = {symbol, symbol.replace(".", "-"), symbol.replace(".", " ")}
    for f in firmy:
        if f[1] in prefiksy and f[2] in symbole:
            return {"nazwa": f[0], "branza": f[3], "region": f[4], "dopasowanie": "symbol"}
    k = klucz_nazwy(nazwa or "")
    if len(k) < 4:
        return None
    trafienia = [f for f in firmy if klucz_nazwy(f[0]) == k]
    if len({(f[3], f[4]) for f in trafienia}) == 1:  # ta sama spółka na kilku giełdach liczy się jako jedno trafienie
        f = trafienia[0]
        return {"nazwa": f[0], "branza": f[3], "region": f[4], "dopasowanie": "nazwa"}
    return None


def srednie_z_xls(sciezka: Path, kolumny: dict[str, str]) -> tuple[str | None, dict[str, dict]]:
    """Arkusz „Industry Averages” -> (data zbioru RRRR-MM-DD, {branża: {nasza nazwa: wartość, 'firm': liczba}})."""
    ks = xlrd.open_workbook(sciezka)
    sh = ks.sheet_by_name("Industry Averages")
    data = None
    if sh.cell_value(0, 0).startswith("Date updated") and isinstance(sh.cell_value(0, 1), float):
        data = xlrd.xldate_as_datetime(sh.cell_value(0, 1), ks.datemode).date().isoformat()
    naglowek = next(r for r in range(sh.nrows) if sh.cell_value(r, 0) == "Industry Name")
    nazwy = [str(x).strip() for x in sh.row_values(naglowek)]
    idx = {nasza: nazwy.index(n) for n, nasza in kolumny.items() if n in nazwy}
    wynik = {}
    for r in range(naglowek + 1, sh.nrows):
        branza = str(sh.cell_value(r, 0)).strip()
        if branza:
            wiersz = {k: sh.cell_value(r, i) for k, i in idx.items()}
            wynik[branza] = {k: (v if isinstance(v, float) else None) for k, v in wiersz.items()} | {"firm": sh.cell_value(r, 1)}
    return data, wynik


def _firmy(folder: Path) -> list[list[str]]:
    xls = pobierz_plik(folder, "indname.xls")
    cache = folder / "damodaran" / "firmy.json"
    if not cache.exists() or cache.stat().st_mtime < xls.stat().st_mtime:
        firmy = firmy_z_xls(xls)  # ok. 48 tys. wierszy; JSON wczytuje się kilkadziesiąt razy szybciej niż .xls
        tymczasowy = cache.with_suffix(".tmp")  # ucięty zapis blokowałby listę firm do następnego zbioru
        tymczasowy.write_text(json.dumps(firmy, ensure_ascii=False), encoding="utf-8")
        tymczasowy.replace(cache)
    klucz = ("firmy", cache.stat().st_mtime)
    if klucz not in _pamiec:
        _pamiec[klucz] = json.loads(cache.read_text(encoding="utf-8"))
    return _pamiec[klucz]


def _srednie(folder: Path, plik: str, region: str) -> tuple[str | None, dict]:
    sciezka = pobierz_plik(folder, f"{PLIKI_USA.get(plik, plik) if not region else plik}{region}.xls")
    klucz = (plik, region, sciezka.stat().st_mtime)
    if klucz not in _pamiec:
        _pamiec[klucz] = srednie_z_xls(sciezka, KOLUMNY[plik])
    return _pamiec[klucz]


def _spolka(folder: Path, gielda_xtb: str, symbol: str, nazwa: str | None) -> tuple[dict, tuple[str, str]]:
    f = znajdz(_firmy(folder), gielda_xtb, symbol, nazwa)
    if not f:
        raise LookupError("spółki nie ma w zbiorze branżowym (np. debiut po aktualizacji w styczniu)")
    region = REGIONY.get(f["region"])
    if not region:
        raise LookupError(f"brak średnich dla regionu {f['region']}")
    return f, region


def branza(folder: Path, gielda_xtb: str, symbol: str, nazwa: str | None) -> str | None:
    """Branża spółki z listy firm (D106): zapas, gdy Yahoo jej nie poda; None = spółki nie ma na liście."""
    with _blokada:
        f = znajdz(_firmy(folder), gielda_xtb, symbol, nazwa)
    return f and f["branza"]


def stopa_wolna(sciezka: Path) -> float:
    """Rentowność długoterminowych obligacji USA z nagłówka wacc.xls („Long Term Treasury bond rate =”)."""
    sh = xlrd.open_workbook(sciezka).sheet_by_name("Industry Averages")
    for r in range(min(sh.nrows, 40)):
        wiersz = sh.row_values(r)
        if str(wiersz[0]).startswith("Long Term Treasury"):
            return next(x for x in wiersz[1:] if isinstance(x, float))
    raise LookupError("brak stopy wolnej od ryzyka w zbiorze kosztu kapitału")


def wycena(folder: Path, gielda_xtb: str, symbol: str, nazwa: str | None) -> dict:
    """Do wyceny (D72): {branza, region, data, zrodlo, wartosci: {cz, wzrost5, ev_ebitda, cwk, wacc, rf}} – ułamki, nie %.
    Koszt kapitału w USD; rf – obligacje USA. Brak wartości w pliku – None (metoda bez danych, nie przerwanie)."""
    with _blokada:
        f, region = _spolka(folder, gielda_xtb, symbol, nazwa)
        wartosci, data = {}, None
        for plik in WYCENA:
            data_pliku, srednie = _srednie(folder, plik, region[0])
            data = data or data_pliku
            wartosci.update({k: v for k, v in (srednie.get(f["branza"]) or dict.fromkeys(KOLUMNY[plik].values())).items() if k != "firm"})
        klucz = ("rf", pobierz_plik(folder, "wacc.xls").stat().st_mtime)
        if klucz not in _pamiec:
            _pamiec[klucz] = stopa_wolna(folder / "damodaran" / "wacc.xls")
        wartosci["rf"] = _pamiec[klucz]
    return {"branza": f["branza"], "region": region[1], "data": data, "zrodlo": ZRODLO, "wartosci": wartosci}


def benchmark(folder: Path, gielda_xtb: str, symbol: str, nazwa: str | None) -> dict:
    """-> {branza, region, firm, data, dopasowanie, wartosci: {brutto, operacyjna, netto, roe, dlug_do_kapitalu w %}}
    albo LookupError z powodem braku (spółka spoza zbioru – interfejs pokazuje progi ogólne)."""
    with _blokada:
        f, region = _spolka(folder, gielda_xtb, symbol, nazwa)
        wartosci, data, firm = {}, None, None
        for plik in BENCHMARK:
            data_pliku, srednie = _srednie(folder, plik, region[0])
            w = srednie.get(f["branza"])
            if w:
                data, firm = data or data_pliku, firm or w["firm"]
                wartosci.update({k: v for k, v in w.items() if k != "firm"})
    if not wartosci:
        raise LookupError(f"brak średnich dla branży {f['branza']}")
    # Damodaran: dług do kapitału D/(D+E); Yahoo podaje D/E – przeliczenie D/E = DC / (1 − DC)
    dc = wartosci.pop("dlug_do_kapitalu", None)
    wartosci["dlug"] = dc / (1 - dc) if dc is not None and dc < 1 else None
    return {"branza": f["branza"], "region": region[1], "firm": int(firm or 0), "data": data, "dopasowanie": f["dopasowanie"],
            "nazwa": f["nazwa"], "wartosci": {k: (v * 100 if v is not None else None) for k, v in wartosci.items()},
            "zrodlo": ZRODLO}
