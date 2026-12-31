// Skaner giełdowy – Zegary giełd, panel portfela i wybór widoku (rysuj, pobierz).
// Dane z sieci trafiają do DOM wyłącznie jako tekst (textContent), nigdy jako HTML.
'use strict';

// ---------- pasek: zegary giełd jako przełączniki cienia poza sesją ----------

function rysujZegary() {
  const box = document.getElementById('zegary');
  if (box.childElementCount !== stan.zegary.length + 1) {
    const et = el('span', 'zeg-et', 'Cień poza sesją:');
    et.setAttribute('aria-hidden', 'true');
    box.replaceChildren(et, ...stan.zegary.map(z => {
      const b = przycisk(null, 'sesja');
      b.dataset.gielda = z.id;
      b.addEventListener('click', () => {
        ust.cien = ust.cien.includes(z.id) ? ust.cien.filter(x => x !== z.id) : [...ust.cien, z.id];
        pamiec.zapisz('cien', ust.cien);
        rysujZegary();
        cieniuj();
      });
      return b;
    }));
  }
  stan.zegary.forEach((z, i) => {
    const b = box.children[i + 1], k = el('span', `kropka ${z.sesja ? 'otw' : 'zam'}`);
    k.setAttribute('aria-hidden', 'true');
    b.replaceChildren(k, el('b', null, `${z.nazwa} ${z.godzina}`), z.sesja ? 'sesja' : 'poza sesją');
    b.setAttribute('aria-pressed', String(ust.cien.includes(z.id)));
    b.title = `${z.sesja ? 'Sesja trwa' : 'Poza sesją'} · sesja ${z.godziny} · stan wg: ${z.zrodlo_stanu}. Kliknij, aby zacienić na wykresie godziny poza sesją. Godziny tej sesji, w których spółka nie ma notowań, wykres pokazuje jako puste miejsce bez świec.`;
  });
  const o = stan.odswiezanie;
  document.getElementById('odswiezenie').textContent =
    o.trwa ? 'Odświeżanie kursów…' : o.ostatnie ? `Ostatnie odświeżenie ${godzina(o.ostatnie)}` : 'Kursy jeszcze nie odświeżone';
  document.getElementById('odswiez').disabled = o.trwa;
}

// ---------- panel portfela ----------

function rysujListe() {
  const listaEl = document.getElementById('lista'), p = stan.portfel;
  document.getElementById('wyciag').textContent = [p
    ? `Wyciąg XTB${p.stan_na ? ' z ' + new Date(p.stan_na).toLocaleString('pl-PL', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : ''} · ${p.pozycje.length} pozycji`
    : (stan.blad_portfela ? `Brak portfela: ${stan.blad_portfela}` : ''), stan.blad_obserwowanych].filter(Boolean).join(' · ');
  const akt = widokZrodel() || widokUstawien() ? null : wybrany(), sesje = Object.fromEntries(stan.zegary.map(z => [z.id, z.sesja])), elementy = [];
  const grupy = KOLEJNOSC.map(g => [`${NAZWY_GIELD[g]}`, (p?.pozycje || []).filter(x => x.gielda === g), g in sesje ? (sesje[g] ? 'sesja' : 'poza sesją') : ''])
    .concat([['Giełdy nieobsługiwane', (p?.pozycje || []).filter(x => !(x.gielda in NAZWY_GIELD)), ''], ['Obserwowane', stan.obserwowane, ''], ['Przeglądane', stan.przegladane, ''],
      ['Kryptowaluty', (stan.rynki || []).filter(x => x.gielda === 'kr'), 'całą dobę'],
      ['Waluty', (stan.rynki || []).filter(x => x.gielda === 'fx'), stan.sesja_walut ? 'sesja' : 'poza sesją']]);
  for (const [nazwa, grupa, opisGrupy] of grupy) {
    if (!grupa.length) continue;
    const n = el('div', 'grupa');
    n.append(el('span', null, `${nazwa} · ${grupa.length}`), el('span', null, opisGrupy));
    elementy.push(n);
    // D97: spółki według symbolu; kryptowaluty i waluty w kolejności stałej listy
    for (const poz of jestRynek(grupa[0]) ? grupa : grupa.toSorted((a, b) => a.symbol.localeCompare(b.symbol, 'pl'))) {
      const b = przycisk(null, jestRynek(poz) ? 'poz rynek' : 'poz');
      if (poz === akt) b.setAttribute('aria-current', 'page');
      const tk = el('b'), k = el('span', `kropka ${poz.kurs?.stan_rynku === 'REGULAR' ? 'otw' : 'zam'}`);
      k.setAttribute('aria-hidden', 'true');
      tk.append(k, poz.symbol);
      let zm;
      if (!poz.kurs) zm = el('span', 'zm bd', 'brak danych');
      else {
        const z = zmiana(poz.kurs);
        zm = el('span', `zm ${poz.kurs.stary ? 'stary' : z.klasa}`, poz.kurs.stary ? `${z.tekst} stary` : z.tekst);
      }
      b.title = poz.kurs ? `${poz.zrodlo} · ostatnia transakcja ${godzina(poz.kurs.czas)}` : `Brak danych z ${poz.zrodlo}${poz.blad ? ': ' + poz.blad : ''}`;
      b.append(tk, el('span', 'n', poz.nazwa), zm);
      b.addEventListener('click', () => { location.hash = encodeURIComponent(poz.ticker); });
      elementy.push(b);
    }
  }
  const fokus = document.activeElement?.closest?.('#lista') ? document.activeElement.textContent : null;
  listaEl.replaceChildren(...elementy);
  if (fokus) [...listaEl.querySelectorAll('.poz')].find(x => x.textContent === fokus)?.focus();
  if (!fokus) listaEl.querySelector('[aria-current="page"]')?.scrollIntoView({ block: 'nearest' });
}

