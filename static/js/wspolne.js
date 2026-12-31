// Skaner giełdowy – wspólne: stałe, pamięć ustawień okna, stan, el(), formatowanie, ponow(), wyslij(). Pliki w static/js ładuje index.html po kolei.
// Dane z sieci i z wyciągu trafiają do DOM wyłącznie jako tekst (textContent), nigdy jako HTML.
'use strict';

const NAZWY_GIELD = { ny: 'USA', wa: 'GPW', pa: 'Paryż', lo: 'Londyn', de: 'Frankfurt', nl: 'Amsterdam', ma: 'Madryt',
  mi: 'Mediolan', zu: 'Zurych', ko: 'Kopenhaga', st: 'Sztokholm', os: 'Oslo', he: 'Helsinki', br: 'Bruksela', li: 'Lizbona', pr: 'Praga' };
const KOLEJNOSC = Object.keys(NAZWY_GIELD);
const ETYKIETY_INTERWALOW = [['1m', '1 min'], ['5m', '5 min'], ['15m', '15 min'], ['30m', '30 min'], ['1h', '1 godz.'],
  ['4h', '4 godz.'], ['1d', 'Dzień'], ['1wk', 'Tydzień'], ['1mo', 'Miesiąc']];
const ETYKIETY_ZAKRESOW = [['1d', '1D', '1 dzień'], ['5d', '5D', '5 dni'], ['1mo', '1M', '1 miesiąc'], ['3mo', '3M', '3 miesiące'],
  ['6mo', '6M', '6 miesięcy'], ['ytd', 'Od pocz. roku'], ['1y', '1R', '1 rok'], ['5y', '5L', '5 lat'], ['max', 'Maks.']];

const pamiec = {
  wczytaj: (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  zapisz: (k, v) => localStorage.setItem(k, JSON.stringify(v)),
};
const ust = { interwal: pamiec.wczytaj('interwal', '1h'), zakres: pamiec.wczytaj('zakres', '5d'), cien: pamiec.wczytaj('cien', ['ny']) };
let stan = null, strona = null;  // strona: { ticker, wykres, ... } zbudowanej strony spółki

function el(tag, klasa, tekst) {
  const e = document.createElement(tag);
  if (klasa) e.className = klasa;
  if (tag === 'h2' && tekst) e.append(opisz(el('span', null, tekst), tekst.trim()));  // dymek tylko na tytule, nie na całej szerokości
  else if (tekst != null) e.textContent = tekst;
  return e;
}

// D111: ponowne odpytanie o zadanie w tle – jeden zegar na nazwę, tylko dla wciąż otwartej strony spółki; bez ms: samo kasowanie
function ponow(s, nazwa, ms, fn) {
  clearTimeout((s.zegary ||= {})[nazwa]);
  if (ms) s.zegary[nazwa] = setTimeout(() => { if (s === strona) fn(); }, ms);
}

function przycisk(tekst, klasa) { const b = el('button', klasa, tekst); b.type = 'button'; return b; }

const liczba = (x, miejsca = 2) => x.toLocaleString('pl-PL', { minimumFractionDigits: miejsca, maximumFractionDigits: miejsca });

function godzina(sek, zSekundami = false) {
  const d = new Date(sek * 1000), dzis = new Date();
  const g = d.toLocaleTimeString('pl-PL', { hour: '2-digit', minute: '2-digit', ...(zSekundami && { second: '2-digit' }) });
  if (d.toDateString() === dzis.toDateString()) return g;
  return `${d.toLocaleDateString('pl-PL', { day: '2-digit', month: '2-digit' })} ${g}`;
}

function zmiana(kurs) {
  if (kurs.zmiana_proc == null) return { tekst: 'bez zmiany dziennej', klasa: 'bd' };
  const z = kurs.zmiana_proc;
  return { tekst: `${z > 0 ? '▲' : z < 0 ? '▼' : '■'} ${liczba(Math.abs(z))}%`, klasa: z > 0 ? 'w' : z < 0 ? 's' : '' };
}

const wszystkiePozycje = () => [...(stan?.portfel?.pozycje || []), ...(stan?.obserwowane || []), ...(stan?.przegladane || []), ...(stan?.rynki || [])];
// D84: kryptowaluty (kr) i pary walut (fx) – stała lista, bez zakładek spółki
const RYNKI = { kr: 'kryptowaluta', fx: 'para walut' };
const jestRynek = (poz) => poz?.gielda in RYNKI;
const para = (poz) => poz.gielda === 'kr' ? `${poz.symbol}/USD` : `${poz.symbol.slice(0, 3)}/${poz.symbol.slice(3)}`;
function wybrany() {
  const t = decodeURIComponent(location.hash.slice(1));  // D116: bez wyboru żadna spółka nie jest wczytywana
  return wszystkiePozycje().find(p => p.ticker === t);
}
function lista(ticker) {
  if (stan.obserwowane.some(p => p.ticker === ticker)) return 'obserwowane';
  return stan.przegladane.some(p => p.ticker === ticker) ? 'przegladane' : 'portfel';
}

// D130: pasek błędu nad treścią, wspólny dla wszystkich widoków; zostaje do zamknięcia
const pasekBledu = document.getElementById('pasek-bledu');
function pokazBlad(tekst) {
  pasekBledu.querySelector('span').textContent = tekst;
  pasekBledu.hidden = false;
}
pasekBledu.querySelector('button').addEventListener('click', () => { pasekBledu.hidden = true; });
// e.error puste: ostrzeżenie przeglądarki (np. ResizeObserver), nie błąd skryptu
addEventListener('error', (e) => { if (e.error) pokazBlad(`Błąd w oknie aplikacji: ${e.error.message}`); });
addEventListener('unhandledrejection', (e) => pokazBlad(`Błąd w oknie aplikacji: ${e.reason?.message || e.reason}`));

const wyslij = (adres, dane) => fetch(adres, { method: 'POST', headers: { 'X-Skaner': '1', 'Content-Type': 'application/json' }, body: JSON.stringify(dane ?? {}) });

// akcja przycisku bez własnego miejsca na błąd: powód trafia na pasek błędu; true = wykonana
async function wykonaj(co, adres, dane) {
  try {
    const odp = await wyslij(adres, dane);
    if (odp.ok) return true;
    pokazBlad(`${co}: ${(await odp.json().catch(() => ({}))).detail || `HTTP ${odp.status}`}`);
  } catch (e) { pokazBlad(`${co}: brak połączenia z serwerem Skanera (${e.message}).`); }
  return false;
}
