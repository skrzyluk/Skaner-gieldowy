// Skaner giełdowy – Mapa portfela i kalendarz portfela.
// Dane z sieci trafiają do DOM wyłącznie jako tekst (textContent), nigdy jako HTML.
'use strict';

// ---------- D78: mapa portfela – wszystkie pozycje wyciągu XTB według sektora; pole: wartość, kapitalizacja albo równo;
// kolor: zmiana z wybranego okresu (D79) ----------

const mapaPort = { rozmiar: 'wartosc', okres: pamiec.wczytaj('okresMapy', 'd'), dane: null, blad: null };
// okres: [id, etykieta, zasięg skali koloru w %] – dłuższy okres, szersza skala, żeby mapa nie była cała jaskrawa
const OKRESY_MAPY = [['d', 'Dzień', 3], ['t', 'Tydzień', 5], ['m', 'Miesiąc', 10], ['k', '3 miesiące', 15], ['r0', 'Od początku roku', 30], ['r', 'Rok', 30]];
if (!OKRESY_MAPY.some(([id]) => id === mapaPort.okres)) mapaPort.okres = 'd';
const SEKTORY = { 'Technology': 'Technologia', 'Financial Services': 'Finanse', 'Healthcare': 'Ochrona zdrowia', 'Consumer Cyclical': 'Dobra cykliczne',
  'Consumer Defensive': 'Dobra podstawowe', 'Industrials': 'Przemysł', 'Communication Services': 'Komunikacja', 'Energy': 'Paliwa i energia',
  'Utilities': 'Usługi komunalne', 'Real Estate': 'Nieruchomości', 'Basic Materials': 'Surowce' };
const SKALA_MAPY = [[-3, [184, 58, 58]], [-2, [143, 59, 61]], [-1, [94, 58, 61]], [0, [46, 53, 50]], [1, [44, 90, 65]], [2, [47, 125, 79]], [3, [51, 163, 95]]];
const ROZMIARY_MAPY = [['wartosc', 'Wartość pozycji'], ['kap', 'Kapitalizacja'], ['rowno', 'Równo']];

function kolorMapy(z, zasieg = 3) {
  if (z == null) return 'rgb(58 69 64)';
  const x = Math.max(-3, Math.min(3, z / zasieg * 3));
  for (let i = 0; i < SKALA_MAPY.length - 1; i++) {
    const [a, ka] = SKALA_MAPY[i], [b, kb] = SKALA_MAPY[i + 1];
    if (x <= b) { const t = (x - a) / (b - a); return `rgb(${ka.map((c, j) => Math.round(c + (kb[j] - c) * t)).join(' ')})`; }
  }
}

// squarified treemap (Bruls i in. 2000): prostokąty o proporcjach jak najbliższych kwadratu
function squarify(elementy, r) {
  const suma = elementy.reduce((a, b) => a + b.v, 0);
  if (!suma) return [];
  const skala = r.w * r.h / suma, wynik = [], reszta = [...elementy].sort((a, b) => b.v - a.v);
  let { x, y, w, h } = r;
  const gorszy = (rz, bok) => {
    const s = rz.reduce((a, b) => a + b.v, 0) * skala, mx = rz[0].v * skala, mn = rz[rz.length - 1].v * skala;
    return Math.max(bok * bok * mx / (s * s), s * s / (bok * bok * mn));
  };
  while (reszta.length) {
    const bok = Math.min(w, h);
    let rzad = [], najl = Infinity;
    while (reszta.length) {
      const kand = [...rzad, reszta[0]], g = gorszy(kand, bok);
      if (g > najl) break;
      rzad = kand; najl = g; reszta.shift();
    }
    const grub = rzad.reduce((a, b) => a + b.v, 0) * skala / bok;
    let off = 0;
    for (const it of rzad) {
      const dl = it.v * skala / grub;
      wynik.push(w >= h ? { ...it, x, y: y + off, w: grub, h: dl } : { ...it, x: x + off, y, w: dl, h: grub });
      off += dl;
    }
    if (w >= h) { x += grub; w -= grub; } else { y += grub; h -= grub; }
  }
  return wynik;
}

