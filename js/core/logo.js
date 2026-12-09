// Create XP logo system v9. The visual is the director's own artwork (the neon glass CXP mark, the
// CREATeXP wordmark and the app tile, cut from the master still in assets/brand/ with the navy
// background keyed out). Nothing is redrawn: the letters are the artwork itself.
// The Hub adds only what the artwork cannot do: an SVG layer on top with the interaction (the crew
// nodes, each opening its office, and the core at the X crossing, which opens the oldest item that
// needs the director) and light (a breathing glow, a sweep masked to the artwork, a flare, dust).
//
//   heroCore()       the brand core at the head of the Operations Dashboard
//   topbarMark()     the small mark for the top bar (the back-glow is CSS)
//   appIcon()        the app tile as an <img>; appIconDataUri() is its favicon URL
//   pillBadge()      the "CXP CREATeXP" pill
// Groups are named by role with data-role: claudius, copilot, codex, gemini, hydrogen, core, wordmark.
// The module has no DOM access so the tests can render it in Node.

const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (ch) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));

/** The palette taken from the reference animation. */
export const PALETTE = { cyan: '#2ee6f0', violet: '#8a5cff', orange: '#ff6a3d', white: '#f4f7ff', navy: '#070b18' };

/** Agent id (as the Hub records it) → role name used in the logo. */
export const ROLE = { claude: 'claudius', copilot: 'copilot', codex: 'codex', gemini: 'gemini', hydrogen: 'hydrogen' };

/** The artwork, cut from logo-import/createxp-logo-master-still.png (1344 × 756). */
export const ASSETS = {
  mark: { src: '/assets/brand/cxp-mark.webp', png: '/assets/brand/cxp-mark.png', width: 430, height: 275 },
  markSmall: { src: '/assets/brand/cxp-mark-sm.webp', png: '/assets/brand/cxp-mark-sm.png', width: 215, height: 138 },
  wordmark: { src: '/assets/brand/createxp-wordmark.webp', png: '/assets/brand/createxp-wordmark.png', width: 495, height: 86 },
  tile: { src: '/assets/brand/cxp-tile.webp', png: '/assets/brand/cxp-tile.png', width: 154, height: 154 },
  favicon: '/assets/brand/cxp-tile-32.png',
  touchIcon: '/assets/brand/cxp-tile-180.png'
};

// ---------------------------------------------------------------- overlay geometry (artwork pixels)
// The overlay's viewBox is the mark image itself (430 × 275), so its points sit on the artwork.
const CORE = { x: 212, y: 131 };            // where the X strokes cross
/** The crew sit on the artwork's orbit arcs, clear of the letters' centres. */
export const NODE_POSITIONS = {
  claude: { x: 40, y: 150, label: 'below' },    // the left orbit arc, beside the C
  copilot: { x: 150, y: 26, label: 'above' },   // the top arc, over the X's left arm
  codex: { x: 322, y: 30, label: 'above' },     // the top arc, over the P
  gemini: { x: 396, y: 150, label: 'below' },   // the right orbit arc, beside the P
  hydrogen: { x: 300, y: 250, label: 'below' }  // the lower arc, under the P's stem
};
/** What each crew member does (node tooltips and labels). */
export const CREW_FOCUS = { claude: 'Engineering', copilot: 'Engineering support', codex: 'QA', gemini: 'Research', hydrogen: 'Automation' };
export const CORE_POSITION = CORE;

/** Dust: tiny particles that burst from behind the mark with each glow pulse. */
function dust() {
  return Array.from({ length: 16 }, (_, i) => {
    const a = (i / 16) * Math.PI * 2;
    const r = 150 + (i % 3) * 24;
    return `<circle class="xp-dust" r="${(1 + (i % 3) * .5).toFixed(1)}" cx="${CORE.x}" cy="${CORE.y}"
      style="--dx:${(Math.cos(a) * r).toFixed(1)}px;--dy:${(Math.sin(a) * r * .58).toFixed(1)}px;--d:${(i * .21).toFixed(2)}s"/>`;
  }).join('');
}

/**
 * The hero XP Core: the artwork with the interaction and light layer on top.
 * @param {object} o
 * @param {Array<{agent:string,name:string,state:string,text:string,href:string}>} o.nodes agent nodes
 * @param {number} o.count Needs-you count
 * @param {boolean} [o.surge] the count just grew
 * @param {string} [o.queueHref]
 * @param {{href:string,title:string}|null} [o.oldest] the oldest item that needs the director
 */