let zrodlaNarysowane = false, ustawieniaNarysowane = false, kalendarzNarysowany = false, mapaNarysowana = false;
const widokZrodel = () => location.hash === '#zrodla';
const widokKalendarza = () => location.hash === '#kalendarz';
const widokMapy = () => location.hash === '#mapa';
const widokUstawien = () => location.hash === '#ustawienia';

function rysujGlowna() {
  const m = document.getElementById('glowna');
  for (const [id, aktywny] of [['menu-mapa', widokMapy()], ['menu-kalendarz', widokKalendarza()], ['menu-zrodla', widokZrodel()], ['menu-ustawienia', widokUstawien()]]) {
    const menu = document.getElementById(id);
    if (aktywny) menu.setAttribute('aria-current', 'page'); else menu.removeAttribute('aria-current');
  }
  if (widokUstawien()) {
    strona?.wykres.chart.remove();
    strona = null;
    zrodlaNarysowane = false;
    if (!ustawieniaNarysowane) { ustawieniaNarysowane = true; wczytajUstawienia(); }  // bez przerysowania co 15 s: zostaje wpisany tekst
    return;
  }
  ustawieniaNarysowane = false;
  if (widokKalendarza()) {
    strona?.wykres.chart.remove();
    strona = null;
    zrodlaNarysowane = false;
    if (!kalendarzNarysowany) { kalendarzNarysowany = true; wczytajKalendarzPortfela(); }  // co 15 s bez przerysowania
    return;
  }
  kalendarzNarysowany = false;
  if (widokMapy()) {
    strona?.wykres.chart.remove();
    strona = null;
    zrodlaNarysowane = false;
    if (!mapaNarysowana) { mapaNarysowana = true; wczytajMapePortfela(); }  // kursy odświeża ponowne wejście na stronę
    return;
  }
  mapaNarysowana = false;
  if (widokZrodel()) {
    strona?.wykres.chart.remove();
    strona = null;
    if (!zrodlaNarysowane) { zrodlaNarysowane = true; wczytajZrodla(); }  // co 15 s bez przerysowania: zostaje przewinięcie i rozwinięcia
    return;
  }
  zrodlaNarysowane = false;
  if (!wybrany()) {
    strona?.wykres.chart.remove();
    strona = null;
    m.replaceChildren(el('p', stan.blad_portfela ? 'kom blad' : 'kom', stan.blad_portfela ? `Brak portfela: ${stan.blad_portfela}`
      : stan.portfel?.pozycje.length ? 'Wybierz spółkę z listy.' : 'Wyciąg nie zawiera otwartych pozycji.'));
    return;
  }
  const poz = wybrany();
  if (strona?.ticker !== poz.ticker) zbudujStrone(poz);
  strona.glowa.replaceChildren(naglowek(poz));
  strona.wykres.kurs(poz.kurs?.cena ?? null);
}

function rysuj() { rysujZegary(); rysujListe(); rysujGlowna(); }

let nrStanu = 0;
async function pobierz() {
  const nr = ++nrStanu;
  let d;
  try { d = await pobierzJSON('/api/stan'); } catch (e) {
    if (nr !== nrStanu) return;
    const opis = e instanceof TypeError ? `Brak połączenia z serwerem Skanera (${e.message}).` : e.message;  // TypeError: fetch bez odpowiedzi
    document.getElementById('odswiezenie').textContent = opis;
    if (!stan) document.getElementById('glowna').replaceChildren(el('p', 'kom blad', opis));  // zamiast „Wczytywanie portfela…” bez końca
    return;
  }
  if (nr !== nrStanu) return;  // spóźniona odpowiedź cofnęłaby nowszy stan
  stan = d;
  window.MODELE = stan.modele;  // nazwy modeli AI do dymków (dymki.js)
  document.getElementById('wersja').textContent = `Wersja ${stan.wersja}`;
  rysuj();  // poza try: błąd rysowania to nie brak połączenia (pasek błędu, D130)
}
