// Create XP logo system v7: the mark from the reference animation (the interlocked C ring, X and
// P bowl with the CREATeXP wordmark) as neon glass: saturated cyan / violet / orange ribbons with
// bright edges, a translucent body, a centre ridge and specular streaks over a soft bloom, with the
// animation's glow pulse, light sweep and dust. The hero is the brand core at the head of the
// Operations Dashboard; the top bar, favicon and pill use the compact monogram.
//
// Every variant is built here as an SVG string, by hand, with no raster images:
//   heroCore()      the brand core on the Operations Dashboard (crew nodes, core count)
//   topbarMark()    the compact monogram for the top bar
//   appIcon()       the rounded-square app icon, also used as the favicon (appIconDataUri())
//   pillBadge()     the "CXP CREATeXP" pill
// Groups are named by role with data-role: claudius, copilot, codex, gemini, hydrogen, core, wordmark.
// The module has no DOM access so the tests can render it in Node.

const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (ch) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));

/** The palette taken from the reference animation. */
export const PALETTE = { cyan: '#2ee6f0', violet: '#8a5cff', orange: '#ff6a3d', white: '#f4f7ff', navy: '#070b18' };

/** Agent id (as the Hub records it) → role name used in the logo. */
export const ROLE = { claude: 'claudius', copilot: 'copilot', codex: 'codex', gemini: 'gemini', hydrogen: 'hydrogen' };

// ---------------------------------------------------------------- geometry (one drawing, 360 × 300)
// The monogram is drawn once in these coordinates; every variant scales it with its viewBox.
const W = 22;                                  // ribbon width
const LETTERS = {
  // Traced from the reference animation (frame at 6 s), scaled so its X matches ours:
  // C: a compact ring, centre (113,118), r 35, open toward the X; its tips are cut on radial angles.
  c: 'M140.3 96.4 A35 35 0 1 0 137.7 143.6',
  xBack: 'M138 50 L226 186',                   // "\": violet top-left arm, orange lower-right arm (the P's stem)
  xFront: 'M138 186 L226 50',                  // "/": violet bottom-left arm, cyan top-right arm
  // P: an open hook. Its upper stroke starts at the top of the X's "/" arm, wraps round the bowl and
  // ends tucked into the X; the X's lower-right arm is its stem. No closed bowl, no separate stem.
  p: 'M221 59 H250 A41 41 0 0 1 250 141 H206'
}


// ---------------------------------------------------------------- shared definitions
// Neon glass, as in the reference animation: each ribbon is a saturated cyan / violet / orange
// light with bright edges, a translucent coloured body, a fine centre ridge and specular streaks,
// over a soft bloom. No textures and no metal banding. Gradients and widths are attributes, so
// the favicon renders the same glass without a stylesheet; no SVG filters (cheap on phones).
const stops = (list) => list.map(([o, c]) => `<stop offset="${o}" stop-color="${c}"/>`).join('');

function defs(p) {
  return `<defs>
    <filter id="${p}-blur" filterUnits="userSpaceOnUse" x="-40" y="-20" width="440" height="260"><feGaussianBlur stdDeviation="5"/></filter>
    <clipPath id="${p}-xcut"><rect x="100" y="50" width="160" height="136"/></clipPath>
    <linearGradient id="${p}-c" gradientUnits="userSpaceOnUse" x1="40" y1="64" x2="132" y2="176">
      ${stops([[0, '#7ff6ff'], [.3, '#36e6ff'], [.75, '#3d7bff'], [1, '#5b5cff']])}</linearGradient>
    <linearGradient id="${p}-xf" gradientUnits="userSpaceOnUse" x1="138" y1="186" x2="226" y2="50">
      ${stops([[0, '#7b48ff'], [.5, '#9b5cff'], [.82, '#5aa8ff'], [1, '#36e6ff']])}</linearGradient>
    <linearGradient id="${p}-xb" gradientUnits="userSpaceOnUse" x1="138" y1="50" x2="226" y2="186">
      ${stops([[0, '#b98aff'], [.42, '#9b5cff'], [.62, '#d4569e'], [.8, '#ff6a3d'], [1, '#ff8a4d']])}</linearGradient>
    <linearGradient id="${p}-p" gradientUnits="userSpaceOnUse" x1="214" y1="50" x2="300" y2="150">
      ${stops([[0, '#ffb070'], [.35, '#ff7a3d'], [.8, '#ff5a6e'], [1, '#ff4d8d']])}</linearGradient>
    <linearGradient id="${p}-trail" gradientUnits="userSpaceOnUse" x1="30" y1="0" x2="330" y2="0">
      ${stops([[0, '#2ee6f0'], [.5, '#8a5cff'], [1, '#ff6a3d']])}</linearGradient>
  </defs>`;
}

