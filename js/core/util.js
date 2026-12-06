// Small, dependency-free helpers shared by every view.

export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/** Escape, then render `code` and **bold** — the only markup the data files use. */
export const md = (s) => esc(s).replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>');

export const nowIso = () => new Date().toISOString();

/** Local calendar day (YYYY-MM-DD) of an ISO timestamp — not the UTC day that `.slice(0, 10)` gives. */
export function localDay(iso) {
  const d = iso ? new Date(iso) : new Date();
  if (isNaN(d)) return String(iso || '').slice(0, 10);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
/** "2026-12-05" → "5 Dec"; with year when not the current one. */
export function day(iso) {
  if (!iso) return '—';
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return iso;
  const y = +m[1], mo = +m[2] - 1, d = +m[3];
  return `${d} ${MONTHS[mo]}${y !== new Date().getFullYear() ? ' ' + y : ''}`;
}
export function stamp(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (isNaN(d)) return iso;
  return `${d.getDate()} ${MONTHS[d.getMonth()]} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}
export function ago(iso) {
  if (!iso) return '';
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (isNaN(s)) return '';
  if (s < 90) return 'just now';
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
}

export const uid = (p = 'u') => `${p}${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
export const by = (k) => (a, b) => (a[k] < b[k] ? -1 : a[k] > b[k] ? 1 : 0);
export const pct = (n) => `${Math.round(n * 100)}%`;

export async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; }
  catch {
    const ta = Object.assign(document.createElement('textarea'), { value: text });
    ta.style.cssText = 'position:fixed;opacity:0';
    document.body.append(ta); ta.select();
    const ok = document.execCommand('copy'); ta.remove(); return ok;
  }
}

/** Save text as a downloaded file. */
export function downloadText(filename, text, type = 'text/markdown') {
  const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(new Blob([text], { type: `${type};charset=utf-8` })), download: filename });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

let toastTimer;
export function toast(msg, ms = 1800) {
  const t = document.getElementById('toast');
  if (!t) return;
  t.textContent = msg; t.classList.add('show');
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove('show'), ms);
}

