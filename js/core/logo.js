// Create XP logo system v2: the neon glass "CXP" monogram and the CREATeXP wordmark, layered with
// a holographic finish (bright rims, an iridescent film, specular lines, moving scanlines and a
// light sweep) and an infinity light trail that runs through the letters and carries the agent nodes.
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
function defs(p, { scan = true } = {}) {
  return `<defs>
    <linearGradient id="${p}-c" gradientUnits="userSpaceOnUse" x1="40" y1="60" x2="140" y2="180">
      <stop offset="0" stop-color="#2ee6f0"/><stop offset=".55" stop-color="#4f9bff"/><stop offset="1" stop-color="#8a5cff"/></linearGradient>
    <linearGradient id="${p}-xf" gradientUnits="userSpaceOnUse" x1="138" y1="186" x2="226" y2="50">
      <stop offset="0" stop-color="#8a5cff"/><stop offset=".5" stop-color="#6d7dff"/><stop offset="1" stop-color="#2ee6f0"/></linearGradient>
    <linearGradient id="${p}-xb" gradientUnits="userSpaceOnUse" x1="138" y1="50" x2="226" y2="186">
      <stop offset="0" stop-color="#a06bff"/><stop offset=".55" stop-color="#d65fb0"/><stop offset="1" stop-color="#ff6a3d"/></linearGradient>
    <linearGradient id="${p}-p" gradientUnits="userSpaceOnUse" x1="240" y1="40" x2="300" y2="190">
      <stop offset="0" stop-color="#ff8f5a"/><stop offset=".55" stop-color="#ff6a3d"/><stop offset="1" stop-color="#ff4f7d"/></linearGradient>
    <linearGradient id="${p}-holo" gradientUnits="userSpaceOnUse" x1="30" y1="40" x2="320" y2="200">
      <stop offset="0" stop-color="#b8fbff"/><stop offset=".2" stop-color="#ff8af0"/><stop offset=".38" stop-color="#8ffff4"/>
      <stop offset=".56" stop-color="#c6a8ff"/><stop offset=".74" stop-color="#fff3a8"/><stop offset="1" stop-color="#9ef6ff"/></linearGradient>
    <linearGradient id="${p}-trail" gradientUnits="userSpaceOnUse" x1="30" y1="0" x2="330" y2="0">
      <stop offset="0" stop-color="#2ee6f0"/><stop offset=".5" stop-color="#8a5cff"/><stop offset="1" stop-color="#ff6a3d"/></linearGradient>
    ${scan ? `<pattern id="${p}-scan" width="4" height="3" patternUnits="userSpaceOnUse">
      <rect width="4" height="1" fill="#e9fdff" fill-opacity=".22"/></pattern>` : ''}
  </defs>`;
}

/** One holographic glass ribbon: bloom, gradient body, translucent core (leaves bright rims),
 *  an iridescent holo film and a specular line. No texture: the mark is light, not material. */
function ribbon(p, d, grad, { holo = true, bloom = true } = {}) {
  return `<g class="xp-ribbon">
      ${bloom ? `<path class="xp-bloom" d="${d}" stroke="url(#${p}-${grad})" stroke-width="${W + 16}"/>` : ''}
      <path class="xp-body" d="${d}" stroke="url(#${p}-${grad})" stroke-width="${W}"/>
      <path class="xp-glass" d="${d}" stroke-width="${W - 7}"/>
      ${holo ? `<path class="xp-holo" d="${d}" stroke="url(#${p}-holo)" stroke-width="${W - 7}"/>` : ''}
      <path class="xp-spec" d="${d}" stroke-width="${holo ? 1.6 : 2.4}"/>
    </g>`;
}

/** The C, X and P ribbons, interlocked. A dark "gap" stroke separates crossing ribbons. */
function letters(p, opts = {}) {
  const gap = (d) => `<path class="xp-gap" d="${d}" stroke-width="${W + 5}"/>`;
  return `<g class="xp-letter" data-letter="c"><title>C · Creation</title>${ribbon(p, LETTERS.c, 'c', opts)}</g>
    <g class="xp-letter" data-letter="x"><title>X · Interactive connection</title>
      ${ribbon(p, LETTERS.xBack, 'xb', opts)}${gap(LETTERS.xFront)}${ribbon(p, LETTERS.xFront, 'xf', opts)}</g>
    <g class="xp-letter" data-letter="p"><title>P · Experience and performance</title>${gap('M250 180 V58')}${ribbon(p, LETTERS.p, 'p', opts)}</g>`;
}