/** One crystal tube: a bright outer contour, a thinner inner contour inset a few units, and a dark,
 *  mostly transparent interior with a faint tint of the letter's colour, etched micro-traces and a
 *  white-hot highlight. Detail adds the blurred bloom, the traces and the travelling light streak. */
function ribbon(p, d, grad, { detail = true, streak = 0 } = {}) {
  const path = (cls, stroke, width, extra = '') => `<path class="${cls}" d="${d}" fill="none" stroke="${stroke}" stroke-width="${width}"${extra}/>`;
  const light = `url(#${p}-${grad})`;
  return `<g class="xp-ribbon">
      ${detail ? `<g class="xp-bloom" filter="url(#${p}-blur)">${path('xp-bloom-stroke', light, W + 4, ' stroke-opacity=".75"')}</g>` : ''}
      ${path('xp-outer', light, W)}
      ${path('xp-gapline', '#050816', W - 2.6, ' stroke-opacity=".92"')}
      ${path('xp-inner', light, W - 6.4, ` stroke-opacity="${detail ? '.5' : '.9'}"`)}
      ${path('xp-core-dark', '#050816', W - 8.6, ` stroke-opacity="${detail ? '.38' : '.45'}"`)}
      ${path('xp-tint', light, W - 8.6, ` stroke-opacity="${detail ? '.5' : '.55'}"`)}
      ${path('xp-glow-core', '#ffffff', W - 14, ` stroke-opacity="${detail ? '.16' : '.12'}"`)}
      ${detail ? path('xp-trace', '#ffffff', .55, ' stroke-opacity=".18" stroke-dasharray="9 3 2 6 14 4"') : ''}
      ${path('xp-hot', '#ffffff', detail ? .9 : 1.3, ` stroke-opacity="${detail ? '.55' : '.6'}"`)}
      ${detail ? path('xp-streak', '#ffffff', 1.6, ` stroke-linecap="round" stroke-dasharray="16 260" stroke-dashoffset="${streak}" style="--s:${streak}"`) : ''}
    </g>`;
}

// The X strokes run past the cap height and are clipped flat, so their ends are cut like prisms.
const X_LONG = { back: 'M131.5 40 L232.5 196', front: 'M131.5 196 L232.5 40' };

/** The C, X and P ribbons, interlocked. A dark gap separates crossing ribbons. */
function letters(p, opts = {}) {
  const gap = (d) => `<path class="xp-gap" d="${d}" fill="none" stroke="#060a15" stroke-width="${W + 4}"/>`;
  return `<g class="xp-letter" data-letter="c"><title>C · Creation</title>${ribbon(p, LETTERS.c, 'c', { ...opts, streak: 0 })}</g>
    <g class="xp-letter" data-letter="x"><title>X · Interactive connection</title>
      <g clip-path="url(#${p}-xcut)">${ribbon(p, X_LONG.back, 'xb', { ...opts, streak: 40 })}${gap(X_LONG.front)}${ribbon(p, X_LONG.front, 'xf', { ...opts, streak: 90 })}</g></g>
    <g class="xp-letter" data-letter="p"><title>P · Experience and performance</title>${gap(LETTERS.p)}${ribbon(p, LETTERS.p, 'p', { ...opts, streak: 20 })}</g>`;
}

// ---------------------------------------------------------------- the brand core (hero, v6)
// The mark from the reference animation, in the Hub's current finish: the interlocked C ring, X and
// P bowl as machined-metal ribbons with light inlays and a holographic film, the CREATeXP wordmark
// and its tagline. A light trail runs through the letters; the crew sit on the C ring and the trail
// as LED sockets (each opens its office); the core at the X crossing shows Needs you (opens the queue).
const CORE = { x: 182, y: 118 };
const TRAIL = {
  back: ['M36 118 C36 176 146 176 182 118', 'M182 118 C218 60 324 60 324 118'],
  front: ['M182 118 C146 60 36 60 36 118', 'M324 118 C324 176 218 176 182 118']
};
export const NODE_POSITIONS = {
  claude: { x: 38, y: 118, label: 'below' },     // the far side of the C ring
  copilot: { x: 95, y: 74.5, label: 'above' },   // where the trail crosses the top of the C
  codex: { x: 265, y: 74.5, label: 'above' },    // top of the right loop
  gemini: { x: 324, y: 118, label: 'below' },    // the far side of the right loop
  hydrogen: { x: 265, y: 161.5, label: 'below' } // bottom of the right loop
};
/** What each crew member does (node tooltips and labels). */
export const CREW_FOCUS = { claude: 'Engineering', copilot: 'Engineering support', codex: 'QA', gemini: 'Research', hydrogen: 'Automation' };
export const CORE_POSITION = CORE;

