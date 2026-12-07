'use strict';

const card = document.getElementById('preview-card');
function applyColors(primary, secondary) {
  if (!/^#[\da-f]{6}$/i.test(primary) || !/^#[\da-f]{6}$/i.test(secondary)) return;
  card.style.setProperty('--card-primary', primary);
  card.style.setProperty('--card-secondary', secondary);
  const rgb = primary.slice(1).match(/../g).map(x => parseInt(x, 16) / 255);
  const linear = rgb.map(x => x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4);
  card.style.setProperty('--card-text', linear[0] * .2126 + linear[1] * .7152 + linear[2] * .0722 > .179 ? '#14231e' : '#ffffff');
}
if (card) applyColors(card.dataset.primary, card.dataset.secondary);

const form = document.getElementById('card-form');
if (form) {
  const field = id => document.getElementById(id);
  const originalButtonText = field('submit-button').textContent;
  const defaults = {business: 'Tu comercio', customer: 'Nombre del cliente', description: 'Cada visita nos acerca a tu próxima recompensa.', reward: 'Algo bueno te espera'};
  const update = () => {
    Object.entries(defaults).forEach(([key, fallback]) => {
      field(`preview-${key}`).textContent = field(key).value.trim() || fallback;
    });
    const count = Math.max(1, Math.min(100, parseInt(field('stamps').value, 10) || 1));
    field('preview-stamps').textContent = count;
    field('stamp-grid').replaceChildren();
    for (let i = 0; i < Math.min(count, 12); i++) {
      const stamp = document.createElement('span');
      stamp.textContent = count > 12 && i === 11 ? `+${count - 11}` : '✦';
      field('stamp-grid').append(stamp);
    }
    ['primary', 'secondary'].forEach(key => { field(`${key}-value`).textContent = field(key).value.toUpperCase(); });
    applyColors(field('primary').value, field('secondary').value);
  };
  form.addEventListener('input', update);
  form.addEventListener('submit', () => {
    const button = field('submit-button');
    button.disabled = true;
    button.textContent = 'Preparando tarjeta…';
  });
  window.addEventListener('pageshow', () => {
    field('submit-button').disabled = false;
    field('submit-button').textContent = originalButtonText;
  });
  update();
}
