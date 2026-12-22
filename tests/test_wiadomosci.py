"""Wiadomości: deduplikacja, trafność, typ według wydawcy, kanały branżowe (bez sieci)."""
import json
import time

import httpx
import pytest

from zrodla import wiadomosci
from zrodla.wiadomosci import Artykul, deduplikuj, dotyczy, slowa_kluczowe, typ_wg_wydawcy


def test_deduplikacja_po_adresie_i_tytule():
    a = [Artykul("AMD beats estimates", "https://www.reuters.com/a/?utm_source=x", "Reuters", "Yahoo Finance", 10),
         Artykul("AMD beats estimates", "https://reuters.com/a", "Reuters", "Finnhub", 11),          # ten sam adres
         Artykul("AMD Beats Estimates!", "https://news.google.com/rss/articles/abc", "Reuters", "Google News EN", 12),  # ten sam tytuł
         Artykul("Inny", "https://finnhub.io/api/news?id=1", "X", "Finnhub", 1),
         Artykul("Jeszcze inny", "https://finnhub.io/api/news?id=2", "Y", "Finnhub", 2)]  # różne id = różne artykuły
    wynik = deduplikuj(a)
    assert [x.tytul for x in wynik] == ["Inny", "Jeszcze inny", "AMD beats estimates"]  # od najwcześniejszego
    assert wynik[2].takze == ["Finnhub", "Google News EN"]


def test_deduplikacja_woli_bezposredni_link():
    """D95: skaner nie otworzy linku Google News, więc adres i wydawca pochodzą z kopii o tym samym tytule."""
    g = Artykul("AMD beats estimates", "https://news.google.com/rss/articles/abc", "NBC News", "Google News EN", 10, strona="https://www.nbcnews.com")
    w = deduplikuj([g, Artykul("AMD beats estimates", "https://www.nbcnews.com/a", "NBC News Business", "Agencje i serwisy ogólne", 11)])
    assert [(x.url, x.wydawca, x.czas, x.takze) for x in w] == [("https://www.nbcnews.com/a", "NBC News Business", 10, ["NBC News"])]


def test_agencje_i_ich_wylacznik(monkeypatch):
    """D95: agencje mają własny kanał (poza ramką portali) i własny wyłącznik; strona notowania Reutera odpada."""
    import ustawienia
    serwisy = ((ustawienia.AGENCJE, "NBC", "https://nbc/rss", False), ("półprzewodniki", "TrendForce", "https://t/rss", False))
    monkeypatch.setattr(wiadomosci, "_wpisy_kanalu", lambda klient, url: [{"title": f"Firma w {url}", "link": f"{url}/1", "summary": ""}])
    monkeypatch.setattr(wiadomosci, "_yahoo", lambda s: [])
    monkeypatch.setattr(wiadomosci, "_rss", lambda klient, url, kanal, *a: [
        Artykul("Firma Stock Price & Latest News", "https://g/1", "Reuters", kanal, 1),
        Artykul("Firma sells a plant", "https://g/2", "Reuters", kanal, 1)] if "apnews" in url else [])
    for wyl, agencje, portale in ((set(), 1, 1), ({"agencje"}, 0, 1), ({"portale"}, 1, 0)):
        monkeypatch.setattr(ustawienia, "wylaczone", lambda folder=None, wyl=wyl: wyl)
        artykuly, stany = wiadomosci.zbierz("NL", "Firma", "FRM", "FRM.AS", None, serwisy)
        kanaly = [a["kanal"] for a in artykuly]
        assert (kanaly.count(ustawienia.AGENCJE), kanaly.count("Branżowe: półprzewodniki")) == (agencje, portale)
        assert [a["tytul"] for a in artykuly if a["wydawca"] == "Reuters"] == ["Firma sells a plant"]
        assert [s["kanal"] for s in stany if s["blad"] == ustawienia.WYLACZONE] == (
            [{"agencje": ustawienia.AGENCJE, "portale": "Portale branżowe"}[next(iter(wyl))]] if wyl else [])


