// Skaner giełdowy – Strona spółki: wykres, wskaźniki, relacje inwestorskie, kalendarz, zdarzenia na wykresie, projekcje.
// Dane z sieci trafiają do DOM wyłącznie jako tekst (textContent), nigdy jako HTML.
'use strict';

// ---------- strona spółki ----------

function naglowek(poz) {
  const glowa = el('header', 'glowa'), opis = el('div');
  opis.append(el('h1', null, poz.nazwa), el('div', 'opis', jestRynek(poz)
    ? `${para(poz)} · ${RYNKI[poz.gielda]} · ${poz.gielda === 'kr' ? 'notowania całą dobę' : 'notowania od niedzieli 23:00 do piątku 23:00'} · Yahoo ${poz.gielda === 'kr' ? `${poz.symbol}-USD` : `${poz.symbol}=X`}`
    : `${poz.symbol} · ${NAZWY_GIELD[poz.gielda] || poz.gielda} · ${poz.kategoria === 'ETF' ? 'ETF' : 'akcje'} · symbol XTB ${poz.ticker}`));
  const cena = el('div', 'cena'), c = el('div', 'c'), stemple = el('div');
  stemple.style.marginTop = '6px';
  if (poz.kurs) {
    const z = zmiana(poz.kurs);
    c.append(`${liczba(poz.kurs.cena)} ${poz.kurs.waluta || ''}`, el('small', z.klasa, z.tekst));
    const sesja = poz.kurs.stan_rynku === 'REGULAR' ? 'sesja otwarta' : 'poza sesją';
    stemple.append(el('span', 'stempel', `${poz.zrodlo} · ostatnia transakcja ${godzina(poz.kurs.czas, true)} · ${sesja}`));
    if (poz.kurs.stary) stemple.append(' ', el('span', 'stempel stary', 'NIEAKTUALNE · ponad 20 min bez transakcji w czasie sesji'));
  } else {
    c.append(el('small', 'bd', `Brak danych z ${poz.zrodlo}`));
  }
  if (poz.blad) stemple.append(' ', el('span', 'stempel', `ostatnia próba ${poz.pobrano ? godzina(poz.pobrano) : ''}: ${poz.blad}`));
  cena.append(c, stemple);
  const l = lista(poz.ticker);
  if (l !== 'portfel') {
    const b = przycisk(l === 'obserwowane' ? 'Przestań obserwować' : 'Obserwuj', 'btn');
    b.style.marginTop = '10px';
    b.addEventListener('click', async () => {
      await wykonaj('Nie zapisano listy obserwowanych', '/api/obserwowane', { ticker: poz.ticker, nazwa: poz.nazwa, kategoria: poz.kategoria, usun: l === 'obserwowane' });
      pobierz();
    });
    opis.append(el('div', 'pod', l === 'obserwowane' ? 'Spoza portfela · na liście Obserwowane' : 'Spoza portfela · na liście Przeglądane'), b);
  }
  glowa.append(opis, cena);
  return glowa;
}

function grupaPrzyciskow(etykieta, opcje, aktywna, przy) {
  const g = opisz(el('div', 'wykres-pas'), etykieta);
  g.setAttribute('role', 'group');
  g.setAttribute('aria-label', etykieta);
  const et = el('span', 'etyk', etykieta.split(' ')[0]);
  et.setAttribute('aria-hidden', 'true');
  g.append(et);
  for (const [id, tekst, pelna] of opcje) {
    const b = przycisk(tekst);
    b.dataset.id = id;
    if (pelna) b.setAttribute('aria-label', pelna);
    b.addEventListener('click', () => przy(id));
    g.append(b);
  }
  g.oznacz = (wybrana, czyDozwolona = () => true) => g.querySelectorAll('button').forEach(b => {
    b.setAttribute('aria-pressed', String(b.dataset.id === wybrana));
    b.disabled = !czyDozwolona(b.dataset.id);
    b.title = b.disabled ? 'Yahoo nie udostępnia tak długiej historii dla tego interwału' : '';
  });
  return g;
}

function zbudujStrone(poz) {
  const m = document.getElementById('glowna'), tresc = el('div');
  const glowa = el('div'), sekcja = el('section');
  sekcja.setAttribute('aria-labelledby', 'h-wyk');
  const h2 = el('h2', null, 'Kurs '), zrodlo = el('span', 'stempel', 'Yahoo Finance · wczytywanie…');
  h2.id = 'h-wyk';
  h2.append(zrodlo, el('span', 'stempel', 'Heikin Ashi: świece uśrednione, kurs rzeczywisty na linii'));
  const interwaly = grupaPrzyciskow('Świeca – interwał', ETYKIETY_INTERWALOW, ust.interwal, (id) => {
    ust.interwal = id;
    if (!wykresDozwolone(id, ust.zakres)) ust.zakres = ETYKIETY_ZAKRESOW.map(z => z[0]).filter(z => wykresDozwolone(id, z)).pop();
    wczytajWykres();
  });
  const zakresy = grupaPrzyciskow('Zakres wykresu', ETYKIETY_ZAKRESOW, ust.zakres, (id) => { ust.zakres = id; wczytajWykres(); });
  const narz = el('div', 'wykres-narz');
  narz.append(interwaly, zakresy);
  const pole = el('div', 'wykres-lc'), ohlc = el('p', 'czas'), legenda = el('p', 'legenda-wyk');
  pole.setAttribute('role', 'img');
  ohlc.style.margin = '6px 0 0';
  const cien = el('span'), romby = opisz(el('span'), 'Zdarzenia na wykresie');
  legenda.append(cien, el('span', null, 'czas warszawski; w USA z handlem przed i po sesji'), romby);
  sekcja.append(h2, narz, pole, ohlc, legenda);
  const rozdz = el('div', 'rozdzielnik');
  rozdz.setAttribute('aria-hidden', 'true');
  const karty = el('dl', 'wskazniki'), statyst = el('dl', 'statyst'), wsk = el('section'), prawa = el('aside', 'boczna-prawa');
  wsk.setAttribute('aria-labelledby', 'h-wsk');
  prawa.setAttribute('aria-label', 'Konsensus i wyniki');
  sekcja.append(statyst);
  // zakładki (D6): kolejne dochodzą w etapach 5-6
  const zakladki = el('div', 'zakladki'), przeglad = el('div'), panelWiad = el('div'), najnowsze = el('section');
  const panelIR = el('div'), panelKal = el('div'), panelDyw = el('div'), ostatnie = el('section'), wydSek = el('section'), podsSek = el('section');
  const panelProj = el('div'), panelFund = el('div'), panelKonk = el('div'), panelJak = el('div', 'p5b'), panelWl = el('div', 'p5b');
  zakladki.setAttribute('role', 'tablist');
  zakladki.setAttribute('aria-label', 'Zakładki spółki');
  const rynek = jestRynek(poz);
  const panele = rynek ? [['Przegląd', przeglad], ['Wiadomości', panelWiad]]  // D84: zakładki spółki nie dotyczą instrumentu
    : [['Przegląd', przeglad], ['Wiadomości', panelWiad], ['Relacje inwestorskie', panelIR], ['Kalendarz', panelKal], ['Dywidendy', panelDyw],
      ['Fundamenty', panelFund], ['Kontrola jakości', panelJak], ['Właściciele', panelWl], ['Konkurencja', panelKonk],
      ['Projekcje', panelProj]];  // Projekcje na końcu (D36); Kontrola jakości zaraz po Fundamentach (D60)
  panele.forEach(([nazwa, panel], i) => {
    const b = przycisk(nazwa);
    b.setAttribute('role', 'tab');
    b.id = `zak-${i}`;
    panel.setAttribute('role', 'tabpanel');
    panel.setAttribute('aria-labelledby', b.id);
    b.addEventListener('click', () => pokazZakladke(nazwa));
    zakladki.append(b);
  });
  najnowsze.setAttribute('aria-labelledby', 'h-naj');
  ostatnie.setAttribute('aria-labelledby', 'h-ost');
  wydSek.setAttribute('aria-labelledby', 'h-wyd');
  podsSek.setAttribute('aria-labelledby', 'h-pods');
  przeglad.append(sekcja, wsk, podsSek, wydSek, najnowsze, ostatnie);
  tresc.append(glowa, rozdz, ...(rynek ? [] : [karty]), zakladki, ...panele.map(p => p[1]));
  const radar = el('section'), sekEps = el('section');
  radar.setAttribute('aria-labelledby', 'h-radar');
  prawa.append(radar, sekEps);
  m.replaceChildren(tresc, prawa);
  strona?.wykres.chart.remove();
  strona = { ticker: poz.ticker, rynek, glowa, zrodlo, interwaly, zakresy, pole, cien, romby, wykres: new Wykres(pole, ohlc, zdarzenieWDymku), zadanie: 0,
    karty, statyst, wsk, prawa, radar, sekEps, zakladki, panele, najnowsze, ostatnie, wydSek, podsSek, panelWiad, panelIR, panelKal, panelDyw,
    widokWiad: pamiec.wczytaj('widokWiad', 'wydarzenia'), filtrWyd: '',  // D63: domyślnie Wydarzenia
    okresPods: pamiec.wczytaj('okresPods', 'd'), pods: {},  // D65
    panelProj, panelFund, panelKonk, panelJak, panelWl, filtr: { okres: '1', wydawca: '', typ: '', zakres: '', ile: 50 }, filtrIR: '', kal: null, gielda: poz.gielda,
    filtrFund: 'roczne', zaladowane: new Set(),
    // zakładki wczytywane przy pierwszym otwarciu (oszczędza limit Finnhub)
    laduj: { Projekcje: wczytajProjekcje, Fundamenty: wczytajFundamenty, Konkurencja: wczytajKonkurencje,
      'Kontrola jakości': wczytajJakosc, 'Właściciele': wczytajWlascicieli, 'Relacje inwestorskie': wczytajStreszczenia } };
  karty.replaceChildren(el('p', 'pod', 'Wczytywanie wskaźników…'));
  radar.replaceChildren(el('p', 'pod', 'Wczytywanie kalendarza…'));
  wczytajWykres();
  wczytajProfil(strona);
  wczytajWiadomosci(strona);
  if (!rynek) {
    const s = strona;
    wczytajRaporty(s);
    wczytajKalendarz(s).then(() => s === strona && wczytajZdarzenia(s));
  }
  pokazZakladke(pamiec.wczytaj('zakladka', 'Przegląd'));
}

