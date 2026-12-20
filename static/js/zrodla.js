// Skaner giełdowy – Portale branżowe i baza źródeł z pokryciem portfela.
// Dane z sieci trafiają do DOM wyłącznie jako tekst (textContent), nigdy jako HTML.
'use strict';

// ---------- D55: szukanie portali branżowych – w danych i przez model AI z siecią; kontrola w kodzie, decyzja użytkownika ----------

async function wczytajPortale(s) {
  s.portaleLaduja = true;
  try { s.portale = await pobierzJSON(`/api/portale?ticker=${encodeURIComponent(s.ticker)}`); }
  catch (e) { s.portale = { blad: e.message, kandydaci: [], szukania: {} }; }
  s.portaleLaduja = false;
  if (s !== strona) return;
  if (s.wiad) { rysujNajnowsze(s); rysujWiadomosci(s); }
  if (s.portale.w_toku) ponow(s, 'portale', 4000, () => wczytajPortale(s));
}

const rodzinaPortali = () => (window.MODELE?.portale || 'AI').replace(/^Claude /, '');  // np. „Sonnet”
const SPOSOBY = { dane: () => 'w danych', siec: () => `${rodzinaPortali()} z sieci` };
function panelPortali(s, przyciski) {
  const p = s.portale, box = el('div');
  if (!p) { box.append(el('p', 'pod', 'Wczytywanie szukania portali…')); return box; }
  if (p.blad) { box.append(el('p', 'pod', `Szukanie portali niedostępne: ${p.blad}`)); return box; }
  if (przyciski || p.w_toku) {
    const pas = el('div', 'szukanie-portali');
    for (const [id, tekst] of [['dane', 'Szukaj w danych'], ['siec', `Szukaj w sieci (${rodzinaPortali()})`]]) {
      const b = opisz(przycisk(tekst, `btn maly${id === 'dane' ? ' gl' : ''}`), id === 'dane' ? tekst : 'Szukaj w sieci');
      b.disabled = Boolean(p.w_toku);
      b.addEventListener('click', async () => {
        const odp = await wyslij('/api/portale/szukaj', { ticker: s.ticker, sposob: id });
        if (odp.ok) { p.w_toku = id; wczytajPortale(s); }
      });
      pas.append(b);
    }
    const ost = Object.values(p.szukania).sort((a, b) => b.czas - a.czas)[0];
    pas.append(el('span', 'pod', p.w_toku ? (p.w_toku === 'siec' ? `${rodzinaPortali()} szuka w sieci… (do kilku minut)` : 'Szukanie w zebranych artykułach…')
      : p.nowa ? `Zatwierdzony portal z branży „${p.branza}” założy ją w bazie – trafi też do innych spółek z tej branży.`
      : ost ? `ostatnie szukanie: ${SPOSOBY[ost.sposob]()} ${dzien(ost.czas)} ${godzina(ost.czas)}${ost.blad ? ` – błąd: ${ost.blad}` : ` – kandydatów: ${ost.ile}`}`
      : 'ostatnie szukanie: nigdy'));
    box.append(pas);
  }
  if (p.kandydaci.length) box.append(tabelaKandydatow(p.kandydaci, false, async () => { await wczytajPortale(s); wczytajWiadomosci(s, true); }));
  return box;
}

function kontrolaKandydata(k) {
  const td = el('td');
  if (k.blad) { td.append(el('span', 'stan zly', k.blad)); return td; }
  td.append(`${k.kanal === k.strona ? 'bez RSS – artykuły czytane ze strony' : 'RSS działa'} · robots.txt ${k.robots === 'tak' ? 'pozwala' : k.robots} · ostatni wpis ${k.najnowszy ? ileTemu(k.najnowszy) + ' temu' : '–'} · `,
    el('span', k.trafienia ? null : 'stan slaby', `nazwa spółki lub tematy w ${k.trafienia} z ${k.ile} wpisów`));
  return td;
}

