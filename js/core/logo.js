// Create XP logo system v3: the "CXP" monogram and the CREATeXP wordmark, given
// a machined-metal finish (chamfered graphite ribbons, brushed grain, engraved channels with thin
// inlaid light, HUD ticks) and an infinity light trail through the letters that carries the agent nodes.
//
// Every variant is built here as an SVG string, by hand, with no raster images:
//   heroCore()      the living XP Core on Studio Command (nodes, core count, motion layers)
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
const CORE = { x: 182, y: 118 };               // the X crossing: the core
const LETTERS = {
  // C ring: centre (96,118), r 50, open to the right (−50° … +50°).
  c: 'M128.1 79.7 A50 50 0 1 0 128.1 156.3',
  xBack: 'M138 50 L226 186',                   // "\" runs behind
  xFront: 'M138 186 L226 50',                  // "/" runs in front
  p: 'M250 186 V52 H268 A33 33 0 0 1 268 118 H250'
};
// The light trail: a lemniscate through the X crossing. Half of each loop is drawn behind the
// letters and half in front, so the trail reads as passing through them.
const WIRE = {
  back: ['M36 118 C36 176 146 176 182 118', 'M182 118 C218 60 324 60 324 118'],
  front: ['M182 118 C146 60 36 60 36 118', 'M324 118 C324 176 218 176 182 118']
};
/** Where each agent sits: on the C ring and on the light trail. */
export const NODE_POSITIONS = {
  claude: { x: 38, y: 118, label: 'below' },     // C: the far side of the ring
  copilot: { x: 95, y: 74.5, label: 'above' },   // where the trail crosses the top of the C
  codex: { x: 265, y: 74.5, label: 'above' },    // top of the right loop
  gemini: { x: 324, y: 118, label: 'below' },    // the far side of the right loop
  hydrogen: { x: 265, y: 161.5, label: 'below' } // bottom of the right loop
};
export const CORE_POSITION = CORE;

// ---------------------------------------------------------------- shared definitions
// Machined metal: banded silver-to-graphite gradients (no filters, so it stays cheap on phones).
const METAL_FACE = [[0, '#2a3346'], [.16, '#717e98'], [.3, '#1c2333'], [.5, '#9aa6bd'], [.66, '#2a3245'], [.84, '#5e6a84'], [1, '#161d2c']];
const METAL_EDGE = [[0, '#9aa6bf'], [.2, '#f1f4fa'], [.42, '#5c6886'], [.56, '#f7f9fd'], [.78, '#6f7b9b'], [1, '#d0d8e8']];
const stops = (list) => list.map(([o, c]) => `<stop offset="${o}" stop-color="${c}"/>`).join('');

function defs(p, { grain = true } = {}) {
  return `<defs>
    <linearGradient id="${p}-c" gradientUnits="userSpaceOnUse" x1="40" y1="60" x2="140" y2="180">
      <stop offset="0" stop-color="#5ff0f6"/><stop offset="1" stop-color="#8f7dff"/></linearGradient>
    <linearGradient id="${p}-xf" gradientUnits="userSpaceOnUse" x1="138" y1="186" x2="226" y2="50">
      <stop offset="0" stop-color="#9b86ff"/><stop offset="1" stop-color="#5ff0f6"/></linearGradient>
    <linearGradient id="${p}-xb" gradientUnits="userSpaceOnUse" x1="138" y1="50" x2="226" y2="186">
      <stop offset="0" stop-color="#9b86ff"/><stop offset="1" stop-color="#ff8a5c"/></linearGradient>
    <linearGradient id="${p}-p" gradientUnits="userSpaceOnUse" x1="240" y1="40" x2="300" y2="190">
      <stop offset="0" stop-color="#ffa06e"/><stop offset="1" stop-color="#ff7a4d"/></linearGradient>
    <linearGradient id="${p}-face" gradientUnits="userSpaceOnUse" x1="0" y1="34" x2="60" y2="204">${stops(METAL_FACE)}</linearGradient>
    <linearGradient id="${p}-edge" gradientUnits="userSpaceOnUse" x1="0" y1="34" x2="60" y2="204">${stops(METAL_EDGE)}</linearGradient>
    <linearGradient id="${p}-trail" gradientUnits="userSpaceOnUse" x1="30" y1="0" x2="330" y2="0">
      <stop offset="0" stop-color="#5ff0f6"/><stop offset=".5" stop-color="#9b86ff"/><stop offset="1" stop-color="#ff8a5c"/></linearGradient>
    ${grain ? `<pattern id="${p}-grain" width="7" height="2" patternUnits="userSpaceOnUse" patternTransform="rotate(-24)">
      <rect width="5" height=".5" fill="#fff" fill-opacity=".07"/><rect x="2" y="1" width="4" height=".4" fill="#000" fill-opacity=".14"/></pattern>` : ''}
  </defs>`;
}

