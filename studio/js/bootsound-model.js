// Start-up sounds (the sound the PS5 plays when it is switched on, and when it comes back from rest mode):
// pure logic, no DOM. The data comes from the Studio server (/api/v1/ps5/bootsound), which asks the Home Screen
// Manager on the console; that one converts, keeps the copy of the console's own file and writes.

export const SOUNDS = ['cold', 'warm'];
export const ACCEPT = '.wav,.mp3,audio/wav,audio/x-wav,audio/mpeg';
export const MAX_SOUND = 32 * 1024 ** 2;
export const STEPS = ['read', 'fit', 'convert', 'save', 'write'];
const SOUND_FILE = /\.(wav|mp3)$/i;

/** why a chosen file is not sent: '' (fine), 'type', 'empty' or 'big' */
export function fileProblem(f, max = MAX_SOUND) {
  if (!f || !SOUND_FILE.test(f.name || '')) return 'type';
  if (!f.size) return 'empty';
  return f.size > max ? 'big' : '';
}

/** What a sound's card is about:
 *  original  the console's own sound is in place
 *  custom    a sound of the user's is in place, the console's own is saved
 *  broken    a write did not read back: the saved copy has to go back
 *  damaged   a sound of the user's is in place, but the saved copy is missing or damaged
 *  changed   the file was replaced after it was written here (a firmware update or another tool)
 *  gone      a sound was written here, and the file is not there any more
 *  blocked   the console's own file is not what a start-up sound was expected to be
 *  missing   this console has no such file */
export function status(s) {
  if (!s) return 'missing';
  if (s.custom) {
    if (s.changed) return 'changed';
    if (s.backup !== 'ok') return 'damaged';
    if (s.broken) return 'broken';
    return s.available ? 'custom' : 'gone';
  }
  if (!s.available) return 'missing';
  return s.usable ? 'original' : 'blocked';
}

/** a sound of the user's may be sent */
export const canSet = s => !!s && s.available && s.usable && status(s) !== 'damaged';
/** "Restore original" has something to do (with a damaged copy Home Screen Manager writes nothing) */
export const canReset = s => !!s && s.custom && (s.changed || s.backup === 'ok');
/** a sound of the user's is what a new one would replace (a file a firmware update put there counts as the console's own) */
export const replaces = s => !!s && !!s.custom && !s.changed;
/** a job can still be cancelled: nothing has been written on the console yet */
export const canCancel = step => step === 'read' || step === 'fit' || step === 'convert';

/** 8.83 -> "8.8" in the user's language (the unit comes from the text) */
export function seconds(v, lang = 'en') {
  const n = Number(v);
  if (!Number.isFinite(n) || n <= 0) return '';
  try { return new Intl.NumberFormat(lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(n); } catch { return n.toFixed(1); }
}

/** -3 -> "−3", 4.5 -> "+4.5", 0 -> "" (as loud as the console's own sound) */
export function decibel(v, lang = 'en') {
  const n = Math.round(Number(v) * 10) / 10;
  if (!Number.isFinite(n) || n === 0) return '';
  let abs;
  try { abs = new Intl.NumberFormat(lang, { maximumFractionDigits: 1 }).format(Math.abs(n)); } catch { abs = String(Math.abs(n)); }
  return (n > 0 ? '+' : '\u2212') + abs;
}

/** the volume a slider may send: whole dB within the console's limits */
export function clampVolume(v, state) {
  const lo = state && Number.isFinite(state.volMin) ? state.volMin : -12, hi = state && Number.isFinite(state.volMax) ? state.volMax : 12;
  const n = Math.round(Number(v));
  return Number.isFinite(n) ? Math.min(hi, Math.max(lo, n)) : 0;
}

/** The text key for a refusal: the one for putting back first when that is what failed, then the general one, then ''
 *  (the caller shows the console's own sentence, or a general one). has = key => whether the language files know it. */
export function errorKey(code, reset, has) {
  const c = String(code || '');
  if (!/^[a-z][a-z-]{0,30}$/.test(c)) return '';
  if (reset && has(`boot.reset.err.${c}`)) return `boot.reset.err.${c}`;
  return has(`boot.err.${c}`) ? `boot.err.${c}` : '';
}

/** 0..100 for the bar: the upload to the console is the first tenth, the job on the console the rest */
export function percent(job) {
  if (!job) return 0;
  if (job.sending) return Math.round(Math.min(1, Math.max(0, job.sent || 0)) * 10);
  return 10 + Math.round(Math.min(1, Math.max(0, job.fraction || 0)) * 90);
}