function pokazZakladke(nazwa) {
  if (!strona.panele.some(([n]) => n === nazwa)) nazwa = 'Przegląd';  // brakująca zakładka (D84) nie nadpisuje zapamiętanej
  else pamiec.zapisz('zakladka', nazwa);
  strona.prawa.hidden = nazwa !== 'Przegląd' || strona.rynek;  // Na radarze i Niespodzianki EPS tylko w Przeglądzie (zadanie 7)
  strona.panele.forEach(([n, panel], i) => {
    panel.hidden = n !== nazwa;
    document.getElementById(`zak-${i}`).setAttribute('aria-selected', String(n === nazwa));
  });
  if (strona.laduj[nazwa] && !strona.zaladowane.has(nazwa)) {
    strona.zaladowane.add(nazwa);
    strona.laduj[nazwa](strona);
  }
}

// ---------- wskaźniki, statystyki, konsensus (Yahoo Finance; wzrost EPS: Finnhub) ----------

function duza(x, waluta) {
  const a = Math.abs(x);
  const [d, j] = a >= 1e12 ? [1e12, 'bln'] : a >= 1e9 ? [1e9, 'mld'] : a >= 1e6 ? [1e6, 'mln'] : a >= 1e3 ? [1e3, 'tys.'] : [1, ''];
  return `${liczba(x / d)}${j ? ' ' + j : ''}${waluta ? ' ' + waluta : ''}`;
}
const walutaKap = (w) => ({ GBp: 'GBP', ILA: 'ILS', ZAc: 'ZAR' }[w] || w);  // Yahoo: kurs w pensach, kapitalizacja w funtach (P12)
const proc = (x) => `${x > 0 ? '▲ ' : x < 0 ? '▼ ' : ''}${liczba(Math.abs(x))}%`;
const klasaZnaku = (x) => (x > 0 ? 'w' : x < 0 ? 's' : '');

// pozycja listy wartości: [etykieta, wartość albo null, tekst, klasa, dopisek]
function wiersz(dl, etykieta, wartosc, tekst, klasa = '', dopisek = '', brak = 'brak danych') {
  const d = opisz(el('div'), etykieta), dd = el('dd', wartosc == null ? 'bd' : klasa, wartosc == null ? brak : tekst);
  if (dopisek && wartosc != null) dd.append(el('span', null, dopisek));
  d.append(el('dt', null, etykieta), dd);
  dl.append(d);
}

async function wczytajProfil(s) {
  let d;
  try {
    const odp = await fetch(`/api/spolka?ticker=${encodeURIComponent(s.ticker)}`);
    d = await odp.json();
    if (!odp.ok) throw new Error(d.detail || `HTTP ${odp.status}`);
  } catch (e) {
    if (s !== strona) return;
    const msg = e.message.startsWith('Brak danych') ? e.message : `Brak danych z Yahoo Finance: ${e.message}`;
    s.karty.replaceChildren(el('p', 'kom blad', msg));
    return;
  }
  if (s !== strona) return;
  if (d.rynek) {  // D84: statystyki ze świec dziennych z roku
    const st = d.statystyki, poz = wybrany(), w = poz?.kurs?.waluta || '', f = (x) => (x >= 100 ? liczba(x) : kwota(x));
    const zakres = st.min_52t != null && `${f(st.min_52t)} – ${f(st.max_52t)} ${w}`;
    s.statyst.replaceChildren();
    wiersz(s.statyst, 'Zmiana 1 rok', st.zmiana_1r_proc, st.zmiana_1r_proc != null && proc(st.zmiana_1r_proc), klasaZnaku(st.zmiana_1r_proc));
    wiersz(s.statyst, 'Zmienność 30 dni (rocznie)', st.zmiennosc_30d_proc, st.zmiennosc_30d_proc != null && `${liczba(st.zmiennosc_30d_proc, 1)}%`);
    wiersz(s.statyst, 'Od szczytu 52 tyg.', st.od_szczytu_proc, st.od_szczytu_proc != null && proc(st.od_szczytu_proc), klasaZnaku(st.od_szczytu_proc));
    wiersz(s.statyst, 'Zakres 52 tyg.', st.min_52t, zakres);
    s.statyst.style.gridTemplateColumns = 'repeat(4, 1fr)';
    s.wsk.replaceChildren();
    return;
  }
  const k = d.karty, st = d.statystyki, w = d.wskazniki, zr = `${d.zrodlo} · ${godzina(d.pobrano)}`;
  s.karty.replaceChildren();
  wiersz(s.karty, 'Kapitalizacja', k.kapitalizacja, k.kapitalizacja != null && duza(k.kapitalizacja, walutaKap(d.waluta)));
  wiersz(s.karty, 'C/Z (TTM)', k.cz_ttm, k.cz_ttm != null && liczba(k.cz_ttm, 1), '', zr);
  const eps = k.eps_wzrost_5l;
  wiersz(s.karty, 'Wzrost EPS, 5 lat (CAGR)', eps.wartosc_proc, eps.wartosc_proc != null && `${liczba(eps.wartosc_proc, 1)}%`, '',
    `${eps.zrodlo}`, `brak danych: ${eps.blad || ''}`);
  wiersz(s.karty, 'Dywidenda', k.dywidenda_proc, k.dywidenda_proc != null && `${liczba(k.dywidenda_proc)}%`, '',
    k.wyplata_proc != null ? `wypłata ${liczba(k.wyplata_proc, 1)}% zysku` : '');

  s.statyst.replaceChildren();
  wiersz(s.statyst, 'Zmiana 1 rok', st.zmiana_1r_proc, st.zmiana_1r_proc != null && proc(st.zmiana_1r_proc), klasaZnaku(st.zmiana_1r_proc));
  wiersz(s.statyst, 'Wolumen, śr. 10 dni', st.wolumen_10d, st.wolumen_10d != null && duza(st.wolumen_10d, ''));
  wiersz(s.statyst, 'Beta', st.beta, st.beta != null && liczba(st.beta));
  wiersz(s.statyst, 'Zmienność 30 dni (rocznie)', st.zmiennosc_30d_proc, st.zmiennosc_30d_proc != null && `${liczba(st.zmiennosc_30d_proc, 1)}%`);
  wiersz(s.statyst, 'Od szczytu 52 tyg.', st.od_szczytu_proc, st.od_szczytu_proc != null && proc(st.od_szczytu_proc), klasaZnaku(st.od_szczytu_proc));

  const h = el('h2', null, 'Wskaźniki '), dl = el('dl', 'statyst');
  h.id = 'h-wsk';
  h.append(el('span', 'stempel', zr));
  dl.style.gridTemplateColumns = 'repeat(4, 1fr)';
  wiersz(dl, 'Cena / sprzedaż (TTM)', w.cs, w.cs != null && liczba(w.cs));
  wiersz(dl, 'ROE', w.roe_proc, w.roe_proc != null && `${liczba(w.roe_proc, 1)}%`);
  wiersz(dl, 'Marża netto', w.marza_netto_proc, w.marza_netto_proc != null && `${liczba(w.marza_netto_proc, 1)}%`);
  wiersz(dl, 'Dług netto', w.dlug_netto, w.dlug_netto != null && duza(w.dlug_netto, w.waluta_sprawozdan));
  s.wsk.replaceChildren(h, dl);

  // prawa kolumna: niespodzianki EPS (konsensus analityków tylko w zakładce Projekcje – D36)
  const se = s.sekEps, he = el('h2', null, 'Niespodzianki EPS');
  se.replaceChildren(he);
  if (!d.eps.length) se.append(el('p', 'pod', `Brak danych z ${d.zrodlo}.`));
  else {
    const t = el('table', 'tab-eps'), gl = el('tr');
    for (const x of ['Kwartał', 'Oczekiwany', 'Rzeczywisty', 'Różnica']) gl.append(el('th', null, x));
    t.append(gl);
    for (const e of [...d.eps].reverse()) {
      const tr = el('tr');
      tr.append(el('td', null, new Date(e.kwartal).toLocaleDateString('pl-PL', { month: '2-digit', year: 'numeric' })),
        el('td', null, e.oczekiwany != null ? liczba(e.oczekiwany) : '–'), el('td', null, e.rzeczywisty != null ? liczba(e.rzeczywisty) : '–'),
        el('td', klasaZnaku(e.niespodzianka_proc), e.niespodzianka_proc != null ? proc(e.niespodzianka_proc) : '–'));
      t.append(tr);
    }
    se.append(t, el('div', 'pod', `${zr} · EPS w walucie sprawozdań`));
  }
}