function tabelaKandydatow(lista, zSpolka, poDecyzji) {
  const gotowy = (k) => !k.blad && k.kanal;
  const gotowi = lista.filter(gotowy).sort((a, b) => (b.trafienia || 0) - (a.trafienia || 0) || (b.najnowszy || 0) - (a.najnowszy || 0));
  const reszta = lista.filter(k => !gotowy(k));
  const box = el('div', 'kandydaci-portali');
  const t = tabelaKand(gotowi.length ? gotowi : reszta, zSpolka, poDecyzji);
  box.append(t);
  if (gotowi.length && reszta.length) {
    const z = el('details', 'nieuzyteczne');
    z.append(el('summary', null, `Bez kanału RSS, z zakazem robots.txt albo z błędem (${reszta.length}) – skaner ich nie przeczyta`),
      tabelaKand(reszta, zSpolka, poDecyzji, false));
    box.append(z);
  }
  if (!zSpolka) opisz(t.querySelector('th'), 'Kandydaci do zatwierdzenia');  // w sekcji spółki tabela nie ma tytułu: dymek na nagłówku „Serwis”
  return box;
}

function tabelaKand(lista, zSpolka, poDecyzji, naglowek = true) {
  const t = el('table', 'tab-eps tekst kandydaci'), gl = el('tr');
  for (const x of ['Serwis', ...(zSpolka ? ['Dla spółki'] : []), 'Opis', 'Kontrola', '']) gl.append(el('th', null, x));
  const thead = el('thead'), tbody = el('tbody');
  thead.append(gl);
  for (const k of lista) {
    const tr = el('tr'), nazwa = el('td'), akcje = el('td');
    if (/^https?:\/\//.test(k.strona)) {
      const a = el('a', null, `${k.nazwa} ↗`);
      a.href = k.strona; a.target = '_blank'; a.rel = 'noopener noreferrer';
      nazwa.append(a);
    } else nazwa.append(k.nazwa);
    for (const [tekst, dodaj] of [['Dodaj do bazy', true], ['Odrzuć', false]]) {
      if (dodaj && (k.blad || !k.kanal)) continue;
      const b = przycisk(tekst, `btn maly${dodaj ? ' gl' : ''}`);
      b.addEventListener('click', async () => {
        b.disabled = true;
        const odp = await wyslij('/api/portale/decyzja', { id: k.id, dodaj });
        if (!odp.ok) { b.disabled = false; b.title = (await odp.json()).detail; return; }
        poDecyzji();
      });
      akcje.append(b, ' ');
    }
    const dla = el('td', 'dla');
    if (zSpolka) {
      dla.append(el('b', null, k.ticker), ` · ${k.branza}`);
      dla.addEventListener('mouseenter', () => { dla.title = dla.scrollWidth > dla.clientWidth ? dla.textContent : ''; });
    }
    const opis = el('td');  // D110: sekcja, do której trafi serwis; w Bazie źródeł stoi w kolumnie „Dla spółki”
    opis.append(...(zSpolka ? [] : [el('b', null, k.branza), ' · ']), k.skad.replace(/^[^:]* z sieci: /, ''));
    tr.append(nazwa, ...(zSpolka ? [dla] : []), opis, kontrolaKandydata(k), akcje);
    tbody.append(tr);
  }
  t.append(...(naglowek ? [thead] : []), tbody);
  return t;
}

// D87: pobranie artykułów od razu (z portali branżowych i pozostałych kanałów), jak „Odśwież kursy” w menu
async function odswiezArtykuly(s) {
  s.odswiezaWiad = true;
  s.bladOdswiezania = null;
  rysujWiadomosci(s);
  await wczytajWiadomosci(s, true, true);
  s.odswiezaWiad = false;
  if (s === strona) { rysujWiadomosci(s); rysujNajnowsze(s); }
}