def test_trafnosc_bez_akcentow_i_calych_slow():
    slowa = slowa_kluczowe("Kering", "KER")
    assert dotyczy("Kering reopens store", slowa)
    assert not dotyczy("Bakering Street", slowa)  # „kering” tylko jako całe słowo
    assert dotyczy("PKO wyprzedził konkurencję", slowa_kluczowe("PKO", "PKO"))


@pytest.mark.parametrize("nazwa, tytul, obcy", [
    ("台积电", "阿斯麦赢得台积电和三星承诺", "联电宣布扩产"), ("輝達", "輝達股價創高", "聯發科股價創高"),
    ("삼성전자", "삼성전자가 신제품을 공개했다", "삼성물산 주가 상승"), ("トヨタ", "米でトヨタが新工場", "ホンダが新工場"),
    ("ปตท", "ราคาหุ้นปตท.วันนี้", "ราคาทองวันนี้"), ("أرامكو", "توقع لأرامكو السعودية", "سابك تعلن النتائج"),
    ("रिलायंस", "रिलायंस के शेयर में तेजी", "टाटा के शेयर में तेजी"), ("Vingroup", "Cổ phiếu Vingroup tăng", "Cổ phiếu Vingroups tăng"),
    ("Toyota", "米Toyotaの決算", "米Toyotasuの決算")])
def test_nazwa_w_pismach_azji_i_arabskim(nazwa, tytul, obcy):
    slowa = wiadomosci._nazwy_branzowe(nazwa, ())
    assert slowa and dotyczy(tytul, slowa) and not dotyczy(obcy, slowa)


def test_koreanska_sylaba_nie_pasuje_czesciowo():
    assert not dotyczy("각본", ("가",))


@pytest.mark.parametrize("a, b, inny", [
    ("台积电宣布在美国亚利桑那州扩建新晶圆厂", "台积电宣布将在美国亚利桑那州扩建新晶圆厂", "台积电十一月营收同比增长三成创历史新高"),
    ("トヨタ、北米で新型電気自動車の生産を開始へ", "トヨタ、北米で新型電気自動車の生産を開始", "トヨタ、国内工場の稼働を一時停止"),
    ("ปตท. ประกาศลงทุนโรงงานแบตเตอรี่แห่งใหม่", "ปตท. ประกาศลงทุนโรงงานแบตเตอรี่แห่งใหม่แล้ว", "ปตท. ปรับราคาน้ำมันลงวันนี้"),
    ("रिलायंस ने नई बैटरी फैक्ट्री का ऐलान किया", "रिलायंस ने नई बैटरी फैक्ट्री का ऐलान किया है", "रिलायंस के शेयर में भारी गिरावट आई")])
def test_przedruk_w_innym_pismie(a, b, inny):
    w = deduplikuj([Artykul(t, f"https://x{i}.example/1", f"W{i}", "K", 10 + i) for i, t in enumerate((a, b, inny))])
    assert [x.tytul for x in w] == [a, inny]


def test_kodowanie_i_dlugosc_stron_z_azji():
    """GBK bez charset w nagłówku; krótszy tekst chiński nie jest zajawką, a do modelu idzie odpowiednio mniej znaków."""
    from zrodla import tresc
    strona = lambda n: f'<html><head><meta charset="gb2312"></head><article><p>{"台积电宣布扩产" * n}</p></article></html>'.encode("gbk")
    k = wiadomosci.nowy_klient()
    odp = lambda n: httpx.Response(200, content=strona(n), headers={"content-type": "text/html"}, default_encoding=k._default_encoding)
    assert "台积电" in odp(1).text
    p = tresc.Pobieracz(k)
    p.wolno = lambda url: True
    for n, stan, znaki in ((10, "niepobrany", 0), (60, "strona", 420), (2000, "strona", 4800)):
        p._get = lambda url, n=n: httpx.Response(200, content=strona(n), headers={"content-type": "text/html"},
                                                 default_encoding=k._default_encoding, request=httpx.Request("GET", url))
        w = p.pobierz("https://a.example/1")
        assert (w["stan"], len(w["tekst"])) == (stan, znaki)
    assert wiadomosci._kodowanie(b'<meta charset="nieznane-1">') == "utf-8"


