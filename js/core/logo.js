// Create XP logo system v4. The hero is the emblem as a technical drawing on a blueprint sheet:
// bevelled steel block letters C R E / A T E / X P in a ring, a looping light ribbon woven through
// them, a checkered P stem, construction lines, dimensions, callouts, a Detail A inset and a title
// block. The agent nodes ride on the ribbon; the core sits at the centre crosshair on the T.
// The compact variants keep the machined-metal "CXP" monogram (chamfered graphite, light inlays).
//
// Every variant is built here as an SVG string, by hand, with no raster images:
//   heroCore()      the emblem sheet on Studio Command (nodes, core count, drafting motion)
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
  // C ring: centre (96,118), r 50, open to the right (−50° … +50°).
  c: 'M128.1 79.7 A50 50 0 1 0 128.1 156.3',
  xBack: 'M138 50 L226 186',                   // "\" runs behind
  xFront: 'M138 186 L226 50',                  // "/" runs in front
  p: 'M250 186 V52 H268 A33 33 0 0 1 268 118 H250'
};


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

// ---------------------------------------------------------------- the emblem sheet (hero, v4)
// A technical drawing of the emblem on a blueprint sheet (640 × 480): bevelled steel block letters
// C R E / A T E / X P inside a ring, a looping light ribbon woven through them, a checkered P stem,
// construction lines, dimensions, callouts, a Detail A inset and a title block. The agent nodes
// ride on the ribbon; the core sits at the centre crosshair on the T.
const SHEET = { w: 640, h: 480 };
const EMBLEM = { x: 280, y: 225, r: 168 };
const GLYPHS = [ // [letter, x, baseline]
  ['C', 200, 168], ['R', 280, 168], ['E', 360, 168],
  ['A', 200, 258], ['T', 280, 258], ['E', 360, 258],
  ['X', 236, 348], ['P', 326, 348]
];
// The ribbon: a thin looping track through the middle row and a wider band round the bottom.
// Each part is split so it passes behind some letters and in front of others.
const RIBBON = {
  back: [['thin', 'M250 232 C280 268 330 262 360 228'], ['band', 'M112 322 C108 292 160 306 205 340']],
  front: [['thin', 'M108 238 C150 190 220 196 250 232'], ['thin', 'M360 228 C390 194 440 196 452 222'],
    ['band', 'M205 340 C260 382 370 388 425 350 C452 330 458 300 434 296']]
};
export const NODE_POSITIONS = {
  claude: { x: 108, y: 238, label: 'above', no: '01' },     // the ribbon's start, left of the A
  copilot: { x: 183.5, y: 203.5, label: 'above', no: '02' }, // on the ribbon over the A
  codex: { x: 452, y: 222, label: 'right', no: '03' },     // the ribbon's far loop, right of the E
  gemini: { x: 140, y: 307, label: 'left', no: '04' },     // the band, under the A
  hydrogen: { x: 425, y: 350, label: 'below', no: '05' }   // the band, right of the P
};
export const CORE_POSITION = { x: EMBLEM.x, y: EMBLEM.y };
/** viewBoxes: the whole sheet, and the emblem alone for narrow screens (keeps 44 px targets). */
export const VIEWBOX = { full: `0 0 ${SHEET.w} ${SHEET.h}`, compact: '78 40 404 372' };