function rysujWiadomosci(s) {
  const d = s.wiad, f = s.filtr, teraz = Date.now() / 1000;
  const h = el('h2', null, 'Wiadomości ');
  h.append(el('span', 'stempel', s.odswiezaWiad ? 'pobieranie artykułów…' : `pobrano ${godzina(d.pobrano)}`));
  if (s.bladOdswiezania) h.append(el('span', 'stempel stary', `odświeżenie nieudane: ${s.bladOdswiezania}`));
  else if (teraz - d.pobrano > PROG_WIADOMOSCI) h.append(el('span', 'stempel stary', 'NIEAKTUALNE · ponad 1 godz. od pobrania'));
  const t = d.ai;
  // D63: przełącznik widoku; widok Artykuły – kanały, „Szukaj szerzej”, filtry i lista jak dotąd
  if (s.rynek && s.widokWiad === 'podsumowania') s.widokWiad = 'wydarzenia';
  const widoki = [['wydarzenia', 'Wydarzenia'], ['artykuly', 'Artykuły'], ...(s.rynek ? [] : [['podsumowania', 'Podsumowania']])];
  const widok = el('div', 'widok'), przel = grupaPrzyciskow('Widok wiadomości', widoki, s.widokWiad,
    (id) => { s.widokWiad = id; pamiec.zapisz('widokWiad', id); rysujWiadomosci(s); });
  przel.oznacz(s.widokWiad);
  widok.append(przel, pasekAnalizy(d, f.okres ? +f.okres : 365));  // D96: okres z filtra „Okres publikacji” w widoku Artykuły
  if (t) h.append(opisz(el('span', t.blad ? 'stempel stary' : 'stempel',
    t.blad ? `AI niedostępne – tytuły w oryginale, bez oceny: ${t.blad}` : `tłumaczenie AI${t.czeka ? ` · ${t.czeka} w kolejce` : t.watki ? ' · układanie wątków' : ''}`), 'Tłumaczenie tytułów'));
  const odsw = opisz(przycisk('Odśwież artykuły', 'odswiez zloty'), 'Odśwież artykuły');
  odsw.disabled = Boolean(s.odswiezaWiad);
  odsw.addEventListener('click', () => odswiezArtykuly(s));
  h.append(odsw);
  if (s.widokWiad === 'wydarzenia') {
    s.panelWiad.replaceChildren(h, widok, ...widokWydarzen(s));
    return;
  }
  if (s.widokWiad === 'podsumowania') {
    s.panelWiad.replaceChildren(h, widok, ...widokPodsumowan(s));
    return;
  }
  // stan kanałów zwinięty (zadanie 7): w podsumowaniu liczba wpisów i każdy kanał wyłączony albo bez danych
  const kan = el('details', 'kanaly'), sum = el('summary'), wyl = d.kanaly.filter(k => k.blad === 'wyłączone w Ustawieniach').length;
  const bez = d.kanaly.filter(k => k.blad && k.blad !== 'wyłączone w Ustawieniach').length, wpisy = d.kanaly.reduce((n, k) => n + (k.blad ? 0 : k.ile), 0);
  sum.append(el('b', null, `Kanały: ${d.kanaly.length}`), ` · ${wpisy} ${odmiana(wpisy, 'wpis', 'wpisy', 'wpisów')}`);
  if (wyl) sum.append(' · ', el('span', 'zly', `${wyl} ${odmiana(wyl, 'wyłączony', 'wyłączone', 'wyłączonych')}`));
  if (bez) sum.append(' · ', el('span', 'zly', `${bez} bez danych`));
  kan.open = Boolean(s.kanalyOtwarte);
  kan.addEventListener('toggle', () => { s.kanalyOtwarte = kan.open; });
  kan.append(sum, el('p', 'pod', d.kanaly.map(k => (k.blad === 'wyłączone w Ustawieniach' ? `${k.kanal}: ${k.blad}` : k.blad ? `${k.kanal}: brak danych (${k.blad})` : `${k.kanal} ${k.ile}`)).join(' · ')));
  // na żądanie (D38): serwisy, których skaner nie może czytać automatycznie – do sprawdzenia ręcznie w przeglądarce
  const szerzej = opisz(przycisk(s.szerzej ? 'Ukryj wyszukiwanie ręczne' : 'Szukaj szerzej', 'btn'), 'Szukaj szerzej');
  szerzej.setAttribute('aria-expanded', String(!!s.szerzej));
  szerzej.addEventListener('click', () => { if (s.szerzej) { s.szerzej = null; rysujWiadomosci(s); } else wczytajSzerzej(s); });
  const pSzerzej = el('p', 'szerzej');
  pSzerzej.append(szerzej);
  const recznie = s.szerzej ? [panelSzerzej(s.szerzej)] : [];
  if (s.rynek) pSzerzej.hidden = true;  // ręczne serwisy branżowe dotyczą spółek
  // filtry
  const pas = el('div', 'wykres-narz');
  const okresy = grupaPrzyciskow('Okres publikacji', [['1', '24 godz.'], ['3', '3 dni'], ['7', '7 dni'], ['', 'Wszystkie']], f.okres,
    (id) => { f.okres = id; f.ile = 50; rysujWiadomosci(s); });
  okresy.oznacz(f.okres);
  const typy = grupaPrzyciskow('Typ według wydawcy', [['', 'Wszystkie'], ['wiadomość', 'Wiadomości'], ['komunikat', 'Komunikaty'], ['opinia', 'Opinie']], f.typ,
    (id) => { f.typ = id; f.ile = 50; rysujWiadomosci(s); });
  typy.oznacz(f.typ);
  const wyd = el('select', 'odswiez');
  wyd.setAttribute('aria-label', 'Wydawca');
  const liczby = {};
  for (const a of d.artykuly) liczby[a.wydawca] = (liczby[a.wydawca] || 0) + 1;
  wyd.append(new Option('Wszyscy wydawcy', ''), ...Object.entries(liczby).sort((a, b) => b[1] - a[1]).map(([w, n]) => new Option(`${w} (${n})`, w)));
  wyd.value = f.wydawca;
  wyd.addEventListener('change', () => { f.wydawca = wyd.value; f.ile = 50; rysujWiadomosci(s); });
  const zakres = grupaPrzyciskow('Zakres wiadomości', [['', 'Wszystkie'], ['spolka', 'O spółce'], ['branza', 'Branża i technologie']], f.zakres,
    (id) => { f.zakres = id; f.ile = 50; rysujWiadomosci(s); });
  zakres.oznacz(f.zakres);
  pas.append(...(s.rynek ? [] : [zakres]), okresy, typy, wyd);
  // artykuły bez daty (np. kanał z błędną strefą czasową) zostają w każdym okresie, na końcu listy, z opisem „bez daty”
  const lista = d.artykuly.filter(a => (!f.okres || !a.czas || teraz - a.czas <= +f.okres * 86400)
    && (!f.typ || a.typ === f.typ) && (!f.wydawca || a.wydawca === f.wydawca)
    && (!f.zakres || (f.zakres === 'branza') === Boolean(a.temat)));
  const { rek, szum, inne, zwykle } = podziel(lista);
  const branz = zwykle.filter(zBranzy), pozycje = watkuj(zwykle.filter(a => !zBranzy(a)));
  const elementy = [sekcjaBranzowa(branz, d, 5, 'dla wybranych filtrów', s),
    el('h3', 'lista-tyt', 'Pozostałe wiadomości'),
    ...pozycje.slice(0, f.ile).map(p => blok(p, 0)), ...grupy(rek, szum, inne)];  // D66: wątki zwinięte
  if (!lista.length) elementy.push(el('p', 'pod', 'Brak artykułów dla wybranych filtrów.'));
  const licz = el('p', 'pod', `${lista.length} z ${d.artykuly.length} artykułów (po usunięciu powtórzeń)${pozycje.length < zwykle.length ? `, artykuły o tym samym zdarzeniu i wątku zgrupowane przez AI` : ''}.${inne.length ? ` ${inne.length} według AI nie o tej spółce.` : ''}`);
  const reszta = [];
  if (pozycje.length > f.ile) {
    const b = przycisk(`Pokaż kolejne (${pozycje.length - f.ile})`, 'btn');
    b.style.marginTop = '12px';
    b.addEventListener('click', () => { f.ile += 50; rysujWiadomosci(s); });
    reszta.push(b);
  }
  s.panelWiad.replaceChildren(h, widok, kan, pSzerzej, ...recznie, pas, licz, ...elementy, ...reszta);
}