def test_krotki_tytul_chinski_na_liscie_html():
    html = '<h2><a href="/a/1">台积电宣布扩建美国晶圆厂</a></h2><h2><a href="/a/2">财经</a></h2>'
    assert wiadomosci.lista_z_html(html, "https://s.example/") == ["https://s.example/a/1"]


def test_tytul_z_o_kreskowanym_idzie_do_tlumaczenia():
    import ai
    assert ai.wymaga_tlumaczenia("Vingroup có kế hoạch mới") and ai.wymaga_tlumaczenia("La inversión crece")
    assert not ai.wymaga_tlumaczenia("Spółka podnosi prognozę")


def test_typ_wedlug_wydawcy():
    assert typ_wg_wydawcy("PR Newswire") == "komunikat"
    assert typ_wg_wydawcy("Seeking Alpha") == "opinia"
    assert typ_wg_wydawcy("Reuters") == "wiadomość"


def test_dopasuj_nazwa_przed_tematem():
    nazwy, tematy = ("intel",), ("HBM", "DRAM")
    assert wiadomosci.dopasuj("Intel ships HBM4 samples", nazwy, tematy) == (True, None)
    assert wiadomosci.dopasuj("Samsung expands HBM capacity", nazwy, tematy) == (True, "HBM")
    assert wiadomosci.dopasuj("New SRAM design at ISSCC", nazwy, tematy) == (False, None)
    assert wiadomosci.dopasuj("HBMX launches", nazwy, tematy) == (False, None)  # tylko całe słowa


def test_czas_z_przyszlosci_to_czas_nieznany():
    teraz = time.gmtime(time.time() + 6 * 3600)  # kanał podaje czas koreański jako UTC
    assert wiadomosci._czas_wpisu({"published_parsed": teraz}) is None
    assert wiadomosci._czas_wpisu({"published_parsed": time.gmtime(1_700_000_000)}) == 1_700_000_000


def test_kanal_branzowy_filtruje_i_oznacza_temat(monkeypatch):
    wpisy = [{"title": "Intel raises HBM output", "link": "https://x.com/1", "summary": ""},
             {"title": "Samsung DRAM prices rise", "link": "https://x.com/2", "summary": "<p>Contract prices</p>"},
             {"title": "Unrelated EV news", "link": "https://x.com/3", "summary": "nothing"},
             {"title": "Bad link", "link": "javascript:alert(1)", "summary": "Intel"}]
    monkeypatch.setattr(wiadomosci, "_wpisy_kanalu", lambda klient, url: wpisy)
    a = wiadomosci._branzowy(None, "półprzewodniki", "TrendForce", "https://t/rss", ("intel",), ("DRAM",))
    assert [(x.tytul, x.temat, x.kanal, x.wydawca) for x in a] == [
        ("Intel raises HBM output", None, "Branżowe: półprzewodniki", "TrendForce"),
        ("Samsung DRAM prices rise", "DRAM", "Branżowe: półprzewodniki", "TrendForce")]



def test_tematy_google_tylko_z_tematem_w_tytule(monkeypatch):
    monkeypatch.setattr(wiadomosci, "_rss", lambda *a: [Artykul("Samtec connectors rise", "https://a/1", "X", "G", 1),
                                                       Artykul("HBM4 demand surges", "https://a/2", "X", "G", 2),
                                                       Artykul("Intel opens fab", "https://a/3", "X", "G", 3)])
    a = wiadomosci._tematy_google(None, "u", ("intel",), ("HBM4",))
    assert [(x.tytul, x.temat) for x in a] == [("HBM4 demand surges", "HBM4"), ("Intel opens fab", None)]