function sheetDefs(p) {
  const glyphs = GLYPHS.map(([ch, x, y]) => `<text x="${x}" y="${y}" text-anchor="middle">${ch}</text>`).join('');
  return `<defs>
    <linearGradient id="${p}-steel" gradientUnits="userSpaceOnUse" x1="0" y1="90" x2="0" y2="350">
      ${stops([[0, '#c9d2e3'], [.12, '#6c7894'], [.2, '#e8edf6'], [.36, '#46516c'], [.5, '#aeb9cf'], [.62, '#3a4560'], [.78, '#9aa6bd'], [1, '#2a3346']])}</linearGradient>
    <linearGradient id="${p}-rim" gradientUnits="userSpaceOnUse" x1="150" y1="90" x2="420" y2="360">
      <stop offset="0" stop-color="#ffffff"/><stop offset=".45" stop-color="#7d89a6"/><stop offset="1" stop-color="#0b1020"/></linearGradient>
    <linearGradient id="${p}-light" gradientUnits="userSpaceOnUse" x1="150" y1="100" x2="420" y2="350">
      <stop offset="0" stop-color="#5ff0f6"/><stop offset=".55" stop-color="#9b86ff"/><stop offset="1" stop-color="#ff8a5c"/></linearGradient>
    <linearGradient id="${p}-ribbon" gradientUnits="userSpaceOnUse" x1="100" y1="0" x2="460" y2="0">
      <stop offset="0" stop-color="#5ff0f6"/><stop offset=".5" stop-color="#9b86ff"/><stop offset="1" stop-color="#ff8a5c"/></linearGradient>
    <linearGradient id="${p}-scanband" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5ff0f6" stop-opacity="0"/><stop offset="1" stop-color="#5ff0f6" stop-opacity=".1"/></linearGradient>
    <radialGradient id="${p}-energy"><stop offset="0" stop-color="#fff"/><stop offset=".35" stop-color="#9ff8fc"/><stop offset="1" stop-color="#2ee6f0" stop-opacity="0"/></radialGradient>
    <pattern id="${p}-check" width="12" height="12" patternUnits="userSpaceOnUse">
      <rect width="12" height="12" fill="#151d31"/><rect width="6" height="6" fill="#c9d2e3"/><rect x="6" y="6" width="6" height="6" fill="#c9d2e3"/></pattern>
    <pattern id="${p}-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <rect width=".6" height="6" fill="#ffffff" fill-opacity=".14"/></pattern>
    <clipPath id="${p}-glyphs" class="xp-glyph-text">${glyphs}</clipPath>
    <clipPath id="${p}-pstem"><text class="xp-glyph-text" x="326" y="348" text-anchor="middle">P</text></clipPath>
    <clipPath id="${p}-detail"><rect x="482" y="300" width="132" height="92"/></clipPath>
  </defs>`;
}

/** Bevelled steel block letters: extrusion, steel face with a lit rim, chisel hatching, a thin light edge. */
function emblemLetters(p) {
  const each = (cls, attrs) => GLYPHS.map(([ch, x, y]) => `<text class="${cls}" x="${x}" y="${y}" text-anchor="middle"${attrs}>${ch}</text>`).join('');
  return `<g class="xp-extrude" transform="translate(4 4)" aria-hidden="true">${each('xp-glyph xp-glyph-deep', '')}</g>
    <g class="xp-extrude" transform="translate(2 2)" aria-hidden="true">${each('xp-glyph xp-glyph-mid', '')}</g>
    <g class="xp-faces">${each('xp-glyph xp-glyph-face', ` fill="url(#${p}-steel)" stroke="url(#${p}-rim)"`)}</g>
    <g clip-path="url(#${p}-glyphs)" aria-hidden="true"><rect class="xp-chisel" x="150" y="90" width="270" height="270" fill="url(#${p}-hatch)"/>
      <path class="xp-facet" d="M150 104L420 344M150 344L420 104M150 135h270M150 225h270M150 315h270"/></g>
    <g clip-path="url(#${p}-pstem)" aria-hidden="true"><rect class="xp-checker" x="292" y="278" width="24" height="72" fill="url(#${p}-check)"/></g>
    <g class="xp-edges" aria-hidden="true">${each('xp-glyph xp-glyph-light', ` stroke="url(#${p}-light)"`)}</g>`;
}

