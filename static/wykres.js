// Wykres kursu (D27): świece Heikin Ashi w Lightweight Charts, cień poza sesją zaznaczonych giełd,
// kropki zdarzeń (D107): kolor = reakcja kursu w pierwszej sesji po wydarzeniu, szczegóły w dymku pod kursorem.
// D32: świece pełne, wzrost zielony, spadek czerwony. Świece HA są uśrednione - ceny rzeczywiste (OHLC) pokazuje legenda pod kursorem, a bieżący kurs osobna linia.
'use strict';

const LC = window.LightweightCharts;
const KOLORY = { wzrost: '#22C55E', spadek: '#EF4444', cien: 'rgba(169, 180, 173, 0.09)', brak: '#3B82F6', nieznany: '#A9B4AD' };
// interwał -> [długość świecy w sekundach, najdłuższy zakres w dniach (limit Yahoo)]
const INTERWALY = { '1m': [60, 7], '5m': [300, 60], '15m': [900, 60], '30m': [1800, 60], '1h': [3600, 730],
  '4h': [14400, 730], '1d': [86400, null], '1wk': [604800, null], '1mo': [2592000, null] };
const ZAKRESY = { '1d': 1, '5d': 5, '1mo': 31, '3mo': 92, '6mo': 183, 'ytd': 366, '1y': 366, '5y': 1827, 'max': null };
const dozwolone = (i, z) => INTERWALY[i][1] == null || (ZAKRESY[z] != null && ZAKRESY[z] <= INTERWALY[i][1]);
const srodsesyjny = (i) => INTERWALY[i][0] < 86400;

function heikinAshi(swiece) {
  let po, pc;
  return swiece.map((b, i) => {
    const c = (b.o + b.h + b.l + b.c) / 4, o = i ? (po + pc) / 2 : (b.o + b.c) / 2;
    po = o; pc = c;
    return { o, c, h: Math.max(b.h, o, c), l: Math.min(b.l, o, c) };
  });
}

