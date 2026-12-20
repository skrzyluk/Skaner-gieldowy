// Skaner giełdowy – Kontrola jakości i właściciele.
// Dane z sieci trafiają do DOM wyłącznie jako tekst (textContent), nigdy jako HTML.
'use strict';

// ---------- kontrola jakości i właściciele (etap 5b, D60, D62) ----------

const procent = (x, miejsca = 1) => `${liczba(x, miejsca)}%`;
const zeZnakiem = (x, miejsca = 1) => `${x > 0 ? '+' : x < 0 ? '−' : ''}${liczba(Math.abs(x), miejsca)}%`;
const akcjeZeZnakiem = (x) => `${x > 0 ? '+' : x < 0 ? '−' : ''}${Math.abs(x).toLocaleString('pl-PL')}`;
const udzial = (x) => `${x.toLocaleString('pl-PL', { minimumFractionDigits: 1, maximumFractionDigits: 2 })}%`;
const miesiacRok = (iso) => `${iso.slice(5, 7)}.${iso.slice(0, 4)}`;
const dzienISO = (iso) => dataPL(iso, false);

// ocena słowem i kropką w kolorze (kolor nigdy sam); poziom null = bez oceny
function ocenaEl(o) { return o?.tekst ? el('span', `oc ${o.poziom || 'nd'}`, o.tekst) : null; }

// pozycja listy z oceną: etykieta, wartość (null = brak danych), ocena, dopisek pod spodem; opis – dymek z progiem
function pozycjaOceny(dl, etykieta, wartosc, ocena, dopisek, opis) {
  const nieDotyczy = ocena?.poziom === 'nd' && (!ocena.tekst || ocena.tekst === 'nie dotyczy');
  const d = el('div'), dd = el('dd', wartosc == null ? 'bd' : nieDotyczy ? 'nd' : null, wartosc ?? 'brak danych');
  d.append(el('dt', null, etykieta), dd);
  if (wartosc != null) { const o = ocenaEl(ocena); if (o) d.append(o); }
  if (dopisek && wartosc != null) d.append(el('span', 'br', dopisek));
  if (opis) { d.dataset.opis = opis; d.tabIndex = 0; } else opisz(d, etykieta);
  dl.append(d);
}

// licznik ocen do paska: „5 dobrych, 1 słaby · 2 nie dotyczą”; null – nic nie ocenione
function tekstLicznika(lw) {
  const czesci = [['dobry', ['dobry', 'dobre', 'dobrych']], ['sredni', ['przeciętny', 'przeciętne', 'przeciętnych']], ['slaby', ['słaby', 'słabe', 'słabych']]]
    .filter(([k]) => lw[k]).map(([k, f]) => `${lw[k]} ${odmiana(lw[k], ...f)}`);
  const ocenionych = lw.dobry + lw.sredni + lw.slaby;
  return !ocenionych ? null : lw.dobry === ocenionych && !lw.nd ? `${ocenionych} z ${ocenionych} ${odmiana(ocenionych, 'dobry', 'dobre', 'dobrych')}`
    : czesci.join(', ') + (lw.nd ? ` · ${lw.nd} ${odmiana(lw.nd, 'nie dotyczy', 'nie dotyczą', 'nie dotyczy')}` : '');
}