function lightRibbon(p, part) {
  return RIBBON[part].map(([kind, d], i) => `<g class="xp-rib xp-rib-${kind}">
      <path class="xp-rib-glow" d="${d}" stroke="url(#${p}-ribbon)"/><path class="xp-rib-body" d="${d}"/>
      <path class="xp-rib-edge" d="${d}" stroke="url(#${p}-ribbon)"/><path class="xp-rib-pulse" d="${d}" style="--t:${i + (part === 'front' ? 2 : 0)}"/></g>`).join('');
}

function sheetFrame() {
  const cols = 'ABCDEF'.split('').map((ch, i) => { const x = 24 + (i + .5) * (592 / 6); return `<text x="${x.toFixed(0)}" y="19">${ch}</text><text x="${x.toFixed(0)}" y="470">${ch}</text>`; }).join('');
  const rows = [1, 2, 3, 4].map((n, i) => { const y = 24 + (i + .5) * (432 / 4) + 3; return `<text x="16" y="${y.toFixed(0)}">${n}</text><text x="624" y="${y.toFixed(0)}">${n}</text>`; }).join('');
  const colTicks = [1, 2, 3, 4, 5].map((i) => { const x = (24 + i * 592 / 6).toFixed(0); return `M${x} 8v16M${x} 456v16`; }).join('');
  const rowTicks = [1, 2, 3].map((i) => { const y = (24 + i * 108).toFixed(0); return `M8 ${y}h16M616 ${y}h16`; }).join('');
  return `<g class="xp-frame" aria-hidden="true">
      <rect class="xp-frame-outer" x="8" y="8" width="624" height="464"/><rect class="xp-frame-inner" x="24" y="24" width="592" height="432"/>
      <path class="xp-frame-ticks" d="${colTicks}${rowTicks}"/><g class="xp-frame-ref">${cols}${rows}</g></g>`;
}

function construction() {
  const { x, y, r } = EMBLEM;
  const centres = GLYPHS.map(([, gx, gy]) => `<circle cx="${gx}" cy="${gy - 32}" r="3"/>`).join('');
  return `<g class="xp-construct" aria-hidden="true">
      <circle class="xp-ring" cx="${x}" cy="${y}" r="${r}"/><circle class="xp-ring xp-ring-thick" cx="${x}" cy="${y}" r="${r - 6}"/>
      <circle class="xp-ring-dash" cx="${x}" cy="${y}" r="${r - 20}"/>
      <path class="xp-guide" d="M84 ${y}H476M${x} 40V410M150 95L410 355M410 95L150 355M150 135H410M150 315H410"/>
      <g class="xp-centres">${centres}</g>
      <g class="xp-rotor"><path class="xp-rot-arrow" d="M${x + 128} ${y - 118} A174 174 0 0 1 ${x + 172} ${y - 30}"/><path class="xp-rot-head" d="M${x + 172} ${y - 30} l-7 -9 m7 9 l5 -10"/>
        <path class="xp-rot-arrow" d="M${x - 128} ${y + 118} A174 174 0 0 1 ${x - 172} ${y + 30}"/><path class="xp-rot-head" d="M${x - 172} ${y + 30} l7 9 m-7 -9 l-5 10"/></g>
    </g>`;
}

function dimensions() {
  return `<g class="xp-dims" aria-hidden="true">
      <path class="xp-dim" d="M152 50H408M152 44v40M408 44v40M152 50l8 -3v6zM408 50l-8 -3v6z"/>
      <text class="xp-label" x="280" y="44" text-anchor="middle">OVERALL WIDTH: 320 MM</text>
      <path class="xp-dim" d="M92 94V356M86 94h40M86 356h40M92 94l-3 8h6zM92 356l-3 -8h6z"/>
      <text class="xp-label" transform="translate(86 225) rotate(-90)" text-anchor="middle">OVERALL HEIGHT: 320 MM</text>
    </g>`;
}