// ---------- baza źródeł (D50): serwisy branżowe, cotygodniowa kontrola, archiwum ----------

const dzien = (sek) => new Date(sek * 1000).toLocaleDateString('pl-PL', { day: '2-digit', month: '2-digit', year: 'numeric' });
const strona_ = (adres) => { try { return new URL(adres).origin; } catch { return adres; } };

function stanSerwisu(x, k) {
  if (!x.kontrola) return ['jeszcze nie sprawdzony', ''];
  if (x.blad) return [`${x.nieudane} z ${k.nieudane_do_archiwum} nieudanych kontroli z rzędu (${x.blad})`, 'stan slaby'];
  const cisza = x.ostatni_wpis ? Math.floor((Date.now() / 1000 - x.ostatni_wpis) / 86400) : null;
  if (cisza != null && cisza > 30) return [`brak nowych wpisów od ${cisza} dni`, 'stan slaby'];
  return ['działa', 'stan dobry'];
}

function serwisEl(x, dopisek, akcja) {
  const d = el('div', 'art'), meta = el('div', 'meta');
  meta.append(el('span', null, x.branze.join(', ')), el('span', null, dopisek));
  if (akcja) meta.append(akcja);
  d.append(linkZewn(`${x.nazwa} ↗`, strona_(x.adres)), el('span', 'czas', x.stan_od ? `od ${dzien(x.stan_od)}` : ''), meta);
  return d;
}