export function heroCore({ nodes = [], count = 0, surge = false, queueHref = '#cxp-inbox', oldest = null } = {}) {
  const n = Number(count) || 0;
  const { mark, wordmark } = ASSETS;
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
        <circle class="xp-node-hit" r="35"/>
        <circle class="xp-node-halo" r="15"/>
        <circle class="xp-node-ring" r="8"/>
        <circle class="xp-node-dot" r="3.6"/>
        <text class="xp-node-label" y="${at.label === 'above' ? -16 : 26}" text-anchor="middle">${esc(node.name.split(' ')[0].toUpperCase())}</text>
      </g></a>`;
  }).join('');
  const coreHref = n && oldest?.href ? oldest.href : queueHref;
  const coreLabel = n && oldest ? `CreateXP core: ${n} need${n === 1 ? 's' : ''} you. Open the oldest: ${esc(oldest.title)}`
    : `CreateXP core. Open the Needs you queue (${n})`;
  return `<div class="xp-art${n ? ' has-needs' : ''}${surge ? ' surge' : ''}" style="--art-w:${mark.width};--art-h:${mark.height}">
    <img class="xp-art-glow" src="${mark.src}" alt="" aria-hidden="true" width="${mark.width}" height="${mark.height}" decoding="async">
    <img class="xp-art-mark" src="${mark.src}" alt="CreateXP" width="${mark.width}" height="${mark.height}" decoding="async">
    <span class="xp-art-sweep" aria-hidden="true" style="--mask:url('${mark.src}')"></span>
    <svg class="xp-core xp-brand xp-overlay${n ? ' has-needs' : ''}${surge ? ' surge' : ''}" viewBox="0 0 ${mark.width} ${mark.height}" role="group"
        aria-label="Create XP core: ${n} item${n === 1 ? '' : 's'} need you${summary ? `; ${esc(summary)}` : ''}">
      <g class="xp-layer xp-back" aria-hidden="true"><g class="xp-sparks">${dust()}</g></g>
      <a class="xp-layer xp-front xp-core-link" data-role="core" href="${esc(coreHref)}" aria-label="${coreLabel}">
        <title>${n && oldest ? `${n} need${n === 1 ? 's' : ''} you · open the oldest: ${esc(oldest.title)}` : `CreateXP · ${n} need${n === 1 ? 's' : ''} you · open the queue`}</title>
        <g class="xp-flare" transform="translate(${CORE.x} ${CORE.y})" aria-hidden="true">
          <path class="xp-flare-ray" d="M0 -40 L2.6 -2.6 L40 0 L2.6 2.6 L0 40 L-2.6 2.6 L-40 0 L-2.6 -2.6 Z"/>
          <path class="xp-flare-ray xp-flare-diag" d="M0 -16 L1.4 -1.4 L16 0 L1.4 1.4 L0 16 L-1.4 1.4 L-16 0 L-1.4 -1.4 Z" transform="rotate(45)"/>
        </g>
        <circle class="xp-shock" cx="${CORE.x}" cy="${CORE.y}" r="22"/>
        <g class="xp-core-gem" transform="translate(${CORE.x} ${CORE.y})">
          <circle class="xp-core-hit" r="35"/>
          ${n ? `<circle class="xp-core-badge-ring" r="13"/><text class="xp-core-count" y="5" text-anchor="middle">${n > 99 ? '99+' : n}</text>` : ''}
        </g>
      </a>
      <g class="xp-layer xp-mid">${nodeMarkup}</g>
    </svg>
  </div>
  <div class="xp-wordmark" data-role="wordmark">
    <img class="xp-art-word" src="${wordmark.src}" alt="CREATeXP" width="${wordmark.width}" height="${wordmark.height}" decoding="async">
    <p class="xp-art-tagline">Make technology an experience.</p>
  </div>`;
}

// ---------------------------------------------------------------- compact variants
/** The small mark for the top bar (the artwork; the back-glow is CSS). Decorative: the link is labelled. */
export function topbarMark(_prefix = 'xpt', size = { width: 52, height: 30 }) {
  const { markSmall } = ASSETS;
  return `<img class="xp-mark-img" src="${markSmall.src}" width="${size.width}" height="${Math.round(size.width * markSmall.height / markSmall.width)}" alt="" aria-hidden="true" decoding="async">`;
}

/**
 * Keeps a brand <img> from showing a broken-image icon: if it fails to load (a dropped request
 * on a phone link, an old cached copy), retry once, then try the PNG, then show a "CXP" text
 * badge instead. Called by the page; the module itself stays DOM-free.
 */
export function guardImage(img) {
  if (!img) return;
  const entry = Object.values(ASSETS).find((asset) => asset && asset.src && img.getAttribute('src') === asset.src);
  const steps = [`${img.getAttribute('src')}?retry=1`, entry?.png].filter(Boolean);
  img.addEventListener('error', () => {
    const next = steps.shift();
    if (next) { img.src = next; return; }
    const badge = img.ownerDocument.createElement('span');
    badge.className = 'xp-mark-fallback';
    badge.textContent = 'CXP';
    badge.setAttribute('aria-hidden', 'true');
    img.replaceWith(badge);
  });
  if (img.complete && img.naturalWidth === 0 && img.getAttribute('src')) img.dispatchEvent(new Event('error'));
}

/** The app tile (the artwork's glass tile). */
export function appIcon() {
  const { tile } = ASSETS;
  return `<img class="xp-app-tile" src="${tile.src}" width="${tile.width}" height="${tile.height}" alt="CreateXP app icon">`;
}
/** The favicon (the app tile at 32 px). */
export const appIconDataUri = () => ASSETS.favicon;

/** The pill badge: the small mark + the wordmark artwork. */
export function pillBadge({ href = '', label = 'Create XP' } = {}) {
  const inner = `${topbarMark('xpp', { width: 40, height: 26 })}<img class="cxp-word-img" src="${ASSETS.wordmark.src}" width="104" height="18" alt="" aria-hidden="true" decoding="async">`;
  return href ? `<a class="cxp-pill" href="${esc(href)}" aria-label="${esc(label)}">${inner}</a>`
    : `<span class="cxp-pill" role="img" aria-label="${esc(label)}">${inner}</span>`;
}

/** The "Icon breakdown" caption (shown on hover, focus or long-press). */
export const BREAKDOWN = [['C', 'Creation'], ['X', 'Interactive connection'], ['P', 'Experience / performance']];
export function breakdownCaption() {
  return `<div class="xp-breakdown" role="note" aria-label="Icon breakdown"><b>Icon breakdown</b>
    ${BREAKDOWN.map(([letter, meaning]) => `<span><i>${letter}</i>${esc(meaning)}</span>`).join('')}</div>`;
}