function callouts() {
  const c = (x1, y1, x2, y2, tx, ty, lines, anchor = 'start') => `<path class="xp-leader" d="M${x1} ${y1}L${x2} ${y2}"/><circle class="xp-leader-dot" cx="${x1}" cy="${y1}" r="2"/>
      <text class="xp-label" x="${tx}" y="${ty}" text-anchor="${anchor}">${lines.map((l, i) => `<tspan x="${tx}" dy="${i ? 9 : 0}">${l}</tspan>`).join('')}</text>`;
  return `<g class="xp-callouts" aria-hidden="true">
      ${c(166, 122, 120, 104, 38, 100, ['3D BEVELED', 'LETTERFORM'])}
      ${c(160, 312, 118, 380, 38, 384, ['LOOPING', 'RIBBON TRACK'])}
      ${c(304, 340, 316, 386, 300, 396, ['CHECKERED', 'TRACK ELEMENT'])}
    </g>`;
}

function detailA(p) {
  return `<g class="xp-detail" aria-hidden="true">
      <rect class="xp-detail-box" x="482" y="300" width="132" height="116"/>
      <g clip-path="url(#${p}-detail)">
        <text class="xp-glyph xp-glyph-deep xp-detail-c" x="551" y="389" text-anchor="middle">C</text>
        <text class="xp-glyph xp-glyph-face xp-detail-c" x="548" y="386" text-anchor="middle" fill="url(#${p}-steel)" stroke="url(#${p}-rim)">C</text>
        <text class="xp-glyph xp-glyph-light xp-detail-c" x="548" y="386" text-anchor="middle" stroke="url(#${p}-light)">C</text>
        <path class="xp-guide" d="M482 346H614M548 300V392M500 310L600 392"/>
      </g>
      <path class="xp-detail-rule" d="M482 392H614"/>
      <text class="xp-label" x="548" y="403" text-anchor="middle">DETAIL A – LETTERFORM</text>
      <text class="xp-label" x="548" y="412" text-anchor="middle">BEVEL GEOMETRY</text>
    </g>`;
}

function titleBlock(build, date) {
  return `<g class="xp-title-block" aria-hidden="true">
      <rect class="xp-tb" x="300" y="422" width="316" height="34"/><path class="xp-tb-rule" d="M352 422V456M352 439H616M540 439V456"/>
      <text class="xp-tb-mark" x="326" y="444" text-anchor="middle">CXP</text>
      <text class="xp-label xp-tb-title" x="358" y="433">CREATE XP · TECHNICAL SPECIFICATION: EMBLEM</text>
      <text class="xp-label xp-tb-small" x="358" y="450">R&amp;D · BUILD ${esc(build)} · ${esc(date)}</text>
      <text class="xp-label xp-tb-small" x="578" y="450" text-anchor="middle">SHEET 01/01 · 1:1</text>
    </g>`;
}

/**
 * The hero XP Core: the emblem on its blueprint sheet.
 * @param {object} o
 * @param {Array<{agent:string,name:string,state:string,text:string,href:string}>} o.nodes agent nodes
 * @param {number} o.count Needs-you count
 * @param {boolean} [o.surge] the count just grew
 * @param {string} [o.queueHref]
 * @param {string} [o.build] short build id for the title block
 * @param {string} [o.date] date for the title block
 */