async function wczytajWykres(odswiezenie = false) {
  const s = strona, nr = ++s.zadanie;
  pamiec.zapisz('interwal', ust.interwal);
  pamiec.zapisz('zakres', ust.zakres);
  s.interwaly.oznacz(ust.interwal);
  s.zakresy.oznacz(ust.zakres, (z) => wykresDozwolone(ust.interwal, z));
  if (!odswiezenie) s.zrodlo.textContent = 'Yahoo Finance · wczytywanie…';
  try {
    const odp = await fetch(`/api/wykres?ticker=${encodeURIComponent(s.ticker)}&interwal=${ust.interwal}&zakres=${ust.zakres}`);
    const d = await odp.json();
    if (nr !== s.zadanie || s !== strona) return;  // w międzyczasie inny wybór
    if (!odp.ok) throw new Error(d.detail || `HTTP ${odp.status}`);
    s.wykres.ustaw(d.swiece, d.interwal, odswiezenie);
    s.zrodlo.textContent = d.swiece.length ? `${d.zrodlo} · pobrano ${godzina(d.pobrano)}` : `Brak danych z ${d.zrodlo} dla tego zakresu`;
    s.pole.setAttribute('aria-label', `Wykres świecowy Heikin Ashi, ${d.swiece.length} świec, źródło ${d.zrodlo}`);
    cieniuj();
    zdarzeniaNaWykresie();
    s.wykres.kurs(wybrany()?.kurs?.cena ?? null);
  } catch (e) {
    if (nr !== s.zadanie) return;
    s.wykres.ustaw([], ust.interwal);
    zdarzeniaNaWykresie();
    s.zrodlo.textContent = e.message.startsWith('Brak danych') ? e.message : `Brak danych z Yahoo Finance: ${e.message}`;
  }
}

function cieniuj() {
  if (!strona || !stan) return;
  const gieldy = stan.zegary.filter(z => ust.cien.includes(z.id));
  strona.wykres.cieniuj(gieldy);
  strona.cien.replaceChildren();
  if (!wykresSrodsesyjny(ust.interwal)) strona.cien.textContent = 'cień sesji tylko dla świec do 4 godz.';
  else if (gieldy.length) {
    strona.cien.append(Object.assign(el('i'), { style: 'background:rgba(169,180,173,.35)' }),
      `poza sesją: ${gieldy.map(g => `${g.nazwa} (${g.godziny})`).join(', ')}`);
  } else strona.cien.textContent = 'cień sesji wyłączony (zegary u góry)';
}

// ---------- relacje inwestorskie (D29): SEC EDGAR dla USA, ESPI/EBI z Bankier.pl dla GPW ----------