/** One machined-metal ribbon: a dark outline, a bright chamfer, a brushed graphite face, an
 *  engraved channel down the middle and a thin line of light (the letter's colour) inlaid in it.
 *  Colour is light here, not paint. Styling is in attributes so the favicon renders it too. */
function ribbon(p, d, grad, { detail = true } = {}) {
  const path = (cls, stroke, width, extra = '') => `<path class="${cls}" d="${d}" fill="none" stroke="${stroke}" stroke-width="${width}"${extra}/>`;
  return `<g class="xp-ribbon">
      ${detail ? path('xp-underglow', `url(#${p}-${grad})`, W + 12, ' stroke-opacity=".1"') : ''}
      ${path('xp-outline', '#03060d', W + 1.5)}
      ${path('xp-chamfer', `url(#${p}-edge)`, W - 1)}
      ${path('xp-face', `url(#${p}-face)`, W - 6.5)}
      ${detail ? path('xp-grain', `url(#${p}-grain)`, W - 6.5) : ''}
      ${path('xp-groove', '#04070f', detail ? 4.2 : 5, ' stroke-opacity=".75"')}
      ${path('xp-inlay', `url(#${p}-${grad})`, detail ? 1.7 : 2.6)}
    </g>`;
}

/** The C, X and P ribbons, interlocked. A dark gap separates crossing ribbons. */
function letters(p, opts = {}) {
  const gap = (d) => `<path class="xp-gap" d="${d}" fill="none" stroke="#060a15" stroke-width="${W + 4}"/>`;
  return `<g class="xp-letter" data-letter="c"><title>C · Creation</title>${ribbon(p, LETTERS.c, 'c', opts)}</g>
    <g class="xp-letter" data-letter="x"><title>X · Interactive connection</title>
      ${ribbon(p, LETTERS.xBack, 'xb', opts)}${gap(LETTERS.xFront)}${ribbon(p, LETTERS.xFront, 'xf', opts)}</g>
    <g class="xp-letter" data-letter="p"><title>P · Experience and performance</title>${gap('M250 180 V58')}${ribbon(p, LETTERS.p, 'p', opts)}</g>`;
}

/** Precision details: micro-ticks round the C ring, vias on its circuit trace. */
function machining() {
  const ticks = [];
  for (let deg = 60; deg <= 300; deg += 6) {
    const a = deg * Math.PI / 180, r1 = 64, r2 = deg % 30 === 0 ? 70 : 67;
    ticks.push(`M${(96 + r1 * Math.cos(a)).toFixed(1)} ${(118 + r1 * Math.sin(a)).toFixed(1)}L${(96 + r2 * Math.cos(a)).toFixed(1)} ${(118 + r2 * Math.sin(a)).toFixed(1)}`);
  }
  const vias = [150, 200, 250].map((deg) => { const a = deg * Math.PI / 180; return `<circle class="xp-via" cx="${(96 + 50 * Math.cos(a)).toFixed(1)}" cy="${(118 + 50 * Math.sin(a)).toFixed(1)}" r="2.2"/>`; }).join('');
  return `<path class="xp-ticks" d="${ticks.join('')}"/>${vias}`;
}

/** HUD measurement ring: ticks every 6°, longer every 30°. */
function hudRing(cx, cy, r) {
  const marks = [];
  for (let deg = 0; deg < 360; deg += 6) {
    const a = deg * Math.PI / 180, r2 = r + (deg % 30 === 0 ? 8 : 4);
    marks.push(`M${(cx + r * Math.cos(a)).toFixed(1)} ${(cy + r * Math.sin(a)).toFixed(1)}L${(cx + r2 * Math.cos(a)).toFixed(1)} ${(cy + r2 * Math.sin(a)).toFixed(1)}`);
  }
  return `<path class="xp-hud-ticks" d="${marks.join('')}"/>`;
}

function trail(p, part, pulse = true) {
  // A thin light trail through the letters; sparse data pulses run along it toward the agents.
  return WIRE[part].map((d, i) => `<path class="xp-trail-glow" d="${d}" stroke="url(#${p}-trail)"/><path class="xp-trail" d="${d}" stroke="url(#${p}-trail)"/>`
    + (pulse ? `<path class="xp-trail-pulse" d="${d}" style="--t:${i}"/>` : '')).join('');
}

// ---------------------------------------------------------------- variants
/**
 * The hero XP Core.
 * @param {object} o
 * @param {Array<{agent:string,name:string,state:string,text:string,href:string}>} o.nodes agent nodes
 * @param {number} o.count Needs-you count
 * @param {boolean} [o.surge] the count just grew
 * @param {string} [o.queueHref]
 */
export function heroCore({ nodes = [], count = 0, surge = false, queueHref = '#cxp-inbox' } = {}) {
  const p = 'xph';
  const n = Number(count) || 0;
  const summary = nodes.map((node) => `${node.name} ${node.text}`).join('; ');
  const nodeMarkup = nodes.map((node, index) => {
    const at = NODE_POSITIONS[node.agent];
    if (!at) return '';
    const role = ROLE[node.agent] || node.agent;
    const ly = at.label === 'above' ? -22 : 30;
    return `<a class="xp-node agent-${esc(node.agent)} is-${esc(node.state)}" data-role="${esc(role)}" href="${esc(node.href)}" style="--i:${index}"
        aria-label="${esc(node.name)}: ${esc(node.text)}. Open office">
      <title>${esc(node.name)} · ${esc(node.text)}</title>
      <g class="xp-node-body" transform="translate(${at.x} ${at.y})">
        <circle class="xp-node-hit" r="26"/>
        <circle class="xp-node-halo" r="17"/>
        <circle class="xp-node-socket" r="12.5"/>
        <circle class="xp-node-orbit" r="15.5"/>
        <circle class="xp-node-ring" r="8"/>
        <circle class="xp-node-dot" r="3.6"/>
        <path class="xp-node-cross" d="M-19 0h-4M19 0h4M0 -19v-4M0 19v4"/>
        <text class="xp-node-label" y="${ly}" text-anchor="middle">${esc(node.name.split(' ')[0].toUpperCase())}</text>
      </g></a>`;
  }).join('');
  // A short, sparse burst of light from the core, used only when the Needs-you count grows.
  const sparks = Array.from({ length: 8 }, (_, i) => {
    const a = (i / 8) * Math.PI * 2 + .39;
    const r = 58 + (i % 2) * 18;
    return `<circle class="xp-spark" r="1.1" cx="${CORE.x}" cy="${CORE.y}"
      style="--dx:${(Math.cos(a) * r).toFixed(1)}px;--dy:${(Math.sin(a) * r * .7).toFixed(1)}px;--d:${(i * .05).toFixed(2)}s"/>`;
  }).join('');
  return `<svg class="xp-core${n ? ' has-needs' : ''}${surge ? ' surge' : ''}" viewBox="-7 0 360 300" role="group"
      aria-label="Create XP core: ${n} item${n === 1 ? '' : 's'} need you${summary ? `; ${esc(summary)}` : ''}">
    ${defs(p)}
    <defs>
      <radialGradient id="${p}-aura"><stop offset="0" stop-color="#5a6cff" stop-opacity=".2"/><stop offset=".6" stop-color="#2ee6f0" stop-opacity=".04"/><stop offset="1" stop-color="#2ee6f0" stop-opacity="0"/></radialGradient>
      <linearGradient id="${p}-band" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".55"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
      <linearGradient id="${p}-word" gradientUnits="userSpaceOnUse" x1="0" y1="214" x2="0" y2="252">${stops([[0, '#ffffff'], [.45, '#dde3ee'], [.55, '#8f9bb5'], [.8, '#c9d2e3'], [1, '#f2f5fb']])}</linearGradient>
      <linearGradient id="${p}-xp" gradientUnits="userSpaceOnUse" x1="222" y1="0" x2="282" y2="0"><stop offset="0" stop-color="#5ff0f6"/><stop offset=".5" stop-color="#9b86ff"/><stop offset="1" stop-color="#ff8a5c"/></linearGradient>
      <radialGradient id="${p}-energy"><stop offset="0" stop-color="#fff"/><stop offset=".35" stop-color="#9ff8fc"/><stop offset="1" stop-color="#2ee6f0" stop-opacity="0"/></radialGradient>
      <mask id="${p}-glassmask" maskUnits="userSpaceOnUse" x="0" y="0" width="360" height="220">
        ${[LETTERS.c, LETTERS.xBack, LETTERS.xFront, LETTERS.p].map((d) => `<path d="${d}" fill="none" stroke="#fff" stroke-width="${W}"/>`).join('')}
      </mask>
    </defs>
    <g class="xp-layer xp-back" aria-hidden="true">
      <circle class="xp-aura" cx="${CORE.x}" cy="${CORE.y}" r="160" fill="url(#${p}-aura)"/>
      <circle class="xp-reticle" cx="${CORE.x}" cy="${CORE.y}" r="146"/>
      <circle class="xp-reticle xp-reticle-in" cx="${CORE.x}" cy="${CORE.y}" r="112"/>
      ${hudRing(CORE.x, CORE.y, 146)}
      <path class="xp-reticle-tick" d="M${CORE.x} -30v16M${CORE.x} 250v16M${CORE.x - 160} ${CORE.y}h16M${CORE.x + 144} ${CORE.y}h16"/>
      <text class="xp-spec-label" x="6" y="16">CXP // CORE · REV 3</text>
      <text class="xp-spec-label" x="352" y="16" text-anchor="end">NODES 05 · LINK ∞</text>
      <text class="xp-spec-label" x="6" y="212">Ø 100 · 22 MM</text>
      <path class="xp-sweep" d="M${CORE.x} -28 A146 146 0 0 1 ${CORE.x + 126.4} ${CORE.y - 73}"/>
      <path class="xp-cross" d="M60 86h10M65 81v10M300 166h10M305 161v10M150 30h8M154 26v8"/>
      <g class="xp-trail-back">${trail(p, 'back')}</g>
    </g>
    <a class="xp-layer xp-front xp-core-link" data-role="core" href="${esc(queueHref)}" aria-label="CreateXP core. Open the Needs you queue (${n})">
      <title>CreateXP · ${n} need${n === 1 ? 's' : ''} you · open the queue</title>
      <g class="xp-monogram">${letters(p)}<g class="xp-machining" aria-hidden="true">${machining()}</g></g>
      <g class="xp-sheen" mask="url(#${p}-glassmask)" aria-hidden="true"><rect class="xp-sheen-band" x="-80" y="20" width="26" height="190" fill="url(#${p}-band)"/></g>
      <g class="xp-trail-front" aria-hidden="true">${trail(p, 'front')}</g>
      <g class="xp-sparks" aria-hidden="true">${sparks}</g>
      <circle class="xp-shock" cx="${CORE.x}" cy="${CORE.y}" r="30"/>
      <g class="xp-core-gem" transform="translate(${CORE.x} ${CORE.y})">
        <circle class="xp-core-hit" r="26"/>
        <circle class="xp-core-socket" r="17"/>
        <circle class="xp-core-ring" r="13"/>
        ${n ? `<text class="xp-core-count" y="5" text-anchor="middle">${n > 99 ? '99+' : n}</text>`
    : `<circle class="xp-core-energy" r="7" fill="url(#${p}-energy)"/>`}
      </g>
      <g class="xp-wordmark" data-role="wordmark">
        <text class="xp-word" x="173" y="250" text-anchor="middle"><tspan fill="url(#${p}-word)">CREAT</tspan><tspan class="xp-word-e" fill="url(#${p}-word)">e</tspan><tspan class="xp-word-xp" fill="url(#${p}-word)" stroke="url(#${p}-xp)">XP</tspan></text>
        <text class="xp-word-sub" x="173" y="274" text-anchor="middle">INTERACTIVE WEB EXPERIENCES</text>
        <text class="xp-word-tag" x="173" y="292" text-anchor="middle">EXPERIENCE DESIGN LAB · FUTURE TECH</text>
      </g>
    </a>
    <g class="xp-layer xp-mid">${nodeMarkup}</g>
  </svg>`;
}

/** The compact monogram for the top bar and the pill (no trail, grain or machining: too small). */
export function topbarMark(prefix = 'xpt', size = { width: 52, height: 30 }) {
  return `<svg class="xp-mark-compact" viewBox="26 34 294 170" width="${size.width}" height="${size.height}" aria-hidden="true" focusable="false">
    ${defs(prefix, { grain: false })}<g class="xp-monogram">${letters(prefix, { detail: false })}</g></svg>`;
}

/** The rounded-square app icon. Standalone (xmlns, inline styles) so it also works as a favicon. */
export function appIcon(prefix = 'xpi') {
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">
    <defs><linearGradient id="${prefix}-rim" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#c9d2e3"/><stop offset=".5" stop-color="#4a556f"/><stop offset="1" stop-color="#8f9bb5"/></linearGradient>
      <linearGradient id="${prefix}-bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1b2335"/><stop offset="1" stop-color="#0a0f1d"/></linearGradient>
      <linearGradient id="${prefix}-light" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#5ff0f6"/><stop offset=".5" stop-color="#9b86ff"/><stop offset="1" stop-color="#ff8a5c"/></linearGradient></defs>
    <rect x="2" y="2" width="60" height="60" rx="14" fill="url(#${prefix}-bg)" stroke="url(#${prefix}-rim)" stroke-width="2"/>
    <rect x="12" y="57.5" width="40" height="1.6" rx=".8" fill="url(#${prefix}-light)"/>
    <svg x="5" y="13" width="54" height="38" viewBox="26 34 294 170">${defs(prefix, { grain: false })}${letters(prefix, { detail: false })}</svg>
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