/** A light sweep across the glass, masked to the ribbons (the reference animation's sheen). */
function lightSweep(prefix) {
  const paths = [LETTERS.c, LETTERS.xBack, LETTERS.xFront, LETTERS.p];
  return `<defs>
      <linearGradient id="${prefix}-sweep" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".8"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
      <mask id="${prefix}-mask" maskUnits="userSpaceOnUse" x="0" y="0" width="360" height="240">${paths.map((d) => `<path d="${d}" fill="none" stroke="#fff" stroke-width="${W}"/>`).join('')}</mask>
    </defs>
    <g mask="url(#${prefix}-mask)"><rect class="xp-light-sweep" x="-40" y="20" width="34" height="200" fill="url(#${prefix}-sweep)"/></g>`;
}

/** The node dots and crosshair marks on the C ring, as in the reference animation. */
function ringDetails() {
  const dots = [[200, 2.4], [228, 1.8], [150, 1.8], [130, 2.4]].map(([deg, r]) => {
    const a = deg * Math.PI / 180;
    return `<circle class="xp-ring-dot" cx="${(113 + 35 * Math.cos(a)).toFixed(1)}" cy="${(118 + 35 * Math.sin(a)).toFixed(1)}" r="${r}"/>`;
  }).join('');
  return `<g class="xp-ring-details" aria-hidden="true">${dots}<path class="xp-crosshair" d="M107 112h12M113 106v12"/><path class="xp-sparkle" d="M140 30h10M145 25v10M300 160h8M304 156v8M318 52h6M321 49v6M58 196h6M61 193v6"/></g>`;
}

/** Dust: tiny particles that swirl round the mark and burst from it with each glow pulse. */
function dust() {
  return Array.from({ length: 18 }, (_, i) => {
    const a = (i / 18) * Math.PI * 2;
    const r = 120 + (i % 3) * 22;
    return `<circle class="xp-dust" r="${(0.8 + (i % 3) * .45).toFixed(2)}" cx="${CORE.x}" cy="${CORE.y}"
      style="--dx:${(Math.cos(a) * r).toFixed(1)}px;--dy:${(Math.sin(a) * r * .62).toFixed(1)}px;--d:${(i * .19).toFixed(2)}s"/>`;
  }).join('');
}

function lightTrail(p, part) {
  return TRAIL[part].map((d, i) => `<path class="xp-trail-glow" d="${d}" stroke="url(#${p}-trail)"/><path class="xp-trail" d="${d}" stroke="url(#${p}-trail)"/>`
    + `<path class="xp-trail-pulse" d="${d}" style="--t:${i}"/>`).join('');
}

/**
 * The hero XP Core: the brand core at the head of the Operations Dashboard.
 * @param {object} o
 * @param {Array<{agent:string,name:string,state:string,text:string,href:string}>} o.nodes agent nodes
 * @param {number} o.count Needs-you count
 * @param {boolean} [o.surge] the count just grew
 * @param {string} [o.queueHref]
 */