const filtrZrodel = { szukaj: '', branza: '', stan: '', sort: 'branza', kier: 1 };
const KOLUMNY_ZRODEL = [['nazwa', 'Serwis'], ['branza', 'Branże'], ['wpis', 'Ostatni wpis'], ['portfel', 'Artykuły, 7 dni'], ['opis', 'Opis'], ['stan', 'Stan']];
let pokrycieZrodel = null;  // D47: wynik /api/pokrycie dla widoku Baza źródeł
const STANY_ZRODEL = { dobry: 'działa', slaby: 'z problemem', nowy: 'jeszcze nie sprawdzony' };
const rodzajStanu = (klasa) => (klasa.includes('dobry') ? 'dobry' : klasa.includes('slaby') ? 'slaby' : 'nowy');

function tabelaZrodel(akt, k, cel) {
  const f = filtrZrodel, fraza = f.szukaj.trim().toLocaleLowerCase('pl');
  const wiersze = akt.map(x => ({ x, stan: stanSerwisu(x, k) })).filter(({ x, stan }) =>
    (!fraza || x.nazwa.toLocaleLowerCase('pl').includes(fraza)) && (!f.branza || x.branze.includes(f.branza))
    && (!f.stan || rodzajStanu(stan[1]) === f.stan));
  const klucz = {
    nazwa: ({ x }) => x.nazwa, branza: ({ x }) => x.branze.join(', '), opis: ({ x }) => x.opis || '',
    wpis: ({ x }) => -(x.ostatni_wpis || 0), portfel: ({ x }) => -(pokrycieZrodel?.serwisy[x.nazwa] || 0), stan: ({ stan }) => `${rodzajStanu(stan[1]) === 'dobry' ? 1 : 0}${stan[0]}`,
  }[f.sort];
  const por = (a, b) => { const p = klucz(a), q = klucz(b); return typeof p === 'number' ? p - q : p.localeCompare(q, 'pl'); };
  wiersze.sort((a, b) => f.kier * por(a, b) || a.x.nazwa.localeCompare(b.x.nazwa, 'pl'));
  const t = el('table', 'tab-eps tekst tab-zrodel'), gl = el('tr');
  for (const [id, nazwa] of KOLUMNY_ZRODEL) {
    const th = el('th'), b = przycisk(`${nazwa}${f.sort === id ? (f.kier > 0 ? ' ▲' : ' ▼') : ''}`, 'sortuj');
    if (f.sort === id) th.setAttribute('aria-sort', f.kier > 0 ? 'ascending' : 'descending');
    b.addEventListener('click', () => { f.kier = f.sort === id ? -f.kier : 1; f.sort = id; tabelaZrodel(akt, k, cel); cel.querySelector(`th[aria-sort] button`)?.focus(); });
    th.append(opisz(b, id === 'portfel' ? 'Artykuły dla portfela' : 'Sortowanie źródeł'));
    gl.append(th);
  }
  t.append(gl);
  for (const { x, stan: [tekst, klasa] } of wiersze) {
    const tr = el('tr');
    // jeden wiersz na serwis: branże i opis ucięte wielokropkiem; dymek z pełnym tekstem tylko w komórce uciętej
    const komorki = [[linkZewn(`${x.nazwa} ↗`, strona_(x.adres)), 'utnij waski'], [x.branze.join(', '), 'utnij waski'],
      [x.ostatni_wpis ? `${ileTemu(x.ostatni_wpis)} temu` : '–'],
      [pokrycieZrodel?.czas ? String(pokrycieZrodel.serwisy[x.nazwa] || 0) : '…', 'liczba'], [x.opis || '–', 'utnij reszta'], [el('span', klasa, tekst), 'utnij waski']];
    for (const [tresc, klasaTd] of komorki) {
      const td = el('td', klasaTd);
      td.append(tresc);
      if (klasaTd?.startsWith('utnij')) td.addEventListener('mouseenter', () => { td.title = td.scrollWidth > td.clientWidth ? td.textContent : ''; });
      tr.append(td);
    }
    t.append(tr);
  }
  cel.replaceChildren(t, ...(wiersze.length ? [] : [el('p', 'pod', 'Żaden serwis nie pasuje do filtrów.')]),
    el('p', 'pod', `${wiersze.length} z ${akt.length} serwisów`));
}

