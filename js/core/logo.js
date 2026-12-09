// Create XP logo system v5. The hero is the studio emblem: bevelled steel block letters
// C R E / A T E / X P in a HUD reticle over a deep-space studio stage, a live commit graph flowing
// through the letters and merging at the core, the crew as LED sockets on it, live telemetry and a
// "Now building" card. The compact variants are the machined-metal "CXP" monogram; the top-bar
// one adds a holographic film and light sweep (holo option).
//
// Every variant is built here as an SVG string, by hand, with no raster images:
//   heroCore()      the studio emblem on Studio Command (crew nodes, core count, telemetry)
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

// ---------------------------------------------------------------- the studio emblem (hero, v5)
// Mission control for a studio that builds interactive experiences with an AI crew (640 × 480):
// bevelled steel block letters C R E / A T E / X P inside a HUD reticle, floating in a deep-space
// studio (volumetric glow, a perspective grid floor). A live commit graph flows through the
// letters and merges at the core; the crew ride on it as LED sockets; live studio telemetry
// (real /api/studio and /api/health values only) and a "Now building" card frame the emblem.
const SHEET = { w: 640, h: 480 };
const EMBLEM = { x: 280, y: 225, r: 168 };
const GLYPHS = [ // [letter, x, baseline]
  ['C', 200, 168], ['R', 280, 168], ['E', 360, 168],
  ['A', 200, 258], ['T', 280, 258], ['E', 360, 258],
  ['X', 236, 348], ['P', 326, 348]
];
// The commit graph: a branch through the middle row and the main line round the bottom, each split
// to pass behind some letters and in front of others, plus merge lines into the core.
const RIBBON = {
  back: [['thin', 'M250 232 C280 268 330 262 360 228'], ['band', 'M112 322 C108 292 160 306 205 340']],
  front: [['thin', 'M108 238 C150 190 220 196 250 232'], ['thin', 'M360 228 C390 194 440 196 452 222'],
    ['band', 'M205 340 C260 382 370 388 425 350 C452 330 458 300 434 296']]
};
const MERGES = ['M221 211 C246 214 262 222 280 225', 'M334 248 C312 236 296 229 280 225', 'M315 375 C300 320 288 262 280 225'];
const COMMITS = [[143.7, 211.8], [221.1, 211], [275.6, 251.3], [334.4, 248], [385.3, 209.1], [436.8, 207.2],
  [118.5, 307.4], [170.9, 318.6], [254.8, 364.6], [315, 375], [375.2, 370.4], [448.6, 317]];
export const NODE_POSITIONS = {
  claude: { x: 108, y: 238, label: 'above', no: '01' },     // the branch's start, left of the A
  copilot: { x: 183.5, y: 203.5, label: 'above', no: '02' }, // on the branch over the A
  codex: { x: 452, y: 222, label: 'right', no: '03' },     // the branch's far loop, right of the E
  gemini: { x: 140, y: 307, label: 'left', no: '04' },     // the main line, under the A
  hydrogen: { x: 425, y: 350, label: 'below', no: '05' }   // the main line, right of the P
};
/** What each crew member does, for the node labels. */
export const CREW_FOCUS = { claude: 'ENGINEERING', copilot: 'ENGINEERING SUPPORT', codex: 'QA', gemini: 'RESEARCH', hydrogen: 'AUTOMATION' };
export const CORE_POSITION = { x: EMBLEM.x, y: EMBLEM.y };
/** viewBoxes: the whole stage, and the emblem alone for narrow screens (keeps 44 px targets). */
export const VIEWBOX = { full: `0 0 ${SHEET.w} ${SHEET.h}`, compact: '78 40 404 372' };

