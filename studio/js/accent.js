// The accent colour for a hue, readable in both looks: text in the accent colour, and the text on the accent's
// buttons and badges, keep a contrast of at least 4.5:1 (WCAG 2.1 AA) for every hue. A light hue (teal, orange)
// gets dark text on its buttons, a dark one (blue, violet) white text; the lightness moves only as far as needed.

/* the backgrounds accent text sits on (tokens.css: --bg-0 to --bg-3) and the base lightness of each look */
const LOOK = {
  dark: { bgs: ['#06080d', '#0b0f17', '#111724', '#182032'], text: [100, 66], strong: [100, 58], second: [92, 68], soft: .14 },
  light: { bgs: ['#e9edf5', '#f4f6fb', '#ffffff', '#eef1f8'], text: [90, 50], strong: [90, 44], second: [80, 52], soft: .12 },
};
const WHITE = [255, 255, 255], DARK = [7, 16, 31]; /* DARK is the dark look's --text-inv */
const NEED = 4.6; /* 4.5 and a little room for rounding in the browser */

export function hsl(h, s, l) {
  h = ((h % 360) + 360) % 360; s /= 100; l /= 100;
  const k = n => (n + h / 30) % 12, a = s * Math.min(l, 1 - l);
  return [0, 8, 4].map(n => Math.round(255 * (l - a * Math.max(-1, Math.min(k(n) - 3, 9 - k(n), 1)))));
}
const hex = s => [1, 3, 5].map(i => parseInt(s.slice(i, i + 2), 16));
const over = (top, a, under) => top.map((v, i) => v * a + under[i] * (1 - a));
const mix = (a, b, w) => a.map((v, i) => v * w + b[i] * (1 - w));
export function contrast(a, b) {
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const x = lum(a), y = lum(b);
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}
const css = c => `rgb(${c.map(v => Math.round(v)).join(' ')})`;

/* the lightness nearest to l, moving one way, at which ok(lightness) holds (or the end of the scale) */
function fit(l, step, ok) {
  while (!ok(l) && l + step > 4 && l + step < 96) l += step;
  return l;
}

/* the CSS variables for a hue in one look: --accent-l (text in the accent colour), --btn-a and --btn-b (the two
   ends of a primary button's gradient), --on-accent (the text on them), --btn-tint (laid over the button under
   the pointer: it darkens behind white text and lightens behind dark text, so the text stays readable) */
export function accentVars(hue, dark) {
  const L = dark ? LOOK.dark : LOOK.light;
  /* the page's background with the accent's glow at its strongest (layout.css: 90% 60% / .10), and --accent-soft
     (a chosen item) on each background */
  const bgs = L.bgs.map(hex);
  bgs.push(over(hsl(hue, 90, 60), .1, bgs[0]));
  const soft = bgs.map(b => over(hsl(hue, L.text[0], L.text[1]), L.soft, b));
  const textOk = l => [...bgs, ...soft].every(b => contrast(hsl(hue, L.text[0], l), b) >= NEED);
  const textL = fit(L.text[1], dark ? 1 : -1, textOk);
  /* a button: from the accent to the second hue (52 degrees on), as components.css drew it */
  const ends = (la, lb) => { const a = hsl(hue, L.strong[0], la); return [a, mix(hsl(hue + 52, L.second[0], lb), a, .8)]; };
  const way = (fg, step) => {
    const la = fit(L.strong[1], step, l => contrast(fg, ends(l, L.second[1])[0]) >= NEED);
    const lb = fit(L.second[1], step, l => contrast(fg, ends(la, l)[1]) >= NEED);
    const [a, b] = ends(la, lb);
    return { fg, a, b, moved: Math.max(Math.abs(la - L.strong[1]), Math.abs(lb - L.second[1])),
      ok: contrast(fg, a) >= NEED && contrast(fg, b) >= NEED };
  };
  const white = way(WHITE, -1), darkText = way(DARK, 1);
  /* white text, the Studio's look, unless that needs a much darker button than dark text needs a lighter one */
  const pick = white.ok && (white.moved <= 10 || white.moved <= darkText.moved || !darkText.ok) ? white : darkText;
  const w = pick.fg === WHITE;
  return { '--accent-l': `${textL}%`, '--btn-a': css(pick.a), '--btn-b': css(pick.b), '--on-accent': w ? '#fff' : css(DARK),
    '--btn-tint': w ? 'rgb(0 0 0 / .1)' : 'rgb(255 255 255 / .16)' };
}