export function heroCore({ nodes = [], count = 0, surge = false, queueHref = '#cxp-inbox', build = 'local', date = '' } = {}) {
  const p = 'xph';
  const n = Number(count) || 0;
  const { x: cx, y: cy } = CORE_POSITION;
  const summary = nodes.map((node) => `${node.name} ${node.text}`).join('; ');
  const nodeMarkup = nodes.map((node, index) => {
    const at = NODE_POSITIONS[node.agent];
    if (!at) return '';
    const role = ROLE[node.agent] || node.agent;
    const label = `NODE ${at.no} · ${node.name.split(' ')[0].toUpperCase()}`;
    const [lx, ly, anchor] = at.label === 'above' ? [0, -20, 'middle'] : at.label === 'below' ? [0, 27, 'middle'] : at.label === 'left' ? [-20, -16, 'end'] : [20, -16, 'start'];
    return `<a class="xp-node agent-${esc(node.agent)} is-${esc(node.state)}" data-role="${esc(role)}" href="${esc(node.href)}" style="--i:${index}"
        aria-label="${esc(node.name)}: ${esc(node.text)}. Open office">
      <title>${esc(node.name)} · ${esc(node.text)}</title>
      <g class="xp-node-body" transform="translate(${at.x} ${at.y})">
        <circle class="xp-node-hit" r="32"/>
        <circle class="xp-node-halo" r="15"/>
        <circle class="xp-node-socket" r="10.5"/>
        <circle class="xp-node-orbit" r="13.5"/>
        <circle class="xp-node-ring" r="6.8"/>
        <circle class="xp-node-dot" r="3"/>
        <text class="xp-node-label" x="${lx}" y="${ly}" text-anchor="${anchor}">${esc(label)}</text>
        <text class="xp-node-short" y="${at.y > 300 ? 28 : -19}" text-anchor="middle">${esc(node.name.split(' ')[0].toUpperCase())}</text>
      </g></a>`;
  }).join('');
  const sparks = Array.from({ length: 8 }, (_, i) => {
    const a = (i / 8) * Math.PI * 2 + .39;
    const r = 46 + (i % 2) * 16;
    return `<circle class="xp-spark" r="1.1" cx="${cx}" cy="${cy}"
      style="--dx:${(Math.cos(a) * r).toFixed(1)}px;--dy:${(Math.sin(a) * r).toFixed(1)}px;--d:${(i * .05).toFixed(2)}s"/>`;
  }).join('');
  return `<svg class="xp-core xp-sheet${n ? ' has-needs' : ''}${surge ? ' surge' : ''}" viewBox="${VIEWBOX.full}"
      data-viewbox-full="${VIEWBOX.full}" data-viewbox-compact="${VIEWBOX.compact}" role="group"
      aria-label="Create XP core: ${n} item${n === 1 ? '' : 's'} need you${summary ? `; ${esc(summary)}` : ''}">
    ${sheetDefs(p)}
    <g class="xp-layer xp-back" aria-hidden="true">
      ${sheetFrame()}
      ${construction()}
      ${dimensions()}
      ${callouts()}
      ${detailA(p)}
      ${titleBlock(build, date)}
      <text class="xp-label xp-caption" x="200" y="420" text-anchor="middle">MAIN FRONT ELEVATION – EMBLEM ASSEMBLY</text>
      <g class="xp-rib-back">${lightRibbon(p, 'back')}</g>
      <rect class="xp-scanline" x="24" y="24" width="592" height="14" fill="url(#${p}-scanband)"/>
    </g>
    <a class="xp-layer xp-front xp-core-link" data-role="core" href="${esc(queueHref)}" aria-label="CreateXP core. Open the Needs you queue (${n})">
      <title>CreateXP · ${n} need${n === 1 ? 's' : ''} you · open the queue</title>
      <g class="xp-wordmark xp-emblem" data-role="wordmark"><title>CREATeXP emblem</title>${emblemLetters(p)}</g>
      <g class="xp-rib-front" aria-hidden="true">${lightRibbon(p, 'front')}</g>
      <g class="xp-sparks" aria-hidden="true">${sparks}</g>
      <circle class="xp-shock" cx="${cx}" cy="${cy}" r="24"/>
      <g class="xp-core-gem" transform="translate(${cx} ${cy})">
        <circle class="xp-core-hit" r="30"/>
        <circle class="xp-core-socket" r="15"/>
        <circle class="xp-core-ring" r="11.5"/>
        ${n ? `<text class="xp-core-count" y="5" text-anchor="middle">${n > 99 ? '99+' : n}</text>`
    : `<circle class="xp-core-energy" r="6" fill="url(#${p}-energy)"/>`}
      </g>
    </a>
    <g class="xp-layer xp-mid">${nodeMarkup}</g>
  </svg>`;
}

// ---------------------------------------------------------------- compact variants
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
