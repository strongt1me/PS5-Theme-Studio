/* Procedural demo game covers (SVG data URIs) — colourful stand-ins for the user's real games. */

const NAMES = ['Aurora Drift', 'Neon Rush', 'Skyward', 'Hollow Peaks', 'Ashen Gate', 'Tidebound', 'Last Signal', 'Ember Court',
  'Verdant', 'Starfall', 'Iron Dune', 'Moonlit', 'Crimson Tide', 'Glacier', 'Pulse', 'Nightfall'];
const HUES = [212, 305, 28, 150, 355, 188, 262, 12, 120, 235, 42, 280, 340, 200, 320, 250];

const cache = new Map();

function svgFor(i) {
  const h = HUES[i % HUES.length], h2 = (h + 48) % 360, kind = i % 6;
  const name = NAMES[i % NAMES.length].toUpperCase();
  const [a, b] = name.split(' ');
  let art = '';
  if (kind === 0) art = `<circle cx="150" cy="170" r="70" fill="hsl(${h2},90%,70%)" opacity=".9"/><path d="M0 300 L90 190 L150 250 L220 160 L300 270 V450 H0z" fill="hsl(${h},50%,14%)"/><path d="M0 340 L110 250 L190 310 L300 230 V450 H0z" fill="hsl(${h},45%,9%)"/>`;
  else if (kind === 1) art = `<g stroke="hsl(${h2},100%,65%)" stroke-width="2" opacity=".85">${Array.from({ length: 9 }, (_, k) => `<path d="M${k * 38 - 30} 450 L150 230"/>`).join('')}${Array.from({ length: 6 }, (_, k) => `<path d="M0 ${240 + k * k * 8} H300"/>`).join('')}</g><circle cx="150" cy="190" r="52" fill="hsl(${h},100%,60%)"/>`;
  else if (kind === 2) art = `<path d="M-20 330 Q80 230 150 300 T320 280 V450 H-20z" fill="hsl(${h},60%,18%)"/><path d="M-20 380 Q90 300 170 350 T320 340 V450 H-20z" fill="hsl(${h2},55%,12%)"/>${[[60, 80], [210, 60], [250, 140], [110, 130], [170, 40]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="2.2" fill="#fff" opacity=".9"/>`).join('')}<circle cx="215" cy="120" r="30" fill="hsl(${h2},80%,85%)"/>`;
  else if (kind === 3) art = `<path d="M150 70 L225 200 L150 330 L75 200z" fill="hsl(${h2},85%,62%)"/><path d="M150 70 L225 200 L150 330z" fill="hsl(${h},85%,48%)"/><path d="M150 330 L150 450" stroke="hsl(${h2},80%,60%)" stroke-width="3" opacity=".6"/>`;
  else if (kind === 4) art = `${Array.from({ length: 7 }, (_, k) => `<path d="M-10 ${200 + k * 30} Q75 ${160 + k * 30} 150 ${200 + k * 30} T310 ${200 + k * 30}" fill="none" stroke="hsl(${(h + k * 14) % 360},80%,${50 + k * 3}%)" stroke-width="10" opacity="${0.9 - k * 0.08}"/>`).join('')}<circle cx="150" cy="130" r="40" fill="hsl(${h2},95%,75%)"/>`;
  else art = `${Array.from({ length: 5 }, (_, k) => `<rect x="${40 + k * 44}" y="${300 - (k % 3) * 60 - 40}" width="34" height="${200 + (k % 3) * 60}" fill="hsl(${h},55%,${12 + k * 4}%)"/>`).join('')}<circle cx="150" cy="150" r="46" fill="none" stroke="hsl(${h2},95%,70%)" stroke-width="6"/><circle cx="150" cy="150" r="14" fill="hsl(${h2},95%,70%)"/>`;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 450" preserveAspectRatio="xMidYMid slice"><defs><linearGradient id="g" x1="0" y1="0" x2=".5" y2="1"><stop offset="0" stop-color="hsl(${h},70%,38%)"/><stop offset="1" stop-color="hsl(${h2},75%,12%)"/></linearGradient><linearGradient id="s" x1="0" y1="0" x2="0" y2="1"><stop offset=".55" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".78"/></linearGradient></defs><rect width="300" height="450" fill="url(#g)"/>${art}<rect width="300" height="450" fill="url(#s)"/><text x="150" y="${b ? 372 : 392}" text-anchor="middle" font-family="Impact,Arial Black,sans-serif" font-size="${a.length > 7 ? 38 : 46}" letter-spacing="3" fill="#fff">${a}</text>${b ? `<text x="150" y="412" text-anchor="middle" font-family="Arial,sans-serif" font-weight="700" font-size="24" letter-spacing="9" fill="hsl(${h2},90%,78%)">${b}</text>` : ''}</svg>`;
}

/** CSS `url(...)` of demo cover i */
export function cover(i) {
  const k = ((i % NAMES.length) + NAMES.length) % NAMES.length;
  let u = cache.get(k);
  if (!u) { u = `url("data:image/svg+xml;utf8,${encodeURIComponent(svgFor(k))}")`; cache.set(k, u); }
  return u;
}

export const gameName = (i) => NAMES[((i % NAMES.length) + NAMES.length) % NAMES.length];