export function heroCore({ nodes = [], count = 0, surge = false, queueHref = '#cxp-inbox', oldest = null } = {}) {
  const p = 'xph';
  const n = Number(count) || 0;
  const summary = nodes.map((node) => `${node.name} ${node.text}`).join('; ');
  const nodeMarkup = nodes.map((node, index) => {
    const at = NODE_POSITIONS[node.agent];
    if (!at) return '';
    const role = ROLE[node.agent] || node.agent;
    const focus = CREW_FOCUS[node.agent] || 'Crew';
    return `<a class="xp-node agent-${esc(node.agent)} is-${esc(node.state)}" data-role="${esc(role)}" href="${esc(node.href)}" style="--i:${index}"
        aria-label="${esc(node.name)}, ${esc(focus)}: ${esc(node.text)}. Open office">
      <title>${esc(node.name)} · ${esc(focus)} · ${esc(node.text)}</title>
      <g class="xp-node-body" transform="translate(${at.x} ${at.y})">
        <circle class="xp-node-hit" r="29"/>
        <circle class="xp-node-halo" r="17"/>
        <circle class="xp-node-socket" r="12.5"/>
        <circle class="xp-node-orbit" r="15.5"/>
        <circle class="xp-node-ring" r="8"/>
        <circle class="xp-node-dot" r="3.6"/>
        <text class="xp-node-label" y="${at.label === 'above' ? -22 : 30}" text-anchor="middle">${esc(node.name.split(' ')[0].toUpperCase())}</text>
      </g></a>`;
  }).join('');
  const sparks = Array.from({ length: 8 }, (_, i) => {
    const a = (i / 8) * Math.PI * 2 + .39;
    const r = 58 + (i % 2) * 18;
    return `<circle class="xp-spark" r="1.1" cx="${CORE.x}" cy="${CORE.y}"
      style="--dx:${(Math.cos(a) * r).toFixed(1)}px;--dy:${(Math.sin(a) * r * .7).toFixed(1)}px;--d:${(i * .05).toFixed(2)}s"/>`;
  }).join('');
  return `<svg class="xp-core xp-brand${n ? ' has-needs' : ''}${surge ? ' surge' : ''}" viewBox="-7 0 360 300" role="group"
      aria-label="Create XP core: ${n} item${n === 1 ? '' : 's'} need you${summary ? `; ${esc(summary)}` : ''}">
    ${defs(p)}
    <defs>
      <radialGradient id="${p}-aura"><stop offset="0" stop-color="#6d5cff" stop-opacity=".3"/><stop offset=".6" stop-color="#2ee6f0" stop-opacity=".06"/><stop offset="1" stop-color="#2ee6f0" stop-opacity="0"/></radialGradient>
      <linearGradient id="${p}-word" gradientUnits="userSpaceOnUse" x1="0" y1="214" x2="0" y2="252">${stops([[0, '#ffffff'], [.6, '#eef2fb'], [1, '#c9d3e8']])}</linearGradient>
      <linearGradient id="${p}-xp" gradientUnits="userSpaceOnUse" x1="222" y1="0" x2="282" y2="0"><stop offset="0" stop-color="#5ff0f6"/><stop offset=".5" stop-color="#9b86ff"/><stop offset="1" stop-color="#ff8a5c"/></linearGradient>
      <radialGradient id="${p}-energy"><stop offset="0" stop-color="#fff"/><stop offset=".35" stop-color="#9ff8fc"/><stop offset="1" stop-color="#2ee6f0" stop-opacity="0"/></radialGradient>
    </defs>
    <g class="xp-layer xp-back" aria-hidden="true">
      <circle class="xp-aura" cx="${CORE.x}" cy="${CORE.y}" r="160" fill="url(#${p}-aura)"/>
      <circle class="xp-reticle" cx="${CORE.x}" cy="${CORE.y}" r="146"/>
      <path class="xp-hud-sweep xp-brand-sweep" d="M${CORE.x} -28 A146 146 0 0 1 ${CORE.x + 126.4} ${CORE.y - 73}"/>
      <path class="xp-cross" d="M60 86h10M65 81v10M300 166h10M305 161v10M150 30h8M154 26v8"/>
      <g class="xp-trail-back">${lightTrail(p, 'back')}</g>
    </g>
    <a class="xp-layer xp-front xp-core-link" data-role="core" href="${esc(n && oldest?.href ? oldest.href : queueHref)}"
      aria-label="${n && oldest ? `CreateXP core: ${n} need${n === 1 ? 's' : ''} you. Open the oldest: ${esc(oldest.title)}` : `CreateXP core. Open the Needs you queue (${n})`}">
      <title>${n && oldest ? `${n} need${n === 1 ? 's' : ''} you · open the oldest: ${esc(oldest.title)}` : `CreateXP · ${n} need${n === 1 ? 's' : ''} you · open the queue`}</title>
      <g class="xp-monogram">${letters(p)}${lightSweep(p)}${ringDetails()}</g>
      <g class="xp-trail-front" aria-hidden="true">${lightTrail(p, 'front')}</g>
      <g class="xp-sparks" aria-hidden="true">${sparks}${dust()}</g>
      <g class="xp-flare" transform="translate(${CORE.x} ${CORE.y})" aria-hidden="true">
        <path class="xp-flare-ray" d="M0 -46 L3 -3 L46 0 L3 3 L0 46 L-3 3 L-46 0 L-3 -3 Z"/>
        <path class="xp-flare-ray xp-flare-diag" d="M0 -20 L1.6 -1.6 L20 0 L1.6 1.6 L0 20 L-1.6 1.6 L-20 0 L-1.6 -1.6 Z" transform="rotate(45)"/>
      </g>
      <circle class="xp-shock" cx="${CORE.x}" cy="${CORE.y}" r="24"/>
      <g class="xp-core-gem" transform="translate(${CORE.x} ${CORE.y})">
        <circle class="xp-core-hit" r="29"/>
        <circle class="xp-core-socket" r="16"/>
        <circle class="xp-core-ring" r="12"/>
        ${n ? `<text class="xp-core-count" y="5" text-anchor="middle">${n > 99 ? '99+' : n}</text>`
    : `<circle class="xp-core-energy" r="6.5" fill="url(#${p}-energy)"/>`}
      </g>
      <g class="xp-wordmark" data-role="wordmark">
        <text class="xp-word" x="173" y="246" text-anchor="middle"><tspan fill="url(#${p}-word)">CREAT</tspan><tspan class="xp-word-e" fill="url(#${p}-word)">e</tspan><tspan class="xp-word-xp" fill="url(#${p}-xp)">XP</tspan></text>
        <text class="xp-word-sub" x="173" y="280" text-anchor="middle">Make technology an experience.</text>
      </g>
    </a>
    <g class="xp-layer xp-mid">${nodeMarkup}</g>
  </svg>`;
}