// nowe oceny jakości (D77): wartość, ocena słowem i kolorem, pod spodem próg albo koszt kapitału
const pkt = (v) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${liczba(Math.abs(v), 1)} pkt proc.`;
const FORMAT_JZ = { roic: procent, nadwyzka: pkt, fcf_zysk: liczba, sloan: procent, akcje: zeZnakiem, sbc: procent,
  odsetki: (v) => `${v < 0 ? '−' : ''}${liczba(Math.abs(v), 1)}×`, dywidenda: procent, beneish: (v) => `${v < 0 ? '−' : ''}${liczba(Math.abs(v))}`,
  krotka: procent, krotka_dni: (v) => liczba(v, 1) };
function listaOcen(pozycje) {
  const dl = el('dl', 'statyst dwa');
  for (const k of pozycje) {
    // bez liczby, ale z oceną (np. „odsetki netto dodatnie”) – kreska i ocena; „nie dotyczy”, „nie wypłaca”, „strata – bez oceny” – sam tekst
    const wart = k.wartosc != null ? FORMAT_JZ[k.klucz](k.wartosc) : k.poziom && k.poziom !== 'nd' ? '–' : k.tekst === 'brak danych' ? null : k.tekst;
    pozycjaOceny(dl, k.nazwa, wart, k.poziom === 'nd' ? { poziom: 'nd' } : k.wartosc != null || k.poziom ? k : null, k.dopisek || k.prog);
  }
  return dl;
}

// brak danych sekcji: jawny powód, bez powtarzania „brak”
function brakSekcji(c) {
  const b = c.blad || '';
  if (b === 'wyłączone w Ustawieniach') return el('p', 'brak', `${c.zrodlo || 'Źródło'} – wyłączone w Ustawieniach.`);
  if (b.startsWith('błąd')) return el('p', 'brak', `Brak danych z ${c.zrodlo} (${b}).`);
  if (b.startsWith('brak')) return el('p', 'brak', `${b[0].toUpperCase()}${b.slice(1)}.`);
  return el('p', 'brak', `Brak danych: ${b}.`);
}

function wynikEl(tekst, ocena, skala) {
  const w = el('div', 'wynik'), b = el('b', ocena?.poziom || null, tekst);
  w.append(b);
  const o = ocenaEl(ocena);
  if (o) w.append(o);
  if (skala) w.append(el('span', 'skala', skala));
  return w;
}

// tabela z wierszami grup (rentowność, zadłużenie…); wiersz: [[tekst, klasa], …] albo {grupa}
function tabelaGrup(naglowki, wiersze, klasa = 'tab-eps') {
  const t = el('table', klasa), gl = el('tr');
  for (const x of naglowki) gl.append(el('th', null, x));
  t.append(gl);
  for (const w of wiersze) {
    const tr = el('tr');
    if (w.grupa) {
      tr.className = 'sek';
      const td = el('td', null, w.grupa);
      td.colSpan = naglowki.length;
      tr.append(td);
    } else w.forEach(([tekst, k]) => { const td = el('td', k || null); if (tekst instanceof Node) td.append(tekst); else td.textContent = tekst; tr.append(td); });
    t.append(tr);
  }
  return t;
}

async function wczytajJakosc(s) {
  const p = s.panelJak;
  p.replaceChildren(el('p', 'pod', 'Wczytywanie sprawozdań i średnich branży…'));
  let d;
  try { d = await pobierzJSON(`/api/jakosc?ticker=${encodeURIComponent(s.ticker)}`); } catch (e) { if (s === strona) p.replaceChildren(el('p', 'brak', brakYahoo(e))); return; }
  if (s !== strona) return;
  if (d.etf) { p.replaceChildren(el('p', 'brak', `Brak danych: ${d.blad}.`)); return; }
  const w = d.waluta || '', pi = d.piotroski, al = d.altman, lw = d.licznik, dcf = d.dcf, zr = `${d.zrodlo} · pobrano ${godzina(d.pobrano)}`;

  // pasek ocen: cztery wyniki jednym spojrzeniem
  const skrot = el('dl', 'wskazniki skrot');
  const wynikPi = pi.blad ? null : pi.mozliwe === 9 ? `${pi.wynik} z 9` : `${pi.wynik} z ${pi.mozliwe} możliwych`;
  pozycjaOceny(skrot, 'Piotroski F-Score', wynikPi, pi.ocena);
  pozycjaOceny(skrot, 'Altman Z-Score', al.nie_dotyczy ? 'nie dotyczy' : al.blad ? null : liczba(al.wynik, 1), al.nie_dotyczy ? { poziom: 'nd' } : al.ocena);
  pozycjaOceny(skrot, 'Wskaźniki jakości', tekstLicznika(lw), lw.ocena);
  const jz = d.jakosc_zysku;
  pozycjaOceny(skrot, 'Jakość zysku', jz.blad ? null : tekstLicznika(jz.licznik), jz.licznik?.ocena);
  const dd = dcf.dane, wy = d.wycena;
  // pasek ocen: DCF skanera, bez niego mnożniki branży, na końcu DCF z FMP (D72)
  const [tekstWg, ocenaWg] = wy.dcf.wartosc != null ? [`kurs ${zeZnakiem(wy.dcf.roznica, 0)} od DCF`, wy.dcf.ocena]
    : wy.mnozniki_razem ? [`kurs ${zeZnakiem(wy.mnozniki_razem.roznica, 0)} od mnożników`, wy.mnozniki_razem.ocena]
      : dd?.roznica != null ? [`kurs ${zeZnakiem(dd.roznica, 0)} od DCF FMP`, dd.ocena] : [null, null];
  pozycjaOceny(skrot, 'Wartość godziwa', tekstWg, ocenaWg);
  const x = [skrot];

  // Piotroski F-Score
  x.push(naglowekSekcji('Piotroski F-Score', pi.okresy ? `${d.zrodlo} · sprawozdania roczne ${miesiacRok(pi.okresy[0])} i ${miesiacRok(pi.okresy[1])}` : d.zrodlo));
  if (pi.blad) x.push(el('p', 'brak', `Brak danych: ${pi.blad}.`));
  else {
    const bd = pi.kryteria.filter(k => k.stan === 'brak danych').length, nd = pi.kryteria.filter(k => k.stan === 'nie dotyczy').length;
    const uwagi = [bd && `${bd} ${odmiana(bd, 'kryterium', 'kryteria', 'kryteriów')} bez danych`,
      nd && `${nd} ${odmiana(nd, 'kryterium nie dotyczy', 'kryteria nie dotyczą', 'kryteriów nie dotyczy')} instytucji finansowej`].filter(Boolean);
    x.push(wynikEl(wynikPi, pi.ocena, uwagi.length ? uwagi.join(' · ') : '0–3 słaba · 4–6 przeciętna · 7–9 mocna'));
    const fmt = (v, rodzaj) => (v == null ? '–' : rodzaj === 'proc' ? procent(v * 100) : rodzaj === 'kwota' ? duza(v, w)
      : rodzaj === 'akcje' ? `${duza(v, '')} akcji` : liczba(v));
    const wiersze = [];
    let grupa = null;
    for (const k of pi.kryteria) {
      if (k.grupa !== grupa) { grupa = k.grupa; wiersze.push({ grupa }); }
      const teraz = k.obok != null && k.teraz != null ? `${duza(k.teraz, '')} / ${duza(k.obok, w)}` : fmt(k.teraz, k.rodzaj);
      const punkt = k.stan === 'ok' ? [String(k.punkt), k.punkt ? 'tak' : 'nie']
        : [k.stan === 'nie dotyczy' ? 'nie dotyczy' : `Yahoo nie podaje ${k.brak.join(', ')}`, 'bd'];
      wiersze.push([[k.nazwa], [teraz], [fmt(k.wczesniej, k.rodzaj)], punkt]);
    }
    x.push(tabelaGrup(['Kryterium', `Rok do ${miesiacRok(pi.okresy[0])}`, `Rok do ${miesiacRok(pi.okresy[1])}`, 'Punkt'], wiersze));
  }

  // Altman Z-Score
  x.push(naglowekSekcji('Altman Z-Score', al.okres ? `${d.zrodlo} · bilans ${miesiacRok(al.okres)}, kapitalizacja bieżąca` : null));
  if (al.nie_dotyczy) x.push(el('p', 'brak', `Nie dotyczy: ${al.nie_dotyczy}.`));
  else if (al.blad) x.push(el('p', 'brak', `Brak danych: ${al.blad}.`));
  else {
    x.push(wynikEl(liczba(al.wynik, 1), al.ocena, 'powyżej 2,99 bezpieczna · 1,81–2,99 szara · poniżej 1,81 zagrożenia'),
      tabelaGrup(['Składnik', 'Wartość', 'Waga', 'Wkład'], al.skladniki.map(c => [[c.nazwa], [liczba(c.wartosc, 3)], [`× ${liczba(c.waga, 1)}`], [liczba(c.wklad)]])));
  }

  // wskaźniki jakości z oceną względem branży (D62)
  const b = d.branza, h = naglowekSekcji('Wskaźniki jakości', `${zr} · 12 mies.${w ? ` · w ${w}` : ''}`);
  h.append(' ', el('span', 'stempel', b ? `branża: ${b.branza}, ${b.region}, ${b.firm} ${odmiana(b.firm, 'firma', 'firmy', 'firm')} · ${b.zrodlo}, ${miesiacRok(b.data)}`
    : `bez średnich branży (${d.blad_branzy}) – progi ogólne`));
  const dl = el('dl', 'statyst dwa');
  for (const k of d.wskazniki) {
    const v = k.wartosc == null ? null : k.klucz === 'fcf' ? duza(k.wartosc, w) : k.klucz === 'plynnosc' ? liczba(k.wartosc)
      : k.klucz.startsWith('wzrost') ? zeZnakiem(k.wartosc) : procent(k.wartosc);
    const dopisek = k.branza != null ? `branża ${procent(k.branza)}` : k.prog;
    pozycjaOceny(dl, k.nazwa, v, { poziom: k.poziom, tekst: k.tekst }, dopisek, [window.OPISY[k.nazwa], window.PROGI_OCEN[k.klucz]].filter(Boolean).join(' '));
  }
  x.push(h, dl);

  // tworzenie wartości, jakość zysku, bezpieczeństwo, krótka sprzedaż (D77)
  if (jz.blad) x.push(naglowekSekcji('Jakość zysku i rozwodnienie', d.zrodlo), el('p', 'brak', `Brak danych: ${jz.blad}.`));
  else {
    const rok = `${d.zrodlo} · rok obrotowy ${miesiacRok(jz.okres)}`;
    x.push(naglowekSekcji('Tworzenie wartości', `${rok} · koszt kapitału: Damodaran`, null, 'Tworzenie wartości'), listaOcen(jz.tworzenie),
      naglowekSekcji('Jakość zysku i rozwodnienie', rok, null, 'Jakość zysku i rozwodnienie'), listaOcen(jz.zysk),
      naglowekSekcji('Bezpieczeństwo', rok, null, 'Bezpieczeństwo'), listaOcen(jz.bezpieczenstwo));
    const kr = jz.krotka;
    x.push(naglowekSekcji('Krótka sprzedaż', kr.data ? `${d.zrodlo} · stan na ${dzienISO(kr.data)}` : d.zrodlo, null, 'Krótka sprzedaż'),
      kr.blad ? el('p', 'brak', `${kr.blad}.`) : listaOcen(kr.pozycje));
  }

  // wartość godziwa (D72): metody na jednej osi cen, pod spodem DCF skanera z założeniami, DCF z FMP i mnożniki branży
  const wal = wy.waluta || '', br = wy.branza;
  x.push(naglowekSekcji('Wartość godziwa', `w ${wal} · DCF: ${d.zrodlo}, Damodaran${br ? ` · mnożniki: Damodaran ${miesiacRok(br.data)}` : ''}`));
  const os = osWyceny(wy, dd);
  if (os) x.push(os);
  if (wy.dcf.wartosc != null) {
    const w = wy.dcf, ds = el('dl', 'statyst');
    pozycjaOceny(ds, 'Wartość z modelu DCF', `${liczba(w.wartosc)} ${wal}`, null, `przedział ${liczba(w.nizej)}–${liczba(w.wyzej)}`);
    pozycjaOceny(ds, 'Kurs', `${liczba(wy.kurs)} ${wal}`, null, null, window.OPISY['Kurs (wycena)']);
    pozycjaOceny(ds, 'Kurs względem wartości DCF', zeZnakiem(w.roznica), w.ocena);
    x.push(ds, zalozeniaDCF(w.zalozenia));
  } else x.push(brakWyceny(wy.dcf.blad));
  if (dd) {
    const ds = el('dl', 'statyst');
    pozycjaOceny(ds, 'DCF Financial Modeling Prep', `${liczba(dd.dcf)} USD`, dd.ocena,
      [dd.roznica != null && zeZnakiem(dd.roznica, 0), dzienISO(dd.data)].filter(Boolean).join(' · '));
    x.push(ds);
  } else x.push(dcf.blad?.startsWith('błąd') || dcf.blad === 'wyłączone w Ustawieniach' ? brakSekcji(dcf)
    : el('p', 'brak', `DCF Financial Modeling Prep – ${dcf.blad}.`));

  // mnożniki branży (D72)
  x.push(naglowekSekcji('Wycena na tle branży', br ? `średnie: ${br.zrodlo}, ${br.branza}, ${br.region}, ${miesiacRok(br.data)}` : null));
  if (!wy.mnozniki.length) x.push(brakWyceny(wy.blad_mnoznikow));
  else {
    const t = el('table', 'tab-eps tab-mn'), gl = el('tr');
    for (const n of ['Wskaźnik', 'Spółka', 'Branża', 'Cena przy średniej branży', 'Kurs względem']) gl.append(el('th', null, n));
    t.append(gl);
    for (const m of wy.mnozniki) {
      const miejsca = m.klucz === 'C/WK' ? 2 : 1, tr = el('tr'), td = el('td');
      td.append(`${zeZnakiem(m.roznica, 0)} `, ocenaEl(m.ocena));
      tr.append(opisz(el('td', null, m.klucz), m.klucz), el('td', 'sp', liczba(m.spolka, miejsca)), el('td', null, liczba(m.branza, miejsca)),
        el('td', null, `${liczba(m.cena)} ${wal}`), td);
      t.append(tr);
    }
    x.push(t, el('p', 'pod', `Średnie branży z ${miesiacRok(br.data)} – zmiana cen i zysków od tego czasu przesuwa wynik. Przy spółkach cyklicznych zysk ze szczytu cyklu zawyża cenę przy średniej branży.`));
  }
  p.replaceChildren(...x);
}

// powód braku metody: brak danych ze źródła albo ograniczenie modelu („Nie liczymy: …”)
function brakWyceny(b) {
  return el('p', 'brak', /^(brak danych|źródło)/.test(b) ? `${b[0].toUpperCase()}${b.slice(1)}.` : `Nie liczymy: ${b}.`);
}

function zalozeniaDCF(z) {
  const ul = el('ul', 'zalozenia'), poz = (a, b) => { const li = el('li', null, `${a}: `); li.append(el('b', null, b)); ul.append(li); };
  const pr = (v, m = 1) => procent(v * 100, m);
  const ogr = z.wzrost !== z.wzrost_prognoza ? ` (${zeZnakiem(z.wzrost_prognoza * 100)}, ograniczona do ${z.wzrost ? pr(z.wzrost, 0) : '0%'})` : '';
  poz('Wolny przepływ (FCF)', `średnia marża ${pr(z.marza)} z ${z.lat} lat × przychody 12 mies.`);
  poz('Wzrost w latach 1–5', `${pr(z.wzrost, 0)} – ${z.wzrost_zrodlo}${ogr}`);
  poz('Lata 6–10', `wzrost maleje liniowo do ${pr(z.rf, 2)}`);
  poz('Stopa dyskontowa', `${pr(z.stopa, 2)} – koszt kapitału branży (przedział: ±1 pkt proc.)`);
  poz('Wzrost po 10. roku', `${pr(z.rf, 2)} – rentowność długoterminowych obligacji USA`);
  poz('Od wartości firmy', 'odjęty dług netto (dług − gotówka)');
  return ul;
}

// wszystkie metody na jednej osi cen: DCF skanera jako przedział, pozostałe jako punkty, złota linia – kurs
function osWyceny(wy, fmp) {
  const wal = wy.waluta || '', w = [];
  w.push(wy.dcf.wartosc != null ? { n: 'DCF skanera', od: wy.dcf.nizej, sr: wy.dcf.wartosc, do: wy.dcf.wyzej, t: `${liczba(wy.dcf.nizej, 0)}–${liczba(wy.dcf.wyzej, 0)} ${wal}` }
    : { n: 'DCF skanera' });
  w.push(fmp ? { n: 'DCF FMP', sr: fmp.dcf, t: `${liczba(fmp.dcf, 0)} USD` } : { n: 'DCF FMP' });
  for (const m of wy.mnozniki) w.push({ n: `${m.klucz} branży`, sr: m.cena, t: `${liczba(m.cena, 0)} ${wal}` });
  const wart = w.flatMap(r => [r.od, r.sr, r.do]).filter(v => v != null);
  if (!wart.length || wy.kurs == null) return null;
  wart.push(wy.kurs);
  const min = Math.min(...wart) * 0.85, max = Math.max(...wart) * 1.08, f = (v) => (v - min) / (max - min);
  const box = el('div', 'os-wyceny'), tory = el('div', 'tory');
  for (const r of w) {
    const rz = el('div', `rz${r.sr == null ? ' bd' : ''}`), tor = el('div', 'tor');
    if (r.od != null) {
      const pas = el('span', 'pas'), i = el('i');
      pas.style.left = `${f(r.od) * 100}%`; pas.style.width = `${(f(r.do) - f(r.od)) * 100}%`;
      i.style.left = `${(r.sr - r.od) / (r.do - r.od) * 100}%`;
      pas.append(i); tor.append(pas);
    } else if (r.sr != null) { const pk = el('span', 'pkt'); pk.style.left = `${f(r.sr) * 100}%`; tor.append(pk); }
    rz.append(opisz(el('span', 'nz', r.n), r.n), tor, el('span', 'wr', r.t ?? 'brak'));
    tory.append(rz);
  }
  const lk = el('div', 'linia-kursu');
  lk.style.setProperty('--f', f(wy.kurs));
  lk.append(el('b', null, `kurs ${liczba(wy.kurs)}`));
  tory.append(lk);
  // podziałka: 5–10 okrągłych wartości
  const krok = Math.pow(10, Math.floor(Math.log10(max - min))) / 2, skala = el('div', 'rz skala'), st = el('div', 'tor');
  for (let v = Math.ceil(min / krok) * krok; v <= max; v += krok) {
    const sp = el('span', null, liczba(v, krok < 1 ? 2 : 0));
    sp.style.left = `${f(v) * 100}%`;
    st.append(sp);
  }
  skala.append(el('span'), st, el('span'));
  box.append(tory, skala);
  box.setAttribute('role', 'img');
  box.setAttribute('aria-label', `Kurs ${liczba(wy.kurs)} ${wal}; ` + w.map(r => `${r.n}: ${r.t ?? 'brak'}`).join('; '));
  return box;
}

async function wczytajWlascicieli(s) {
  const p = s.panelWl;
  p.replaceChildren(el('p', 'pod', 'Wczytywanie akcjonariatu…'));
  let d;
  try { d = await pobierzJSON(`/api/wlasciciele?ticker=${encodeURIComponent(s.ticker)}`); } catch (e) { if (s === strona) p.replaceChildren(el('p', 'brak', brakYahoo(e))); return; }
  if (s !== strona) return;
  if (d.etf) { p.replaceChildren(el('p', 'brak', `Brak danych: ${d.blad}.`)); return; }
  const y = d.yahoo.dane, ins = d.insiderzy, zg = d.zgloszenia, pobrano = `pobrano ${godzina(d.pobrano)}`, x = [];

  // pasek ocen
  const skrot = el('dl', 'wskazniki skrot');
  if (ins?.dane) {
    const ps = ins.dane.podsumowanie;
    pozycjaOceny(skrot, 'Insiderzy w 12 mies.', `${ps.zakupy} ${odmiana(ps.zakupy, 'zakup', 'zakupy', 'zakupów')} · ${ps.sprzedaze} ${odmiana(ps.sprzedaze, 'sprzedaż', 'sprzedaże', 'sprzedaży')}`, ps.ocena);
  }
  if (y) {
    for (const [et, z] of [['10 największych instytucji w kwartale', y.zmiana_instytucji], ['10 największych funduszy w kwartale', y.zmiana_funduszy]]) {
      pozycjaOceny(skrot, et, z.zmiana != null ? `${zeZnakiem(z.zmiana)} akcji` : null, { poziom: 'nd', tekst: z.tekst });
    }
  }
  if (zg?.dane) {
    const o = zg.dane.o_spolce;
    pozycjaOceny(skrot, 'Zgłoszenia 5% akcji (13D/13G)', o.length ? `ostatnie ${dzienISO(o[0].data)}` : 'brak w 2 latach',
      o.length ? { poziom: 'nd', tekst: o.some(z => z.forma.startsWith('13D')) ? 'jest 13D – inwestor aktywny' : 'tylko 13G – inwestorzy pasywni' } : null);
  }
  if (skrot.childElementCount) x.push(skrot);

  // struktura akcjonariatu (Yahoo)
  x.push(naglowekSekcji('Struktura akcjonariatu', `${d.yahoo.zrodlo} · ${pobrano}`));
  const st = y?.struktura || {};
  if (!y) x.push(brakSekcji(d.yahoo));
  else if (Object.values(st).every(v => v == null)) x.push(el('p', 'brak', 'Brak danych z Yahoo Finance o strukturze akcjonariatu.'));
  else {
    const dl = el('dl', 'statyst');
    pozycjaOceny(dl, 'Insiderzy', st.insiderzy != null ? procent(st.insiderzy, 2) : null);
    pozycjaOceny(dl, 'Instytucje', st.instytucje != null ? procent(st.instytucje, 2) : null);
    pozycjaOceny(dl, 'Instytucje w akcjach w obrocie', st.instytucje_w_obrocie != null ? procent(st.instytucje_w_obrocie, 2) : null);
    pozycjaOceny(dl, 'Liczba instytucji', st.liczba_instytucji != null ? Math.round(st.liczba_instytucji).toLocaleString('pl-PL') : null);
    x.push(dl);
  }

  // GPW: akcjonariusze z co najmniej 5% głosów i komunikaty (Bankier.pl)
  if (d.gpw) {
    const g = d.gpw;
    x.push(naglowekSekcji('Najwięksi akcjonariusze', `${g.zrodlo} · ${pobrano}`));
    if (!g.dane) x.push(brakSekcji(g));
    else {
      x.push(g.dane.akcjonariusze.length ? tabelaGrup(['Akcjonariusz', 'Akcje', 'Głosy', 'Udział w głosach', 'Data zmiany'], g.dane.akcjonariusze.map(a => [
        [a.nazwa], [lub(a.akcje, v => v.toLocaleString('pl-PL'))], [lub(a.glosy, v => v.toLocaleString('pl-PL'))], [lub(a.udzial_glosow, v => procent(v, 2))], [lub(a.data, dzienISO)]]))
        : el('p', 'brak', 'Brak tabeli akcjonariuszy w Bankier.pl.'));
      x.push(naglowekSekcji('Komunikaty o akcjonariacie', g.zrodlo));
      if (!g.dane.komunikaty.length) x.push(el('p', 'pod', 'Brak komunikatów w kategorii „Akcjonariusze”.'));
      for (const k of g.dane.komunikaty) {
        const a = el('div', 'art');
        a.append(linkZewn(k.tytul, k.url), el('span', 'czas', k.czas ? new Date(k.czas * 1000).toLocaleDateString('pl-PL') : '–'));
        x.push(a);
      }
    }
  }

  // najwięksi inwestorzy: instytucje i fundusze (Yahoo)
  if (y && (y.instytucje.length || y.fundusze.length)) {
    const dwie = el('div', 'dwie');
    for (const [tytul, kol, lista, z13f] of [['Najwięksi inwestorzy instytucjonalni', 'Instytucja', y.instytucje, true], ['Najwięksi inwestorzy – fundusze', 'Fundusz', y.fundusze, false]]) {
      const sek = el('section');
      if (!lista.length) { sek.append(naglowekSekcji(tytul, d.yahoo.zrodlo), el('p', 'brak', 'Brak danych z Yahoo Finance.')); dwie.append(sek); continue; }
      const daty = lista.map(i => i.stan_na).filter(Boolean), glowna = daty.sort((a, b) => daty.filter(v => v === b).length - daty.filter(v => v === a).length)[0];
      sek.append(naglowekSekcji(tytul, `${d.yahoo.zrodlo}${z13f ? ' (13F)' : ''}${glowna ? ` · stan na ${dzienISO(glowna)}` : ''}`),
        tabelaGrup([kol, 'Akcje', 'Udział', 'Zmiana w kwartale'], lista.map(i => {
          const n = el('span', null, i.nazwa);
          if (i.stan_na && i.stan_na !== glowna) n.append(' ', el('span', 'stempel', `stan na ${dzienISO(i.stan_na)}`));
          return [[n], [lub(i.akcje, v => duza(v, ''))], [lub(i.udzial, v => procent(v, 2))], [lub(i.zmiana, v => zeZnakiem(v, 2)), klasaZnaku(i.zmiana)]];
        })));
      dwie.append(sek);
    }
    x.push(dwie);
  }

  // transakcje insiderów (Form 4)
  if (ins) {
    x.push(naglowekSekcji('Transakcje insiderów', ins.dane ? `${ins.dane.zrodlo} · ${pobrano}` : null));
    if (!ins.dane) x.push(brakSekcji(ins));
    else {
      const ps = ins.dane.podsumowanie, t = ins.dane.transakcje;
      const kw = (v) => (v ? ` za ${duza(v, 'USD')}` : '');
      x.push(el('p', 'pod', `12 mies.: ${ps.sprzedaze} ${odmiana(ps.sprzedaze, 'zgłoszenie', 'zgłoszenia', 'zgłoszeń')} sprzedaży${kw(ps.wartosc_sprzedazy)}, ${ps.zakupy} ${odmiana(ps.zakupy, 'zgłoszenie', 'zgłoszenia', 'zgłoszeń')} zakupu${kw(ps.wartosc_zakupow)}.`));
      if (!t.length) x.push(el('p', 'pod', 'Brak transakcji insiderów w ostatnich 12 miesiącach.'));
      else {
        const box = el('div'), rysuj = (ile) => {
          const cena = (i) => (i.cena_od == null ? '–' : liczba(i.cena_od) === liczba(i.cena_do) ? `${liczba(i.cena_od)} USD` : `${liczba(i.cena_od)}–${liczba(i.cena_do)} USD`);
          const tab = tabelaGrup(['Transakcja', 'Osoba', 'Rodzaj', 'Akcje', 'Cena', 'Akcje po transakcji'], t.slice(0, ile).map(i => [
            [dzienISO(i.data)], [i.osoba], [i.rodzaj], [lub(i.akcje, akcjeZeZnakiem), klasaZnaku(i.akcje)], [cena(i)], [lub(i.po_transakcji, v => v.toLocaleString('pl-PL'))]]), 'tab-eps tekst');
          const el2 = [tab];
          if (t.length > ile) {
            const b = przycisk(`Pokaż wszystkie z 12 mies. (${t.length})`, 'btn maly');
            b.addEventListener('click', () => rysuj(t.length));
            el2.push(b);
          }
          box.replaceChildren(...el2);
        };
        rysuj(10);
        x.push(box);
      }
    }
  }

  // zgłoszenia 5% akcji (13D/13G): o spółce i złożone przez spółkę o innych emitentach
  if (zg) {
    x.push(naglowekSekcji('Zgłoszenia 5% akcji (13D/13G)', zg.dane ? `${zg.zrodlo} · ${pobrano}` : null));
    if (!zg.dane) x.push(brakSekcji(zg));
    else {
      const wiersze = (lista, pole) => lista.map(z => [[dzienISO(z.data)], [z[pole] || '– (starszy format bez danych)'], [z.forma], [lub(z.udzial, udzial)], [linkZewn('otwórz w SEC', z.url)]]);
      const o = zg.dane.o_spolce, pz = zg.dane.przez_spolke;
      x.push(o.length ? tabelaGrup(['Złożone', 'Inwestor', 'Formularz', 'Udział', 'Dokument'], wiersze(o, 'inwestor'), 'tab-eps tekst')
        : el('p', 'pod', 'Brak zgłoszeń 13D/13G z ostatnich 2 lat.'));
      if (pz.length) x.push(naglowekSekcji('Pakiety w innych spółkach', `${zg.zrodlo} · zgłoszenia 13D/13G złożone przez spółkę`),
        tabelaGrup(['Złożone', 'Spółka', 'Formularz', 'Udział', 'Dokument'], wiersze(pz, 'emitent'), 'tab-eps tekst'));
    }
  }
  p.replaceChildren(...x);
}
