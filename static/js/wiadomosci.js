// Skaner giełdowy – Wiadomości, podsumowania, wydarzenia, analiza treści, streszczenia raportów.
// Dane z sieci trafiają do DOM wyłącznie jako tekst (textContent), nigdy jako HTML.
'use strict';

// ---------- wiadomości: agregacja z kanałów (zrodla/wiadomosci.py), filtry, stan każdego kanału ----------

const PROG_WIADOMOSCI = 3600;  // wiadomości starsze niż 1 h od pobrania = nieaktualne (CLAUDE.md)

function ileTemu(sek) {
  const m = Math.round((Date.now() / 1000 - sek) / 60);
  if (m < 60) return `${Math.max(m, 0)} min`;
  if (m < 48 * 60) return `${Math.round(m / 60)} godz.`;
  return `${Math.round(m / 1440)} dni`;
}

function artykul(a, tag = 'div', inne = null) {
  const d = el(tag, 'art'), link = el('a', null, a.tytul_pl || a.tytul);
  if (a.tytul_pl) link.title = `Oryginał: ${a.tytul}`;  // tłumaczenie AI (D42), oryginał w dymku
  link.href = /^https?:\/\//.test(a.url) ? a.url : '#';  // tylko adresy http(s) z kanałów
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  const meta = el('div', 'meta');
  if (a.typ !== 'wiadomość') meta.append(opisz(el('span', `plak ${a.typ === 'opinia' ? 'opinia' : ''}`, a.typ), 'typ wiadomości'));  // typ domyślny bez plakietki
  if (a.dotyczy === 'wzmianka' && !a.temat) meta.append(opisz(el('span', 'plak', 'wzmianka'), 'wzmianka'));
  if (a.waga === 'wartosciowy') {  // D46: powód oceny AI w dymku plakietki
    const w = opisz(el('span', 'plak wart', 'wartościowy'), 'wartościowy');
    if (a.powod) { w.dataset.opis = a.powod; w.tabIndex = 0; }
    meta.append(w);
  }
  meta.append(el('span', null, a.wydawca));
  if (a.kraj) meta.append(opisz(el('span', 'plak', a.kraj), 'kraj artykułu'));
  if (a.temat) meta.append(opisz(el('span', 'plak temat', `temat: ${a.temat}`), 'temat'));
  // D68: w wierszu sam serwis artykułu, bez kanału („przez …”) i przedruków („także: …”)
  const inni = inne ? [...new Set(inne.map(x => x.wydawca))].filter(w => w !== a.wydawca) : [];
  if (inne) meta.append(opisz(el('span', 'plak zrodla', `${inne.length + 1} ${liczebnik(inne.length + 1)} o tym zdarzeniu`), 'artykuły o tym zdarzeniu'));
  if (inni.length) meta.append(el('span', null, `· ${kilka(inni)}`));
  if (a.waga === 'szum' && a.powod) meta.append(el('span', 'powod', a.powod));  // tylko w zwiniętej grupie „Szum informacyjny”
  // strona artykułu bez godziny publikacji: sam dzień zamiast „x godz.”
  const kiedy = !a.czas ? 'bez daty' : a.tylko_data ? new Date(a.czas * 1000).toLocaleDateString('pl-PL', { day: '2-digit', month: '2-digit' }) : ileTemu(a.czas);
  d.append(link, el('span', 'czas', kiedy), meta);
  if (a.czas) d.lastElementChild.previousElementSibling.title = new Date(a.czas * 1000).toLocaleString('pl-PL');
  return d;
}

async function wczytajWiadomosci(s, cicho = false, odswiez = false) {
  if (!cicho) {  // ciche ponowienie = dociągnięcie tłumaczeń, bez migania listy
    s.panelWiad.replaceChildren(el('p', 'pod', 'Wczytywanie wiadomości…'));
    s.najnowsze.replaceChildren();
  }
  let d;
  try {
    const odp = await fetch(`/api/wiadomosci?ticker=${encodeURIComponent(s.ticker)}${odswiez ? '&odswiez=true' : ''}`);
    d = await odp.json();
    if (!odp.ok) throw new Error(d.detail || `HTTP ${odp.status}`);
  } catch (e) {
    if (odswiez) s.bladOdswiezania = e.message;
    if (s === strona && !cicho) s.panelWiad.replaceChildren(el('p', 'kom blad', `Brak danych o wiadomościach: ${e.message}`));
    return;
  }
  if (s !== strona) return;
  s.wiad = d;
  rysujWiadomosci(s);
  // tytuły tłumaczone i wątki układane w tle: co 15 s dociągnij gotowe, dopóki coś czeka
  if (d.ai?.czeka || d.ai?.watki) ponow(s, 'wiadomosci', 15000, () => wczytajWiadomosci(s, true));
  rysujNajnowsze(s);
  if (!s.rynek && !s.portale && !s.portaleLaduja) wczytajPortale(s);
  if (!cicho) wczytajAnalizy(s);
  if (!cicho && s.rynek) wczytajWydarzenia(s);  // D84: bez podsumowań AI
  else if (!cicho) { wczytajWydarzenia(s); wczytajPodsumowanie(s, 'd'); if (s.okresPods !== 'd') wczytajPodsumowanie(s, s.okresPods); }
  else if (s.wyd) rysujWydarzenia(s);  // nowe artykuły: liczby i linki w wydarzeniach
}

// ---------- D65: podsumowania dnia, tygodnia i miesiąca z Wnioskami; skrót dnia w Przeglądzie ----------
const OKRES_PODS = { d: 'ostatnie 24 godz.', t: '7 dni', m: '30 dni' }, Z_OKRESU = { d: 'ostatnich 24 godz.', t: '7 dni', m: '30 dni' };
const KLASA_PUNKTU = { pozytywny: 'bycz', negatywny: 'niedz', mieszany: 'mieszany', neutralny: '' };
const dataISO = (iso) => iso.replace(/(\d{4})-(\d{2})-(\d{2})/g, '$3.$2.$1');
const dataDnia = (sek) => new Date(sek * 1000).toLocaleDateString('pl-PL', { day: '2-digit', month: '2-digit', year: 'numeric' });
const dzisiaj = (sek) => new Date(sek * 1000).toDateString() === new Date().toDateString();