function stageDefs(p) {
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
    <linearGradient id="${p}-band" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#e9fdff" stop-opacity=".5"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
    <linearGradient id="${p}-floor" gradientUnits="userSpaceOnUse" x1="0" y1="330" x2="0" y2="480">
      <stop offset="0" stop-color="#5ff0f6" stop-opacity="0"/><stop offset="1" stop-color="#7fb6ff" stop-opacity=".4"/></linearGradient>
    <radialGradient id="${p}-nebula" cx=".44" cy=".47" r=".55">
      <stop offset="0" stop-color="#6d5cff" stop-opacity=".34"/><stop offset=".45" stop-color="#2ee6f0" stop-opacity=".08"/><stop offset="1" stop-color="#070b18" stop-opacity="0"/></radialGradient>
    <radialGradient id="${p}-energy"><stop offset="0" stop-color="#fff"/><stop offset=".35" stop-color="#9ff8fc"/><stop offset="1" stop-color="#2ee6f0" stop-opacity="0"/></radialGradient>
    <pattern id="${p}-check" width="12" height="12" patternUnits="userSpaceOnUse">
      <rect width="12" height="12" fill="#151d31"/><rect width="6" height="6" fill="#c9d2e3"/><rect x="6" y="6" width="6" height="6" fill="#c9d2e3"/></pattern>
    <pattern id="${p}-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <rect width=".6" height="6" fill="#ffffff" fill-opacity=".14"/></pattern>
    <clipPath id="${p}-glyphs" class="xp-glyph-text">${glyphs}</clipPath>
    <clipPath id="${p}-pstem"><text class="xp-glyph-text" x="326" y="348" text-anchor="middle">P</text></clipPath>
  </defs>`;
}

/** Bevelled steel block letters: extrusion, steel face with a lit rim, chisel hatching, a thin light edge. */
function emblemLetters(p) {
  const each = (cls, attrs) => GLYPHS.map(([ch, x, y]) => `<text class="${cls}" x="${x}" y="${y}" text-anchor="middle"${attrs}>${ch}</text>`).join('');
  return `<g class="xp-extrude" transform="translate(4 4)" aria-hidden="true">${each('xp-glyph xp-glyph-deep', '')}</g>
    <g class="xp-extrude" transform="translate(2 2)" aria-hidden="true">${each('xp-glyph xp-glyph-mid', '')}</g>
    <g class="xp-faces">${each('xp-glyph xp-glyph-face', ` fill="url(#${p}-steel)" stroke="url(#${p}-rim)"`)}</g>
    <g clip-path="url(#${p}-glyphs)" aria-hidden="true"><rect class="xp-chisel" x="150" y="90" width="270" height="270" fill="url(#${p}-hatch)"/>
      <path class="xp-facet" d="M150 104L420 344M150 344L420 104"/>
      <rect class="xp-sheen-band" x="60" y="80" width="30" height="290" fill="url(#${p}-band)"/></g>
    <g clip-path="url(#${p}-pstem)" aria-hidden="true"><rect class="xp-checker" x="292" y="278" width="24" height="72" fill="url(#${p}-check)"/></g>
    <g class="xp-edges" aria-hidden="true">${each('xp-glyph xp-glyph-light', ` stroke="url(#${p}-light)"`)}</g>`;
}

/** The commit graph: branch lines with commit dots, merges into the core, light pulses running along. */
function commitGraph(p, part) {
  const lines = RIBBON[part].map(([kind, d], i) => `<g class="xp-rib xp-rib-${kind}">
      <path class="xp-rib-glow" d="${d}" stroke="url(#${p}-ribbon)"/><path class="xp-rib-edge" d="${d}" stroke="url(#${p}-ribbon)"/>
      <path class="xp-rib-pulse" d="${d}" style="--t:${i + (part === 'front' ? 2 : 0)}"/></g>`).join('');
  if (part === 'back') return lines;
  const merges = MERGES.map((d) => `<path class="xp-merge" d="${d}" stroke="url(#${p}-ribbon)"/>`).join('');
  const commits = COMMITS.map(([x, y], i) => `<circle class="xp-commit" cx="${x}" cy="${y}" r="3.2" style="--i:${i}"/>`).join('');
  return `${lines}<g class="xp-merges">${merges}</g><g class="xp-commits">${commits}</g>`;
}

/** Deep-space studio: volumetric glow and a perspective grid floor, as in a game engine viewport. */
function stage(p) {
  const vx = EMBLEM.x, vy = 300;
  const rays = [-520, -360, -220, -100, 0, 100, 220, 360, 520].map((dx) => `M${vx} ${vy}L${vx + dx * 1.4} 480`).join('');
  const rows = [352, 366, 384, 408, 440, 478].map((y) => `M0 ${y}H640`).join('');
  return `<g class="xp-stage" aria-hidden="true">
      <rect class="xp-nebula" x="0" y="0" width="640" height="480" fill="url(#${p}-nebula)"/>
      <path class="xp-floor" d="${rays}${rows}" stroke="url(#${p}-floor)"/>
    </g>`;
}

/** HUD reticle round the emblem: ring, ticks, corner brackets and a slow sweep. */
function hud() {
  const { x, y, r } = EMBLEM;
  const ticks = [];
  for (let deg = 0; deg < 360; deg += 10) {
    const a = deg * Math.PI / 180, r2 = r + (deg % 90 === 0 ? 10 : 5);
    ticks.push(`M${(x + r * Math.cos(a)).toFixed(1)} ${(y + r * Math.sin(a)).toFixed(1)}L${(x + r2 * Math.cos(a)).toFixed(1)} ${(y + r2 * Math.sin(a)).toFixed(1)}`);
  }
  const b = 14, [x1, y1, x2, y2] = [92, 46, 468, 404];
  const brackets = `M${x1} ${y1 + b}V${y1}H${x1 + b}M${x2 - b} ${y1}H${x2}V${y1 + b}M${x2} ${y2 - b}V${y2}H${x2 - b}M${x1 + b} ${y2}H${x1}V${y2 - b}`;
  return `<g class="xp-hud" aria-hidden="true">
      <circle class="xp-ring" cx="${x}" cy="${y}" r="${r}"/><circle class="xp-ring-dash" cx="${x}" cy="${y}" r="${r - 18}"/>
      <g class="xp-hud-spin"><path class="xp-hud-ticks" d="${ticks.join('')}"/></g>
      <path class="xp-hud-sweep" d="M${x} ${y - r} A${r} ${r} 0 0 1 ${x + r * Math.cos(-Math.PI / 4)} ${y + r * Math.sin(-Math.PI / 4)}"/>
      <path class="xp-brackets" d="${brackets}"/>
    </g>`;
}

/** Code glyphs drifting round the emblem: the studio writes software. */
function codeGlyphs() {
  const glyphs = [['</>', 120, 120], ['{ }', 436, 128], ['>_', 470, 286], ['</>', 104, 376], ['{ }', 300, 420], ['>_', 150, 82]];
  return `<g class="xp-code" aria-hidden="true">${glyphs.map(([g, x, y], i) => `<text class="xp-code-glyph" x="${x}" y="${y}" style="--i:${i}">${esc(g)}</text>`).join('')}</g>`;
}

/** Live studio telemetry: lines given by the caller from real data; nothing is invented here. */
function telemetry({ left = [], right = [] } = {}) {
  const col = (lines, x, anchor) => lines.slice(0, 4).map((line, i) => `<text class="xp-tele${i ? '' : ' xp-tele-head'}" x="${x}" y="${50 + i * 13}" text-anchor="${anchor}">${esc(line)}</text>`).join('');
  return `<g class="xp-telemetry" aria-hidden="true"><circle class="xp-live" cx="36" cy="46" r="3"/>${col(left, 46, 'start')}${col(right, 604, 'end')}</g>`;
}

/** "Now building": the active assignment, if any, as a small card (a link to it). */
function nowBuilding(item) {
  const wrap = (text, width = 24, lines = 3) => {
    const words = String(text || '').split(/\s+/); const out = ['']; 
    for (const word of words) {
      if ((out[out.length - 1] + ' ' + word).trim().length > width && out[out.length - 1]) out.push(word);
      else out[out.length - 1] = `${out[out.length - 1]} ${word}`.trim();
    }
    if (out.length > lines) { out.length = lines; out[lines - 1] = `${out[lines - 1].slice(0, width - 1)}…`; }
    return out;
  };
  const body = item ? `${wrap(item.title).map((line, i) => `<text class="xp-nb-title" x="496" y="${342 + i * 12}">${esc(line)}</text>`).join('')}
        <text class="xp-nb-meta agent-${esc(item.agent)}" x="496" y="386">${esc(`${item.agentName} · ${item.project}`.toUpperCase().slice(0, 30))}</text>
        <text class="xp-nb-status" x="496" y="398">${esc(String(item.status || '').toUpperCase())}</text>`
    : '<text class="xp-nb-title" x="496" y="350">Nothing in progress</text><text class="xp-nb-status" x="496" y="364">THE CREW IS READY</text>';
  const card = `<rect class="xp-nb-card" x="484" y="306" width="132" height="102" rx="8"/>
      <path class="xp-nb-play" d="M497 316l7 4.5-7 4.5z"/><text class="xp-nb-head" x="510" y="324">NOW BUILDING</text>${body}`;
  return item?.href ? `<a class="xp-now-building" href="${esc(item.href)}" aria-label="Now building: ${esc(item.title)} (${esc(item.agentName)}, ${esc(item.project)})">${card}</a>`
    : `<g class="xp-now-building" aria-hidden="true">${card}</g>`;
}

/**
 * The hero XP Core: the studio emblem.
 * @param {object} o
 * @param {Array<{agent:string,name:string,state:string,text:string,href:string}>} o.nodes agent nodes
 * @param {number} o.count Needs-you count
 * @param {boolean} [o.surge] the count just grew
 * @param {string} [o.queueHref]
 * @param {{left?:string[], right?:string[]}} [o.telemetry] live studio telemetry lines (real data)
 * @param {{title:string, agent:string, agentName:string, project:string, status:string, href:string}|null} [o.nowBuilding]
 */
export function heroCore({ nodes = [], count = 0, surge = false, queueHref = '#cxp-inbox', telemetry: tele = {}, nowBuilding: now = null } = {}) {
  const p = 'xph';
  const n = Number(count) || 0;
  const { x: cx, y: cy } = CORE_POSITION;
  const summary = nodes.map((node) => `${node.name} ${node.text}`).join('; ');
  const nodeMarkup = nodes.map((node, index) => {
    const at = NODE_POSITIONS[node.agent];
    if (!at) return '';
    const role = ROLE[node.agent] || node.agent;
    const crewName = node.name.replace(/\s*\/\s*/g, '/').toUpperCase();
    const label = `${crewName} · ${CREW_FOCUS[node.agent] || 'CREW'}`;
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
  return `<svg class="xp-core xp-sheet xp-studio${n ? ' has-needs' : ''}${surge ? ' surge' : ''}" viewBox="${VIEWBOX.full}"
      data-viewbox-full="${VIEWBOX.full}" data-viewbox-compact="${VIEWBOX.compact}" role="group"
      aria-label="Create XP core: ${n} item${n === 1 ? '' : 's'} need you${summary ? `; ${esc(summary)}` : ''}">
    ${stageDefs(p)}
    <g class="xp-layer xp-back" aria-hidden="true">
      ${stage(p)}
      ${hud()}
      ${codeGlyphs()}
      ${telemetry(tele)}
      <g class="xp-rib-back">${commitGraph(p, 'back')}</g>
    </g>
    <a class="xp-layer xp-front xp-core-link" data-role="core" href="${esc(queueHref)}" aria-label="CreateXP core. Open the Needs you queue (${n})">
      <title>CreateXP · ${n} need${n === 1 ? 's' : ''} you · open the queue</title>
      <g class="xp-wordmark xp-emblem" data-role="wordmark"><title>CREATeXP emblem</title>${emblemLetters(p)}</g>
      <g class="xp-rib-front" aria-hidden="true">${commitGraph(p, 'front')}</g>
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
    <g class="xp-layer xp-mid">${nowBuilding(now)}${nodeMarkup}</g>
  </svg>`;
}

// ---------------------------------------------------------------- compact variants
/** The compact monogram for the top bar and the pill (no trail, grain or machining: too small). */
export function topbarMark(prefix = 'xpt', size = { width: 52, height: 30 }, { holo = false } = {}) {
  const paths = [LETTERS.c, LETTERS.xBack, LETTERS.xFront, LETTERS.p];
  // Holographic film for the top-bar mark: an iridescent sheen over the metal and a light sweep,
  // both masked to the ribbons.
  const film = holo ? `<defs>
      <linearGradient id="${prefix}-holo" gradientUnits="userSpaceOnUse" x1="30" y1="40" x2="320" y2="200">
        <stop offset="0" stop-color="#7ff6ff"/><stop offset=".25" stop-color="#c39bff"/><stop offset=".5" stop-color="#7ff6ff"/>
        <stop offset=".75" stop-color="#ffb08a"/><stop offset="1" stop-color="#c39bff"/></linearGradient>
      <linearGradient id="${prefix}-sweep" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".85"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
      <mask id="${prefix}-mask" maskUnits="userSpaceOnUse" x="0" y="0" width="360" height="240">${paths.map((d) => `<path d="${d}" fill="none" stroke="#fff" stroke-width="${W}"/>`).join('')}</mask>
    </defs>
    <g class="xp-holo-film" mask="url(#${prefix}-mask)"><rect x="20" y="30" width="310" height="180" fill="url(#${prefix}-holo)"/></g>
    <g mask="url(#${prefix}-mask)"><rect class="xp-holo-sweep" x="-40" y="20" width="40" height="200" fill="url(#${prefix}-sweep)"/></g>` : '';
  return `<svg class="xp-mark-compact${holo ? ' is-holo' : ''}" viewBox="26 34 294 170" width="${size.width}" height="${size.height}" aria-hidden="true" focusable="false">
    ${defs(prefix, { grain: false })}<g class="xp-monogram">${letters(prefix, { detail: false })}</g>${film}</svg>`;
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