async function wczytajMapePortfela() {
  Object.assign(mapaPort, { dane: null, blad: null });
  rysujMapePortfela();
  const okres = mapaPort.okres;
  try {
    const d = await pobierzJSON(`/api/mapa?okres=${okres}`);
    if (okres !== mapaPort.okres) return;  // w międzyczasie wybrano inny okres
    mapaPort.dane = d;
  } catch (e) { if (okres === mapaPort.okres) mapaPort.blad = e.message; else return; }
  if (widokMapy()) rysujMapePortfela();
}

function rysujMapePortfela() {
  const m = document.getElementById('glowna'), d = mapaPort.dane, r = mapaPort.rozmiar;
  const [okres, nazwaOkresu, zasieg] = OKRESY_MAPY.find(([id]) => id === mapaPort.okres);
  // zmiana kafelka: dzień z notowań, dłuższy okres ze świec dziennych (serwer, D79)
  const zmiana = (p) => okres === 'd' ? { z: p.zmiana_proc } : p.okres ? p.okres : { z: null, blad: p.blad_okresu };
  const w = el('div', 'baza-zrodel'), gl = el('div', 'kal-glowa');
  const n = d?.pozycje.length;
  gl.append(opisz(el('h1', null, 'Mapa portfela'), 'Mapa portfela'), el('span', 'stempel', !d ? 'Yahoo Finance · wczytywanie…'
    : `Yahoo Finance · ${n} ${odmiana(n, 'pozycja', 'pozycje', 'pozycji')}${d.stan_na ? ` · wyciąg XTB z ${dataPL(d.stan_na.slice(0, 10), false)}` : ''} · pobrano ${godzina(d.pobrano)}`));
  w.append(gl);
  if (mapaPort.blad) {
    w.append(el('p', 'kom blad', `Brak danych mapy portfela: ${mapaPort.blad}`));
    m.replaceChildren(w);
    return;
  }
  const go = grupaPrzyciskow('Okres zmiany', OKRESY_MAPY, okres, (id) => {
    if (id === mapaPort.okres) return;
    mapaPort.okres = id;
    pamiec.zapisz('okresMapy', id);
    wczytajMapePortfela();
  });
  go.oznacz(okres);
  const g = grupaPrzyciskow('Rozmiar kafelków', ROZMIARY_MAPY, r, (id) => { mapaPort.rozmiar = id; rysujMapePortfela(); });
  g.oznacz(r);
  const pasy = el('div', 'mapa-pasy');
  pasy.append(go, g);
  const pole = el('div', 'mapa');
  pole.setAttribute('role', 'group');
  pole.setAttribute('aria-label', 'Mapa portfela');
  const skala = el('div', 'skala-mapy');
  for (const i of [-3, -2, -1, 0, 1, 2, 3]) {
    const v = i * zasieg / 3;
    const s = el('span', null, `${v > 0 ? '+' : v < 0 ? '−' : ''}${liczba(Math.abs(v), Number.isInteger(v) ? 0 : 1)}%`);
    s.style.background = kolorMapy(v, zasieg);
    skala.append(s);
  }
  w.append(pasy, pole, skala);
  m.replaceChildren(w);
  if (!d) return;

  const wartosc = (p) => r === 'wartosc' ? p.wartosc_usd : r === 'kap' ? p.kapitalizacja_usd : 1;
  const suma = d.pozycje.reduce((a, p) => a + (p.wartosc_usd || 0), 0);
  const grupy = {}, poza = [];
  for (const p of d.pozycje) {
    if (!(wartosc(p) > 0)) { poza.push(p); continue; }
    const sektor = p.kategoria === 'ETF' ? 'ETF' : SEKTORY[p.sektor] || p.sektor || 'Bez sektora';
    (grupy[sektor] ||= []).push({ ...p, v: wartosc(p) });
  }
  const sektory = squarify(Object.entries(grupy).map(([s, l]) => ({ s, l, v: l.reduce((a, b) => a + b.v, 0) })),
    { x: 0, y: 0, w: pole.clientWidth, h: pole.clientHeight });
  const x = [];
  for (const s of sektory) {
    const ramka = el('div', 'sektor');
    Object.assign(ramka.style, { left: `${s.x}px`, top: `${s.y}px`, width: `${s.w}px`, height: `${s.h}px` });
    ramka.append(el('b', null, s.s));
    x.push(ramka);
    const nag = s.h > 60 && s.w > 60 ? 18 : 0;
    for (const k of squarify(s.l, { x: s.x, y: s.y + nag, w: s.w, h: s.h - nag })) {
      const b = przycisk(null, `kafel${k.stary ? ' stary' : ''}`);
      const c = zmiana(k);
      Object.assign(b.style, { left: `${k.x}px`, top: `${k.y}px`, width: `${k.w}px`, height: `${k.h}px`, background: kolorMapy(c.z, zasieg) });
      const bok = Math.min(k.w, k.h), fs = Math.max(9, Math.min(40, bok / 3.2, (k.w - 6) / (k.symbol.length * 0.68)));  // symbol mieści się w szerokości
      const zm = c.z == null ? 'brak danych' : zeZnakiem(c.z, Math.abs(c.z) >= 10 ? 1 : 2);
      if (bok > 22) { const t = el('span', 't', k.symbol); t.style.fontSize = `${fs}px`; b.append(t); }
      if (bok > 44) { const z = el('span', 'z', zm); z.style.fontSize = `${Math.max(9, fs * 0.55)}px`; b.append(z); }
      b.setAttribute('aria-label', `${k.nazwa}: ${nazwaOkresu} ${zm}`);
      const opisZmiany = okres === 'd'
        ? (k.cena == null ? 'brak kursu' : `${nazwaOkresu}: ${zm} · kurs ${liczba(k.cena)} ${k.waluta}`)
        : c.od ? `${nazwaOkresu}: ${zm} · ${c.krotko ? 'od pierwszej sesji ' : 'od '}${dataPL(c.od, false)}: ${liczba(c.przed)} → ${liczba(c.teraz)} ${k.waluta || ''}`.trim()
          : `${nazwaOkresu}: ${c.blad || 'brak danych'}`;
      b.dataset.opis = [`${k.nazwa} (${k.ticker})`, opisZmiany, k.stary ? 'kurs nieaktualny' : null,
        k.wartosc_usd ? `${liczba(k.wartosc_usd / suma * 100, 1)}% portfela` : null].filter(Boolean).join(' · ');
      b.addEventListener('click', () => { location.hash = encodeURIComponent(k.ticker); });
      x.push(b);
    }
  }
  pole.replaceChildren(...x);
  if (poza.length) {
    const powod = (p) => r === 'kap' ? p.blad_kap || p.blad : p.blad;
    const lista = el('div', 'mapa-poza');
    lista.append(el('span', 'pod', `Bez pola na mapie (${poza.length}):`));
    for (const p of poza) {
      const a = el('a', null, `${p.symbol} – ${powod(p) || 'brak danych'}`);
      a.href = `#${encodeURIComponent(p.ticker)}`;
      lista.append(a);
    }
    w.append(lista);
  }
}