async function wczytajPodsumowanie(s, okres, naZadanie = false) {
  ponow(s, `pods-${okres}`);
  try {
    const odp = naZadanie ? await wyslij('/api/podsumowania', { ticker: s.ticker, okres })
      : await fetch(`/api/podsumowania?ticker=${encodeURIComponent(s.ticker)}&okres=${okres}`);
    const d = await odp.json();
    if (!odp.ok) throw new Error(d.detail || `HTTP ${odp.status}`);
    s.pods[okres] = d;
  } catch (e) {
    s.pods[okres] = { ...(s.pods[okres] || {}), okres, blad: e.message, w_toku: false, ocena: false };
  }
  if (s !== strona) return;
  rysujPodsumowania(s);
  const d = s.pods[okres];  // w tle: dociągaj wynik, dopóki Sonnet podsumowuje albo Haiku ocenia tytuły (dzień powstaje po ocenie)
  if (d.w_toku || (okres === 'd' && d.ocena && !d.blad)) ponow(s, `pods-${okres}`, 8000, () => wczytajPodsumowanie(s, okres));
}

function rysujPodsumowania(s) {
  if (s.widokWiad === 'podsumowania' && s.wiad) rysujWiadomosci(s);
  rysujSkrotPodsumowania(s);
}

// stempel i stany (wspólne dla widoku i skrótu): [stemple, komunikaty, czy pokazać wynik]
function stanPodsumowania(d, okres) {
  const stemple = [], stany = [], teraz = Date.now() / 1000;
  const pokaz = Boolean(d.wynik) && !(okres === 'd' && d.pusto);
  if (d.czas && pokaz) stemple.push(el('span', 'stempel', `${OKRES_PODS[okres]} · podsumowano ${godzina(d.czas)}`));
  else if (d.pusto && !d.w_toku) stemple.push(el('span', 'stempel', `${OKRES_PODS[okres]} · sprawdzono ${godzina(d.sprawdzono)}`));
  else stemple.push(el('span', 'stempel', OKRES_PODS[okres]));
  if (pokaz && !d.w_toku) {
    if (d.nowe) stemple.push(el('span', 'stempel stary', `NIEAKTUALNE · ${d.nowe} ${odmiana(d.nowe, 'nowe zdarzenie', 'nowe zdarzenia', 'nowych zdarzeń')}`));
    else if (okres === 'd' && !dzisiaj(d.czas)) stemple.push(el('span', 'stempel stary', 'NIEAKTUALNE · z poprzedniego dnia'));
  }
  if (d.blad === 'wyłączone w Ustawieniach') stany.push(el('p', 'kom', 'Podsumowania wymagają Claude – wyłączone w Ustawieniach. Wydarzenia i Artykuły działają bez nich.'));
  else if (d.blad) stany.push(el('p', 'kom blad', `Brak podsumowania z Claude: ${d.blad}.${pokaz ? ' Poniżej poprzednie podsumowanie.' : ''}`));
  if (d.w_toku) stany.push(el('p', 'pod', `Podsumowywanie ${{ d: 'ostatnich 24 godz.', t: 'tygodnia', m: 'miesiąca' }[okres]}… zwykle kilkanaście sekund.`));
  else if (d.pusto) stany.push(el('p', 'pod', `Brak nowych informacji o spółce z ${Z_OKRESU[okres]} – bez podsumowania.`));
  else if (!pokaz && d.ocena && !d.blad) stany.push(el('p', 'pod', `Podsumowanie powstanie po ocenie tytułów${d.czeka ? `: ${d.czeka} w kolejce` : ''}.`));
  else if (!pokaz && okres !== 'd' && !d.blad && d.teraz) {
    stany.push(el('p', 'pod', `Podsumowanie ${okres === 't' ? 'tygodnia' : 'miesiąca'} powstaje na żądanie: ${d.teraz.zdarzen} ${odmiana(d.teraz.zdarzen, 'zdarzenie', 'zdarzenia', 'zdarzeń')} z ${d.teraz.artykulow} ${d.teraz.artykulow === 1 ? 'artykułu' : 'artykułów'}, kilkanaście sekund.`));
  } else if (pokaz && d.nowe && !d.w_toku && okres !== 'd') stany.push(el('p', 'pod', 'Poniżej poprzednie podsumowanie.'));
  if (okres === 'm' && !d.pusto && teraz - (d.archiwum_od || teraz) < 30 * 86400) {
    const od = d.archiwum_od || teraz;
    stany.push(el('p', 'kom', `Archiwum wiadomości od ${dataDnia(od)}: pełne 30 dni od ${dataDnia(od + 30 * 86400)}. Teraz wiadomości z około 7 dni z kanałów, raporty z całego miesiąca.`));
  }
  return [stemple, stany, pokaz];
}

function punktyPodsumowania(xs) {
  const u = el('ul', 'punkty');
  for (const p of xs) {
    const li = el('li');
    li.append(el('span', `plak ${KLASA_PUNKTU[p.kierunek]}`, p.kierunek), el('span', null, p.tekst));
    u.append(li);
  }
  return u;
}

function kursPodsumowania(k, okres) {
  const d = el('div', 'kurs');
  if (k?.zmiana_proc == null) {
    const blad = dataISO(k?.blad || 'brak danych');
    d.append(el('span', 'pod', /^Brak danych/.test(blad) ? `Kurs: ${blad}.` : `Kurs: brak danych z Yahoo Finance – ${blad}.`));
    return d;
  }
  const w = k.waluta ? ` ${k.waluta}` : '', zm = k.zmiana_proc;
  d.append(el('span', zm < 0 ? 'spadek' : 'wzrost', `${zm < 0 ? '−' : zm > 0 ? '+' : ''}${liczba(Math.abs(zm))}%`),
    el('span', null, okres === 'd' ? `ostatnia sesja ${dataISO(k.data).slice(0, 5)} · ${liczba(k.do)}${w}`
      : `${liczba(k.od)} → ${liczba(k.do)}${w} · zamknięcie ${dataISO(k.data).slice(0, 5)}`),
    el('span', 'pod', 'Yahoo Finance'));
  return d;
}

function zrodlaPodsumowania(i) {
  const czesci = [];
  if (i.zdarzen) czesci.push(`${i.wszystkich > i.zdarzen ? `${i.zdarzen} najnowszych i wartościowych zdarzeń z ${i.wszystkich}` : `${i.zdarzen} ${i.zdarzen === 1 ? 'zdarzenia' : 'zdarzeń'}`} (${i.artykulow} ${i.artykulow === 1 ? 'artykułu' : 'artykułów'})`);
  if (i.wydarzen) czesci.push(`${i.wydarzen} ${i.wydarzen === 1 ? 'wydarzenia' : 'wydarzeń'}`);
  if (i.raporty.length === 1) czesci.push(`streszczenia raportu „${i.raporty[0]}”`);
  else if (i.raporty.length) czesci.push(`streszczeń ${i.raporty.length} raportów wynikowych`);
  if (i.kalendarz) czesci.push('kalendarza');
  if (i.kurs?.zmiana_proc != null) czesci.push('kursu');
  return `Z ${czesci.length > 1 ? `${czesci.slice(0, -1).join(', ')} i ${czesci.at(-1)}` : czesci[0] || 'danych skanera'}.`;
}