def test_lista_artykulow_z_html():
    html = """<h2><a href="/2026/12/03/c-pace-is-moving-up-the-capital-stack/">C-PACE Is Moving Up the Capital Stack</a></h2>
      <article><a href="https://www.globest.com/2026/12/02/small-landlords-fill-the-gap/#komentarze">Small Landlords Fill the Gap as Buyers Retreat</a></article>
      <h3><a href="https://obcy.example.com/x">Obca domena z długim tytułem artykułu</a></h3>
      <h3><a href="/krotki">Krótki</a></h3>
      <div class="karuzela"><a href="/2026/12/01/office-loans-reprice-across-markets/">Office Loans Reprice Across Major Markets</a></div>
      <nav><a href="/o-nas/zespol-redakcji-i-kontakt">Zespół redakcji i kontakt z wydawcą</a></nav>"""
    assert wiadomosci.lista_z_html(html, "https://www.globest.com/") == [  # poza nagłówkiem tylko adres z datą
        "https://www.globest.com/2026/12/03/c-pace-is-moving-up-the-capital-stack/",
        "https://www.globest.com/2026/12/02/small-landlords-fill-the-gap/",
        "https://www.globest.com/2026/12/01/office-loans-reprice-across-markets/"]


def test_artykul_z_html_tytul_i_data():
    ld = """<html><head><meta property="og:title" content="Rząd nie odpuszcza zmian w podatkach">
      <script type="application/ld+json">{"@type": "NewsArticle", "datePublished": "2025-12-03T10:35:49Z"}</script></head></html>"""
    a = wiadomosci.artykul_z_html(ld, "https://www.pb.pl/x-1271585")
    assert a["title"] == "Rząd nie odpuszcza zmian w podatkach" and a["czas"] == 1764758149 and not a["tylko_data"]
    tylko_dzien = wiadomosci.artykul_z_html('<title>China battery boom</title><script type="application/ld+json">{"datePublished":"2025-12-03"}</script>', "u")
    assert tylko_dzien["tylko_data"] and tylko_dzien["czas"] == 1764720000
    z_adresu = wiadomosci.artykul_z_html("<title>OSHA lists</title>", "https://ohsonline.com/articles/2025/12/03/osha.aspx")
    assert z_adresu["czas"] == 1764720000
    assert wiadomosci.artykul_z_html("<title>Bez daty</title>", "u")["czas"] is None
    assert wiadomosci.artykul_z_html("<p>bez tytułu</p>", "u") is None


def test_html_tytul_bez_nazwy_serwisu(monkeypatch):
    monkeypatch.setattr(wiadomosci, "_wpisy_html", lambda k, u: [{"title": "Mirbud wygrywa przetarg - BUILDER POLSKA", "link": "https://b/1",
                                                                  "summary": "", "czas": 1, "tylko_data": True}])
    a = wiadomosci._branzowy(None, "Polska – budownictwo i infrastruktura", "Builder", "https://b/", ("mirbud",), (), html=True)
    assert a[0].tytul == "Mirbud wygrywa przetarg" and a[0].tylko_data


def test_przedruk_z_innym_tytulem_zostaje_raz_najwczesniejszy():
    h = 3600
    a = [Artykul("AMD shares slip ahead of Huang Senate appearance, sources say", "https://yahoo.com/1", "Reuters", "Yahoo Finance", 5 * h),
         Artykul("AMD shares slip ahead of Huang Senate appearance", "https://reuters.com/1", "Reuters", "Finnhub", 4 * h),
         Artykul("AMD shares slip ahead of Huang's Senate appearance", "https://marketwatch.com/1", "MarketWatch", "Google News EN", 6 * h),
         Artykul("AMD shares slip ahead of Huang Senate appearance today", "https://inny.com/1", "Inny", "Google News EN", 60 * h),  # po 48 godz.
         Artykul("AMD shares rise after Huang Senate appearance", "https://x.com/2", "X", "Finnhub", 7 * h)]
    w = deduplikuj(a)
    assert [(x.url, x.takze) for x in w] == [("https://reuters.com/1", ["Yahoo Finance", "MarketWatch"]),
                                             ("https://x.com/2", []), ("https://inny.com/1", [])]


def test_rekomendacja_wedlug_tytulu():
    for t in ["Morgan Stanley raises AMD price target to $260", "Intel upgraded to Buy at Citi", "Analysts see 40% upside",
              "Jefferies initiates coverage of Snowflake", "DM BOŚ podnosi cenę docelową PKO", "Nowa rekomendacja dla Mirbudu"]:
        assert wiadomosci.rekomendacja(t), t
    for t in ["AMD CEO testifies before Senate", "Intel opens HBM plant in Japan", "PKO wypłaci dywidendę"]:
        assert not wiadomosci.rekomendacja(t), t



