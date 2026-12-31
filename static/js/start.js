// Skaner giełdowy – Start: zwijanie panelu, nasłuch zdarzeń, pierwsze pobranie stanu i odświeżanie (ładowany jako ostatni).
// Dane z sieci trafiają do DOM wyłącznie jako tekst (textContent), nigdy jako HTML.
'use strict';

// ---------- panel z listą spółek: zwijanie (stan zapamiętany) ----------
const zwin = document.getElementById('zwin'), boczny = document.querySelector('.boczny');
function ustawZwiniecie(zw) {
  boczny.classList.toggle('zwiniety', zw);
  // zwinięty: przycisk przed „Cień poza sesją:” w górnym pasku; rozwinięty: obok nazwy aplikacji
  if (zw) document.querySelector('.pasek').prepend(zwin); else boczny.querySelector('.logo').append(zwin);
  zwin.setAttribute('aria-expanded', String(!zw));
  const opis = zw ? 'Rozwiń listę spółek' : 'Zwiń listę spółek';
  zwin.setAttribute('aria-label', opis);
  zwin.querySelector('path').setAttribute('d', zw ? 'm9 5 7 7-7 7' : 'm15 5-7 7 7 7');  // w prawo: rozwiń, w lewo: zwiń
}
zwin.addEventListener('click', () => { const zw = !boczny.classList.contains('zwiniety'); pamiec.zapisz('zwiniety', zw); ustawZwiniecie(zw); });
opisz(zwin, 'Zwiń listę spółek');
ustawZwiniecie(pamiec.wczytaj('zwiniety', false));

document.getElementById('odswiez').addEventListener('click', async () => {
  if (await wykonaj('Nie odświeżono kursów', '/api/odswiez')) setTimeout(pobierz, 500);
});
addEventListener('hashchange', () => stan && rysuj());
pobierz();
setInterval(pobierz, 15000);
setInterval(() => strona && wykresSrodsesyjny(ust.interwal) && wczytajWykres(true), 60000);