function kolumnaWnioskow(tytul, klasa, xs) {
  const k = el('div');
  k.append(el('h3', klasa, tytul));
  if (xs.length) { const u = el('ul'); u.append(...xs.map(x => el('li', null, x))); k.append(u); } else k.append(el('p', 'bd', 'Brak w danych okresu.'));
  return k;
}

function widokPodsumowan(s) {
  const okres = s.okresPods, d = s.pods[okres], h = el('h2', null, 'Podsumowanie ');
  const glowa = el('div', 'pods-glowa'), pas = grupaPrzyciskow('Okres podsumowania', [['d', 'Dzień'], ['t', 'Tydzień'], ['m', 'Miesiąc']], okres, (id) => {
    s.okresPods = id;
    pamiec.zapisz('okresPods', id);
    if (!s.pods[id]) wczytajPodsumowanie(s, id);
    rysujWiadomosci(s);
  });
  pas.oznacz(okres);
  glowa.append(pas);
  const b = el('div', 'pods');
  if (!d) { b.append(h, glowa, el('p', 'pod', 'Wczytywanie podsumowania…')); return [b]; }
  const [stemple, stany, pokaz] = stanPodsumowania(d, okres);
  h.append(...stemple);
  if (okres !== 'd') {
    const p = opisz(przycisk(d.wynik ? 'Podsumuj ponownie' : `Podsumuj ${okres === 't' ? 'tydzień' : 'miesiąc'}`, 'btn'), 'Podsumuj');
    p.disabled = Boolean(d.w_toku || d.ocena || d.pusto || d.blad === 'wyłączone w Ustawieniach');
    p.addEventListener('click', () => { d.w_toku = true; d.blad = null; rysujWiadomosci(s); wczytajPodsumowanie(s, okres, true); });
    glowa.append(p);
  }
  b.append(h, glowa, ...stany);
  if (!pokaz) return [b];
  const w = d.wynik, wn = el('div', 'wnioski'), sek = (t) => el('span', 'sek', t);
  wn.append(kolumnaWnioskow('Argumenty za', 'za', w.wnioski.argumenty_za), kolumnaWnioskow('Argumenty przeciw', 'przeciw', w.wnioski.argumenty_przeciw),
    kolumnaWnioskow('Co obserwować', null, w.wnioski.obserwuj));
  b.append(el('p', 'lead', w.podsumowanie), sek('Kurs'), kursPodsumowania(d.info.kurs, okres));
  if (w.najwazniejsze.length) b.append(sek('Najważniejsze'), punktyPodsumowania(w.najwazniejsze));
  b.append(opisz(sek('Wnioski'), 'Wnioski'), wn, el('p', 'dol', zrodlaPodsumowania(d.info)));
  return [b];
}

function rysujSkrotPodsumowania(s) {
  const d = s.pods.d, h = el('h2', null, 'Podsumowanie dnia '), b = el('div', 'pods pods-skrot');
  h.id = 'h-pods';
  if (!d) { s.podsSek.replaceChildren(); return; }
  const [stemple, stany, pokaz] = stanPodsumowania(d, 'd');
  h.append(...stemple);
  b.append(h, ...stany);
  if (pokaz) {
    const p = przycisk('Pełne podsumowanie i Wnioski', 'btn');
    p.style.marginTop = '10px';
    p.addEventListener('click', () => {
      s.widokWiad = 'podsumowania'; s.okresPods = 'd';
      pamiec.zapisz('widokWiad', s.widokWiad); pamiec.zapisz('okresPods', 'd');
      pokazZakladke('Wiadomości');
      rysujWiadomosci(s);
    });
    b.append(el('p', 'lead', d.wynik.podsumowanie), punktyPodsumowania(d.wynik.najwazniejsze.slice(0, 3)), p);
  }
  s.podsSek.replaceChildren(b);
}

// ---------- D63: Wydarzenia – artykuły z 7 dni połączone przez AI w wydarzenia; skrót w Przeglądzie ----------
const SILA = { wysoki: 'wpływ wysoki', sredni: 'wpływ średni', niski: 'wpływ niski' }, KOLEJ_SILY = { wysoki: 0, sredni: 1, niski: 2 };
const KLASA_KIERUNKU = { negatywny: 'niedz', pozytywny: 'bycz', mieszany: 'mieszany', niejasny: '' };
const dzienMies = (sek) => new Date(sek * 1000).toLocaleDateString('pl-PL', { day: '2-digit', month: '2-digit' });

async function wczytajWydarzenia(s, siec = false) {
  try {
    const odp = siec ? await wyslij('/api/wydarzenia', { ticker: s.ticker }) : await fetch(`/api/wydarzenia?ticker=${encodeURIComponent(s.ticker)}`);
    const d = await odp.json();
    if (!odp.ok) throw new Error(d.detail || `HTTP ${odp.status}`);
    s.wyd = d;
  } catch (e) {
    s.wyd = { ...(s.wyd || {}), blad: e.message, w_toku: null, ocena: false };
  }
  if (s !== strona) return;
  rysujWydarzenia(s);
  // układanie w tle (D63): dociągaj wynik, dopóki Haiku ocenia tytuły albo Sonnet układa wydarzenia
  if (s.wyd.w_toku || (s.wyd.ocena && !s.wyd.blad)) ponow(s, 'wydarzenia', 10000, () => wczytajWydarzenia(s));
}

function rysujWydarzenia(s) {
  if (s.widokWiad === 'wydarzenia' && s.wiad) rysujWiadomosci(s);
  rysujNajwazniejsze(s);
}

// lista wydarzeń z artykułami z bieżącej listy (te same reguły co wejście AI): najpierw wpływ wysoki, w grupie najnowsze
function listaWydarzen(s) {
  const teraz = Date.now() / 1000, poZdarzeniu = {};
  for (const a of s.wiad?.artykuly || []) {
    if (a.zdarzenie && a.dotyczy !== 'inny' && a.waga !== 'szum' && !a.rekomendacja && !a.temat && a.czas && teraz - a.czas <= 7 * 86400)
      (poZdarzeniu[a.zdarzenie] ||= []).push(a);
  }
  return (s.wyd?.wydarzenia || []).map((w, i) => {
    const arts = w.zdarzenia.flatMap(z => poZdarzeniu[z] || []).sort((a, b) => b.czas - a.czas);
    return { ...w, i, arts, wydawcy: new Set(arts.map(a => a.wydawca)).size, od: Math.min(...arts.map(a => a.czas)), do: Math.max(...arts.map(a => a.czas)) };
  }).filter(w => w.arts.length).sort((a, b) => KOLEJ_SILY[a.sila] - KOLEJ_SILY[b.sila] || b.do - a.do);
}