window.addEventListener('resize', () => { if (widokMapy() && mapaPort.dane) rysujMapePortfela(); });

// ---------- D70: kalendarz portfela – nadchodzące wydarzenia spółek portfela i obserwowanych (Yahoo, /api/kalendarz) ----------

const kalPort = { f: { rodzaj: '', okres: '30' }, dane: new Map(), bledy: new Map(), spolki: [] };
const ileAkcji = (n) => `${n.toLocaleString('pl-PL', { maximumFractionDigits: 4 })} ${Number.isInteger(n) ? odmiana(n, 'akcja', 'akcje', 'akcji') : 'akcji'}`;

async function wczytajKalendarzPortfela() {
  const spolki = [...(stan.portfel?.pozycje || []), ...(stan.obserwowane || [])].filter(p => !p.blad?.startsWith('giełda'));
  Object.assign(kalPort, { dane: new Map(), bledy: new Map(), spolki });
  rysujKalendarzPortfela();
  const kolejka = [...spolki];
  const watek = async () => {
    for (let p; (p = kolejka.shift());) {
      try { kalPort.dane.set(p.ticker, await pobierzJSON(`/api/kalendarz?ticker=${encodeURIComponent(p.ticker)}`)); }
      catch (e) { kalPort.bledy.set(p.ticker, e.message); }
      if (widokKalendarza() && kalPort.spolki === spolki) rysujKalendarzPortfela();
    }
  };
  await Promise.all(Array.from({ length: 6 }, watek));  // przeglądarka i tak trzyma 6 połączeń na serwer
}