const dataCzas = (sek) => new Date(sek * 1000).toLocaleString('pl-PL', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
const dzisISO = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
function dataPL(iso, dzienTyg = true) {
  if (iso === dzisISO()) return 'dziś';
  return new Date(`${iso}T12:00:00`).toLocaleDateString('pl-PL', { ...(dzienTyg && { weekday: 'short' }), day: '2-digit', month: '2-digit', year: 'numeric' });
}
const kwota = (x) => x.toLocaleString('pl-PL', { minimumFractionDigits: 2, maximumFractionDigits: 4 });
function linkZewn(tekst, url) {
  const a = el('a', null, tekst);
  a.href = /^https?:\/\//.test(url) ? url : '#';  // tylko adresy http(s) ze źródła
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  return a;
}

function raportEl(r) {
  const d = el('div', 'art'), meta = el('div', 'meta');
  meta.append(opisz(el('span', 'plak', r.typ), r.typ.replace('/A', '')));
  if (r.wyniki) meta.append(opisz(el('span', 'plak', 'wyniki'), 'wyniki'));
  if (r.waga) meta.append(opisz(el('span', 'plak', `Bankier: ${r.waga}`), 'waga Bankier'));
  meta.append(el('span', null, r.zrodlo));
  if (r.zalaczniki === null) meta.append(el('span', null, 'załączniki: brak danych z SEC'));
  for (const z of r.zalaczniki || []) {  // opis z SEC bywa samą nazwą pliku: wtedy tylko typ, nazwa w dymku
    const plik = /\.\w{2,4}$/.test(z.opis), a = linkZewn(plik ? z.typ : `${z.typ}: ${z.opis}`, z.url);
    if (plik) a.title = z.opis;
    meta.append(a);
  }
  d.append(linkZewn(r.tytul, r.url), el('span', 'czas', r.czas ? dataCzas(r.czas) : 'bez daty'), meta);
  return d;
}

async function wczytajRaporty(s) {
  s.panelIR.replaceChildren(el('p', 'pod', 'Wczytywanie raportów…'));
  s.ostatnie.replaceChildren();
  let d;
  try {
    const odp = await fetch(`/api/raporty?ticker=${encodeURIComponent(s.ticker)}`);
    d = await odp.json();
    if (!odp.ok) throw new Error(d.detail || `HTTP ${odp.status}`);
  } catch (e) {
    d = { zrodlo: null, raporty: [], blad: e.message, pobrano: Date.now() / 1000 };
  }
  if (s !== strona) return;
  s.ir = d;
  rysujRaporty(s);
  const h = el('h2', null, 'Ostatnie raporty ');
  h.id = 'h-ost';
  h.append(el('span', 'stempel', `${d.zrodlo || 'brak źródła'} · pobrano ${godzina(d.pobrano)}`));
  const wiecej = przycisk('Wszystkie raporty', 'btn');
  wiecej.style.marginTop = '12px';
  wiecej.addEventListener('click', () => pokazZakladke('Relacje inwestorskie'));
  const tresc = d.blad ? [el('p', 'brak', brakIR(d))] : d.raporty.length ? d.raporty.slice(0, 3).map(raportEl) : [el('p', 'pod', `Brak raportów w ${d.zrodlo}.`)];
  s.ostatnie.replaceChildren(h, ...tresc, ...(d.raporty.length > 3 ? [wiecej] : []));
}

const brakIR = (d) => (d.zrodlo ? `Brak danych z ${d.zrodlo}: ${d.blad}` : `Brak raportów: ${d.blad}`);

function rysujRaporty(s) {
  const d = s.ir, h = el('h2', null, 'Relacje inwestorskie ');
  h.append(el('span', 'stempel', `${d.zrodlo || 'brak źródła'} · pobrano ${godzina(d.pobrano)}`));
  if (d.blad) { s.panelIR.replaceChildren(h, el('p', 'brak', brakIR(d))); return; }
  const opis = d.zrodlo === 'SEC EDGAR'
    ? `${d.raporty.length} najnowszych raportów 8-K, 10-Q, 10-K, 6-K, 20-F i 40-F (bez transakcji insiderów). Załączniki EX-99 to zwykle komunikat prasowy i prezentacja.`
    : `${d.raporty.length} najnowszych komunikatów ESPI i EBI ze strony spółki na Bankier.pl. Waga to ocena redakcji Bankier.pl, nie skanera.`;
  const rodzaj = grupaPrzyciskow('Rodzaj raportu', [['', 'Wszystkie'], ['wyniki', 'Wyniki i raporty okresowe'], ['biezace', 'Bieżące']], s.filtrIR,
    (id) => { s.filtrIR = id; rysujRaporty(s); });
  rodzaj.oznacz(s.filtrIR);
  const pas = el('div', 'wykres-narz');
  pas.append(rodzaj);
  const lista = d.raporty.filter(r => !s.filtrIR || (s.filtrIR === 'wyniki') === r.wyniki);
  const st = s.stresz?.bladZapytania ? [el('p', 'kom blad', `Brak streszczeń: ${s.stresz.bladZapytania}.`)] : [];
  s.panelIR.replaceChildren(h, el('p', 'pod', opis), pas, ...st,
    ...(lista.length ? lista.flatMap(r => wierszRaportu(s, r)) : [el('p', 'pod', 'Brak raportów tego rodzaju.')]));
}

// ---------- kalendarz, dywidendy, „Na radarze” (D29: Yahoo Finance) ----------

function opisZdarzenia(z, waluta) {
  if (z.rodzaj === 'wyniki') {
    const czesci = [`Publikacja wyników${z.pora ? ' ' + z.pora : ''}${z.szacowana ? ' (data szacowana)' : ''}`];
    if (z.eps_sr != null) czesci.push(`konsensus EPS ${liczba(z.eps_sr)}${z.eps_min != null && z.eps_max != null && z.eps_min !== z.eps_max ? ` (${liczba(z.eps_min)}–${liczba(z.eps_max)})` : ''}`);
    if (z.przychody_sr != null) czesci.push(`przychody ${duza(z.przychody_sr, '')}`);
    return czesci.join(' · ');
  }
  return `${z.rodzaj === 'dywidenda_ex' ? 'Dzień ex-dywidendy' : 'Wypłata dywidendy'}${z.kwota != null ? ` · ${kwota(z.kwota)} ${waluta || ''}` : ''}`;
}

function zdarzenieEl(z, waluta) {
  const d = el('div', 'zdarz');
  d.append(el('div', 'd', z.data_do ? `${dataPL(z.data)} – ${dataPL(z.data_do)}` : dataPL(z.data)), opisZdarzenia(z, waluta));
  return d;
}

function tabela(naglowki, wiersze) {
  const t = el('table', 'tab-eps'), gl = el('tr');
  for (const x of naglowki) gl.append(opisz(el('th', null, x), x));
  t.append(gl);
  for (const w of wiersze) {
    const tr = el('tr');
    w.forEach(([tekst, klasa], j) => {
      const td = el('td', klasa || null);
      if (tekst instanceof Node) td.append(tekst); else td.textContent = tekst;
      if (j === 0 && typeof tekst === 'string') opisz(td, tekst);  // objaśnienie nazwy wiersza (D31)
      tr.append(td);
    });
    t.append(tr);
  }
  return t;
}

async function wczytajKalendarz(s) {
  for (const p of [s.panelKal, s.panelDyw]) p.replaceChildren(el('p', 'pod', 'Wczytywanie danych z Yahoo Finance…'));
  let d;
  try {
    const odp = await fetch(`/api/kalendarz?ticker=${encodeURIComponent(s.ticker)}`);
    d = await odp.json();
    if (!odp.ok) throw new Error(d.detail || `HTTP ${odp.status}`);
  } catch (e) {
    if (s !== strona) return;
    const msg = e.message.startsWith('Brak danych') ? e.message : `Brak danych z Yahoo Finance: ${e.message}`;
    for (const p of [s.panelKal, s.panelDyw]) p.replaceChildren(el('p', 'brak', msg));
    const h = el('h2', null, 'Na radarze');
    h.id = 'h-radar';
    s.radar.replaceChildren(h, el('p', 'pod', msg));
    return;
  }
  if (s !== strona) return;
  s.kal = d;
  const zr = `${d.zrodlo} · pobrano ${godzina(d.pobrano)}`, w = d.waluta;

  // Na radarze (prawa kolumna)
  const hr = el('h2', null, 'Na radarze');
  hr.id = 'h-radar';
  s.radar.replaceChildren(hr, ...(d.nadchodzace.length ? d.nadchodzace.slice(0, 4).map(z => zdarzenieEl(z, w)) : [el('p', 'pod', 'Brak zapowiedzianych zdarzeń.')]),
    el('div', 'pod', zr));

  // Kalendarz
  const hk = el('h2', null, 'Kalendarz ');
  hk.append(el('span', 'stempel', zr));
  const minione = d.wyniki.filter(x => x.data < dzisISO()).slice(-8).reverse();
  const usa = s.gielda === 'ny';
  s.panelKal.replaceChildren(hk,
    el('h2', null, 'Nadchodzące'),
    ...(d.nadchodzace.length ? d.nadchodzace.map(z => zdarzenieEl(z, w)) : [el('p', 'pod', 'Brak zapowiedzianych zdarzeń w Yahoo Finance.')]),
    el('h2', null, 'Ostatnie publikacje wyników'),
    minione.length ? tabela(['Data', ...(usa ? ['Pora'] : []), 'EPS oczekiwany', 'EPS rzeczywisty', 'Różnica', 'Kurs: 1. sesja', 'Kurs: 5 sesji'], minione.map(x => [
      [dataPL(x.data, false)], ...(usa ? [[x.godzina_ny >= '16:00' ? 'po sesji' : x.godzina_ny < '09:30' && x.godzina_ny !== '00:00' ? 'przed sesją' : '–']] : []),
      [x.eps_oczekiwany != null ? liczba(x.eps_oczekiwany) : '–'], [x.eps_rzeczywisty != null ? liczba(x.eps_rzeczywisty) : '–'],
      [x.niespodzianka_proc != null ? proc(x.niespodzianka_proc) : '–', klasaZnaku(x.niespodzianka_proc)], [komorkaReakcji(x.data, 'r1')], [komorkaReakcji(x.data, 'r5')]]))
      : el('p', 'pod', 'Brak dat wyników w Yahoo Finance.'),
    el('p', 'pod', 'Daty i konsensus według Yahoo Finance; data szacowana może się zmienić. EPS i przychody w walucie sprawozdań. Dzień ex-dywidendy: kto kupi akcje tego dnia lub później, nie dostanie najbliższej dywidendy.'));

  // Dywidendy
  const hd = el('h2', null, 'Dywidendy ');
  hd.append(el('span', 'stempel', zr));
  if (!d.dywidendy.length) { s.panelDyw.replaceChildren(hd, el('p', 'brak', 'Brak wypłat dywidendy w historii Yahoo Finance.')); return; }
  const p = d.podsumowanie, dyw = d.dywidenda, karty = el('dl', 'statyst');
  const nastEx = d.nadchodzace.find(z => z.rodzaj === 'dywidenda_ex');
  wiersz(karty, 'Stopa dywidendy', dyw.stopa_proc, dyw.stopa_proc != null && `${liczba(dyw.stopa_proc)}%`);
  wiersz(karty, 'Suma z 12 mies.', p.suma_12m, p.suma_12m != null && `${kwota(p.suma_12m)} ${w || ''}`);
  wiersz(karty, 'Wypłata z zysku', dyw.wyplata_z_zysku_proc, dyw.wyplata_z_zysku_proc != null && `${liczba(dyw.wyplata_z_zysku_proc, 1)}%`);
  wiersz(karty, 'Wzrost 5 lat (CAGR)', p.cagr_5l_proc, p.cagr_5l_proc != null && proc(p.cagr_5l_proc), klasaZnaku(p.cagr_5l_proc), '', 'brak (rok bez wypłaty)');
  wiersz(karty, 'Najbliższy dzień ex', nastEx ?? null, nastEx && dataPL(nastEx.data), '', '', 'brak zapowiedzi');
  const dwie = el('div', 'dwie'), lewa = el('div'), prawaT = el('div');
  lewa.append(el('h2', null, 'Suma w roku'), tabela(['Rok', 'Suma', 'Wypłat', 'Zmiana r/r'], p.roczne.map(r => [
    [r.w_toku ? `${r.rok} (w toku)` : String(r.rok)], [kwota(r.suma)], [String(r.ile)],
    [r.zmiana_proc != null ? proc(r.zmiana_proc) : '–', klasaZnaku(r.zmiana_proc)]])));
  prawaT.append(el('h2', null, 'Ostatnie wypłaty'), tabela(['Dzień ex-dywidendy', 'Kwota'], p.ostatnie.map(x => [[dataPL(x.data, false)], [kwota(x.kwota)]])));
  dwie.append(lewa, prawaT);
  s.panelDyw.replaceChildren(hd, karty, dwie,
    el('p', 'pod', `Kwoty na akcję w walucie notowania (${w || 'brak danych o walucie'}), skorygowane o splity; daty to dni ex-dywidendy. Bieżący rok w toku – bez zmiany r/r.`));
}

// ---------- D107: zdarzenia na wykresie i reakcja kursu ----------

// komórki tabeli wyników wypełniane po pobraniu zdarzeń
function komorkaReakcji(data, pole) {
  const e = el('span', null, '…');
  e.dataset.reakcja = pole;
  e.dataset.dzien = data;
  return e;
}

async function wczytajZdarzenia(s) {
  let d;
  try {
    d = await pobierzJSON(`/api/zdarzenia?ticker=${encodeURIComponent(s.ticker)}`);
  } catch (e) {
    d = { zdarzenia: [], bledy: [`Brak zdarzeń na wykresie: ${e.message}`] };
  }
  if (s !== strona) return;
  s.zdarzenia = d;
  zdarzeniaNaWykresie();
  const wyniki = new Map(d.zdarzenia.filter(z => z.data_yahoo).map(z => [z.data_yahoo, z]));
  for (const e of s.panelKal.querySelectorAll('[data-reakcja]')) {
    const x = wyniki.get(e.dataset.dzien)?.[e.dataset.reakcja];
    e.textContent = x != null ? proc(x) : '–';
    e.className = klasaZnaku(x);
  }
}

function zdarzenieWDymku(z) {
  const d = el('div'), kurs = el('p');
  const opis = z.rodzaj === 'dywidenda' ? `dzień ex-dywidendy: ${kwota(z.kwota)} ${strona.kal?.waluta || ''}` : z.tytul ? `${z.typ ? `${z.typ}: ` : ''}${z.tytul}`
    : z.eps != null ? `wyniki: EPS ${liczba(z.eps)}${z.eps_oczekiwany != null ? ` (oczek. ${liczba(z.eps_oczekiwany)})` : ''}` : 'wyniki';
  if (z.r1 == null) kurs.textContent = `Reakcja kursu nieznana: ${z.powod}`;
  else kurs.append('Kurs: 1. sesja ', el('b', klasaZnaku(z.r1), proc(z.r1)), ' · 5 sesji ', z.r5 != null ? el('b', klasaZnaku(z.r5), proc(z.r5)) : '–');
  d.append(el('p', null, `${dataPL(z.data, false)} · ${opis}`), kurs);
  return d;
}

function zdarzeniaNaWykresie() {
  const s = strona, d = s?.zdarzenia;
  if (!d) return;
  const pokazane = s.wykres.zaznacz(d.zdarzenia);
  s.romby.replaceChildren();
  if (pokazane.length) {
    for (const [wplyw, opis] of [['wzrost', 'wzrost po wydarzeniu'], ['spadek', 'spadek'], ['brak', 'brak wpływu']]) {  // pusta kropka: w dymku
      const i = el('i', 'kropka');
      i.style.background = kolorZdarzenia(wplyw);
      s.romby.append(i, opis);
    }
  }
  if (d.bledy.length) s.romby.append(` ${d.bledy.join(' · ')}`);
}

// ---------- projekcje, fundamenty, konkurencja (D33) ----------

async function pobierzJSON(adres) {
  const odp = await fetch(adres), d = await odp.json();
  if (!odp.ok) throw new Error(d.detail || `HTTP ${odp.status}`);
  return d;
}
const brakYahoo = (e) => (e.message.startsWith('Brak danych') ? e.message : `Brak danych z Yahoo Finance: ${e.message}`);
const miesiac = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString('pl-PL', { month: 'long', year: 'numeric' });
const lub = (x, f) => (x == null ? '–' : f(x));
const AKCJE = { up: 'podwyższenie', down: 'obniżenie', main: 'podtrzymanie', init: 'rozpoczęcie wyceny', reit: 'powtórzenie' };
// D76: ocena instytucji po polsku i w skali skanera (kupuj – dobry, trzymaj – przeciętny, sprzedaj – słaby); nieznana – w oryginale, bez koloru
const OCENY_REK = {
  'strong buy': ['kupuj zdecydowanie', 'dobry'], 'buy': ['kupuj', 'dobry'], 'outperform': ['lepiej od rynku', 'dobry'], 'overweight': ['przeważaj', 'dobry'],
  'market outperform': ['lepiej od rynku', 'dobry'], 'sector outperform': ['lepiej od sektora', 'dobry'], 'positive': ['pozytywnie', 'dobry'],
  'accumulate': ['akumuluj', 'dobry'], 'add': ['dokupuj', 'dobry'], 'moderate buy': ['raczej kupuj', 'dobry'], 'speculative buy': ['kupuj spekulacyjnie', 'dobry'],
  'long-term buy': ['kupuj długoterminowo', 'dobry'], 'top pick': ['faworyt', 'dobry'], 'conviction buy': ['kupuj z przekonaniem', 'dobry'],
  'hold': ['trzymaj', 'sredni'], 'neutral': ['neutralnie', 'sredni'], 'equal-weight': ['waga neutralna', 'sredni'], 'equal weight': ['waga neutralna', 'sredni'],
  'market perform': ['jak rynek', 'sredni'], 'sector perform': ['jak sektor', 'sredni'], 'peer perform': ['jak konkurencja', 'sredni'],
  'in-line': ['zgodnie z rynkiem', 'sredni'], 'sector weight': ['waga sektorowa', 'sredni'], 'perform': ['jak rynek', 'sredni'], 'mixed': ['mieszanie', 'sredni'],
  'sell': ['sprzedaj', 'slaby'], 'strong sell': ['sprzedaj zdecydowanie', 'slaby'], 'underperform': ['gorzej od rynku', 'slaby'],
  'underweight': ['niedoważaj', 'slaby'], 'market underperform': ['gorzej od rynku', 'slaby'], 'sector underperform': ['gorzej od sektora', 'slaby'],
  'negative': ['negatywnie', 'slaby'], 'reduce': ['redukuj', 'slaby'], 'moderate sell': ['raczej sprzedaj', 'slaby'],
  // D80: rekomendacje polskich biur (Bankier.pl)
  'kupuj': ['kupuj', 'dobry'], 'akumuluj': ['akumuluj', 'dobry'], 'przeważaj': ['przeważaj', 'dobry'], 'trzymaj': ['trzymaj', 'sredni'],
  'neutralnie': ['neutralnie', 'sredni'], 'neutralny': ['neutralnie', 'sredni'], 'redukuj': ['redukuj', 'slaby'], 'sprzedaj': ['sprzedaj', 'slaby'],
  'niedoważaj': ['niedoważaj', 'slaby'] };
function ocenaRek(o) {
  const p = OCENY_REK[(o || '').toLowerCase()];
  return p ? el('span', `oc ${p[1]}`, p[0]) : el('span', null, o || '–');
}
const OKRESY_YAHOO = { '0m': 'bieżący miesiąc', '-1m': 'miesiąc temu', '-2m': '2 mies. temu', '-3m': '3 mies. temu' };

function naglowekSekcji(tekst, stempel, stary, klucz) {
  const h = el('h2', null, `${tekst} `);
  if (klucz) opisz(h.firstChild, klucz);
  if (stempel) h.append(el('span', 'stempel', stempel));
  if (stary) h.append(' ', el('span', 'stempel stary', stary));
  return h;
}

// D80, D81: rekomendacje biur maklerskich dla GPW – Bankier.pl, link do raportu ze Strefy Inwestorów
function sekcjaRekomendacjiGpw(r, kurs, waluta) {
  const tytul = 'Rekomendacje biur maklerskich';
  if (r.blad) return [naglowekSekcji(tytul, r.zrodlo || 'Bankier.pl', null, tytul), el('p', 'brak', `Brak danych z ${r.zrodlo || 'Bankier.pl'}: ${r.blad}.`)];
  const lista = r.rekomendacje, zr = `${r.zrodlo} · raporty: ${r.raporty.zrodlo} · pobrano ${godzina(r.pobrano)}`;
  if (!lista.length) return [naglowekSekcji(tytul, zr, null, tytul), el('p', 'pod', `${r.zrodlo} nie podaje rekomendacji dla tej spółki.`)];
  const granica = new Date(Date.now() - 183 * 864e5).toISOString().slice(0, 10);  // reguła: starsza niż 6 mies. = nieaktualna
  const akt = lista.filter(x => x.data >= granica), starsze = lista.filter(x => x.data < granica).slice(0, 5);
  const potencjal = (c) => (c != null && kurs && waluta === 'PLN' ? (c / kurs - 1) * 100 : null);
  const t = tabela(['Data', 'Instytucja', 'Rekomendacja', 'Cel (PLN)', 'Potencjał', 'Kurs w dniu wydania', 'Raport'], [...akt, ...starsze].map(x => {
    const ocena = (x.ocena || '').toLowerCase() === 'wycena' ? el('span', null, 'wycena') : ocenaRek(x.ocena);
    if (ocena.textContent === 'wycena') ocena.dataset.opis = 'Wycena – raport z wartością akcji bez zalecenia kupna lub sprzedaży, zwykle zamówiony i opłacony przez spółkę.';
    const raport = el('span', null, x.raport ? null : '–');
    if (x.raport) {
      const a = el('a', null, 'PDF ↗');
      a.href = x.raport; a.target = '_blank'; a.rel = 'noopener noreferrer';
      a.dataset.opis = `Raport biura w Strefie Inwestorów (opublikowany ${dataPL(x.raport_data, false)})`;
      raport.append(a);
    }
    const pot = potencjal(x.cel);
    return [[dataPL(x.data, false)], [x.instytucja || '–'], [ocena], [lub(x.cel, liczba)], [lub(pot, proc), klasaZnaku(pot)],
      [lub(x.kurs_wydania, liczba)], [raport]];
  }));
  t.classList.add('tekst', 'tab-rek');
  [...t.rows].slice(1 + akt.length).forEach(tr => tr.classList.add('starsza'));
  const stopka = el('div', 'rek-stopka'), lewa = el('span', null,
    `${akt.length} z ostatnich 6 mies.${kurs && waluta === 'PLN' ? ` · potencjał od kursu ${liczba(kurs)} PLN (Yahoo Finance)` : ''}`);
  if (r.raporty.blad) lewa.append(` · bez linków do raportów: ${r.raporty.zrodlo} – ${r.raporty.blad}`);
  const a = el('a', null, `Pełna historia (${lista.length}) na ${r.zrodlo} ↗`);
  a.href = r.url; a.target = '_blank'; a.rel = 'noopener noreferrer';
  stopka.append(lewa, a);
  return [naglowekSekcji(tytul, zr, akt.length ? null : `NIEAKTUALNE · najnowsza z ${dataPL(lista[0].data, false)}`, tytul), t, stopka];
}

async function wczytajProjekcje(s) {
  const p = s.panelProj;
  p.replaceChildren(el('p', 'pod', 'Wczytywanie prognoz analityków…'));
  const gpw = s.ticker.endsWith('.PL') && pobierzJSON(`/api/rekomendacje_gpw?ticker=${encodeURIComponent(s.ticker)}`)
    .catch(e => ({ zrodlo: 'Bankier.pl', blad: e.message, rekomendacje: [] }));
  let d;
  try { d = await pobierzJSON(`/api/projekcje?ticker=${encodeURIComponent(s.ticker)}`); } catch (e) { if (s === strona) p.replaceChildren(el('p', 'brak', brakYahoo(e))); return; }
  const rg = gpw && await gpw;
  if (s !== strona) return;
  const zr = `${d.zrodlo} · pobrano ${godzina(d.pobrano)}`, w = d.waluta || '', c = d.cel, el2 = [];

  // cena docelowa: Yahoo + drugie źródło FMP (D18), potencjał w walucie notowania
  const dl = el('dl', 'statyst');
  wiersz(dl, 'Średni cel', c.sredni, c.sredni != null && `${liczba(c.sredni)} ${w}`);
  wiersz(dl, 'Potencjał do celu', c.potencjal_proc, c.potencjal_proc != null && proc(c.potencjal_proc), klasaZnaku(c.potencjal_proc));
  wiersz(dl, 'Mediana celu', c.mediana, c.mediana != null && `${liczba(c.mediana)} ${w}`);
  wiersz(dl, 'Najniższy cel', c.min, c.min != null && `${liczba(c.min)} ${w}`);
  wiersz(dl, 'Najwyższy cel', c.max, c.max != null && `${liczba(c.max)} ${w}`);
  el2.push(naglowekSekcji('Cena docelowa', c.liczba ? `${d.zrodlo} · ${c.liczba} analityków · pobrano ${godzina(d.pobrano)}` : zr), dl);
  const f = d.fmp;
  el2.push(el('p', 'pod', f.dane
    ? `Drugie źródło – ${f.zrodlo}: średni cel ${liczba(f.dane.sredni)} USD, mediana ${lub(f.dane.mediana, liczba)}, zakres ${lub(f.dane.min, liczba)}–${lub(f.dane.max, liczba)}${c.sredni ? `; różnica wobec Yahoo ${proc((f.dane.sredni / c.sredni - 1) * 100)}` : ''}.`
    : `Drugie źródło – ${f.zrodlo}: brak danych (${f.blad}).`));
  if (rg) rg.rekomendacje = celePoPodzialach(rg.rekomendacje || [], d.podzialy || []);  // wykres i tabela
  const [sekcjaHistorii, rysujHistorie] = sekcjaHistoriiCelu(d, rg);
  el2.push(...sekcjaHistorii);
  if (!d.zmiany.length && !rg?.rekomendacje?.length) el2.push(el('p', 'pod', 'Yahoo nie podaje dat pojedynczych rekomendacji dla tej spółki – nie da się sprawdzić, czy cele są aktualne (reguła: rekomendacja starsza niż 6 mies. jest nieaktualna).'));

  // rekomendacje: USA – trend Finnhub z okresem; pozostałe – rozkład Yahoo
  const fh = d.finnhub, nagl = ['Okres', 'Kupuj zdecydowanie', 'Kupuj', 'Trzymaj', 'Sprzedaj', 'Sprzedaj zdecydowanie'];
  const wierszRek = (okres, r) => [[okres], [String(r.strongBuy)], [String(r.buy)], [String(r.hold)], [String(r.sell)], [String(r.strongSell)]];
  if (fh.dane?.length) {
    const stary = (Date.now() - new Date(`${fh.dane[0].okres}T00:00:00`)) / 864e5 > 183;
    el2.push(naglowekSekcji('Rekomendacje', `${fh.zrodlo} · trend miesięczny`, stary && 'NIEAKTUALNE · ponad 6 mies.'),
      tabela(nagl, fh.dane.map(r => wierszRek(miesiac(r.okres), r))));
  } else if (d.rozklad.length) {
    el2.push(naglowekSekcji('Rekomendacje', `${d.zrodlo} · ${fh.blad}`), tabela(nagl, d.rozklad.map(r => wierszRek(OKRESY_YAHOO[r.okres] || r.okres, r))));
  } else el2.push(naglowekSekcji('Rekomendacje'), el('p', 'brak', `Brak rekomendacji w ${d.zrodlo}${fh.blad ? ` i ${fh.blad}` : ''}.`));

  // GPW: rekomendacje biur z Bankier.pl zamiast pustych zmian z Yahoo (D80)
  if (rg) el2.push(...sekcjaRekomendacjiGpw(rg, d.cena, d.waluta));
  // zmiany rekomendacji z 6 miesięcy (Yahoo; w praktyce tylko USA)
  else el2.push(naglowekSekcji('Zmiany rekomendacji (6 mies.)', d.zrodlo));
  const tz = d.zmiany.length ? tabela(['Data', 'Instytucja', 'Zmiana', 'Ocena', `Cel (${w})`], d.zmiany.map(z => {
    const ocena = el('span');
    if (z.z && z.z !== z.na) ocena.append(ocenaRek(z.z), ' → ');
    ocena.append(ocenaRek(z.na));
    const cel = el('span'), wyzej = z.cel_poprz && z.cel && z.cel_poprz !== z.cel ? z.cel > z.cel_poprz : null;
    if (wyzej == null) cel.append(lub(z.cel, liczba));
    else cel.append(`${liczba(z.cel_poprz)} → ${liczba(z.cel)} `, el('span', wyzej ? 'w' : 's', wyzej ? '▲' : '▼'));
    return [[dataPL(z.data, false)], [z.firma || '–'], [el('span', `plak${z.akcja === 'up' ? ' w' : z.akcja === 'down' ? ' s' : ''}`,
      `${z.akcja === 'up' ? '▲ ' : z.akcja === 'down' ? '▼ ' : ''}${AKCJE[z.akcja] || z.akcja || '–'}`)], [ocena], [cel]];
  })) : null;  // nie `&&`: przy 0 zmian `0?.classList` rzucało błąd i Projekcje zostawały na „Wczytywanie”
  tz?.classList.add('tekst');
  if (!rg) el2.push(tz || el('p', 'pod', 'Brak datowanych zmian rekomendacji z ostatnich 6 miesięcy w Yahoo Finance.'));

  // prognozy EPS i przychodów, rewizje EPS
  const wp = d.waluta_prognoz || '';
  el2.push(naglowekSekcji('Prognozy analityków', `${d.zrodlo} · w walucie ${wp || 'nieznanej'}`),
    tabela(['Okres', 'EPS (średnio)', 'Zakres EPS', 'EPS rok wcześniej', 'Wzrost EPS', 'Przychody (średnio)', 'Wzrost przychodów', 'Analityków'],
      d.prognozy.map(x => [[x.nazwa], [lub(x.eps.avg, liczba)], [x.eps.low != null ? `${liczba(x.eps.low)}–${liczba(x.eps.high)}` : '–'],
        [lub(x.eps.yearAgoEps, liczba)], [lub(x.eps_wzrost_proc, proc), klasaZnaku(x.eps_wzrost_proc)], [lub(x.przychody.avg, v => duza(v, ''))],
        [lub(x.przychody_wzrost_proc, proc), klasaZnaku(x.przychody_wzrost_proc)], [lub(x.eps.numberOfAnalysts, v => String(Math.round(v)))]])),
    naglowekSekcji('Rewizje prognoz EPS', d.zrodlo),
    tabela(['Okres', 'Prognoza dziś', '30 dni temu', '90 dni temu', 'Zmiana w 30 dni'], d.prognozy.map(x => {
      const r = x.rewizja, zm = r.current != null && r['30daysAgo'] ? (r.current / r['30daysAgo'] - 1) * 100 : null;
      return [[x.nazwa], [lub(r.current, liczba)], [lub(r['30daysAgo'], liczba)], [lub(r['90daysAgo'], liczba)], [lub(zm, proc), klasaZnaku(zm)]];
    })));
  p.replaceChildren(...el2);
  rysujHistorie?.();  // wykres potrzebuje elementu już na stronie
}

// D128: punkty pola między kursem a celem na każdą sesję; między zapisanymi dniami cel idzie po prostej, jak linia na wykresie.
function punktyPola(kursy, cele) {
  const kurs = new Map(kursy), cel = new Map(cele.map(x => [x.dzien, x]));
  const dni = [...new Set([...kurs.keys(), ...cel.keys()])].sort(), wynik = [];
  let a = -1;  // numer poprzedniego dnia z celem
  dni.forEach((dzien, i) => {
    if (!cel.has(dzien)) return;
    const y = cel.get(dzien).cel, y0 = a < 0 ? y : cel.get(dni[a]).cel;
    for (let j = a < 0 ? i : a + 1; j <= i; j++) {
      wynik.push({ time: dni[j], kurs: kurs.get(dni[j]) ?? cel.get(dni[j]).kurs, cel: j === i ? y : y0 + (y - y0) * (j - a) / (i - a) });
    }
    a = i;
  });
  return wynik;
}

// Cel sprzed podziału akcji Bankier.pl zostawia w starej skali, a kurs z dnia wydania podaje już przeliczony – dzielony jest tylko cel.
function celePoPodzialach(rekomendacje, podzialy) {
  return rekomendacje.map(r => ({ ...r, cel: r.cel && r.cel / podzialy.reduce((k, [dzien, ile]) => (dzien > r.data ? k * ile : k), 1) }));
}

// D128: rekomendacje biur z okresu wykresu, każda na najbliższej sesji
function celeBiur(rekomendacje, kursy) {
  const dni = kursy.map(([dzien]) => dzien);
  return rekomendacje.filter(r => r.cel && r.data >= dni[0]).map(r => ({ ...r, time: dni.find(x => x >= r.data) ?? dni.at(-1) }));
}

function dymekCeluBiura(r) {
  const e = el('div'), cel = el('p', null, `Cel: ${liczba(r.cel)} PLN `), pot = r.kurs_wydania ? (r.cel / r.kurs_wydania - 1) * 100 : null;
  if (pot != null) cel.append(el('span', klasaZnaku(pot), `(${pot > 0 ? '+' : ''}${liczba(pot)}%)`));
  e.append(el('p', null, `${dataPL(r.data, false)} · ${r.instytucja || '–'}`), ocenaRek(r.ocena), cel,
    el('p', null, `Kurs w dniu wydania: ${r.kurs_wydania ? `${liczba(r.kurs_wydania)} PLN` : '–'}`));
  return e;
}

// D128: pół roku kursu i średniego celu, pole między nimi to potencjał. Linia ciągła – cel zapisany z Yahoo, przerywana – średnia
// z celów instytucji sprzed pierwszego zapisu. Zwraca [elementy, funkcja rysująca].
function sekcjaHistoriiCelu(d, rg) {
  const tytul = 'Historia celu', zapis = d.historia, wyl = d.historia_wyliczona, kursy = d.historia_kursu;
  const biura = rg && d.waluta === 'PLN' ? celeBiur(rg.rekomendacje, kursy.dane) : [];
  if (!zapis.length && !wyl.length && !biura.length) return [[naglowekSekcji(tytul, d.zrodlo, null, tytul), el('p', 'brak', `Brak historii celu z ${d.zrodlo}.`)]];
  const kolor = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const legenda = el('p', 'legenda-wyk legenda-linii'), pole = el('div', 'wyk-celu');
  const cele = [...wyl, ...zapis], cel = (x) => [x.dzien, x.cel];
  // nazwa w legendzie, kolor, przerywana, punkty [dzień, wartość]
  const serie = [['Kurs', '--tekst-mocny', false, kursy.dane], ['Średni cel', '--zloto', false, zapis.map(cel)],
    ['Średni cel z rekomendacji', '--zloto', true, wyl.map(cel)]];
  for (const [nazwa, barwa, przerywana, punkty] of serie) {
    if (!punkty.length) continue;
    const poz = el('span'), kreska = el('i');
    kreska.style.background = przerywana ? `repeating-linear-gradient(90deg, var(${barwa}) 0 4px, transparent 4px 7px)` : `var(${barwa})`;
    poz.append(kreska, nazwa);
    legenda.append(poz);
  }
  const pot = el('span');
  const pokazPotencjal = (x) => {
    if (!x) { pot.replaceChildren('Potencjał: –'); return; }
    const r = x.cel - x.kurs, znak = r > 0 ? '+' : '', kwadrat = el('i', 'pole');
    kwadrat.style.background = r < 0 ? 'rgba(239, 68, 68, .5)' : 'rgba(34, 197, 94, .45)';
    pot.replaceChildren(kwadrat, 'Potencjał: ', el('b', r < 0 ? 's' : 'w', `${znak}${liczba(r)} ${d.waluta || ''} (${znak}${liczba(r / x.kurs * 100)}%)`));
  };
  pokazPotencjal(cele.at(-1));
  if (biura.length) {
    const poz = el('span');
    poz.append(el('i', 'kropka-celu'), 'Cel pojedynczego biura');
    legenda.append(poz);
  }
  legenda.append(pot);
  pole.append(el('span', 'os-nazwa', `Cena (${d.waluta || '?'})`));
  const od = [kursy.dane[0]?.[0], wyl[0]?.dzien, zapis[0]?.dzien].filter(Boolean).sort()[0];
  const elementy = [naglowekSekcji(tytul, `${d.zrodlo} · od ${dataPL(od, false)}${biura.length ? ` · rekomendacje: ${rg.zrodlo}` : ''}`, null, tytul), legenda, pole];
  if (kursy.blad) elementy.push(el('p', 'brak', `Brak danych o kursie z ${d.zrodlo}: ${kursy.blad}.`));
  if (d.podzialy === null) elementy.push(el('p', 'brak', `Brak danych o podziałach akcji z ${d.zrodlo} – starsze cele mogą być w innej skali.`));
  else if (!wyl.length && !kursy.blad) elementy.push(el('p', 'pod', `${d.zrodlo} nie podaje wystarczająco wielu datowanych celów dla tej spółki – średni cel tylko z dni zapisanych przez skaner.`));
  return [elementy, () => {
    const LC = window.LightweightCharts, linia = { color: kolor('--linia') }, ramka = { borderColor: kolor('--krawedz') };
    const wykres = LC.createChart(pole, { autoSize: true, grid: { vertLines: linia, horzLines: linia },
      timeScale: { ...ramka, fixLeftEdge: true, fixRightEdge: true },  // oddalanie i przesuwanie nie odsłania pustego miejsca
      layout: { background: { color: 'transparent' }, textColor: kolor('--tekst-2') },
      rightPriceScale: { ...ramka, minimumWidth: 88 }, localization: { locale: 'pl-PL', priceFormatter: (x) => liczba(x) } });
    const [liniaKursu] = serie.map(([, barwa, przerywana, punkty]) => {
      const s = wykres.addSeries(LC.LineSeries, { color: kolor(barwa), lineWidth: 2, lineStyle: przerywana ? LC.LineStyle.Dashed : LC.LineStyle.Solid,
        priceLineVisible: false, lastValueVisible: !przerywana || !zapis.length, pointMarkersVisible: !przerywana && punkty.length < 10 });
      s.setData(punkty.map(([time, value]) => ({ time, value })));
      return s;
    });
    if (kursy.dane.length) liniaKursu.attachPrimitive(new Wypelnienie(punktyPola(kursy.dane, cele)));
    const dymekBiura = el('div', 'dymek dymek-zd');
    dymekBiura.hidden = true;
    pole.append(dymekBiura);
    if (biura.length) liniaKursu.attachPrimitive(new KropkiCelow(biura));
    wykres.subscribeCrosshairMove(z => {
      pokazPotencjal(z.time ? cele.find(x => x.dzien === z.time) : cele.at(-1));
      const x = (r) => wykres.timeScale().timeToCoordinate(r.time), tu = z.point ? biura.filter(r => Math.abs(x(r) - z.point.x) <= 8) : [];
      dymekBiura.hidden = !tu.length;
      if (!tu.length) return;
      dymekBiura.replaceChildren(...tu.map(dymekCeluBiura));
      const lewy = x(tu[0]), szer = pole.clientWidth, zPrawej = lewy > szer / 2;
      dymekBiura.style.left = zPrawej ? 'auto' : `${lewy + 14}px`;
      dymekBiura.style.right = zPrawej ? `${szer - lewy + 14}px` : 'auto';
    });
    wykres.timeScale().fitContent();
  }];
}

const formatWiersza = (nazwa, x) => (x == null ? '–' : nazwa.startsWith('Marża') ? `${liczba(x, 1)}%` : nazwa.startsWith('EPS') ? liczba(x) : duza(x, ''));

async function wczytajFundamenty(s) {
  const p = s.panelFund;
  p.replaceChildren(el('p', 'pod', 'Wczytywanie sprawozdań…'));
  try { s.fund = await pobierzJSON(`/api/fundamenty?ticker=${encodeURIComponent(s.ticker)}`); } catch (e) { if (s === strona) p.replaceChildren(el('p', 'brak', brakYahoo(e))); return; }
  if (s === strona) rysujFundamenty(s);
}

// D76: kierunek zmiany do okresu obok; zielony = dobra dla akcjonariusza (dług, zobowiązania, liczba akcji – w dół)
const KIERUNEK_FUND = { 'Przychody': 1, 'Zysk brutto': 1, 'Zysk operacyjny': 1, 'EBITDA': 1, 'Zysk netto': 1, 'EPS rozwodniony': 1,
  'Marża brutto': 1, 'Marża operacyjna': 1, 'Marża netto': 1, 'Kapitał własny': 1, 'Gotówka': 1, 'Przepływy operacyjne': 1, 'Wolny przepływ (FCF)': 1,
  'Zobowiązania razem': -1, 'Dług': -1, 'Dług netto': -1, 'Liczba akcji': -1 };
function zmianaFund(nazwa, teraz, przed) {
  if (teraz == null || przed == null || !KIERUNEK_FUND[nazwa]) return null;
  const pkt = nazwa.startsWith('Marża'), d = pkt ? teraz - przed : przed === 0 ? null : (teraz - przed) / Math.abs(przed) * 100;
  if (d == null) return null;
  const progi = pkt ? [0.5, 2, 5] : [2, 10, 25], a = Math.abs(d);
  return { d, pkt, dobra: d * KIERUNEK_FUND[nazwa] > 0, stopien: a < progi[0] ? 0 : a < progi[1] ? 1 : a < progi[2] ? 2 : 3 };
}
function legendaFund() {
  const l = el('div', 'legenda-zm');
  l.append('Zmiana do poprzedniego okresu:');
  for (const [k, n] of [['zm-s3', 'mocno gorzej'], ['zm-s1', 'gorzej'], ['', 'bez zmian lub bez oceny'], ['zm-w1', 'lepiej'], ['zm-w3', 'mocno lepiej']]) l.append(el('span', k || null, n));
  return l;
}

function rysujFundamenty(s) {
  const d = s.fund, rodzaj = s.filtrFund, dane = d[rodzaj];
  const przel = grupaPrzyciskow('Okres sprawozdań', [['roczne', 'Rocznie'], ['kwartalne', 'Kwartalnie']], rodzaj, (id) => { s.filtrFund = id; rysujFundamenty(s); });
  przel.oznacz(rodzaj);
  const pas = el('div', 'wykres-narz');
  pas.append(przel);
  const el2 = [naglowekSekcji('Fundamenty', `${d.zrodlo} · pobrano ${godzina(d.pobrano)} · w walucie ${d.waluta || 'nieznanej'}`), pas, legendaFund()];
  for (const [klucz, tytul] of [['rzis', 'Rachunek wyników'], ['bilans', 'Bilans'], ['przeplywy', 'Przepływy pieniężne']]) {
    const t = dane[klucz];
    el2.push(el('h2', null, tytul));
    if (!t.okresy.length) { el2.push(el('p', 'brak', `Brak danych z ${d.zrodlo}${rodzaj === 'kwartalne' ? ' (spółka może raportować półrocznie)' : ''}.`)); continue; }
    // pozycje, których Yahoo nie podaje w żadnym okresie: jedna jawna linijka zamiast wierszy z samymi kreskami
    const pelne = t.wiersze.filter(r => r.wartosci.some(x => x != null)), puste = t.wiersze.filter(r => !pelne.includes(r));
    const zm = pelne.map(r => r.wartosci.map((x, j) => zmianaFund(r.nazwa, x, r.wartosci[j + 1])));
    const tab = tabela(['', ...t.okresy.map(o => `${o.slice(5, 7)}.${o.slice(0, 4)}`)], pelne.map((r, i) => [[r.nazwa],
      ...r.wartosci.map((x, j) => [formatWiersza(r.nazwa, x), zm[i][j]?.stopien ? `zm-${zm[i][j].dobra ? 'w' : 's'}${zm[i][j].stopien}` : null])]));
    tab.classList.add('tab-fund');
    tab.querySelectorAll('tr').forEach((tr, i) => i && [...tr.cells].slice(1).forEach((td, j) => {
      const z = zm[i - 1][j];
      if (z) { td.dataset.opis = `${zeZnakiem(z.d).slice(0, z.pkt ? -1 : undefined)}${z.pkt ? ' pkt proc.' : ''} do poprzedniego okresu`; td.tabIndex = 0; }
    }));
    el2.push(tab);
    if (puste.length) el2.push(el('p', 'pod', `${d.zrodlo} nie podaje: ${puste.map(r => r.nazwa).join(', ')}.`));
  }
  el2.push(el('p', 'pod', 'Kolumny to koniec okresu sprawozdawczego (rok obrotowy nie zawsze pokrywa się z kalendarzowym). Kolor: zmiana do okresu obok (starszego) – rocznie rok do roku, kwartalnie kwartał do kwartału (uwaga na sezonowość); zielony to zmiana dobra dla akcjonariusza. Kwoty w walucie sprawozdań; wydatki (capex, dywidendy, skup akcji) ze znakiem minus. Kreska – brak pozycji w danym okresie (banki i ubezpieczyciele nie raportują m.in. zysku brutto).'));
  s.panelFund.replaceChildren(...el2);
}

async function wczytajKonkurencje(s) {
  const p = s.panelKonk;
  p.replaceChildren(el('p', 'pod', 'Wczytywanie konkurencji…'));
  let d;
  try { d = await pobierzJSON(`/api/konkurencja?ticker=${encodeURIComponent(s.ticker)}`); } catch (e) { if (s === strona) p.replaceChildren(el('p', 'brak', brakYahoo(e))); return; }
  if (s !== strona) return;
  const h = naglowekSekcji('Konkurencja', d.zrodlo ? `${d.zrodlo}${d.branza ? ` · branża: ${d.branza}` : ''} · pobrano ${godzina(d.pobrano)}` : null);
  if (d.blad) { p.replaceChildren(h, el('p', 'brak', d.blad)); return; }
  const zGielda = d.spolki.some(x => x.gielda);
  const wiersze = d.spolki.map(x => {
    const b = przycisk(x.nazwa || x.ticker || x.symbol, 'lnk');
    if (x.ticker === s.ticker || !x.ticker) b.disabled = true;
    else b.addEventListener('click', async () => {
      if (!await wykonaj('Nie otwarto spółki', '/api/otworz', { ticker: x.ticker, nazwa: x.nazwa || x.symbol, kategoria: 'STOCK' })) return;
      location.hash = encodeURIComponent(x.ticker);
      pobierz();
    });
    const gielda = zGielda ? [[x.gielda || '–']] : [];
    if (x.blad) return [[b, 'spolka-konk'], ...gielda, [`brak danych z Yahoo (${x.blad})`], ['–'], ['–'], ['–'], ['–'], ['–'], ['–'], ['–']];
    return [[b, 'spolka-konk'], ...gielda, [lub(x.kapitalizacja, v => duza(v, walutaKap(x.waluta || '')))], [lub(x.cz, v => liczba(v, 1))], [lub(x.cs, liczba)],
      [lub(x.marza_netto_proc, v => `${liczba(v, 1)}%`)], [lub(x.roe_proc, v => `${liczba(v, 1)}%`)],
      [lub(x.zmiana_1r_proc, proc), klasaZnaku(x.zmiana_1r_proc)], [lub(x.dywidenda_proc, v => `${liczba(v)}%`)], [lub(x.potencjal_proc, proc), klasaZnaku(x.potencjal_proc)]];
  });
  const t = tabela(['Spółka', ...(zGielda ? ['Giełda'] : []), 'Kapitalizacja', 'C/Z (TTM)', 'C/S (TTM)', 'Marża netto', 'ROE', 'Zmiana 1 rok', 'Dywidenda', 'Potencjał do celu'], wiersze);
  t.classList.add('tab-konk');
  t.querySelectorAll('td.spolka-konk').forEach((td, i) => { td.dataset.opis = d.spolki[i].ticker || d.spolki[i].symbol; });  // nazwa główna, ticker w dymku (D73)
  t.querySelectorAll('tr')[d.spolki.findIndex(x => x.ticker === s.ticker) + 1]?.classList.add('ten');
  p.replaceChildren(h, t, el('p', 'pod', `Spółki z tej samej branży według Yahoo Finance, notowania główne w USA i na giełdach europejskich, od największej kapitalizacji; wskaźniki z Yahoo Finance (12 mies.). Kliknięcie nazwy otwiera stronę spółki bez dodawania jej do portfela.`));
}