function kartaWydarzenia(w, skrot = null) {
  const k = el('article', `wyd ${w.kierunek}`), m = el('div', 'meta');
  k.id = `wyd-${w.i}`;
  m.append(el('span', 'plak', w.kategoria), el('span', `plak ${w.sila}`, SILA[w.sila]), el('span', `plak ${KLASA_KIERUNKU[w.kierunek]}`, w.kierunek));
  if (w.sprawdzone) m.append(el('span', 'plak spr', 'sprawdzone w sieci'));
  if (skrot) m.append(el('span', null, `${w.wydawcy} ${odmiana(w.wydawcy, 'źródło', 'źródła', 'źródeł')}`));
  const od = dzienMies(w.od), doD = dzienMies(w.do);
  m.append(el('span', 'czas', od === doD ? doD : `${od}–${doD}`));
  const h = el('h3');
  if (skrot) {
    const a = el('a', null, w.tytul);
    a.href = '#';
    a.addEventListener('click', (e) => { e.preventDefault(); skrot(w); });
    h.append(a);
  } else h.textContent = w.tytul;
  k.append(m, h);
  if (skrot) return k;
  const wp = el('div', 'wplyw');
  wp.append(el('b', null, 'Wpływ na biznes'), document.createTextNode(w.wplyw));
  const z = el('details');
  z.append(el('summary', null, `${w.arts.length} ${odmiana(w.arts.length, 'artykuł', 'artykuły', 'artykułów')} · ${w.wydawcy} ${odmiana(w.wydawcy, 'źródło', 'źródła', 'źródeł')}`),
    ...w.arts.map(a => artykul(a)));
  k.append(el('p', null, w.streszczenie), wp, z);
  return k;
}

// nagłówek i stan (wspólne dla Wiadomości i Przeglądu): [h2, komunikaty]
function glowaWydarzen(s, tytul) {
  const d = s.wyd, h = el('h2', null, `${tytul} `), stany = [], teraz = Date.now() / 1000;
  if (!d) return [h, [el('p', 'pod', 'Wczytywanie wydarzeń…')]];
  if (d.czas) h.append(el('span', 'stempel', `z 7 dni · ${d.siec ? 'sprawdzono w sieci' : 'ułożono'} ${godzina(d.czas)}`));
  if (d.w_toku === 'siec') h.append(el('span', 'stempel', 'sprawdzanie w sieci…'));
  else if (d.w_toku && d.czas) h.append(el('span', 'stempel', 'układanie…'));
  else if (d.czas && d.nowe) h.append(el('span', 'stempel stary', `NIEAKTUALNE · ${d.nowe} ${odmiana(d.nowe, 'nowe zdarzenie', 'nowe zdarzenia', 'nowych zdarzeń')} po ułożeniu`));
  else if (d.czas && d.blad && teraz - d.czas > 3600) h.append(el('span', 'stempel stary', 'NIEAKTUALNE · ponad 1 godz.'));
  if (d.blad === 'wyłączone w Ustawieniach') stany.push(el('p', 'kom', 'Wydarzenia wymagają Claude – wyłączone w Ustawieniach. Artykuły działają bez AI.'));
  else if (d.blad) stany.push(el('p', 'kom blad', `Brak nowych wydarzeń z Claude: ${d.blad}.${d.wydarzenia?.length ? ' Poniżej ostatnie ułożenie.' : ''}`));
  if (!d.czas && !d.blad) {
    if (d.w_toku) stany.push(el('p', 'pod', `Układanie wydarzeń z ${d.artykulow} ${liczebnik(d.artykulow)}… ${d.w_toku === 'siec' ? 'około minuty' : 'zwykle do pół minuty'}.`));
    else if (d.ocena) stany.push(el('p', 'pod', `Wydarzenia powstaną po ocenie tytułów${d.czeka ? `: ${d.czeka} w kolejce` : ''}.`));
    else if (!d.zdarzen) stany.push(el('p', 'pod', 'Brak ocenionych artykułów o spółce z 7 dni.'));
  } else if (d.czas && !d.w_toku && d.nowe && !d.blad && teraz < d.nastepne) {
    stany.push(el('p', 'pod', `Nowe ułożenie przy otwarciu po ${godzina(d.nastepne)} albo teraz przez „Sprawdź w sieci”.`));
  }
  return [h, stany];
}

function widokWydarzen(s) {
  const d = s.wyd, [h, stany] = glowaWydarzen(s, 'Wydarzenia'), wszystkie = listaWydarzen(s), f = s.filtrWyd;
  const elementy = [h];
  if (d) {
    const glowa = el('div', 'wyd-glowa');
    const sila = grupaPrzyciskow('Wpływ na spółkę', [['', 'Wszystkie'], ['sredni', 'Średni i wysoki'], ['wysoki', 'Wysoki']], f,
      (id) => { s.filtrWyd = id; rysujWiadomosci(s); });
    sila.oznacz(f);
    const spr = opisz(przycisk('Sprawdź w sieci', 'btn'), 'Sprawdź w sieci');
    spr.disabled = Boolean(d.w_toku || d.ocena || !d.zdarzen || d.blad === 'wyłączone w Ustawieniach');
    spr.addEventListener('click', () => { s.wyd.w_toku = 'siec'; rysujWydarzenia(s); wczytajWydarzenia(s, true); });
    glowa.append(sila, spr);
    elementy.push(glowa);
  }
  elementy.push(...stany);
  if (d?.czas) {
    const pokaz = wszystkie.filter(w => !f || (f === 'wysoki' ? w.sila === 'wysoki' : w.sila !== 'niski'));
    const lista = el('div', 'wyd-lista');
    lista.append(...pokaz.map(w => kartaWydarzenia(w)));
    if (wszystkie.length) elementy.push(el('p', 'pod', `${pokaz.length} z ${wszystkie.length} wydarzeń · z ${new Set(wszystkie.flatMap(w => w.arts)).size} ${liczebnik(new Set(wszystkie.flatMap(w => w.arts)).size)}`), lista);
    else elementy.push(el('p', 'pod', 'Brak wydarzeń z 7 dni: artykuły nie wnoszą nowych informacji o spółce. Pełna lista w widoku Artykuły.'));
  }
  return elementy;
}