// ---------------------------------------------------------------- compact variants
/** The compact monogram for the top bar (holo: bloom, streaks and a light sweep) and the pill. */
export function topbarMark(prefix = 'xpt', size = { width: 52, height: 30 }, { holo = false } = {}) {
  return `<svg class="xp-mark-compact${holo ? ' is-holo' : ''}" viewBox="26 34 294 170" width="${size.width}" height="${size.height}" aria-hidden="true" focusable="false">
    ${defs(prefix)}<g class="xp-monogram">${letters(prefix, { detail: false })}</g>${holo ? lightSweep(prefix) : ''}</svg>`;
}

/** The rounded-square app icon. Standalone (xmlns, inline styles) so it also works as a favicon. */
export function appIcon(prefix = 'xpi') {
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">
    <defs><linearGradient id="${prefix}-rim" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ffffff" stop-opacity=".55"/><stop offset=".5" stop-color="#9fb6ff" stop-opacity=".18"/><stop offset="1" stop-color="#ffffff" stop-opacity=".35"/></linearGradient>
      <linearGradient id="${prefix}-bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1a2244"/><stop offset="1" stop-color="#0a0f22"/></linearGradient>
      <radialGradient id="${prefix}-glow" cx=".5" cy=".5" r=".55"><stop offset="0" stop-color="#8a5cff" stop-opacity=".45"/><stop offset="1" stop-color="#8a5cff" stop-opacity="0"/></radialGradient></defs>
    <rect x="2" y="2" width="60" height="60" rx="15" fill="url(#${prefix}-bg)" stroke="url(#${prefix}-rim)" stroke-width="1.6"/>
    <rect x="2" y="2" width="60" height="60" rx="15" fill="url(#${prefix}-glow)"/>
    <path d="M16 5.5 H48" fill="none" stroke="#fff" stroke-opacity=".3" stroke-width="1" stroke-linecap="round"/>
    <svg x="5" y="13" width="54" height="38" viewBox="26 34 294 170">${defs(prefix)}${letters(prefix, { detail: false })}</svg>
  </svg>`;
}
export const appIconDataUri = () => `data:image/svg+xml,${encodeURIComponent(appIcon().replace(/\s+/g, ' '))}`;

/** The pill badge: monogram + CREATeXP. HTML (so the wordmark uses the page font). */
export function pillBadge({ href = '', label = 'Create XP' } = {}) {
  const inner = `${topbarMark('xpp', { width: 36, height: 21 })}<b class="cxp-word" aria-hidden="true">CREAT<i>e</i><span>XP</span></b>`;
  return href ? `<a class="cxp-pill" href="${esc(href)}" aria-label="${esc(label)}">${inner}</a>`
    : `<span class="cxp-pill" role="img" aria-label="${esc(label)}">${inner}</span>`;
}

/** The "Icon breakdown" caption (shown on hover, focus or long-press). */
export const BREAKDOWN = [['C', 'Creation'], ['X', 'Interactive connection'], ['P', 'Experience / performance']];
export function breakdownCaption() {
  return `<div class="xp-breakdown" role="note" aria-label="Icon breakdown"><b>Icon breakdown</b>
    ${BREAKDOWN.map(([letter, meaning]) => `<span><i>${letter}</i>${esc(meaning)}</span>`).join('')}</div>`;
}
