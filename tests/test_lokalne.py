"""Prasa lokalna z 13 krajów (D117–D120): nazwy z Wikidata, kanały wyszukiwarek, limit (bez sieci)."""
import json
import time

import httpx
import pytest

import ustawienia
from zrodla import lokalne, wiadomosci
from zrodla.wiadomosci import Artykul


def _encja(symbol: str, nazwy: dict, aliasy: dict | None = None) -> dict:
    return {"labels": {k: {"value": v} for k, v in nazwy.items()}, "aliases": {k: [{"value": x} for x in v] for k, v in (aliasy or {}).items()},
            "claims": {"P414": [{"qualifiers": {"P249": [{"datavalue": {"value": symbol}}]}}]}}


def test_nazwy_z_wikidata_tylko_dla_zgodnego_symbolu(monkeypatch):
    encje = {"Q1": _encja("ZZZ", {"ja": "別の会社"}), "Q2": _encja("BRK-B", {"ja": "バークシャー", "zh-hans": "伯克希尔公司"})}

    def odpowiedz(z):
        if z.url.params["action"] == "wbsearchentities":
            return httpx.Response(200, json={"search": [{"id": i} for i in encje]})
        return httpx.Response(200, json={"entities": encje})
    klient = httpx.Client
    monkeypatch.setattr(lokalne.httpx, "Client", lambda **k: klient(transport=httpx.MockTransport(odpowiedz), **k))
    assert lokalne.z_wikidata("BRK.B.US", "Berkshire") == {"zh-cn": ["伯克希尔"], "ja": ["バークシャー"]}
    assert lokalne.z_wikidata("ABC.US", "Berkshire") == {}


@pytest.mark.parametrize("jezyk, nazwy, wynik", [
    ("zh-cn", ["超威半导体", "超威半导体公司", "AMD"], ["超威半导体"]),        # dłuższy wariant i nazwa łacińska odpadają
    ("ja", ["Snowflake (インターネット企業)", "株式会社アアア"], ["アアア"]),   # nawias to objaśnienie, nie nazwa
    ("ko", ["포드 자동차 회사"], ["포드 자동차"]),
    ("ar", ["شركة فورد"], ["فورد"]),
    ("th", ["เอสเอพี AG"], ["เอสเอพี"]),
])
def test_nazwa_bez_dopiskow(jezyk, nazwy, wynik):
    kod = lokalne.JEZYKI[jezyk][0][0]
    assert lokalne._nazwy({"labels": {kod: {"value": nazwy[0]}}, "aliases": {kod: [{"value": n} for n in nazwy[1:]]}}) == {jezyk: wynik}


def test_nazwy_zapisane_raz(tmp_path):
    pytania = []

    def pobierz(ticker, nazwa):
        pytania.append(ticker)
        if ticker == "CCC.US":
            raise ConnectionError
        return {"ko": ["가나"]} if ticker == "AAA.US" else {}
    for _ in range(2):
        assert lokalne.nazwy_spolki(tmp_path, "AAA.US", "A", pobierz) == {"ko": ["가나"]}
        assert lokalne.nazwy_spolki(tmp_path, "BBB.US", "B", pobierz) == {}
        with pytest.raises(ConnectionError):
            lokalne.nazwy_spolki(tmp_path, "CCC.US", "C", pobierz)
    assert pytania == ["AAA.US", "BBB.US", "CCC.US", "CCC.US"]  # błąd sieci bez zapisu
    mapa = json.loads((tmp_path / lokalne.PLIK).read_text(encoding="utf-8"))
    mapa["BBB.US"]["data"] = "2026-01-01"
    (tmp_path / lokalne.PLIK).write_text(json.dumps(mapa), encoding="utf-8")
    lokalne.nazwy_spolki(tmp_path, "BBB.US", "B", pobierz)
    assert pytania[-1] == "BBB.US" and lokalne.zapisane(tmp_path, "AAA.US") == {"ko": ["가나"]}