function rysujNajwazniejsze(s) {
  const [h, stany] = glowaWydarzen(s, 'Najważniejsze wydarzenia'), wszystkie = s.wyd?.czas ? listaWydarzen(s) : [];
  h.id = 'h-wyd';
  const przejdz = (w) => {
    s.widokWiad = 'wydarzenia';
    pamiec.zapisz('widokWiad', s.widokWiad);
    pokazZakladke('Wiadomości');
    rysujWiadomosci(s);
    if (w) document.getElementById(`wyd-${w.i}`)?.scrollIntoView({ block: 'start' });
  };
  const elementy = [h, ...stany];
  if (wszystkie.length) {
    const skrot = el('div', 'wyd-skrot');
    skrot.append(...wszystkie.slice(0, 3).map(w => kartaWydarzenia(w, przejdz)));
    const b = przycisk(`Wszystkie wydarzenia (${wszystkie.length})`, 'btn');
    b.style.marginTop = '12px';
    b.addEventListener('click', () => przejdz(null));
    elementy.push(skrot, b);
  } else if (s.wyd?.czas) elementy.push(el('p', 'pod', 'Brak wydarzeń z 7 dni: artykuły nie wnoszą nowych informacji o spółce.'));
  s.wydSek.replaceChildren(...elementy);
}

// ---------- D48: pogłębiona analiza treści na żądanie; raport otwiera się w przeglądarce systemowej ----------
const PACZKA_ANALIZY = 25, ROWNOLEGLE_ANALIZY = 3;  // jak w ai.py
const OKRESY_ANALIZY = { 1: 'z 24 godz.', 3: 'z 3 dni', 7: 'z 7 dni', 365: 'ze wszystkich pobranych' };
const krotkaNazwa = (m) => (window.MODELE?.[`analiza_${m}`] || m).replace(/^Claude /, '');

// D85, D96: artykuły do analizy jak w app.py (do_analizy): o spółce, bez rekomendacji i szumu, jedno na zdarzenie, z okresu
// paczka do 25 artykułów trwa ok. 5 min, trzy naraz; przy kilku paczkach dochodzi scalenie (P18c, P22)
function czasAnalizy(n) {
  const paczki = Math.ceil(n / PACZKA_ANALIZY);
  return Math.ceil(paczki / ROWNOLEGLE_ANALIZY) * 5 + (paczki > 1 ? 3 : 0);
}

// D96: jedna analiza wszystkich artykułów z okresu; liczbę artykułów liczy serwer (trasy/wspolne.py: do_analizy)
function pasekAnalizy(d, okres) {
  const n = d.do_analizy[okres], p = el('div', 'analiza-pas'), stan = el('span', 'analiza-stan');
  p.append(opisz(el('span', null, 'Pogłęb analizę treści:'), 'Pogłęb analizę treści'), el('b', null, `${n} ${liczebnik(n)} ${OKRESY_ANALIZY[okres]}`));
  if (!n) return p;
  stan.dataset.klucz = okres;
  wypelnijSlot(stan);
  p.append(stan, el('span', 'pod an-uwaga', `Uwaga: Ok. ${czasAnalizy(n)} min. Większe zużycie planu Claude albo ChatGPT – zalecany okres do 7 dni`));
  return p;
}

// „dziś 08:52” albo „03.12 22:28” (godzina() sama dokleja datę spoza dziś)
const dzisLubData = (czas) => `${new Date(czas * 1000).toDateString() === new Date().toDateString() ? 'dziś ' : ''}${godzina(czas)}`;

function wypelnijSlot(slot) {
  const s = strona, k = slot.dataset.klucz, a = s?.analizy, w = a?.w_toku?.[k], ost = a?.ostatnie?.[k];
  if (w) { slot.replaceChildren(el('span', 'pod', `${krotkaNazwa(w)} czyta treść…`)); return; }
  const elementy = ['sonnet', 'opus', 'sol', 'astra'].map(m => {
    const b = przycisk(krotkaNazwa(m), 'btn maly');
    if (m === 'sol' || m === 'astra') opisz(b, 'Analiza modelem GPT');
    b.addEventListener('click', () => zlecAnalize(s, k, m));
    return b;
  });
  if (s?.bladAnalizy?.[k]) elementy.push(el('span', 'an-blad', ` ${s.bladAnalizy[k]}`));
  else if (a?.blad) elementy.push(el('span', 'an-blad', ` Brak danych o analizach: ${a.blad}`));
  else if (ost?.blad) elementy.push(el('span', 'an-blad', ` ostatnia: ${krotkaNazwa(ost.model)} · ${dzisLubData(ost.czas)} · nie udała się: ${ost.blad}`));
  if (ost?.raport) {  // D99: także obok błędu nowszej analizy
    const r = ost.raport, info = el('span', 'pod', ` ostatnia${ost.blad ? ' udana' : ''}: ${krotkaNazwa(r.model)} · ${dzisLubData(r.czas)} · `), l = el('a', null, 'otwórz w przeglądarce ↗');
    l.href = location.origin + r.url;  // pełny adres: okno aplikacji otwiera go w przeglądarce systemowej
    l.target = '_blank';
    l.rel = 'noopener noreferrer';
    info.append(l);
    elementy.push(info);
  }
  slot.replaceChildren(...elementy);
}

async function wczytajAnalizy(s) {
  ponow(s, 'analizy');
  try { const d = await pobierzJSON(`/api/analiza?ticker=${encodeURIComponent(s.ticker)}`); s.analizy = d; }
  catch (e) { s.analizy = { w_toku: {}, ostatnie: {}, blad: e.message }; }
  if (s !== strona) return;
  for (const x of document.querySelectorAll('.analiza-stan')) wypelnijSlot(x);
  if (Object.keys(s.analizy.w_toku).length) ponow(s, 'analizy', 5000, () => wczytajAnalizy(s));
}

async function zlecAnalize(s, klucz, model) {
  s.bladAnalizy = { ...s.bladAnalizy, [klucz]: null };
  try {
    const odp = await wyslij('/api/analiza', { ticker: s.ticker, okres: +klucz, model });
    if (!odp.ok) s.bladAnalizy[klucz] = (await odp.json().catch(() => ({}))).detail || `HTTP ${odp.status}`;
  } catch (e) { s.bladAnalizy[klucz] = `Brak połączenia z serwerem Skanera (${e.message}).`; }
  if (s === strona) wczytajAnalizy(s);
}

// Przegląd: 5 najnowszych
function rysujNajnowsze(s) {
  const d = s.wiad, h = el('h2', null, 'Najnowsze wiadomości ');
  h.id = 'h-naj';
  h.append(el('span', 'stempel', `${new Set(d.artykuly.map(a => a.wydawca)).size} wydawców · pobrano ${godzina(d.pobrano)}`));
  const wiecej = przycisk('Wszystkie wiadomości', 'btn');
  wiecej.style.marginTop = '12px';
  wiecej.addEventListener('click', () => pokazZakladke('Wiadomości'));
  const { rek, szum, inne, zwykle } = podziel(d.artykuly);
  const tydzien = (a) => !a.czas || Date.now() / 1000 - a.czas <= 7 * 86400;
  const branz = zwykle.filter(a => zBranzy(a) && tydzien(a)), pozostale = zwykle.filter(a => !zBranzy(a));
  s.najnowsze.replaceChildren(h, pasekAnalizy(d, 1), sekcjaBranzowa(branz, d, 3, 'z 7 dni', s), el('h3', 'lista-tyt', 'Pozostałe wiadomości'),
    ...(pozostale.length ? watkuj(pozostale).slice(0, 5).map(p => blok(p, 0)) : [el('p', 'pod', 'Brak wiadomości z ostatnich 7 dni.')]),
    ...grupy(rek, szum, inne), wiecej);
}

