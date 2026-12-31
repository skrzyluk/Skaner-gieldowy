// Skaner giełdowy – Ustawienia.
// Dane z sieci trafiają do DOM wyłącznie jako tekst (textContent), nigdy jako HTML.
'use strict';

// ---------- Ustawienia (D8, D10, D30): folder wyciągów, klucze API (DPAPI, nigdy nie wracają do okna), adres dla SEC ----------
async function wczytajUstawienia(bledy = {}) {
  const m = document.getElementById('glowna');
  let d;
  try { d = await pobierzJSON('/api/ustawienia'); } catch (e) {
    if (widokUstawien()) m.replaceChildren(el('p', 'kom blad', `Brak danych o ustawieniach: ${e.message}`));
    return;
  }
  if (widokUstawien()) rysujUstawienia(d, bledy);
}

// zapis jednej sekcji: odpowiedź to nowy stan ustawień albo błąd pokazany w tej sekcji
async function zapiszUstawienie(adres, dane, sekcja, przycisk_) {
  przycisk_.disabled = true;
  let d, blad = null;
  try {
    const odp = await wyslij(adres, dane);
    d = await odp.json().catch(() => ({}));
    if (!odp.ok) blad = d.detail || `HTTP ${odp.status}`;
  } catch (e) { blad = `Brak połączenia z serwerem Skanera (${e.message}).`; }
  if (!widokUstawien()) return;
  if (blad) { przycisk_.disabled = false; return wczytajUstawienia({ [sekcja]: blad }); }
  rysujUstawienia(d, {});
  if (sekcja === 'wyciag') pobierz();  // nowy wyciąg = nowa lista spółek
}

function poleUstawien(etykieta, id, wartosc, ...przyciski) {
  const p = el('div', 'pole'), l = el('label', null, etykieta), i = el('input');
  l.htmlFor = id;
  i.id = id;
  i.type = 'text';
  i.value = wartosc || '';
  p.append(l, i, ...przyciski);
  return [p, i];
}