def test_jedna_nazwa_serwisu():
    """D68: „Yahoo Finance” (Google News, kanał Yahoo) i „Yahoo” (Finnhub) to ten sam serwis."""
    assert Artykul("t", "https://a", "Yahoo Finance", "Google News EN", 1).wydawca == "Yahoo"
    assert Artykul("t", "https://a", "SeekingAlpha", "Google News EN", 1).wydawca == "Seeking Alpha"
    assert Artykul("t", "https://a", "Reuters", "Yahoo Finance", 1).wydawca == "Reuters"


def test_tresc_bez_adresow_lokalnych():
    """Link z obcego kanału do tego komputera albo sieci lokalnej nie jest otwierany, także po przekierowaniu."""
    import httpx
    from zrodla import portale, tresc
    odwiedzone = []

    def odpowiedz(r):
        odwiedzone.append(str(r.url))
        if r.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(302, headers={"Location": "http://127.0.0.1:8010/api/podsumowania?ticker=AMD.US"})

    with httpx.Client(transport=httpx.MockTransport(odpowiedz), follow_redirects=True,
                      event_hooks={"request": [wiadomosci.tylko_publiczne]}) as k:
        p = tresc.Pobieracz(k)
        assert p.pobierz("http://192.168.1.1/admin")["powod"] == "adres lokalny zablokowany"
        assert p.pobierz("http://93.184.216.34/artykul")["powod"] == "adres lokalny zablokowany"  # przekierowanie
    assert odwiedzone == ["http://93.184.216.34/robots.txt", "http://93.184.216.34/artykul"]
    # klienci aplikacji mają tę straż: bez żadnego połączenia
    assert tresc.pobierz_tresci([{"url": "http://127.0.0.1:1/x"}])[0]["powod"] == "adres lokalny zablokowany"
    assert portale.kontroluj({"strona": "http://[::1]:1/", "kanal": None}, (), ())["blad"] == "adres lokalny zablokowany"
    with pytest.raises(wiadomosci.AdresLokalny):  # kanał portalu dodanego do bazy, np. po przekierowaniu (kontrola co tydzień)
        wiadomosci.czasy_wpisow("http://127.0.0.1:1/rss", False)


def test_tresc_mimo_ciasteczka_spoza_ascii():
    """Strona, która ustawia ciasteczko z polską literą (np. miasto), nie przerywa analizy treści; inny błąd to jawny stan."""
    import httpx

    from zrodla.tresc import Pobieracz

    def serwer(zapytanie):
        if "zly" in zapytanie.url.path:
            raise ValueError("x")
        return httpx.Response(200, headers=[(b"set-cookie", "miasto=Wrocław; Path=/".encode())],
                              text="" if "robots" in zapytanie.url.path else f"<article><p>{'treść artykułu ' * 80}</p></article>")

    with httpx.Client(transport=httpx.MockTransport(serwer)) as klient:
        p = Pobieracz(klient)
        assert [p.pobierz(f"https://a.example/{x}")["stan"] for x in (1, 2)] == ["strona", "strona"]
        assert p.pobierz("https://a.example/zly")["powod"] == "ValueError"
        # D98: płatny wydawca za linkiem Google News też jest pominięty
        assert p.pobierz("https://news.google.com/rss/articles/x", "https://seekingalpha.com")["stan"] == "pominiety"