async function wczytajSzerzej(s) {
  try { s.szerzej = await pobierzJSON(`/api/szukaj_szerzej?ticker=${encodeURIComponent(s.ticker)}`); }
  catch (e) { s.szerzej = { reczne: [], blad: e.message }; }
  if (s === strona) rysujWiadomosci(s);
}

function panelSzerzej(d) {
  const sek = el('section', 'recznie');
  sek.append(el('h3', null, 'Do sprawdzenia ręcznie w przeglądarce'));
  if (d.auto && d.branze?.length) sek.append(el('p', 'pod', `Branże przypisane automatycznie przy pierwszym skanie (${d.auto}): ${d.branze.join(', ')}. Poprawka: plik dane/branze_spolek.json.`));
  if (d.blad) sek.append(el('p', 'brak', `Brak listy: ${d.blad}.`));
  else if (!d.reczne.length) sek.append(el('p', 'pod', `Dla branż spółki (${d.branze.join(', ')}) nie ma serwisów do sprawdzania ręcznego.`));
  else {
    const ul = el('ul');
    for (const r of d.reczne) {
      const li = el('li');
      const opis = el('span', 'pod utnij', `${r.branza} · ${r.opis}`);
      opis.addEventListener('mouseenter', () => { opis.title = opis.scrollWidth > opis.clientWidth ? r.opis : ''; });
      li.append(linkZewn(`${r.serwis} ↗`, r.url), opis);
      ul.append(li);
    }
    sek.append(ul, el('p', 'pod', 'Skaner tych serwisów nie czyta: link otwiera wyszukiwanie nazwy spółki w Twojej przeglądarce.'));
  }
  return sek;
}

const odmiana = (n, jeden, kilka_, wiele) => (n === 1 ? jeden : n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? kilka_ : wiele);
const liczebnik = (n) => (n === 1 ? 'artykuł' : n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? 'artykuły' : 'artykułów');

// D126: kraj giełdy spółki, potem USA i Europa, na końcu reszta świata; w grupie krajów od najnowszych
const wgKraju = (lista, grupa) => lista.sort((a, b) => (grupa(a) ?? 1) - (grupa(b) ?? 1));

// D37: artykuły o tym samym zdarzeniu (ocena AI) w jednej pozycji, w miejscu najnowszego z nich;
// wiersz pokazuje najwcześniejszą publikację z najbliższych krajów (D126; najbliżej źródła pierwotnego), reszta po rozwinięciu
// to samo zdarzenie najwyżej 48 godz. od poprzedniego artykułu grupy (jak przedruki, D41): ogólne nazwy typu
// „wzrost kursu dziś” z różnych dni to różne zdarzenia
const OKNO_ZDARZENIA = 48 * 3600;
function zgrupuj(lista) {
  const grupy = new Map(), wynik = [];
  for (const a of lista) {  // lista od najnowszych
    const g = a.zdarzenie && grupy.get(a.zdarzenie), ost = g && g[g.length - 1];
    if (g && (!a.czas || !ost.czas || ost.czas - a.czas <= OKNO_ZDARZENIA)) { g.push(a); continue; }
    const nowa = [a];
    if (a.zdarzenie) grupy.set(a.zdarzenie, nowa);
    wynik.push(nowa);
  }
  return wynik.map(g => {
    wgKraju(g, a => a.grupa);
    const datowane = g.filter(a => a.czas && a.grupa === g[0].grupa), pierwszy = datowane.length ? datowane.reduce((x, y) => (y.czas < x.czas ? y : x)) : g[0];
    return [pierwszy, ...g.filter(a => a !== pierwszy)];
  });
}

function wpis([a, ...inne]) {
  if (!inne.length) return artykul(a);
  const d = el('details', 'zdarzenie');
  d.append(artykul(a, 'summary', inne), ...inne.map(x => artykul(x)));
  return d;
}

// D44: zdarzenia (D37) z tego samego wątku AI w jednym bloku, w miejscu najnowszego; wiersz główny bez wcięcia,
// pod nim z wcięciem kolejne pozycje wątku, reszta po rozwinięciu
function watkuj(lista) {
  const watki = new Map(), wynik = [];
  for (const p of zgrupuj(lista)) {
    const w = p[0].watek, b = w && watki.get(w);
    if (b) { b.push(p); continue; }
    const nowy = [p];
    if (w) watki.set(w, nowy);
    wynik.push(nowy);
  }
  for (const b of wynik) wgKraju(b, p => p[0].grupa);
  return wgKraju(wynik, b => b[0][0].grupa);
}

const ileArt = (pozycje) => pozycje.reduce((n, p) => n + p.length, 0);
const rozwiniete = new Set();  // D66: rozwinięte wątki (spółka|wątek) – do zamknięcia okna
function blok(pozycje, widoczne = 3) {
  if (pozycje.length < 2) return wpis(pozycje[0]);
  const d = el('div', 'watek'), glowny = wpis(pozycje[0]);
  const meta = (glowny.querySelector(':scope > summary') || glowny).querySelector('.meta');
  meta.append(opisz(el('span', 'plak wat', `wątek: ${pozycje[0][0].watek}`), 'wątek'));  // D66: liczba artykułów w „Jeszcze N”
  d.append(glowny);
  const w = pozycje[0][0].watek;  // D85: bez analizy pojedynczych wątków
  d.append(...pozycje.slice(1, 1 + widoczne).map(wpis));
  const reszta = pozycje.slice(1 + widoczne);
  if (reszta.length) {
    const r = el('details', 'watek-reszta'), m = ileArt(reszta), k = `${strona?.ticker}|${w}`;
    r.open = rozwiniete.has(k);
    r.addEventListener('toggle', () => (r.open ? rozwiniete.add(k) : rozwiniete.delete(k)));
    r.append(el('summary', null, `Jeszcze ${m} ${liczebnik(m)} w tym wątku`), ...reszta.map(wpis));
    d.append(r);
  }
  return d;
}