function trail(p, part, pulse = true) {
  // A holographic light trail: a soft glow, a bright line and a pulse of light running along it.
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
    const ly = at.label === 'above' ? -24 : 32;
    return `<a class="xp-node agent-${esc(node.agent)} is-${esc(node.state)}" data-role="${esc(role)}" href="${esc(node.href)}" style="--i:${index}"
        aria-label="${esc(node.name)}: ${esc(node.text)}. Open office">
      <title>${esc(node.name)} · ${esc(node.text)}</title>
      <g class="xp-node-body" transform="translate(${at.x} ${at.y})">
        <circle class="xp-node-hit" r="26"/>
        <circle class="xp-node-halo" r="19"/>
        <circle class="xp-node-orbit" r="15"/>
        <circle class="xp-node-ring" r="10"/>
        <circle class="xp-node-dot" r="4.6"/>
        <path class="xp-node-cross" d="M-21 0h-5M21 0h5M0 -21v-5M0 21v5"/>
        <text class="xp-node-label" y="${ly}" text-anchor="middle">${esc(node.name.split(' ')[0])}</text>
      </g></a>`;
  }).join('');
  // Particle burst around the core: 16 sparks on a ring of directions.
  const sparks = Array.from({ length: 16 }, (_, i) => {
    const a = (i / 16) * Math.PI * 2 + (i % 2 ? .2 : 0);
    const r = 70 + (i % 4) * 22;
    return `<circle class="xp-spark" r="${(1.2 + (i % 3) * .5).toFixed(1)}" cx="${CORE.x}" cy="${CORE.y}"
      style="--dx:${(Math.cos(a) * r).toFixed(1)}px;--dy:${(Math.sin(a) * r * .7).toFixed(1)}px;--d:${(i * .11).toFixed(2)}s"/>`;
  }).join('');
  return `<svg class="xp-core${n ? ' has-needs' : ''}${surge ? ' surge' : ''}" viewBox="-7 0 360 300" role="group"
      aria-label="Create XP core: ${n} item${n === 1 ? '' : 's'} need you${summary ? `; ${esc(summary)}` : ''}">
    ${defs(p)}
    <defs>
      <radialGradient id="${p}-aura"><stop offset="0" stop-color="#6d7dff" stop-opacity=".34"/><stop offset=".55" stop-color="#2ee6f0" stop-opacity=".08"/><stop offset="1" stop-color="#2ee6f0" stop-opacity="0"/></radialGradient>
      <linearGradient id="${p}-band" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".75"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
      <linearGradient id="${p}-word" gradientUnits="userSpaceOnUse" x1="70" y1="0" x2="280" y2="0"><stop offset="0" stop-color="#ffffff"/><stop offset=".6" stop-color="#dfe6f5"/><stop offset="1" stop-color="#c9d3e8"/></linearGradient>
      <linearGradient id="${p}-xp" gradientUnits="userSpaceOnUse" x1="222" y1="0" x2="282" y2="0"><stop offset="0" stop-color="#2ee6f0"/><stop offset=".5" stop-color="#8a5cff"/><stop offset="1" stop-color="#ff6a3d"/></linearGradient>
      <mask id="${p}-glassmask" maskUnits="userSpaceOnUse" x="0" y="0" width="360" height="220">
        ${[LETTERS.c, LETTERS.xBack, LETTERS.xFront, LETTERS.p].map((d) => `<path d="${d}" fill="none" stroke="#fff" stroke-width="${W}"/>`).join('')}
      </mask>
    </defs>
    <g class="xp-layer xp-back" aria-hidden="true">
      <circle class="xp-aura" cx="${CORE.x}" cy="${CORE.y}" r="160" fill="url(#${p}-aura)"/>
      <circle class="xp-reticle" cx="${CORE.x}" cy="${CORE.y}" r="146"/>
      <circle class="xp-reticle xp-reticle-in" cx="${CORE.x}" cy="${CORE.y}" r="112"/>
      <path class="xp-reticle-tick" d="M${CORE.x} -30v16M${CORE.x} 250v16M${CORE.x - 160} ${CORE.y}h16M${CORE.x + 144} ${CORE.y}h16"/>
      <path class="xp-sweep" d="M${CORE.x} -28 A146 146 0 0 1 ${CORE.x + 126.4} ${CORE.y - 73}"/>
      <path class="xp-cross" d="M60 86h10M65 81v10M300 166h10M305 161v10M150 30h8M154 26v8"/>
      <g class="xp-trail-back">${trail(p, 'back')}</g>
    </g>
    <a class="xp-layer xp-front xp-core-link" data-role="core" href="${esc(queueHref)}" aria-label="CreateXP core. Open the Needs you queue (${n})">
      <title>CreateXP · ${n} need${n === 1 ? 's' : ''} you · open the queue</title>
      <g class="xp-monogram">${letters(p)}</g>
      <g class="xp-scanlines" mask="url(#${p}-glassmask)" aria-hidden="true"><rect class="xp-scan" x="0" y="-12" width="360" height="232" fill="url(#${p}-scan)"/></g>
      <g class="xp-sheen" mask="url(#${p}-glassmask)" aria-hidden="true"><rect class="xp-sheen-band" x="-80" y="20" width="56" height="190" fill="url(#${p}-band)"/></g>
      <g class="xp-trail-front" aria-hidden="true">${trail(p, 'front')}</g>
      <g class="xp-sparks" aria-hidden="true">${sparks}</g>
      <circle class="xp-shock" cx="${CORE.x}" cy="${CORE.y}" r="30"/>
      <g class="xp-core-gem" transform="translate(${CORE.x} ${CORE.y})">
        <circle class="xp-core-hit" r="26"/>
        ${n ? `<circle class="xp-core-badge" r="17"/><text class="xp-core-count" y="6" text-anchor="middle">${n > 99 ? '99+' : n}</text>`
    : '<path class="xp-core-diamond" d="M0 -9 L9 0 L0 9 L-9 0 Z"/>'}
      </g>
      <g class="xp-wordmark" data-role="wordmark">
        <text class="xp-word" x="173" y="250" text-anchor="middle"><tspan fill="url(#${p}-word)">CREAT</tspan><tspan class="xp-word-e" fill="url(#${p}-word)">e</tspan><tspan fill="url(#${p}-xp)">XP</tspan></text>
        <text class="xp-word-sub" x="173" y="274" text-anchor="middle">INTERACTIVE WEB EXPERIENCES</text>
        <text class="xp-word-tag" x="173" y="292" text-anchor="middle">EXPERIENCE DESIGN LAB · FUTURE TECH</text>
      </g>
    </a>
    <g class="xp-layer xp-mid">${nodeMarkup}</g>
  </svg>`;
}