/* ---- inline SVG icons (currentColor, 24-unit grid) ---- */
const P = {
  branch: '<circle cx="6" cy="5" r="2.2"/><circle cx="6" cy="19" r="2.2"/><circle cx="18" cy="8" r="2.2"/><path d="M6 7.2v9.6M18 10.2c0 4-5.5 3.2-11 6.6"/>',
  commit: '<circle cx="12" cy="12" r="3.6"/><path d="M2 12h6.4M15.6 12H22"/>',
  ext: '<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/>',
  play: '<path d="M7 4.5v15l12-7.5z"/>',
  cloud: '<path d="M7 18h10.5a4 4 0 0 0 .6-7.95A6 6 0 0 0 6.6 9.2 4.5 4.5 0 0 0 7 18z"/>',
  laptop: '<rect x="4" y="5" width="16" height="11" rx="1.5"/><path d="M2 19h20"/>',
  compare: '<circle cx="6" cy="6" r="2.2"/><circle cx="18" cy="18" r="2.2"/><path d="M6 8.2V14a4 4 0 0 0 4 4h5.8M18 15.8V10a4 4 0 0 0-4-4H8.2"/>',
  doc: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/>',
  spore: '<circle cx="12" cy="12" r="3"/><circle cx="12" cy="4" r="1.3"/><circle cx="19" cy="9" r="1.3"/><circle cx="17" cy="18" r="1.3"/><circle cx="6" cy="18" r="1.3"/><circle cx="5" cy="9" r="1.3"/>',
  mushroom: '<path d="M3.5 12C3.5 6.8 7.4 4 12 4s8.5 2.8 8.5 8c-2.8-.9-5.6-1.3-8.5-1.3s-5.7.4-8.5 1.3z"/><path d="M10 11v7.5c0 1.2 4 1.2 4 0V11"/>',
  timeline: '<path d="M12 3v18"/><circle cx="12" cy="6" r="2"/><circle cx="12" cy="13" r="2"/><path d="M14 6h6M4 13h6M14 19h5"/>',
  pillar: '<path d="M4 20h16M6 20V9M10 20V9M14 20V9M18 20V9M3 9l9-5 9 5z"/>',
  gauge: '<path d="M4 17a8 8 0 1 1 16 0"/><path d="M12 17l4-6"/>',
  dossier: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/>',
  checklist: '<path d="M9 6h11M9 12h11M9 18h11"/><path d="M3.5 6l1.5 1.5L7.5 4.5M3.5 12l1.5 1.5 2.5-3M3.5 18h3"/>',
  flask: '<path d="M9 3h6M10 3v6L4.5 19a1.5 1.5 0 0 0 1.3 2h12.4a1.5 1.5 0 0 0 1.3-2L14 9V3"/><path d="M7 15h10"/>',
  loop: '<path d="M4 12a8 8 0 0 1 13.7-5.6L20 9M20 4v5h-5M20 12a8 8 0 0 1-13.7 5.6L4 15M4 20v-5h5"/>',
  eye: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  ledger: '<path d="M4 4h12a3 3 0 0 1 3 3v13H7a3 3 0 0 1-3-3z"/><path d="M8 8h7M8 12h7"/>',
  lineage: '<circle cx="5" cy="12" r="2"/><circle cx="19" cy="6" r="2"/><circle cx="19" cy="18" r="2"/><path d="M7 12c5 0 5-6 10-6M7 12c5 0 5 6 10 6"/>',
  atlas: '<path d="M9 4L3 6v14l6-2 6 2 6-2V4l-6 2z"/><path d="M9 4v14M15 6v14"/>',
  anatomy: '<path d="M12 3c-3 4-3 7 0 10s3 6 0 8"/><path d="M12 8c3-1 5-3 6-5M12 14c-3 1-5 3-6 6"/>',
  morphology: '<path d="M5 19c0-8 3-14 7-14s7 6 7 14"/><path d="M9 19c0-5 1.5-9 3-9s3 4 3 9"/>',
  locomotion: '<path d="M4 18c3-6 5-6 8 0s5 6 8 0"/><circle cx="4" cy="18" r="1.4"/><circle cx="20" cy="18" r="1.4"/>',
  combat: '<path d="M5 19L19 5M15 5h4v4M8 13l3 3M4 20l3-3"/>',
  editor: '<path d="M4 20l4-1 11-11-3-3L5 16z"/><path d="M14 6l3 3"/>',
  save: '<path d="M5 4h11l3 3v13H5z"/><path d="M8 4v5h7V4M8 20v-6h8v6"/>',
  log: '<path d="M6 3h9l4 4v14H6z"/><path d="M9 11h6M9 15h4"/>',
  board: '<rect x="3" y="4" width="5" height="16" rx="1.2"/><rect x="10" y="4" width="5" height="10" rx="1.2"/><rect x="17" y="4" width="4" height="13" rx="1.2"/>',
  question: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .9-1 1.7M12 17h.01"/>',
  handoff: '<path d="M4 12h12M12 6l6 6-6 6"/><path d="M20 5v14"/>',
  data: '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  obs: '<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2M8.5 11h5M11 8.5v5"/>',
  regression: '<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
  warn: '<path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18h.01"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>'
};
export function icon(name, cls = '') {
  const body = P[name] || P.spore;
  const filled = name === 'play';
  return `<svg class="ic ${cls}" width="1em" height="1em" viewBox="0 0 24 24" fill="${filled ? 'currentColor' : 'none'}" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
}

/** Signature hyphal web, used as a hero backdrop. */
export const webSvg = () => `<svg class="web" viewBox="0 0 900 280" preserveAspectRatio="none" aria-hidden="true">
  <path class="hypha-flow" d="M-20 220 C140 170 210 260 340 205 S520 120 620 180 S800 90 920 135"/>
  <path class="hypha-flow" d="M-20 95 C110 150 230 40 360 95 S560 200 680 105 S840 55 920 75"/>
  <path class="hypha-flow" d="M230 300 C260 220 330 200 370 130 S450 40 470 -20"/>
  <path class="hypha-flow" d="M590 300 C610 230 670 205 720 150 S810 80 860 -20"/>
  <circle class="resonance-orb" cx="340" cy="205" r="3"/><circle class="resonance-orb" cx="620" cy="180" r="3"/>
  <circle class="resonance-orb" cx="360" cy="95" r="2.5"/><circle class="resonance-orb" cx="720" cy="150" r="2.5"/></svg>`;