function opisKalendarza(z, waluta, akcje) {
  const op = el('span', 'op');
  if (z.rodzaj === 'wyniki') {
    op.append(opisz(el('span', 'plak k-wyniki', 'wyniki'), 'wyniki'));
    if (z.szacowana) op.append(opisz(el('span', 'plak szac', 'data szacowana'), 'data szacowana'));
    const c = [];
    if (z.pora) c.push(z.pora);
    if (z.eps_sr != null) c.push(`konsensus EPS ${liczba(z.eps_sr)}`);
    if (z.przychody_sr != null) c.push(`przychody ${duza(z.przychody_sr, '')}`);
    if (c.length) op.append(el('span', null, c.join(' · ')));
    return op;
  }
  const ex = z.rodzaj === 'dywidenda_ex';
  op.append(opisz(el('span', `plak ${ex ? 'k-ex' : ''}`, ex ? 'ex-dywidenda' : 'wypłata dywidendy'), ex ? 'ex-dywidenda' : 'wypłata dywidendy'));
  if (z.kwota == null) op.append(el('span', 'pod', `kwota nieogłoszona${akcje ? ` · ${ileAkcji(akcje)}` : ''}`));
  else if (akcje) op.append(el('span', null, `${kwota(z.kwota)} ${waluta} × ${ileAkcji(akcje)} = ${liczba(z.kwota * akcje)} ${waluta}`));
  else op.append(el('span', null, `${kwota(z.kwota)} ${waluta} na akcję`));
  return op;
}

function grupaKalendarza(iso) {
  const dt = (x) => new Date(`${x}T12:00:00`), pon = (x) => { const d = dt(x); d.setDate(d.getDate() - ((d.getDay() + 6) % 7)); return d; };
  const p = pon(iso), tyg = Math.round((p - pon(dzisISO())) / (7 * 86400000));
  if (tyg >= 4) return { k: iso.slice(0, 7), t: dt(iso).toLocaleDateString('pl-PL', { month: 'long', year: 'numeric' }) };
  const k = new Date(p);
  k.setDate(k.getDate() + 6);
  const kr = (d) => d.toLocaleDateString('pl-PL', { day: '2-digit', month: '2-digit' });
  return { k: `t${tyg}`, t: `${['Ten tydzień', 'Następny tydzień', 'Za 2 tygodnie', 'Za 3 tygodnie'][tyg]} · ${kr(p)}–${kr(k)}` };
}