def test_bing_podaje_adres_wydawcy():
    teraz = time.time()
    wpis = lambda tytul, cel, wiek: (f"<item><title>{tytul}</title><link>http://www.bing.com/news/apiclick.aspx?ref=x&amp;url={cel}&amp;c=1</link>"
                                     f"<pubDate>{time.strftime('%a, %d %b %Y %H:%M:%S GMT', time.gmtime(teraz - wiek))}</pubDate>"
                                     "<News:Source>한국신문</News:Source></item>")
    rss = ('<rss version="2.0" xmlns:News="https://www.bing.com/news/search"><channel>'
           + wpis("가나다의 실적", "https%3a%2f%2fgazeta.kr%2f1%3fid%3d2", 60) + wpis("가나다 stary", "https%3a%2f%2fgazeta.kr%2f2", 9 * 86400)
           + wpis("가나다 zły", "javascript%3aalert(1)", 60) + wpis("inna firma", "https%3a%2f%2fgazeta.kr%2f3", 60) + "</channel></rss>")
    with httpx.Client(transport=httpx.MockTransport(lambda z: httpx.Response(200, content=rss.encode()))) as k:
        w = wiadomosci._bing(k, "https://www.bing.com/news/search", ("가나다",))
    assert [(a.url, a.wydawca, a.strona) for a in w] == [("https://gazeta.kr/1?id=2", "한국신문", "https://gazeta.kr")]


@pytest.mark.parametrize("kraj, jezyk, tytul, strona, wynik", [
    ("KR", "ko", "인텔 실적", "https://www.msn.com", "KR"),
    ("TW", "zh-tw", "Boeing recibe un pedido de UPS", "https://tw.tradingview.com", None),  # inny język w wydaniu krajowym
    ("TW", "zh-tw", "Intel Core Ultra", "https://www.example.com.tw", "TW"),
    ("VN", None, "Cổ phiếu Nike giảm", "https://vn.example.com", "VN"),
    ("ID", None, "Volkswagen Diuji Ketegangan dengan IG Metall", None, "ID"),
    ("ID", None, "Why Nike shares fell", "https://finance.yahoo.com", None),
    ("AU", None, "Why Nike shares fell", "https://finance.yahoo.com", None),
    ("AU", None, "Why Nike shares fell", "https://www.afr.com", "AU"),
    ("IN", None, "Intel wins order", "https://economictimes.indiatimes.com", "IN"),
    ("SA", "ar", "نتائج إنتل", "https://www.example.ae", "AE"),  # wydawca z innego kraju niż wydanie
])
def test_tylko_prasa_kraju(kraj, jezyk, tytul, strona, wynik):
    assert lokalne.kraj_artykulu(kraj, jezyk, tytul, strona) == wynik


def test_czas_kanalu_bez_strefy():
    """P28: kanał koreański bez strefy to czas koreański; strefa z wpisu ma pierwszeństwo; Mercom podpisuje czas indyjski jako GMT."""
    from zrodla.branzowe import KANALY_P28
    koreanski = KANALY_P28["KR"]["półprzewodniki"][0][1]
    wpis = lambda opis: {"published": opis, "published_parsed": time.strptime("2026-12-01 21:00:00", "%Y-%m-%d %H:%M:%S")}
    utc = 1_796_158_800  # 2026-12-01 21:00 UTC
    assert wiadomosci._czas_wpisu(wpis("2026-12-01 21:00:00"), koreanski) == utc - 9 * 3600
    assert wiadomosci._czas_wpisu(wpis("Tue, 01 Dec 2026 21:00:00 +0000"), koreanski) == utc == wiadomosci._czas_wpisu(wpis("2026-12-01 21:00:00"))
    assert wiadomosci._czas_wpisu(wpis("Tue, 01 Dec 2026 21:00:00 GMT"), "https://www.mercomindia.com/feed") == utc - 19800
    assert set(KANALY_P28) == set(lokalne.KRAJE)


