// Skaner giełdowy – Wyszukiwarka (Ctrl+K).
// Dane z sieci trafiają do DOM wyłącznie jako tekst (textContent), nigdy jako HTML.
'use strict';

// ---------- wyszukiwarka (D23): Ctrl+K, podpowiedzi z Yahoo Search ----------
const okno = document.getElementById('okno-szukaj'), fraza = document.getElementById('fraza'), wynikiEl = document.getElementById('wyniki');
let opoznienie = null, nrSzukania = 0;
function otworzSzukaj() { if (!okno.open) { okno.showModal(); fraza.select(); } }
document.getElementById('szukaj').addEventListener('click', otworzSzukaj);
addEventListener('keydown', (e) => { if (e.ctrlKey && e.key.toLowerCase() === 'k') { e.preventDefault(); otworzSzukaj(); } });
fraza.addEventListener('input', () => {
  clearTimeout(opoznienie);
  opoznienie = setTimeout(async () => {
    const q = fraza.value.trim(), nr = ++nrSzukania;
    if (!q) { wynikiEl.replaceChildren(); return; }
    wynikiEl.replaceChildren(el('p', 'pod', 'Szukanie…'));
    try {
      const odp = await fetch(`/api/szukaj?q=${encodeURIComponent(q)}`), d = await odp.json();
      if (nr !== nrSzukania) return;
      if (!odp.ok) throw new Error(d.detail || `HTTP ${odp.status}`);
      wynikiEl.replaceChildren(...(d.wyniki.length ? d.wyniki.map(w => {
        const b = przycisk(null);
        b.setAttribute('role', 'listitem');
        const rodzaj = { ETF: 'ETF', KRYPTO: null, WALUTA: null }[w.kategoria] ?? 'akcje';  // D84: kryptowaluty i waluty bez dopisku
        b.append(el('b', null, w.symbol), el('span', null, w.nazwa), el('span', 'g', !w.ticker ? `${w.gielda} · giełda nieobsługiwana` : rodzaj ? `${w.gielda} · ${rodzaj}` : w.gielda));
        b.disabled = !w.ticker;
        b.addEventListener('click', async () => {
          okno.close();  // najpierw: pasek błędu leży pod oknem wyszukiwarki
          if (w.kategoria !== 'KRYPTO' && w.kategoria !== 'WALUTA' && !await wykonaj('Nie otwarto spółki', '/api/otworz', { ticker: w.ticker, nazwa: w.nazwa, kategoria: w.kategoria })) return;
          location.hash = encodeURIComponent(w.ticker);
          pobierz();
        });
        return b;
      }) : [el('p', 'pod', 'Brak wyników.')]), ...[d.blad_gpw, d.blad_yahoo].filter(Boolean).map(x => el('p', 'pod', x)));
    } catch (e) {
      if (nr === nrSzukania) wynikiEl.replaceChildren(el('p', 'kom blad', `Brak danych z Yahoo Finance: ${e.message}`));
    }
  }, 300);
});
fraza.addEventListener('keydown', (e) => { if (e.key === 'Enter') wynikiEl.querySelector('button:not([disabled])')?.click(); });
