// D31: dymki z objaśnieniami (opisy w opisy.js) – wspólne dla aplikacji i makiety.
// Pokazuje się po najechaniu myszą na obszar wskaźnika albo po przejściu na niego klawiszem Tab; bez ikony „?”.
// Znika po zjechaniu myszą z obszaru, po przejściu Tab dalej i po Esc. Na sam dymek można najechać (WCAG 1.4.13).
'use strict';

function opisz(e, klucz) {
  const t = window.OPISY?.[klucz];
  if (!t) return e;
  e.dataset.opis = t;
  if (!e.matches('button, a, select, input')) e.tabIndex = 0;  // dostęp z klawiatury
  return e;
}

// strona statyczna (makieta): opisy według etykiet dt, nagłówków h2 i grup przycisków
function opiszStrone(korzen = document) {
  korzen.querySelectorAll('dl > div').forEach(d => { const dt = d.querySelector('dt'); if (dt) opisz(d, dt.textContent.trim()); });
  korzen.querySelectorAll('h2').forEach(h => opisz(h, (h.firstChild?.textContent || '').trim()));
  korzen.querySelectorAll('[role="group"][aria-label]').forEach(g => opisz(g, g.getAttribute('aria-label')));
}

const dymek = document.createElement('div');
dymek.className = 'dymek';
dymek.id = 'dymek';
dymek.setAttribute('role', 'tooltip');
dymek.hidden = true;
document.body.append(dymek);
let celDymka = null, zwloka = null;

function pokazDymek(cel) {
  ukryjDymek();
  celDymka = cel;
  // {ocena}, {portale}, {wydarzenia}, {raporty}, {podsumowania}, {analiza_…}: nazwa modelu AI z serwera (ai.nazwy_modeli), żeby zmiana modelu nie wymagała poprawek w opisach
  dymek.textContent = cel.dataset.opis.replace(/\{(ocena|portale|wydarzenia|raporty|podsumowania|analiza_sonnet|analiza_opus|analiza_sol|analiza_astra)\}/g, (_, k) => window.MODELE?.[k] || 'model AI');
  dymek.hidden = false;
  cel.setAttribute('aria-describedby', 'dymek');
  const r = cel.getBoundingClientRect(), w = dymek.offsetWidth, h = dymek.offsetHeight;
  dymek.style.left = `${Math.max(8, Math.min(r.left, innerWidth - w - 8))}px`;
  dymek.style.top = `${r.bottom + 6 + h > innerHeight - 8 ? Math.max(8, r.top - h - 6) : r.bottom + 6}px`;
}

function ukryjDymek() {
  clearTimeout(zwloka);
  celDymka?.removeAttribute('aria-describedby');
  celDymka = null;
  dymek.hidden = true;
}

// mysz: pokaz po 300 ms na obszarze, ukrycie po zjechaniu (100 ms zapasu na przejście na sam dymek)
document.addEventListener('mouseover', (e) => {
  if (dymek.contains(e.target)) { clearTimeout(zwloka); return; }
  const cel = e.target.closest?.('[data-opis]');
  if (cel && cel === celDymka) { clearTimeout(zwloka); return; }
  clearTimeout(zwloka);
  if (cel) zwloka = setTimeout(() => pokazDymek(cel), 300);
  else if (celDymka) zwloka = setTimeout(ukryjDymek, 100);
});
document.documentElement.addEventListener('mouseleave', () => { if (celDymka) ukryjDymek(); });
// klawiatura: dymek elementu z fokusem; Tab dalej przenosi albo chowa
document.addEventListener('focusin', (e) => { const cel = e.target.closest?.('[data-opis]'); if (cel) pokazDymek(cel); else if (celDymka) ukryjDymek(); });
document.addEventListener('focusout', (e) => { if (!e.relatedTarget?.closest?.('[data-opis]') && celDymka) ukryjDymek(); });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && celDymka) ukryjDymek(); });
addEventListener('scroll', ukryjDymek, true);