async function wczytajZrodla() {
  const m = document.getElementById('glowna');
  m.replaceChildren(el('p', 'kom', 'Wczytywanie bazy źródeł…'));
  let d;
  try { d = await pobierzJSON('/api/zrodla'); } catch (e) {
    if (widokZrodel()) m.replaceChildren(el('p', 'kom blad', `Brak danych o bazie źródeł: ${e.message}`));
    return;
  }
  if (!widokZrodel()) return;
  const k = d.kontrola, w = el('div', 'baza-zrodel');
  const akt = d.serwisy.filter(x => x.stan === 'aktywny' && !x.platny);
  const platne = d.serwisy.filter(x => x.platny), archiwum = d.serwisy.filter(x => x.stan === 'archiwum' && !x.platny);
  w.append(el('h1', null, 'Baza źródeł'), el('p', 'pod', `Serwisy branżowe, z których skaner czyta wiadomości dla spółek z portfela i wyszukanych. `
    + `Kontrola co ${k.co_ile_dni} dni, w tle – ostatnia: ${k.ostatnia ? `${dzien(k.ostatnia)} ${godzina(k.ostatnia)}` : 'jeszcze nie było (pierwsza ok. 2 min po starcie aplikacji)'}. `
    + `Serwis po ${k.nieudane_do_archiwum} nieudanych kontrolach z rzędu albo bez nowych wpisów od ${k.cisza_do_archiwum_dni} dni trafia do archiwum.`));
  if (d.kandydaci.length) {  // D55
    const ks = el('section');
    ks.append(naglowekSekcji(`Kandydaci do zatwierdzenia (${d.kandydaci.length})`, null, null, 'Kandydaci do zatwierdzenia'),
      tabelaKandydatow(d.kandydaci, true, () => wczytajZrodla()));
    w.append(ks);
  }
  const sekP = el('section'), celP = el('div');
  sekP.append(naglowekSekcji('Pokrycie branżowe spółek', null, null, 'Pokrycie branżowe spółek'), celP);
  w.append(sekP);
  const sek = el('section'), f = filtrZrodel, cel = el('div');
  sek.append(naglowekSekcji(`Aktywne źródła (${akt.length})`, k.ostatnia ? `kontrola ${dzien(k.ostatnia)}` : null, null, 'Aktywne źródła'));
  // filtry: nazwa serwisu, branża, stan kontroli
  const pas = el('div', 'filtry-zrodel'), szukaj = el('input'), branza = el('select'), stanSel = el('select');
  szukaj.type = 'search';
  szukaj.placeholder = 'Szukaj serwisu';
  szukaj.setAttribute('aria-label', 'Szukaj serwisu po nazwie');
  szukaj.value = f.szukaj;
  szukaj.addEventListener('input', () => { f.szukaj = szukaj.value; tabelaZrodel(akt, k, cel); });
  branza.setAttribute('aria-label', 'Branża');
  const branze = [...new Set(akt.flatMap(x => x.branze))].sort((a, b) => a.localeCompare(b, 'pl'));
  branza.append(new Option('Wszystkie branże', ''), ...branze.map(b => new Option(`${b} (${akt.filter(x => x.branze.includes(b)).length})`, b)));
  branza.value = branze.includes(f.branza) ? f.branza : (f.branza = '');
  branza.addEventListener('change', () => { f.branza = branza.value; tabelaZrodel(akt, k, cel); });
  stanSel.setAttribute('aria-label', 'Stan kontroli');
  stanSel.append(new Option('Każdy stan', ''), ...Object.entries(STANY_ZRODEL).map(([id, n]) => new Option(n, id)));
  stanSel.value = f.stan;
  stanSel.addEventListener('change', () => { f.stan = stanSel.value; tabelaZrodel(akt, k, cel); });
  pas.setAttribute('role', 'group');
  pas.setAttribute('aria-label', 'Filtry źródeł');
  pas.append(szukaj, branza, stanSel);
  opisz(pas, 'Filtry źródeł');
  sek.append(pas, cel);
  tabelaZrodel(akt, k, cel);
  w.append(sek);
  if (platne.length) {
    const g = el('details', 'grupa-rek'), s = el('summary');
    s.append(el('span', 'plak', 'płatne'), ' ', opisz(el('span', null, `Pominięte – płatne (${platne.length})`), 'Pominięte – płatne'), ' ', el('span', 'pod', '· nie trafiają na listę wiadomości ani do analizy treści'));
    g.append(s, ...platne.map(x => serwisEl(x, x.powod || 'treść płatna')));
    w.append(g);
  }
  const g = el('details', 'grupa-rek'), s = el('summary');
  s.append(el('span', 'plak', 'archiwum'), ' ', opisz(el('span', null, `Archiwum (${archiwum.length})`), 'Archiwum źródeł'), ' ', el('span', 'pod', archiwum.length ? '· do przywrócenia' : '· puste'));
  g.append(s, ...archiwum.map(x => {
    const b = przycisk('Przywróć', 'btn maly');
    b.addEventListener('click', async () => {
      b.disabled = true;
      const odp = await wyslij('/api/zrodla/przywroc', { id: x.id });
      if (odp.ok) wczytajZrodla(); else { b.disabled = false; b.textContent = `Nie udało się (HTTP ${odp.status})`; }
    });
    return serwisEl(x, x.powod, b);
  }));
  w.append(g);
  m.replaceChildren(w);
  wczytajPokrycie(celP, () => tabelaZrodel(akt, k, cel));
}