def test_kontrola_portalu_bez_rss(monkeypatch):
    """D102: RSS niezgłoszony przez stronę, potem lista co najmniej 5 artykułów z datą; robots.txt artykułów i HTTP 403 szanowane."""
    import httpx
    from zrodla import portale
    dzis = time.strftime("%Y-%m-%dT00:00:00Z", time.gmtime())
    rss = (f"<rss version='2.0'><channel><item><title>Acme news</title><link>https://x/1</link>"
           f"<pubDate>{time.strftime('%a, %d %b %Y %H:%M:%S GMT', time.gmtime(time.time() - 3600))}</pubDate></item></channel></rss>")
    lista = lambda n: "".join(f'<h2><a href="/artykul/{i}">Długi tytuł artykułu o rynku numer {i}</a></h2>' for i in range(n))

    def serwer(r):
        h, p = r.url.host, r.url.path
        if p == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /artykul/" if h == "zakaz.example" else "User-agent: *\nDisallow:")
        if h == "blokada.example":
            return httpx.Response(403)
        if p == "/rss" and h == "ukryty.example":
            return httpx.Response(200, text=rss)
        if p == "/":
            return httpx.Response(200, text=lista(4 if h == "krotka.example" else 6))
        if p.startswith("/artykul/"):
            assert h != "zakaz.example"
            return httpx.Response(200, text=f'<title>Acme {p}</title><meta property="article:published_time" content="{dzis}">')
        return httpx.Response(404)

    klient = httpx.Client
    monkeypatch.setattr(portale.httpx, "Client", lambda **k: klient(transport=httpx.MockTransport(serwer), follow_redirects=True))
    w = {h: portale.kontroluj({"strona": f"https://{h}.example/", "kanal": None}, ("acme",), ())
         for h in ("ukryty", "strona", "krotka", "zakaz", "blokada")}
    assert (w["ukryty"]["kanal"], w["ukryty"]["ok"], w["ukryty"]["trafienia"]) == ("https://ukryty.example/rss", True, 1)
    assert (w["strona"]["kanal"], w["strona"]["ok"], w["strona"]["ile"], w["strona"]["trafienia"]) == ("https://strona.example/", True, 6, 6)
    assert w["krotka"]["kanal"] is None and w["krotka"]["blad"].startswith("brak kanału RSS i listy")
    assert w["zakaz"]["blad"] == "robots.txt nie pozwala" and w["blokada"]["blad"].startswith("HTTP 403")


def test_branza_portalu_z_listy_spolki(monkeypatch, tmp_path):
    """D102: model wskazuje branżę z listy spółki; portal z nazwą spoza listy jest pomijany (D110)."""
    import ai
    x = {"nazwa": "A", "strona": "https://a.example/", "kanal": "", "opis": "o"}
    monkeypatch.setattr(ai, "_wywolaj", lambda *a: {"portale": [{**x, "branza": "druga"}, {**x, "branza": "zmyślona"}]})
    assert [k["branza"] for k in ai.portale({}, ["pierwsza", "druga"], [], tmp_path)] == ["druga"]


def test_branze_portali_wedlug_strony_glownej(monkeypatch, tmp_path):
    """D110: opis ze strony głównej idzie do modelu; sekcja spoza listy i obcy numer odpadają; HTTP 403 = pusty opis."""
    import ai
    from zrodla import portale
    strony = {"token.example": httpx.Response(200, html='<title>Token</title><meta name="description" content="Crypto news">'),
              "blokada.example": httpx.Response(403)}
    klient = httpx.Client
    monkeypatch.setattr(wiadomosci, "tylko_publiczne", lambda r: None)
    monkeypatch.setattr(portale.httpx, "Client", lambda **k: klient(transport=httpx.MockTransport(lambda r: strony[r.url.host]), **k))
    assert portale.opisy_wlasne([f"https://{h}/" for h in strony]) == ["Token – Crypto news", ""]
    wejscia = []
    monkeypatch.setattr(ai, "_wywolaj", lambda f, m, p, s, wejscie: wejscia.append(json.loads(wejscie)) or {"serwisy": [
        {"i": 0, "sekcja": "kryptowaluty", "opis": "rynek kryptowalut."}, {"i": 1, "sekcja": "zmyślona", "opis": "x"},
        {"i": 7, "sekcja": "kryptowaluty", "opis": "x"}]})
    assert ai.branze_portali([("T", "https://t/", "Crypto news"), ("B", "https://b/", "")], ["kryptowaluty"], tmp_path) == {
        "https://t/": ("kryptowaluty", "rynek kryptowalut")}
    assert wejscia[0]["serwisy"][0]["o_sobie"] == "Crypto news"