function rysujUstawienia(d, bledy) {
  const w = el('div', 'baza-zrodel ust'), blad = (s) => (bledy[s] ? [el('p', 'kom blad', bledy[s])] : []);
  w.append(el('h1', null, 'Ustawienia'), el('p', 'pod', 'Zapisywane w folderze danych aplikacji na tym komputerze. Klucze szyfrowane kluczem Twojego konta Windows – nie da się ich odczytać na innym koncie ani komputerze.'));

  const zapiszW = przycisk('Zapisz', 'btn maly gl'), wybierz = przycisk('Wybierz folder…', 'btn maly');
  const api = window.pywebview?.api;
  const [poleW, folder] = poleUstawien('Folder z wyciągami', 'u-folder', d.folder_wyciagow, ...(api ? [wybierz] : []), zapiszW);
  wybierz.addEventListener('click', async () => { const f = await api.wybierz_folder(); if (f) folder.value = f; });
  zapiszW.addEventListener('click', () => zapiszUstawienie('/api/ustawienia/wyciag', { folder: folder.value }, 'wyciag', zapiszW));
  const x = d.wyciag, info = el('p', 'pod');
  if (x.blad) info.append(el('span', 'stan zly', `Brak portfela: ${x.blad}`));
  else info.append('Najnowszy plik: ', el('b', null, x.plik), `${x.stan_na ? ` · stan na ${dzisLubData(Date.parse(x.stan_na) / 1000)}` : ''} · arkusz Open Positions · ${x.pozycji} pozycji. Plik jest tylko czytany, nigdy kopiowany.`);
  const sw = el('section');
  sw.append(el('h2', null, 'Wyciąg XTB'), poleW, info, ...blad('wyciag'));

  const t = el('table', 'tab-eps tekst'), tb = el('tbody'), hr = el('tr');
  for (const h of ['Serwis', 'Klucz', 'Stan', '']) hr.append(el('th', null, h));
  t.append(el('thead'), tb);
  t.tHead.append(hr);
  for (const [n, k] of Object.entries(d.klucze)) {
    const r = el('tr'), pole = el('input'), stanK = el('td'), akcje = el('td');
    pole.type = 'password';
    pole.autocomplete = 'off';
    pole.setAttribute('aria-label', `Klucz ${k.nazwa}`);
    pole.placeholder = k.skad === 'ustawienia' ? 'zapisany – wpisz nowy, aby zmienić' : 'wpisz klucz';
    if (!k.skad) stanK.append(el('span', 'stan zly', 'brak klucza'), ` – brak danych z ${k.nazwa}`);
    else stanK.append(k.skad === 'ustawienia' ? 'zapisany w Ustawieniach' : el('span', 'stan slaby', `ze zmiennej środowiskowej ${k.zmienna}`));
    if (k.skad && k.kontrola) stanK.append(` · sprawdzony ${dzisLubData(k.kontrola.czas)}: `, el('span', k.kontrola.dziala ? 'stan dobry' : 'stan zly', k.kontrola.wynik));
    const zap = przycisk(k.skad ? 'Zapisz i sprawdź' : 'Zapisz', 'btn maly gl');
    zap.addEventListener('click', () => zapiszUstawienie('/api/ustawienia/klucz', { nazwa: n, klucz: pole.value }, `klucz-${n}`, zap));
    pole.addEventListener('keydown', (e) => { if (e.key === 'Enter') zap.click(); });
    akcje.append(zap);
    if (k.skad === 'ustawienia') {
      const usun = przycisk('Usuń', 'btn maly');
      usun.addEventListener('click', () => zapiszUstawienie('/api/ustawienia/klucz/usun', { nazwa: n }, `klucz-${n}`, usun));
      akcje.append(' ', usun);
    }
    const tdPole = el('td');
    tdPole.append(pole);
    const tdNazwa = el('td');
    tdNazwa.append(el('b', null, k.nazwa));
    r.append(tdNazwa, tdPole, stanK, akcje);
    tb.append(r);
  }
  const sk = el('section');
  sk.append(el('h2', null, 'Klucze API'), t, ...Object.keys(d.klucze).flatMap(n => blad(`klucz-${n}`)),
    el('p', 'pod', 'Klucz nie wraca do okna po zapisaniu. Klucz z Ustawień ma pierwszeństwo przed zmienną środowiskową. „Zapisz i sprawdź” z pustym polem sprawdza obecny klucz. Darmowe klucze: finnhub.io/register, financialmodelingprep.com, roic.ai.'));

  const zapiszS = przycisk('Zapisz', 'btn maly gl');
  const [poleS, adres] = poleUstawien('Adres kontaktowy', 'u-sec', d.sec, zapiszS);
  zapiszS.addEventListener('click', () => zapiszUstawienie('/api/ustawienia/sec', { adres: adres.value }, 'sec', zapiszS));
  const ss = el('section');
  ss.append(el('h2', null, 'SEC EDGAR'), poleS, ...(d.sec ? [] : [el('p', 'stan zly', 'Brak adresu – brak raportów spółek z USA.')]), ...blad('sec'),
    el('p', 'pod', 'SEC wymaga adresu e-mail w każdym zapytaniu (nagłówek „SkanerGieldowy adres”). Adres trafia tylko do SEC.'));
  // D105: model do tłumaczeń i ocen
  const so = el('section'), pas = el('div', 'wykres-pas');
  pas.setAttribute('role', 'group');
  pas.setAttribute('aria-label', 'Model');
  pas.append(el('span', 'etyk', 'Model'));
  for (const [id, nazwa] of Object.entries(d.modele_oceny)) {
    const b = przycisk(nazwa.replace(/^Claude /, ''));
    b.setAttribute('aria-pressed', id === d.model_oceny);
    b.addEventListener('click', () => zapiszUstawienie('/api/ustawienia/model_oceny', { model: id }, 'model', b));
    pas.append(b);
  }
  so.append(el('h2', null, 'Tłumaczenie i ocena tytułów'), pas, ...blad('model'),
    el('p', 'pod', 'Obejmuje też układanie wątków i opisy serwisów. Zmiana dotyczy nowych tytułów; gotowe tłumaczenia i oceny zostają.'));
  // D30: wybór źródeł
  const tz = el('table', 'tab-eps tekst'), tbz = el('tbody'), hz = el('tr');
  for (const h of ['Włączone', 'Źródło', 'Co daje', 'Giełdy', 'Wymaga', 'Stan']) hz.append(el('th', h === 'Włączone' ? 'wl' : null, h));
  tz.append(el('thead'), tbz);
  tz.tHead.append(hz);
  let grupaZ = null;
  for (const z of d.zrodla) {
    if (z.grupa !== grupaZ) {
      grupaZ = z.grupa;
      const g = el('tr', 'sek'), td = el('td', null, z.grupa);
      td.colSpan = 6;
      g.append(td);
      tbz.append(g);
    }
    const r = el('tr'), tdP = el('td'), pole = el('input'), stanZ = el('td');
    pole.type = 'checkbox';
    pole.checked = z.wlaczone;
    pole.setAttribute('aria-label', z.nazwa);
    pole.addEventListener('change', () => zapiszUstawienie('/api/ustawienia/zrodlo', { id: z.id, wlaczone: pole.checked }, 'zrodla', pole));
    tdP.append(pole);
    if (!z.wlaczone) stanZ.append('wyłączone');
    else if (z.uwaga) stanZ.append(z.id === 'portale' ? z.uwaga : el('span', 'stan zly', z.uwaga));
    else stanZ.append('włączone');
    r.append(tdP, el('td', null, z.nazwa), el('td', null, z.co), el('td', null, z.gieldy), el('td', null, z.wymaga), stanZ);
    tbz.append(r);
  }
  const sz = el('section');
  sz.append(el('h2', null, 'Źródła danych'), tz, ...blad('zrodla'),
    el('p', 'pod', 'Wyłączone źródło nie jest odpytywane; w oknie spółki widać przy nim „wyłączone w Ustawieniach” zamiast braku danych.'));
  // D135: dziennik aplikacji w oknie terminala
  const sl = el('section'), logi = przycisk('Pokaż logi', 'btn maly'), monitoring = przycisk('Otwórz monitoring', 'btn maly');
  logi.addEventListener('click', () => wykonaj('Nie otwarto logów', '/api/ustawienia/logi'));
  monitoring.addEventListener('click', () => wykonaj('Nie otwarto monitoringu', '/api/ustawienia/monitoring'));
  sl.append(el('h2', null, 'Logi aplikacji'), logi, ' ', monitoring);
  w.append(sw, sk, ss, so, sz, sl);
  document.getElementById('glowna').replaceChildren(w);
}