/** The compact monogram for the top bar and the pill (no trail, no holo film: it is too small). */
export function topbarMark(prefix = 'xpt', size = { width: 52, height: 30 }) {
  return `<svg class="xp-mark-compact" viewBox="26 34 294 170" width="${size.width}" height="${size.height}" aria-hidden="true" focusable="false">
    ${defs(prefix, { scan: false })}<g class="xp-monogram">${letters(prefix, { holo: false, bloom: false })}</g></svg>`;
}

/** The rounded-square app icon. Standalone (xmlns, inline styles) so it also works as a favicon. */
export function appIcon(prefix = 'xpi') {
  const style = '<style>.xp-gap{fill:none;stroke:#0b1024}.xp-ribbon path{fill:none}.xp-glass{stroke:rgba(8,12,32,.35)}.xp-spec{stroke:#fff;stroke-opacity:.7}</style>';
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">
    ${style}
    <defs><linearGradient id="${prefix}-edge" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2ee6f0"/><stop offset=".5" stop-color="#8a5cff"/><stop offset="1" stop-color="#ff6a3d"/></linearGradient>
      <radialGradient id="${prefix}-bg" cx=".35" cy=".3" r=".9"><stop offset="0" stop-color="#1b2550"/><stop offset="1" stop-color="#0b1024"/></radialGradient></defs>
    <rect x="2" y="2" width="60" height="60" rx="15" fill="url(#${prefix}-bg)" stroke="url(#${prefix}-edge)" stroke-width="2.2"/>
    <svg x="5" y="13" width="54" height="38" viewBox="26 34 294 170">${defs(prefix, { scan: false })}${letters(prefix, { holo: false, bloom: false })}</svg>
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