def test_limit_na_zmiane_z_krajow(monkeypatch):
    monkeypatch.setattr(wiadomosci, "LIMIT_LOKALNYCH", 5)
    a = [Artykul(f"{k}{i}", f"https://x/{k}{i}", "W", "K", 100 - i, kraj=k) for k, n in (("JP", 9), ("VN", 2)) for i in range(n)]
    a.append(Artykul("główny", "https://x/g", "W", "K", 1))
    assert [x.tytul for x in wiadomosci._ogranicz_lokalne(a)] == ["JP0", "JP1", "JP2", "VN0", "VN1", "główny"]


def test_artykul_z_kanalu_glownego_nie_jest_lokalny():
    w = wiadomosci.deduplikuj([Artykul("Firma opens a plant", "https://x/1", "W", "K", 1, kraj="AU"), Artykul("Firma opens a plant", "https://x/1", "W", "Yahoo", 2)])
    assert [x.kraj for x in w] == [None]


def test_zbieranie_lokalne(monkeypatch):
    """Zapytanie z nazwą lokalną i łacińską, jeden stan na wyszukiwarkę z krajami bez danych, wyłączone źródło bez zapytań."""
    adresy, wyl = [], set()

    def rss(klient, url, kanal, wydawca, slowa):
        adresy.append(url)
        if kanal == wiadomosci.GOOGLE_LOKALNE and "gl=IN" in url:
            raise httpx.ReadTimeout("")
        return [Artykul("가나다 fabryka", "https://x/kr", "W", kanal, 1)] if "gl=KR" in url else []
    monkeypatch.setattr(wiadomosci, "_rss", rss)
    monkeypatch.setattr(wiadomosci, "_yahoo", lambda s: [])
    monkeypatch.setattr(ustawienia, "wylaczone", lambda folder=None: wyl)

    def zbierz(*a):
        adresy.clear()
        artykuly, stany = wiadomosci.zbierz("NL", "Firma", "FRM", "FRM.AS", None, (), (), (), *a)
        return artykuly, {s["kanal"]: (s["ile"], s["blad"]) for s in stany}
    artykuly, stany = zbierz({"ko": ["가나다"]})
    assert [(a["kraj"], a["kanal"]) for a in artykuly] == [("KR", wiadomosci.GOOGLE_LOKALNE)]
    assert stany[wiadomosci.GOOGLE_LOKALNE] == (1, "bez danych: Indie (ReadTimeout)") and stany[wiadomosci.BING_LOKALNE] == (0, None)
    szukane = {httpx.URL(u).params.get("gl"): httpx.URL(u).params["q"] for u in adresy if "news.google" in u}
    assert szukane["KR"] == '("가나다" OR "Firma") when:7d' and szukane["VN"] == '("Firma") when:7d'
    assert {k for k, _, _ in lokalne.GOOGLE} == set(lokalne.KRAJE)
    wyl.update({"google", "bing"})
    assert zbierz({})[1] == {"Yahoo Finance": (0, None), "Google News EN": (0, ustawienia.WYLACZONE),
                             "Google News – Reuters i AP": (0, ustawienia.WYLACZONE), wiadomosci.BING_LOKALNE: (0, ustawienia.WYLACZONE),
                             wiadomosci.GOOGLE_LOKALNE: (0, ustawienia.WYLACZONE)} and adresy == []
    wyl.clear()
    assert wiadomosci.GOOGLE_LOKALNE not in zbierz()[1] and len(adresy) == 2  # bez prasy lokalnej


@pytest.mark.siec
def test_siec_nazwy_i_wyszukiwarki():
    nazwy = lokalne.z_wikidata("INTC.US", "Intel")
    assert "인텔" in nazwy["ko"]
    artykuly, stany = wiadomosci.zbierz("US", "Intel", "INTC", "INTC", "INTC", (), (), (), nazwy)
    assert {s["kanal"] for s in stany if not s["blad"]} >= {wiadomosci.GOOGLE_LOKALNE, wiadomosci.BING_LOKALNE}
    assert len({a["kraj"] for a in artykuly} - {None}) >= 10