// D47: pokrycie branżowe wszystkich spółek z portfela; liczone na serwerze w tle, odświeżane co 4 s w trakcie
let pokrycieZegar = null, pokryciePokazWszystkie = false;
async function wczytajPokrycie(cel, poWczytaniu, szukanePrzed = {}) {
  clearTimeout(pokrycieZegar);
  let d;
  try { d = await pobierzJSON('/api/pokrycie'); } catch (e) {
    cel.replaceChildren(el('p', 'kom blad', `Brak danych o pokryciu: ${e.message}`));
    return;
  }
  if (!widokZrodel() || !cel.isConnected) return;
  // koniec szukania portali dla którejś spółki: nowi kandydaci – cała Baza źródeł od nowa
  if (Object.keys(szukanePrzed).some(t => !d.szukane[t])) { wczytajZrodla(); return; }
  pokrycieZrodel = d;
  rysujPokrycie(cel, d, poWczytaniu);
  poWczytaniu();
  if (d.w_toku || Object.keys(d.szukane).length) pokrycieZegar = setTimeout(() => wczytajPokrycie(cel, poWczytaniu, d.szukane), 4000);
}

function rysujPokrycie(cel, d, poWczytaniu) {
  if (!d.czas) {
    cel.replaceChildren(el('p', d.blad ? 'kom blad' : 'kom', d.blad ? `Brak danych o pokryciu: ${d.blad}` : 'Liczenie pokrycia (do minuty)…'));
    return;
  }
  const h = cel.closest('section').querySelector('h2');
  h.querySelector('.stempel')?.remove();
  h.append(el('span', 'stempel', `artykuły z 7 dni · ${godzina(d.czas)}${d.w_toku ? ' · odświeżanie…' : ''}`));
  const spolki = [...d.spolki].sort((a, b) => a.artykuly - b.artykuly || a.ticker.localeCompare(b.ticker));
  const dobre = spolki.filter(x => x.artykuly >= PROG_POKRYCIA).length;
  const t = el('table', 'tab-eps tekst tab-pokrycia'), gl = el('tr');
  for (const x of ['Spółka', 'Branże', 'Portale', 'Artykuły', 'Pokrycie', '']) gl.append(el('th', null, x));
  t.append(gl);
  for (const x of spolki) {
    if (x.artykuly >= PROG_POKRYCIA && !pokryciePokazWszystkie) continue;
    const spolka = przycisk('', 'lnk');
    spolka.append(el('b', null, x.ticker.replace(/\.(US|PL|FR|UK)$/, '')), ' ', el('span', 'n', x.nazwa));
    spolka.addEventListener('click', () => { location.hash = encodeURIComponent(x.ticker); });
    const stanTd = el('td');
    stanTd.append(el('span', `stan ${x.artykuly >= PROG_POKRYCIA ? 'dobry' : x.artykuly ? 'slaby' : 'zly'}`,
      x.artykuly >= PROG_POKRYCIA ? 'dobre' : x.artykuly ? 'słabe' : 'brak artykułów'));
    if (x.bledy.length) stanTd.append(el('span', 'pod', ` · ${x.bledy.length} ${x.bledy.length === 1 ? 'serwis' : 'serwisy'} bez danych`));
    const akcje = el('td');
    const szuka = d.szukane[x.ticker];
    if (szuka) akcje.append(el('span', 'pod', szuka === 'siec' ? `${rodzinaPortali()} szuka w sieci…` : 'szukanie w danych…'));
    else if (x.artykuly < PROG_POKRYCIA) {
      for (const [id, tekst] of [['dane', 'Szukaj w danych'], ['siec', `Szukaj w sieci (${rodzinaPortali()})`]]) {
        const b = opisz(przycisk(tekst, 'btn maly'), id === 'dane' ? tekst : 'Szukaj w sieci');
        b.addEventListener('click', async () => {
          b.disabled = true;
          const odp = await wyslij('/api/portale/szukaj', { ticker: x.ticker, sposob: id });
          if (!odp.ok) { b.disabled = false; b.title = (await odp.json()).detail; return; }
          wczytajPokrycie(cel, poWczytaniu, { ...d.szukane, [x.ticker]: id });
        });
        akcje.append(b, ' ');
      }
    }
    const tr = el('tr'), td0 = el('td');
    td0.append(spolka);
    tr.append(td0, el('td', null, x.branze.join(', ') || '–'), el('td', 'liczba', String(x.portale)),
      el('td', 'liczba', String(x.artykuly)), stanTd, akcje);
    t.append(tr);
  }
  const reszta = przycisk(pokryciePokazWszystkie ? 'Ukryj spółki z dobrym pokryciem' : `Pokaż spółki z dobrym pokryciem (${dobre})`, 'btn maly');
  reszta.addEventListener('click', () => { pokryciePokazWszystkie = !pokryciePokazWszystkie; rysujPokrycie(cel, d, poWczytaniu); });
  cel.replaceChildren(t, ...(dobre ? [reszta] : []));
}