// minuty od północy i dzień tygodnia w strefie giełdy
const formaty = {};
function wStrefie(sek, strefa) {
  formaty[strefa] ??= new Intl.DateTimeFormat('en-GB', { timeZone: strefa, weekday: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  const c = Object.fromEntries(formaty[strefa].formatToParts(new Date(sek * 1000)).map(p => [p.type, p.value]));
  return { min: +c.hour * 60 + +c.minute, weekend: c.weekday === 'Sat' || c.weekday === 'Sun' };
}
const minuty = (hhmm) => { const [h, m] = hhmm.split(':'); return +h * 60 + +m; };

// Czy chwila (sekundy UTC) wypada w dniu i godzinach sesji giełdy; zPrzerwa - przerwa obiadowa liczy się jak sesja.
function wSesji(sek, gielda, zPrzerwa = false) {
  const s = wStrefie(sek, gielda.strefa), min = s.min;
  if (s.weekend || min < minuty(gielda.otwarcie) || min >= minuty(gielda.zamkniecie)) return false;
  return zPrzerwa || !gielda.przerwa || min < minuty(gielda.przerwa[0]) || min >= minuty(gielda.przerwa[1]);
}

// Odcinki świecy poza sesją, jako ułamki jej szerokości [od, do]; próbkowanie co 1/24 świecy.
function pozaSesja(t, dlugosc, gielda) {
  const N = 24, wynik = [];
  for (let k = 0; k < N; k++) {
    if (wSesji(t + (k + 0.5) * dlugosc / N, gielda)) continue;
    const ost = wynik[wynik.length - 1];
    if (ost && ost[1] === k / N) ost[1] = (k + 1) / N; else wynik.push([k / N, (k + 1) / N]);
  }
  return wynik;
}

class CienSesji {
  constructor() { this.odcinki = []; this.wykres = null; this.odswiez = null; }
  attached({ chart, requestUpdate }) { this.wykres = chart; this.odswiez = requestUpdate; }
  detached() { this.wykres = null; }
  ustaw(odcinki) { this.odcinki = odcinki; this.odswiez?.(); }
  paneViews() {
    return [{
      zOrder: () => 'bottom',
      renderer: () => ({
        draw: (cel) => {
          const ts = this.wykres?.timeScale();
          if (!ts || !this.odcinki.length) return;
          const szer = ts.options().barSpacing;
          cel.useBitmapCoordinateSpace(({ context, bitmapSize, horizontalPixelRatio: r }) => {
            context.fillStyle = KOLORY.cien;
            for (const { czas, fr } of this.odcinki) {
              const x = ts.timeToCoordinate(czas);
              if (x == null) continue;
              for (const [a, b] of fr) {
                const x0 = (x - szer / 2 + a * szer) * r;
                context.fillRect(Math.floor(x0), 0, Math.ceil((b - a) * szer * r), bitmapSize.height);
              }
            }
          });
        },
      }),
    }];
  }
}

class Kropki {
  constructor() { this.punkty = []; this.wykres = null; this.odswiez = null; }
  attached({ chart, requestUpdate }) { this.wykres = chart; this.odswiez = requestUpdate; }
  detached() { this.wykres = null; }
  ustaw(punkty) { this.punkty = punkty; this.odswiez?.(); }
  paneViews() {
    return [{
      zOrder: () => 'top',
      renderer: () => ({
        draw: (cel) => {
          const ts = this.wykres?.timeScale();
          if (!ts || !this.punkty.length) return;
          cel.useBitmapCoordinateSpace(({ context: c, bitmapSize, horizontalPixelRatio: r, verticalPixelRatio: v }) => {
            c.lineWidth = 1.5 * r;
            for (const { czas, wplyw, poziom } of this.punkty) {
              const x = ts.timeToCoordinate(czas);
              if (x == null) continue;
              c.strokeStyle = c.fillStyle = KOLORY[wplyw || 'nieznany'];
              c.beginPath();
              c.arc(x * r, bitmapSize.height - (9 + poziom * 12) * v, (wplyw ? 4.5 : 3.75) * r, 0, 2 * Math.PI);
              if (wplyw) c.fill(); else c.stroke();  // pusta: reakcja jeszcze nieznana
            }
          });
        },
      }),
    }];
  }
}

const liczbaW = (x) => x.toLocaleString('pl-PL', { minimumFractionDigits: 2, maximumFractionDigits: x < 10 ? 4 : 2 });
// czas świecy śródsesyjnej przesunięty o strefę komputera, bo biblioteka wyświetla czas UTC
const lokalnie = (t) => t - new Date(t * 1000).getTimezoneOffset() * 60;

// Pole między kursem a celem (D128): zielone, gdy cel jest powyżej kursu, czerwone, gdy poniżej. Punkty: { time, kurs, cel }.
class Wypelnienie {
  constructor(punkty) { this.punkty = punkty; }
  attached({ chart, series }) { this.wykres = chart; this.seria = series; }
  paneViews() {
    return [{
      zOrder: () => 'bottom',
      renderer: () => ({
        draw: (plotno) => plotno.useBitmapCoordinateSpace(({ context: c, horizontalPixelRatio: r, verticalPixelRatio: v }) => {
          const p = this.punkty.map(d => ({ x: this.wykres.timeScale().timeToCoordinate(d.time) * r,
            k: this.seria.priceToCoordinate(d.kurs) * v, c: this.seria.priceToCoordinate(d.cel) * v }));
          // jeden kształt na odcinek między przecięciami linii: osobne paski dawałyby widoczne szwy
          const pole = (o) => {
            c.fillStyle = o.some(q => q.c < q.k) ? 'rgba(34, 197, 94, .20)' : 'rgba(239, 68, 68, .28)';  // piksele rosną w dół
            c.beginPath();
            o.forEach(q => c.lineTo(q.x, q.k));
            o.toReversed().forEach(q => c.lineTo(q.x, q.c));
            c.fill();
          };
          let odcinek = [];
          p.forEach((q, i) => {
            const o = p[i - 1], ro = o && o.k - o.c, rq = q.k - q.c;
            if (o && ro * rq < 0) {
              const u = ro / (ro - rq), y = o.k + u * (q.k - o.k), s = { x: o.x + u * (q.x - o.x), k: y, c: y };
              pole([...odcinek, s]);
              odcinek = [s];
            }
            odcinek.push(q);
          });
          pole(odcinek);
        }),
      }),
    }];
  }
}

// Cele pojedynczych biur (D128): puste kropki bez linii, żeby nie wyglądały na średnią. Punkty: { time, cel }.
class KropkiCelow {
  constructor(punkty) { this.punkty = punkty; }
  attached({ chart, series }) { this.wykres = chart; this.seria = series; }
  autoscaleInfo() {  // skala obejmuje także cele spoza zakresu kursu
    const c = this.punkty.map(p => p.cel);
    return { priceRange: { minValue: Math.min(...c), maxValue: Math.max(...c) } };
  }
  paneViews() {
    return [{
      zOrder: () => 'top',
      renderer: () => ({
        draw: (plotno) => plotno.useBitmapCoordinateSpace(({ context: c, horizontalPixelRatio: r, verticalPixelRatio: v }) => {
          c.lineWidth = 2 * r;
          c.strokeStyle = '#C9A55A';
          c.fillStyle = '#121614';
          for (const p of this.punkty) {
            c.beginPath();
            c.arc(this.wykres.timeScale().timeToCoordinate(p.time) * r, this.seria.priceToCoordinate(p.cel) * v, 4.5 * r, 0, 2 * Math.PI);
            c.fill(); c.stroke();
          }
        }),
      }),
    }];
  }
}

class Wykres {
  // opisZdarzenia(zdarzenie) -> element do dymka
  constructor(kontener, legenda, opisZdarzenia) {
    this.legenda = legenda;
    this.kontener = kontener;
    this.opisZdarzenia = opisZdarzenia;
    this.pokazane = [];
    this.dymek = document.createElement('div');
    this.dymek.className = 'dymek dymek-zd';
    this.dymek.hidden = true;
    kontener.append(this.dymek);
    this.chart = LC.createChart(kontener, {
      autoSize: true,
      layout: { background: { color: '#121614' }, textColor: '#A9B4AD', fontFamily: "'Libre Franklin', 'Segoe UI', sans-serif", fontSize: 12 },
      grid: { vertLines: { color: '#1E2420' }, horzLines: { color: '#1E2420' } },
      rightPriceScale: { borderColor: '#2B332F' },
      timeScale: { borderColor: '#2B332F', rightOffset: 4 },
      crosshair: { mode: LC.CrosshairMode.Normal },
      localization: { locale: 'pl-PL', priceFormatter: liczbaW },
    });
    this.seria = this.chart.addSeries(LC.CandlestickSeries, {
      upColor: KOLORY.wzrost, borderUpColor: KOLORY.wzrost, wickUpColor: KOLORY.wzrost,
      downColor: KOLORY.spadek, borderDownColor: KOLORY.spadek, wickDownColor: KOLORY.spadek,
      priceLineVisible: false, lastValueVisible: false,
    });
    this.cien = new CienSesji();
    this.seria.attachPrimitive(this.cien);
    this.kropki = new Kropki();
    this.seria.attachPrimitive(this.kropki);
    this.liniaKursu = null;
    this.swiece = []; this.ha = []; this.czasy = []; this.puste = [];
    this.chart.subscribeCrosshairMove((p) => { this.pokazOHLC(p); this.pokazZdarzenia(p); });
  }

  ustaw(swiece, interwal, zachowajWidok = false) {
    const widok = zachowajWidok ? this.chart.timeScale().getVisibleLogicalRange() : null;
    this.swiece = swiece;
    this.interwal = interwal;
    const sr = srodsesyjny(interwal);
    this.czasy = swiece.map(b => (sr ? lokalnie(b.t) : b.t));
    this.ha = heikinAshi(swiece);
    this.puste = this.policzPuste(this.gieldy ?? []);
    this.wstawDane();
    this.chart.applyOptions({ timeScale: { timeVisible: sr, secondsVisible: false } });
    if (widok) this.chart.timeScale().setVisibleLogicalRange(widok); else this.chart.timeScale().fitContent();
    this.pokazOHLC(null);
  }

  // świece + puste miejsca (D54) w kolejności czasu
  wstawDane() {
    const dane = this.ha.map((h, i) => ({ time: this.czasy[i], open: h.o, high: h.h, low: h.l, close: h.c }));
    this.seria.setData(this.puste.length ? [...dane, ...this.puste.map(t => ({ time: lokalnie(t) }))].sort((a, b) => a.time - b.time) : dane);
  }

  // D54: godziny sesji zaznaczonych giełd bez notowań spółki dostają puste miejsca na osi czasu,
  // żeby cień pokazywał sesję każdej giełdy, także gdy nie pokrywa się z notowaniami spółki (np. Hongkong i USA)
  policzPuste(gieldy) {
    const puste = [];
    if (!this.interwal || !srodsesyjny(this.interwal) || !gieldy.length) return puste;
    const dl = INTERWALY[this.interwal][0];
    for (let i = 0; i + 1 < this.swiece.length; i++) {
      for (let t = this.swiece[i].t + dl; t < this.swiece[i + 1].t; t += dl) {
        if (gieldy.some(g => wSesji(t + dl / 2, g, true) || wSesji(t, g, true))) puste.push(t);
      }
    }
    return puste;
  }

  cieniuj(gieldy) {
    this.gieldy = gieldy;
    const sr = this.interwal && srodsesyjny(this.interwal) && gieldy.length;
    const dl = sr ? INTERWALY[this.interwal][0] : 0;
    const puste = this.policzPuste(gieldy);
    if (puste.join() !== this.puste.join()) {
      this.puste = puste;
      this.wstawDane();
      this.chart.timeScale().fitContent();
    }
    if (!sr) { this.cien.ustaw([]); return; }
    const odcinki = [];
    const sloty = [...this.swiece.map((b, i) => [b.t, this.czasy[i]]), ...puste.map(t => [t, lokalnie(t)])];
    for (const g of gieldy) {
      for (const [t, czas] of sloty) {
        const fr = pozaSesja(t, dl, g);
        if (fr.length) odcinki.push({ czas, fr });
      }
    }
    this.cien.ustaw(odcinki);
  }

  // zdarzenia [{t: sekundy UTC, data: 'RRRR-MM-DD', wplyw}]: kropki tych, które mieszczą się w świecach; kilka przy jednej świecy - jedna nad drugą
  zaznacz(lista) {
    const n = this.swiece.length, pokazane = [];
    if (n) {
      const dl = INTERWALY[this.interwal][0], dzis = new Date().toISOString().slice(0, 10);
      for (const z of lista) {
        let i;
        if (srodsesyjny(this.interwal)) i = z.t >= this.swiece[0].t ? this.swiece.findIndex(b => b.t + dl > z.t) : -1;
        else if (this.interwal === '1d') i = z.data >= this.swiece[0].t ? this.swiece.findIndex(b => b.t >= z.data) : -1;
        else {
          i = this.swiece.findLastIndex(b => b.t <= z.data);
          if (i === n - 1 && z.data > dzis) i = -1;
        }
        if (i >= 0) pokazane.push({ ...z, czas: this.czasy[i] });
      }
    }
    const ile = new Map();
    this.kropki.ustaw(pokazane.map(z => {
      const poziom = ile.get(z.czas) ?? 0;
      ile.set(z.czas, poziom + 1);
      return { czas: z.czas, wplyw: z.wplyw, poziom };
    }));
    this.pokazane = pokazane;
    this.dymek.hidden = true;
    return pokazane;
  }

  pokazZdarzenia(p) {
    const tu = p?.point ? this.pokazane.filter(z => z.czas === p.time) : [];
    this.dymek.hidden = !tu.length;
    if (!tu.length) return;
    this.dymek.replaceChildren(...tu.map(this.opisZdarzenia));
    const x = this.chart.timeScale().timeToCoordinate(p.time), szer = this.kontener.clientWidth, zPrawej = x > szer / 2;
    this.dymek.style.left = zPrawej ? 'auto' : `${x + 14}px`;
    this.dymek.style.right = zPrawej ? `${szer - x + 14}px` : 'auto';
  }

  kurs(cena) {
    if (this.liniaKursu) this.seria.removePriceLine(this.liniaKursu);
    this.liniaKursu = cena == null ? null : this.seria.createPriceLine({
      price: cena, color: '#A9B4AD', lineWidth: 1, lineStyle: LC.LineStyle.Dashed, axisLabelVisible: true, title: 'kurs',
    });
  }

  pokazOHLC(p) {
    const i = p?.time != null ? this.czasy.indexOf(p.time) : this.swiece.length - 1;
    const b = this.swiece[i];
    if (!b) { this.legenda.textContent = p?.time != null ? 'brak notowań spółki w tej godzinie' : ''; return; }
    const d = srodsesyjny(this.interwal)
      ? new Date(b.t * 1000).toLocaleString('pl-PL', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
      : new Date(b.t).toLocaleDateString('pl-PL');
    this.legenda.textContent = `${d} · ceny rzeczywiste: otwarcie ${liczbaW(b.o)} · maks. ${liczbaW(b.h)} · min. ${liczbaW(b.l)} · zamknięcie ${liczbaW(b.c)}`;
  }
}

window.Wykres = Wykres;
window.kolorZdarzenia = (wplyw) => KOLORY[wplyw];
window.wykresDozwolone = dozwolone;
window.wykresSrodsesyjny = srodsesyjny;