// D36: rekomendacje analityków, D46: szum informacyjny, D43: artykuły nie o tej spółce (ocena AI) – zwinięte sekcje na końcu listy
function podziel(lista) {
  const rek = lista.filter(a => a.rekomendacja), reszta = lista.filter(a => !a.rekomendacja);
  const inny = (a) => a.dotyczy === 'inny' && !a.temat;  // artykuł z tematem (D40) z założenia nie wymienia spółki
  const inne = reszta.filter(inny), oSpolce = reszta.filter(a => !inny(a));
  return { rek, inne, szum: oSpolce.filter(a => a.waga === 'szum'), zwykle: oSpolce.filter(a => a.waga !== 'szum') };
}

function grupa(lista, plak, tytul, dopisek) {
  const g = el('details', 'grupa-rek'), sum = el('summary');
  sum.append(el('span', 'plak', plak), ' ', opisz(el('span', null, `${tytul} (${lista.length})`), tytul), ' ', el('span', 'pod', dopisek));
  g.append(sum, ...watkuj(lista).map(p => blok(p, 3)));
  return g;
}

const kilka = (x) => { const u = [...new Set(x)]; return `${u.slice(0, 3).join(', ')}${u.length > 3 ? ` i ${u.length - 3} inne` : ''}`; };

function grupy(rek, szum, inne) {
  const wynik = [];
  if (rek.length) wynik.push(grupa(rek, 'rekomendacje', 'Rekomendacje analityków',
    `· ${kilka(rek.map(a => a.wydawca))}${rek[0].czas ? ` · ostatnia ${ileTemu(rek[0].czas)} temu` : ''}`));
  if (szum.length) wynik.push(grupa(szum, 'szum', 'Szum informacyjny',
    `· ${kilka(szum.map(a => a.wydawca))}${szum[0].czas ? ` · ostatni ${ileTemu(szum[0].czas)} temu` : ''}`));
  if (inne.length) wynik.push(grupa(inne, 'inne', 'Nie o tej spółce', `· ${kilka(inne.map(a => a.kanal))}`));
  return wynik;
}

// D45: artykuły z portali branżowych (kanały „Branżowe: …” z bazy źródeł, D50) – grupa wyznaczona po źródle,
// otwarta, nad główną listą; brak portali albo artykułów to jawny stan
const zBranzy = (a) => a.kanal.startsWith('Branżowe');
// D47: pokrycie branżowe – artykuły z portali branżowych o spółce z 7 dni: dobre ≥ 5, słabe 1–4, brak 0
const PROG_POKRYCIA = 5;
const pokrycie = (d) => d.artykuly.filter(a => zBranzy(a) && (a.temat || a.dotyczy !== 'inny') && !a.rekomendacja
  && (!a.czas || Date.now() / 1000 - a.czas <= 7 * 86400)).length;

function sekcjaBranzowa(lista, d, widoczne, okres, s) {
  const box = el('div', 'branzowe'), h = el('h3');
  h.append(opisz(el('span', null, 'Z portali branżowych'), 'Z portali branżowych'), ' ');
  const kan = d.kanaly.filter(zBranzy), portali = kan.reduce((n, k) => n + (k.serwisy || 0), 0), n7 = pokrycie(d);
  if (s.rynek && !kan.length) return document.createDocumentFragment();  // D84: pary walut bez portali branżowych
  box.append(h);
  if (!kan.length) {
    h.append(el('span', 'stempel', `${s.portale?.auto || 'branża nieznana'} · 0 portali`));
    box.append(el('p', 'pod', s.portale?.nowa
      ? `Brak portali branżowych dla tej spółki: branża „${s.portale.branza}” nie ma jeszcze serwisów w bazie źródeł.`
      : 'Brak portali branżowych dla tej spółki: jej branża nie ma aktywnych serwisów w bazie źródeł.'), panelPortali(s, true));
    return box;
  }
  h.append(el('span', 'stempel', `${kan.map(k => k.kanal.slice('Branżowe: '.length)).join(', ')} · ${portali} ${portali === 1 ? 'portal' : 'portali'} · ${lista.length} ${liczebnik(lista.length)} ${okres}`));
  const slabe = !s.rynek && n7 < PROG_POKRYCIA;  // D109: pokrycie i szukanie portali dotyczą spółek
  if (slabe) h.append(opisz(el('span', `stan ${n7 ? 'slaby' : 'zly'}`, n7 ? 'pokrycie słabe' : 'pokrycie: brak artykułów z 7 dni'), 'Pokrycie branżowe'));
  const panel = slabe || s.portale?.kandydaci.length || s.portale?.w_toku ? [panelPortali(s, slabe)] : [];
  if (!lista.length) {
    box.append(el('p', 'pod', `Brak artykułów o ${s.rynek ? 'tej kryptowalucie' : 'spółce i jej tematach'} z portali branżowych ${okres}.`), ...panel);
    return box;
  }
  const pozycje = watkuj(lista);
  box.append(...pozycje.slice(0, widoczne).map(p => blok(p, 1)));
  const reszta = pozycje.slice(widoczne);
  if (reszta.length) {
    const r = el('details', 'watek-reszta'), m = ileArt(reszta);
    r.append(el('summary', null, `Jeszcze ${m} ${liczebnik(m)} z portali branżowych`), ...reszta.map(p => blok(p, 1)));
    box.append(r);
  }
  box.append(...panel);
  return box;
}

// ---------- D64: streszczenie raportu wynikowego (najnowszy sam, starsze na żądanie) i rozmowy o wynikach (ROIC.ai, D123) ----------
const NASTROJ = { optymistyczny: 'optymistyczny', neutralny: 'neutralny', ostrozny: 'ostrożny', brak: 'brak wypowiedzi zarządu' };

async function wczytajStreszczenia(s, zadanie = null) {
  ponow(s, 'stresz');
  try {
    const odp = zadanie ? await wyslij('/api/streszczenia', { ticker: s.ticker, ...zadanie }) : await fetch(`/api/streszczenia?ticker=${encodeURIComponent(s.ticker)}`);
    const d = await odp.json();
    if (!odp.ok) throw new Error(d.detail || `HTTP ${odp.status}`);
    s.stresz = d;
  } catch (e) {
    s.stresz = { ...(s.stresz || {}), bladZapytania: e.message };
  }
  if (s !== strona) return;
  if (s.ir) rysujRaporty(s);
  if (s.stresz.w_toku?.length) ponow(s, 'stresz', 5000, () => wczytajStreszczenia(s));
}