function rysujKalendarzPortfela() {
  const m = document.getElementById('glowna'), f = kalPort.f, dzis = dzisISO();
  const granica = new Date(`${dzis}T12:00:00`);
  granica.setDate(granica.getDate() + +f.okres);
  const doDnia = granica.toISOString().slice(0, 10);
  const wszystkie = [], bez = [];
  for (const p of kalPort.spolki) {
    const d = kalPort.dane.get(p.ticker);
    if (!d) continue;
    if (!d.nadchodzace.length) bez.push(p);
    for (const z of d.nadchodzace) wszystkie.push({ ...z, p, waluta: d.waluta });
  }
  const lista = wszystkie.filter(z => z.data <= doDnia && (!f.rodzaj || (f.rodzaj === 'wyniki') === (z.rodzaj === 'wyniki')))
    .sort((a, b) => a.data.localeCompare(b.data) || a.p.symbol.localeCompare(b.p.symbol));

  const w = el('div', 'baza-zrodel'), gl = el('div', 'kal-glowa'), h = opisz(el('h1', null, 'Kalendarz portfela'), 'Kalendarz portfela');
  const wczytane = kalPort.dane.size + kalPort.bledy.size, n = kalPort.spolki.length, stanNa = stan.portfel?.stan_na;
  gl.append(h, el('span', 'stempel', wczytane < n ? `Yahoo Finance · wczytano ${wczytane} z ${n} spółek`
    : `Yahoo Finance · ${n} ${odmiana(n, 'spółka', 'spółki', 'spółek')}${stanNa ? ` · akcje z wyciągu XTB z ${dataPL(stanNa.slice(0, 10), false)}` : ''}`),
  el('span', 'pod', `${lista.length} ${odmiana(lista.length, 'wydarzenie', 'wydarzenia', 'wydarzeń')}`));
  const filtry = el('div', 'kal-filtry');
  for (const [et, klucz, opcje] of [['Rodzaj wydarzeń', 'rodzaj', [['', 'Wszystko'], ['wyniki', 'Wyniki'], ['dyw', 'Dywidendy']]],
    ['Okres kalendarza', 'okres', [['30', '30 dni'], ['90', '90 dni']]]]) {
    const g = grupaPrzyciskow(et, opcje, f[klucz], (id) => { f[klucz] = id; rysujKalendarzPortfela(); });
    g.oznacz(f[klucz]);
    filtry.append(g);
  }
  w.append(gl, filtry);
  if (kalPort.bledy.size) w.append(el('p', 'kom blad', `Brak danych z Yahoo Finance dla ${kalPort.bledy.size} ${odmiana(kalPort.bledy.size, 'spółki', 'spółek', 'spółek')}: `
    + [...kalPort.bledy].map(([t, b]) => `${t.split('.')[0]} (${b.replace(/^Brak danych z Yahoo Finance: /, '')})`).join(', ') + '.'));

  const t = el('table', 'kal-tab'), naglowek = el('tr');
  for (const x of ['Data', 'Spółka', 'Wydarzenie']) naglowek.append(el('th', null, x));
  t.append(naglowek);
  let ost = null;
  for (const z of lista) {
    const g = grupaKalendarza(z.data);
    if (g.k !== ost) {
      const r = el('tr', 'tydz'), c = el('td', null, g.t);
      c.colSpan = 3;
      r.append(c);
      t.append(r);
      ost = g.k;
    }
    const r = el('tr'), sp = el('td', 'tk'), a = el('a', null, z.p.symbol), o = el('td');
    a.href = `#${encodeURIComponent(z.p.ticker)}`;
    a.title = z.p.nazwa;
    a.addEventListener('click', () => pamiec.zapisz('zakladka', 'Kalendarz'));
    sp.append(a);
    o.append(opisKalendarza(z, z.waluta || '', z.p.akcje));
    r.append(el('td', z.data === dzis ? 'dzis' : null, z.data === dzis ? 'dziś' : new Date(`${z.data}T12:00:00`).toLocaleDateString('pl-PL', { weekday: 'short', day: '2-digit', month: '2-digit' })), sp, o);
    t.append(r);
  }
  if (lista.length) w.append(t);
  else if (wczytane === n) w.append(el('p', 'pod', 'Brak zapowiedzianych wydarzeń w wybranym okresie.'));
  if (bez.length) {
    const s = el('section', 'kal-bez');
    s.append(el('h2', null, `Bez zapowiedzianych wydarzeń (${bez.length})`), el('p', 'pod', 'Yahoo Finance nie podaje dla nich terminu wyników ani dywidendy:'),
      el('p', null, bez.map(p => `${p.symbol} (${p.nazwa})`).join(' · ')));
    w.append(s);
  }
  m.replaceChildren(w);
}