// wiersz raportu z przyciskiem „Streść” (starsze komunikaty o wynikach) i streszczeniami pod spodem
function wierszRaportu(s, r) {
  const d = s.stresz, wiersz = raportEl(r);
  if (!d?.streszczalne?.includes(r.url)) return [wiersz];
  const zapis = d.streszczenia[r.url] || {}, tok = (rodzaj) => d.w_toku.some(x => x.url === r.url && x.rodzaj === rodzaj);
  const blad = (rodzaj) => d.bledy.find(x => x.url === r.url && x.rodzaj === rodzaj)?.blad;
  const zlec = (rodzaj) => { d.w_toku.push({ url: r.url, rodzaj }); rysujRaporty(s); wczytajStreszczenia(s, { url: r.url, rodzaj }); };
  const najnowszy = d.streszczalne[0] === r.url, bloki = [];
  const serwisRozmowy = zapis.rozmowa?.wynik.serwis || 'Bigdata.com'; // zapisy sprzed D123 nie mają pola serwis
  if (!zapis.raport && !tok('raport') && (!najnowszy || blad('raport')) && !d.blad) {
    const b = opisz(przycisk('Streść', 'btn maly'), 'Streść');
    b.addEventListener('click', () => zlec('raport'));
    wiersz.append(b);
  }
  if (zapis.raport) {
    const rozmowaMozliwa = d.rozmowa && !tok('rozmowa') && (!zapis.rozmowa || !zapis.rozmowa.wynik.znaleziono);
    let przyc = null;
    if (rozmowaMozliwa) {
      przyc = opisz(przycisk('Streść rozmowę o wynikach', 'btn'), 'Streść rozmowę o wynikach');
      if (d.blad_rozmowy) { przyc.disabled = true; przyc.title = `Claude albo ROIC.ai ${d.blad_rozmowy}`; }
      else przyc.addEventListener('click', () => zlec('rozmowa'));
    }
    const dok = zapis.raport.wynik.dokumenty || [];
    const zrodlo = r.zrodlo === 'SEC EDGAR'
      ? `Z ${dok.length > 1 ? 'załączników' : 'załącznika'} ${dok.map(n => (r.zalaczniki || []).find(z => z.url.endsWith(`/${n}`))?.typ || n).join(' i ')} (SEC EDGAR).`
      : `Z komunikatu ${r.typ} na Bankier.pl.`;
    bloki.push(streszczenieEl(zapis.raport, { tytul: 'Streszczenie raportu', zrodlo, przyc }));
  } else if (tok('raport')) bloki.push(stanStreszczenia('Streszczenie raportu', el('p', 'pod', 'Streszczanie komunikatu o wynikach… zwykle kilkanaście sekund.')));
  else if (blad('raport')) bloki.push(stanStreszczenia('Streszczenie raportu', el('p', 'kom blad', `Brak streszczenia: ${blad('raport')}.`)));
  else if (najnowszy && d.blad) bloki.push(stanStreszczenia('Streszczenie raportu', el('p', 'kom', 'Streszczenia wymagają Claude – wyłączone w Ustawieniach. Lista raportów działa bez AI.')));
  if (tok('rozmowa')) bloki.push(stanStreszczenia('Rozmowa o wynikach', el('p', 'pod', 'Pobieranie zapisu rozmowy z ROIC.ai i streszczanie… zwykle poniżej minuty.'), true));
  else if (blad('rozmowa')) bloki.push(stanStreszczenia('Rozmowa o wynikach', el('p', 'kom blad', `Brak streszczenia rozmowy: ${blad('rozmowa')}.`), true));
  else if (zapis.rozmowa?.wynik.znaleziono) {
    bloki.push(streszczenieEl(zapis.rozmowa, { tytul: 'Rozmowa o wynikach', rozmowa: true,
      zrodlo: `Z zapisu rozmowy w ${serwisRozmowy}${zapis.rozmowa.wynik.zrodlo ? `: ${zapis.rozmowa.wynik.zrodlo}` : ''}.` }));
  } else if (zapis.rozmowa) {
    bloki.push(stanStreszczenia('Rozmowa o wynikach', el('p', 'pod', `Brak zapisu rozmowy o wynikach za ten okres w ${serwisRozmowy}.`), true, `sprawdzono ${godzina(zapis.rozmowa.czas)}`));
  }
  return [wiersz, ...bloki];
}

// ramka streszczenia; zwinięcie kliknięciem w tytuł, zapamiętane osobno dla raportu i rozmowy
function ramkaStreszczenia(tytul, rozmowa, stempel) {
  const b = el('details', `stresz${rozmowa ? ' rozmowa' : ''}`), sum = el('summary'), h = el('h3'), klucz = `zwin${rozmowa ? 'Rozmowe' : 'Stresz'}`;
  h.append(opisz(el('span', null, tytul), tytul));
  if (stempel) h.append(el('span', 'stempel', stempel));
  sum.append(h);
  b.append(sum);
  b.open = !pamiec.wczytaj(klucz, false);
  b.addEventListener('toggle', () => pamiec.zapisz(klucz, !b.open));
  return b;
}

const stanStreszczenia = (tytul, tresc, rozmowa = false, stempel = null) => { const b = ramkaStreszczenia(tytul, rozmowa, stempel); b.append(tresc); return b; };

function streszczenieEl(z, { tytul, zrodlo, rozmowa = false, przyc = null }) {
  const w = z.wynik, b = ramkaStreszczenia(tytul, rozmowa, `streszczono ${godzina(z.czas)}`);
  const sek = (t) => el('span', 'sek', t), lista = (xs) => { const u = el('ul'); u.append(...xs.map(x => el('li', null, x))); return u; };
  if (w.wyniki?.length) {
    const t = el('table', 'tab-eps'), g = el('tr');
    g.append(el('th', null, 'Wynik'), el('th', null, 'Wartość'), el('th', null, 'Zmiana r/r'));
    t.append(g);
    for (const x of w.wyniki) {
      const r = el('tr');
      r.append(el('td', null, x.nazwa), el('td', null, x.wartosc), el('td', x.zmiana_rr ? null : 'bd', x.zmiana_rr || '–'));
      t.append(r);
    }
    b.append(sek('Najważniejsze liczby'), t);
  }
  b.append(sek('Prognoza'), w.prognoza ? el('p', null, w.prognoza) : el('p', 'bd', rozmowa ? 'Zarząd nie podał prognozy w rozmowie.' : 'Raport nie zawiera prognozy.'));
  const n = el('div', 'nastroj'), nastroj = NASTROJ[w.nastroj] ? w.nastroj : 'brak';
  n.append(el('span', `plak ${nastroj}`, NASTROJ[nastroj]));
  if (w.nastroj_powod) n.append(el('span', null, w.nastroj_powod));
  b.append(opisz(sek('Nastrój zarządu'), 'Nastrój zarządu'), n);
  if (w.najwazniejsze?.length) b.append(sek('Najważniejsze'), lista(w.najwazniejsze));
  if (w.ryzyka?.length) b.append(sek('Ryzyka'), lista(w.ryzyka));
  const dol = el('div', 'dol');
  dol.append(el('span', null, zrodlo));
  if (przyc) dol.append(przyc);
  b.append(dol);
  return b;
}
