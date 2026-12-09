// Create XP platform shell (Phase 1 "See everything"): Studio Command, Projects, Agents, Builds,
// Inbox, Activity and each project's Project Space. Read-only views over records the Hub already
// keeps; every action still happens on the existing record pages (Directives, Assignments, Desk).
import { ago, day, esc, icon, localDay, stamp, toast } from '../core/util.js';
import * as hub from './workspace.js';

export const CREW_ORDER = ['claude', 'copilot', 'codex', 'gemini', 'hydrogen'];
const CREW_ROLES = {
  claude: 'Principal engineer · implementation',
  copilot: 'Engineering support',
  codex: 'Coordination, architecture & QA',
  gemini: 'Research & development',
  hydrogen: 'Process coordination',
  gpt: 'Design & critique'
};
const KIND = {
  'approve-directive': ['Approve', 'approval'],
  'dispatch-directive': ['Dispatch', 'dispatch'],
  'dispatch-failed': ['Dispatch failed', 'warn'],
  'handoff-ready': ['Handoff', 'handoff'],
  disposition: ['Disposition', 'approval'],
  permission: ['Permission', 'warn']
};
const CATEGORY = {
  directive: 'Directive', approval: 'Approval', dispatch: 'Dispatch', checkpoint: 'Checkpoint',
  handoff: 'Handoff', session: 'Session', availability: 'Availability', qa: 'QA', return: 'Return'
};

let studio = null;
let activity = [];
let loadError = null;
const filters = { project: '', agent: '' };

const agentLabel = (id) => (id === 'claude' ? 'Claudius' : id === 'codex' ? 'Codex / Dot'
  : id === 'copilot' ? 'Copilot' : id === 'director' ? 'Director' : hub.agentName(id));
const agentDot = (id) => `<span class="cxp-dot agent-${esc(id)}" aria-hidden="true"></span>`;
const projects = () => hub.getProjects();
const projectById = (id) => projects().find((project) => project.id === id);
const projectColour = (id) => projectById(id)?.manifest?.colour || '#8a93a6';
const projectTag = (id, name) => `<span class="cxp-project-tag" style="--project:${esc(projectColour(id))}">${esc(name || projectById(id)?.name || id)}</span>`;
const waited = (iso) => { const text = ago(iso); return text === 'just now' ? 'just now' : text.replace(' ago', ''); };
const projectSpaceHref = (id, tab = 'project-overview') => `?project=${encodeURIComponent(id)}#${tab}`;

async function getJson(url) {
  const response = await fetch(url, { cache: 'no-store' });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Request failed');
  return data;
}

function activityUrl() {
  const query = new URLSearchParams({ limit: '300' });
  if (filters.project) query.set('project', filters.project);
  if (filters.agent) query.set('agent', filters.agent);
  return `/api/activity?${query}`;
}

export async function load() {
  try {
    [studio, activity] = await Promise.all([getJson('/api/studio'), getJson(activityUrl())]);
    loadError = null;
  } catch (error) {
    loadError = error.message;
  }
}

export const attention = () => studio?.attention ?? null;

export async function setFilter(key, value) {
  filters[key] = value;
  try {
    activity = await getJson(activityUrl());
  } catch (error) {
    toast(error.message, 6000);
  }
}

/* ------------------------------------------------------------------ shared pieces */
function head(eyebrow, title, description, aside = '') {
  return `<header class="cxp-head"><div><div class="cxp-eyebrow">${eyebrow}</div><h1>${title}</h1>
    ${description ? `<p>${description}</p>` : ''}</div>${aside}</header>`;
}

function needsRow(item) {
  const [label, tone] = KIND[item.kind] || [item.kind, 'approval'];
  return `<li class="cxp-need">
    <a href="${esc(item.href)}" class="cxp-need-link">
      <span class="cxp-need-age" title="Waiting since ${esc(stamp(item.since))}">${esc(waited(item.since) || '—')}</span>
      <span class="cxp-need-main">
        <span class="cxp-need-top"><span class="cxp-kind tone-${tone}">${esc(label)}</span>${projectTag(item.project, item.projectName)}
          ${item.agent ? `<span class="cxp-agent-name">${agentDot(item.agent)}${esc(agentLabel(item.agent))}</span>` : ''}</span>
        <strong>${esc(item.title)}</strong>
        <small>${esc(item.detail)}</small>
      </span>
      <span class="cxp-need-action">${esc(item.action)} <span aria-hidden="true">→</span></span>
    </a></li>`;
}

function needsList(items, empty) {
  return items.length ? `<ol class="cxp-needs">${items.map(needsRow).join('')}</ol>`
    : `<p class="cxp-empty">${empty}</p>`;
}

function crewCard(member) {
  const current = member.currentAssignment;
  const availability = member.connected ? member.availability : 'not connected';
  return `<article class="cxp-crew agent-${esc(member.agent)}" aria-label="${esc(member.name)}">
    <div class="cxp-crew-top"><span class="cxp-avatar" aria-hidden="true">${esc(member.name.slice(0, 1))}</span>
      <div><h3>${esc(member.name)}</h3><small>${esc(CREW_ROLES[member.agent] || '')}</small></div></div>
    <p class="cxp-avail avail-${esc(availability.replace(' ', '-'))}"><span aria-hidden="true"></span>${esc(availability)}
      ${member.availabilityStale ? '<em>stale</em>' : ''}</p>
    ${!member.connected ? '<p class="cxp-crew-line dim">No Hub records yet. Hydrogen joins the records in a later phase.</p>'
      : current ? `<p class="cxp-crew-line"><a href="${esc(current.href)}">${esc(current.title)}</a>
          <small>${esc(current.projectName)} · ${esc(hub.taskLabel(current.status))}${member.assignmentCount > 1 ? ` · +${member.assignmentCount - 1} more` : ''}</small></p>`
        : '<p class="cxp-crew-line dim">No assignment</p>'}
    <p class="cxp-crew-meta">${member.lastCheckpoint ? `Last checkpoint ${esc(ago(member.lastCheckpoint))}`
      : member.connected ? 'No checkpoint yet' : '—'}</p>
  </article>`;
}

function health(project) {
  const status = project.workspaceStatus;
  if (!status?.service) return '<span class="cxp-health none">No linked service</span>';
  const online = status.serviceStatus?.online;
  return `<span class="cxp-health ${online ? 'up' : 'down'}"><span aria-hidden="true"></span>${esc(status.serviceLabel || 'Service')} · ${online ? 'online' : 'not responding'}</span>`;
}

function checkout(status) {
  if (!status) return '<span class="dim">No workspace linked</span>';
  if (!status.pathFound) return '<span class="dim">Workspace folder not found</span>';
  return `${icon('branch')}<code>${esc(status.branch || '?')}</code> @ <code>${esc((status.head || '?').slice(0, 10))}</code>`;
}

function trackerButton(project, cls = 'btn sm') {
  const tracker = project.manifest?.tracker;
  return tracker ? `<a class="${cls}" href="${esc(tracker.url)}" target="_blank" rel="noopener noreferrer">Open in ${esc(tracker.label)} ${icon('ext')}</a>` : '';
}

function portfolioTile(project) {
  const stats = studio.portfolio.find((item) => item.project === project.id) || {};
  return `<article class="cxp-tile" style="--project:${esc(projectColour(project.id))}">
    <header><h3><a href="${esc(projectSpaceHref(project.id))}">${esc(project.name)}</a></h3>${health(project)}</header>
    <p class="cxp-tile-desc">${esc(project.description || '')}</p>
    <p class="cxp-tile-git">${checkout(project.workspaceStatus)}</p>
    <dl class="cxp-stats">
      <div><dt>Active assignments</dt><dd>${stats.activeAssignments ?? 0}</dd></div>
      <div><dt>Open directives</dt><dd>${stats.openDirectives ?? 0}</dd></div>
      <div class="${stats.needsYou ? 'hot' : ''}"><dt>Needs you</dt><dd>${stats.needsYou ?? 0}</dd></div>
    </dl>
    <footer><a class="btn sm" href="${esc(projectSpaceHref(project.id))}">Project Space</a>${trackerButton(project)}</footer>
  </article>`;
}

function activityItem(entry) {
  return `<li class="cxp-event cat-${esc(entry.category)}">
    <time datetime="${esc(entry.at)}">${esc(stamp(entry.at).split(' ').slice(2).join(' ') || stamp(entry.at))}</time>
    <span class="cxp-event-dots">${entry.agents.filter((id) => id !== 'director').slice(0, 3).map(agentDot).join('') || agentDot('director')}</span>
    <div class="cxp-event-body">
      <div class="cxp-event-top"><span class="cxp-cat">${esc(CATEGORY[entry.category] || entry.category)}</span>${projectTag(entry.project, entry.projectName)}
        <span class="dim">${esc(entry.actor ? `by ${agentLabel(entry.actor)}` : '')}</span></div>
      <a href="${esc(entry.href)}"><strong>${esc(entry.title)}</strong></a>
      ${entry.detail ? `<small>${esc(entry.detail)}</small>` : ''}
    </div></li>`;
}

function activityStream(entries, empty = 'Nothing recorded yet.') {
  if (!entries.length) return `<p class="cxp-empty">${empty}</p>`;
  const groups = new Map();
  for (const entry of entries) {
    const key = entry.at ? day(localDay(entry.at)) : 'Undated';
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(entry);
  }
  return [...groups].map(([label, items]) => `<section class="cxp-day"><h3>${esc(label)}</h3>
    <ol class="cxp-events">${items.map(activityItem).join('')}</ol></section>`).join('');
}

function guard(render) {
  return () => {
    const hubError = !hub.getWorkspace() && !projects().length;
    if (loadError || hubError) {
      return `<div class="banner" role="alert">Create XP Hub could not load its records. ${esc(loadError || 'Projects were not loaded.')}</div>`;
    }
    return studio ? render() : '<p role="status">Loading Create XP Hub…</p>';
  };
}

/* ------------------------------------------------------------------ XP Core: the living logo */
// The Create XP mark as an instrument: a command core (the `>_` prompt) wired to one node per
// agent. Nodes take each agent's colour and live state from /api/studio; links carry a flow when
// the agent owns work; the core shows the Needs-you count and sends out a surge when it grows.
// It leans toward the pointer (or finger) and every part is a real link, reachable by keyboard.
const CORE = { cx: 170, cy: 170, orbit: 122 };
const LAST_SEEN = 'cxp.core.lastAttention';

function nodeState(member) {
  if (!member.connected) return ['offline', 'not connected'];
  if (member.availability === 'unavailable') return ['blocked', 'at limit / unavailable'];
  if (member.currentAssignment) return ['working', `on ${member.currentAssignment.title}`];
  if (member.availability === 'available') return ['ready', 'available'];
  if (member.availability === 'busy') return ['working', 'busy'];
  return ['idle', 'availability unknown'];
}

function xpCore() {
  const count = studio.attention;
  let previous = null;
  try { previous = Number(localStorage.getItem(LAST_SEEN)); localStorage.setItem(LAST_SEEN, String(count)); } catch { /* private mode */ }
  const surge = count > 0 && Number.isFinite(previous) && count > previous;
  const crew = CREW_ORDER.map((id) => studio.crew.find((member) => member.agent === id)).filter(Boolean);
  const nodes = crew.map((member, index) => {
    const angle = (-90 + index * (360 / crew.length)) * Math.PI / 180;
    const x = CORE.cx + CORE.orbit * Math.cos(angle);
    const y = CORE.cy + CORE.orbit * Math.sin(angle);
    const inner = 54; // link starts at the core's edge
    const lx = CORE.cx + inner * Math.cos(angle);
    const ly = CORE.cy + inner * Math.sin(angle);
    const [state, text] = nodeState(member);
    const below = y > CORE.cy + 10;
    return `<a class="xp-node agent-${esc(member.agent)} is-${state}" href="#cxp-agents" style="--i:${index}"
        aria-label="${esc(member.name)}: ${esc(text)}">
      <title>${esc(member.name)} · ${esc(text)}</title>
      <line class="xp-link" x1="${lx.toFixed(1)}" y1="${ly.toFixed(1)}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}"/>
      <g class="xp-node-body" transform="translate(${x.toFixed(1)} ${y.toFixed(1)})">
        <circle class="xp-node-halo" r="24"/>
        <circle class="xp-node-ring" r="16"/>
        <circle class="xp-node-dot" r="7"/>
        <text class="xp-node-label" y="${below ? 36 : -26}" text-anchor="middle">${esc(member.name.split(' ')[0])}</text>
      </g></a>`;
  }).join('');
  return `<div class="xp-core-wrap">
    <svg class="xp-core${count ? ' has-needs' : ''}${surge ? ' surge' : ''}" viewBox="0 0 340 340" role="group"
      aria-label="Create XP core: ${count} item${count === 1 ? '' : 's'} need you; ${crew.map((m) => `${m.name} ${nodeState(m)[1]}`).join('; ')}">
      <defs>
        <radialGradient id="xpGlow"><stop offset="0" stop-color="#c4f04d" stop-opacity=".35"/><stop offset="1" stop-color="#c4f04d" stop-opacity="0"/></radialGradient>
        <linearGradient id="xpEdge" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#e6ff9a"/><stop offset="1" stop-color="#8fb8ff"/></linearGradient>
      </defs>
      <g class="xp-layer xp-back">
        <circle class="xp-aura" cx="170" cy="170" r="150" fill="url(#xpGlow)"/>
        <circle class="xp-ring xp-ring-outer" cx="170" cy="170" r="152"/>
        <circle class="xp-ring xp-orbit" cx="170" cy="170" r="${CORE.orbit}"/>
        <path class="xp-sweep" d="M170 18 A152 152 0 0 1 301.6 94"/>
      </g>
      <g class="xp-layer xp-mid">${nodes}</g>
      <a class="xp-layer xp-front xp-core-link" href="#cxp-inbox" aria-label="Open the Needs you queue (${count})">
        <title>${count} need${count === 1 ? 's' : ''} you · open the queue</title>
        <circle class="xp-shock" cx="170" cy="170" r="52"/>
        <rect class="xp-core-body" x="118" y="118" width="104" height="104" rx="26"/>
        <rect class="xp-core-edge" x="118" y="118" width="104" height="104" rx="26"/>
        <path class="xp-glyph" d="M146 150 l20 20 -20 20"/>
        <rect class="xp-caret" x="172" y="186" width="24" height="7" rx="2"/>
        ${count ? `<g class="xp-badge" transform="translate(222 118)"><circle r="17"/><text y="6" text-anchor="middle">${count}</text></g>` : ''}
      </a>
    </svg></div>`;
}

let tiltFrame = 0;
function tilt(event) {
  const svg = document.querySelector('.xp-core');
  if (!svg || tiltFrame) return;
  tiltFrame = requestAnimationFrame(() => {
    tiltFrame = 0;
    const box = svg.getBoundingClientRect();
    const px = Math.max(-1, Math.min(1, (event.clientX - box.left - box.width / 2) / (box.width / 1.2)));
    const py = Math.max(-1, Math.min(1, (event.clientY - box.top - box.height / 2) / (box.height / 1.2)));
    svg.style.setProperty('--px', px.toFixed(3));
    svg.style.setProperty('--py', py.toFixed(3));
  });
}
if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
  document.addEventListener('pointermove', tilt, { passive: true });
  document.addEventListener('pointerdown', tilt, { passive: true });
}

/* ------------------------------------------------------------------ Studio Command */
function studioCommand() {
  const needs = studio.needsYou;
  const today = new Date().toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' });
  const working = studio.crew.filter((member) => member.currentAssignment).length;
  const live = projects().filter((project) => project.workspaceStatus?.serviceStatus?.online).length;
  return `<div class="cxp-page">
    <section class="cxp-hero" aria-labelledby="studio-title">
      ${xpCore()}
      <div class="cxp-hero-text">
        <div class="cxp-eyebrow">Create XP · Studio Command</div>
        <h1 id="studio-title">Studio Command</h1>
        <p class="cxp-hero-tag">Experiences through technology. Every project, agent and decision on one deck.</p>
        <p class="dim">${esc(today)}</p>
        <dl class="cxp-hero-stats">
          <div class="${needs.length ? 'hot' : ''}"><dt>Need you</dt><dd><a href="#cxp-inbox">${needs.length}</a></dd></div>
          <div><dt>Agents working</dt><dd>${working}<small>/${studio.crew.filter((m) => m.connected).length}</small></dd></div>
          <div><dt>Projects</dt><dd>${projects().length}</dd></div>
          <div><dt>Services online</dt><dd>${live}</dd></div>
        </dl>
      </div>
    </section>
    <div class="cxp-grid-home">
      <section class="cxp-panel cxp-needs-panel" aria-labelledby="needs-title">
        <div class="cxp-panel-head"><h2 id="needs-title">Needs you</h2><span class="dim">Oldest first, across all projects</span>
          <a class="cxp-more" href="#cxp-inbox">Inbox →</a></div>
        ${needsList(needs.slice(0, 7), 'Nothing is waiting on you. Directives, handoffs and dispositions appear here the moment they do.')}
        ${needs.length > 7 ? `<p class="cxp-more-line"><a href="#cxp-inbox">${needs.length - 7} more in the Inbox →</a></p>` : ''}
      </section>
      <section class="cxp-panel cxp-recent" aria-labelledby="recent-title">
        <div class="cxp-panel-head"><h2 id="recent-title">Latest activity</h2><a class="cxp-more" href="#cxp-activity">All activity →</a></div>
        ${activityStream(activity.slice(0, 6))}
      </section>
    </div>
    <section class="cxp-section" aria-labelledby="crew-title">
      <div class="cxp-panel-head"><h2 id="crew-title">Crew</h2><span class="dim">Availability and assignments from Hub records. Live session state arrives in Phase 2.</span>
        <a class="cxp-more" href="#cxp-agents">Agents →</a></div>
      <div class="cxp-crew-strip">${studio.crew.map(crewCard).join('')}</div>
    </section>
    <section class="cxp-section" aria-labelledby="portfolio-title">
      <div class="cxp-panel-head"><h2 id="portfolio-title">Portfolio</h2><a class="cxp-more" href="#cxp-projects">Projects →</a></div>
      <div class="cxp-portfolio">${projects().map(portfolioTile).join('')}</div>
    </section>
  </div>`;
}

/* ------------------------------------------------------------------ top-level pages */
function projectsPage() {
  return `<div class="cxp-page">${head('Create XP · Projects', 'Projects',
    'Every project Create XP manages. Each one plugs in through its connector manifest in <code>local/hub-projects/</code>.')}
    <div class="cxp-portfolio">${projects().map(portfolioTile).join('')}</div></div>`;
}

function agentsPage() {
  return `<div class="cxp-page">${head('Create XP · Agents', 'Agents',
    'The crew, their availability and the work they own. Each agent keeps an office in every project for its correspondence.')}
    <div class="cxp-crew-strip">${studio.crew.map(crewCard).join('')}</div>
    <section class="cxp-panel"><div class="cxp-panel-head"><h2>Agent offices in ${esc(hub.getWorkspace()?.name || 'this project')}</h2>
      <span class="dim">Switch project at the top to see another project’s offices.</span></div>
      <ul class="cxp-office-list">${hub.offices.map(([id, name, role]) => `<li><a href="#office-${id}">${agentDot(id)}<strong>${esc(agentLabel(id) === name ? name : `${agentLabel(id)} · ${name}`)}</strong><small>${esc(role)}</small><span aria-hidden="true">→</span></a></li>`).join('')}</ul>
    </section>
    ${hub.getWorkspace() ? hub.capacityPanel() : ''}
  </div>`;
}

function buildsPage() {
  return `<div class="cxp-page">${head('Create XP · Builds', 'Builds', '')}
    <section class="cxp-panel cxp-placeholder"><span class="cxp-phase">Phase 3</span>
      <h2>Builds and candidates across projects</h2>
      <p>This is where every project’s builds, exact candidate revisions and playtest results will line up side by side.
        It arrives in Phase 3 with the Work Graph. Until then, candidate records live in each project’s Records tab.</p>
    </section></div>`;
}

function inboxPage() {
  const needs = studio.needsYou;
  const groups = projects().map((project) => [project, needs.filter((item) => item.project === project.id)])
    .filter(([, items]) => items.length);
  return `<div class="cxp-page">${head('Create XP · Inbox', 'Inbox',
    'Everything waiting on your decision, oldest first. Each item opens the record where you act on it.')}
    <section class="cxp-panel"><div class="cxp-panel-head"><h2>All projects</h2><span class="dim">${needs.length} waiting</span></div>
      ${needsList(needs, 'Inbox zero. Nothing is waiting on you.')}</section>
    ${groups.map(([project, items]) => `<section class="cxp-panel" style="--project:${esc(projectColour(project.id))}">
      <div class="cxp-panel-head"><h2>${projectTag(project.id, project.name)}</h2><span class="dim">${items.length} waiting</span>
        <a class="cxp-more" href="${esc(projectSpaceHref(project.id))}">Project Space →</a></div>
      ${needsList(items, '')}</section>`).join('')}
  </div>`;
}

function filterBar() {
  const agents = ['claude', 'copilot', 'codex', 'gemini', 'gpt', 'director'];
  return `<div class="cxp-filters" role="group" aria-label="Filter activity">
    <label>Project<select data-cxp-filter="project"><option value="">All projects</option>
      ${projects().map((project) => `<option value="${esc(project.id)}"${filters.project === project.id ? ' selected' : ''}>${esc(project.name)}</option>`).join('')}</select></label>
    <label>Agent<select data-cxp-filter="agent"><option value="">Everyone</option>
      ${agents.map((id) => `<option value="${id}"${filters.agent === id ? ' selected' : ''}>${esc(agentLabel(id))}</option>`).join('')}</select></label>
    <span class="dim">${activity.length} event${activity.length === 1 ? '' : 's'}${activity.length >= 300 ? ' (latest 300)' : ''}</span>
  </div>`;
}

function activityPage() {
  return `<div class="cxp-page">${head('Create XP · Activity', 'Activity',
    'One stream of everything recorded across projects: directives, approvals, dispatches, checkpoints, handoffs and sessions. Newest first.')}
    ${filterBar()}
    <section class="cxp-panel cxp-activity">${activityStream(activity, 'No activity matches these filters.')}</section></div>`;
}

/* ------------------------------------------------------------------ Project Space */
const TABS = [
  ['project-overview', 'Overview'], ['project-board', 'Board'], ['project-records', 'Records'],
  ['project-graph', 'Work Graph'], ['project-settings', 'Settings']
];
export const RECORD_VIEWS = ['hub-directives', 'hub-tasks', 'hub-desk', ...hub.offices.map(([id]) => `office-${id}`)];

/** Header and tabs of the current project's Project Space. `active` is a tab view id. */
export function projectHeader(active) {
  const project = hub.getProject();
  if (!project) return '';
  const status = project.workspaceStatus;
  return `<div class="cxp-space"><header class="cxp-space-head" style="--project:${esc(projectColour(project.id))}">
    <div class="cxp-space-title"><div class="cxp-eyebrow">Project Space</div><h1>${esc(project.name)}</h1>
      <p class="cxp-space-facts">
        <a href="${esc(project.repository)}" target="_blank" rel="noopener noreferrer">${esc(project.repository.replace('https://github.com/', ''))} ${icon('ext')}</a>
        <span>${checkout(status)}</span>${health(project)}
      </p></div>
    <div class="cxp-space-actions">${trackerButton(project, 'btn')}</div>
  </header>
  <nav class="cxp-tabs" aria-label="${esc(project.name)} sections">${TABS.map(([id, label]) =>
    `<a href="#${id}"${id === active ? ' aria-current="page" class="on"' : ''}>${esc(label)}${id === 'project-graph' ? ' <small>Phase 3</small>' : ''}</a>`).join('')}</nav></div>`;
}

function projectStats(id) {
  return studio.portfolio.find((item) => item.project === id) || { board: {} };
}

function projectOverview() {
  const project = hub.getProject();
  const stats = projectStats(project.id);
  const needs = studio.needsYou.filter((item) => item.project === project.id);
  const events = activity.filter((entry) => entry.project === project.id).slice(0, 8);
  const rules = project.manifest?.workRules || [];
  return `<div class="cxp-page">${projectHeader('project-overview')}
    <dl class="cxp-stats wide">
      <div><dt>Active assignments</dt><dd>${stats.activeAssignments ?? 0}</dd></div>
      <div><dt>Open directives</dt><dd>${stats.openDirectives ?? 0}</dd></div>
      <div class="${stats.handoffReady ? 'hot' : ''}"><dt>Ready to hand off</dt><dd>${stats.handoffReady ?? 0}</dd></div>
      <div class="${needs.length ? 'hot' : ''}"><dt>Needs you</dt><dd>${needs.length}</dd></div>
    </dl>
    <div class="cxp-grid-home">
      <section class="cxp-panel"><div class="cxp-panel-head"><h2>Needs you here</h2></div>
        ${needsList(needs, 'Nothing in this project is waiting on you.')}</section>
      <section class="cxp-panel"><div class="cxp-panel-head"><h2>Recent activity</h2>
        <a class="cxp-more" href="#cxp-activity" data-act="cxp-activity-project" data-id="${esc(project.id)}">All →</a></div>
        ${activityStream(events, 'Nothing recorded in this project yet.')}</section>
    </div>
    ${rules.length ? `<section class="cxp-panel"><div class="cxp-panel-head"><h2>Work rules</h2><span class="dim">From the project manifest</span></div>
      <ul class="cxp-rules">${rules.map((rule) => `<li>${esc(rule)}</li>`).join('')}</ul></section>` : ''}
    ${hub.managedProjectPanel()}
    ${hub.githubSyncPanel()}
  </div>`;
}

function projectBoard() {
  const project = hub.getProject();
  const board = projectStats(project.id).board || {};
  const columns = ['active', 'checkpointed', 'transferred', ...Object.keys(board)
    .filter((status) => !['active', 'checkpointed', 'transferred'].includes(status))];
  return `<div class="cxp-page">${projectHeader('project-board')}
    <p class="dim">Assignments grouped by status. Open a card to checkpoint, hand off or review its trail.</p>
    <div class="cxp-board">${columns.map((status) => {
      const cards = board[status] || [];
      return `<section class="cxp-column" aria-labelledby="col-${esc(status)}"><h2 id="col-${esc(status)}">${esc(hub.taskLabel(status))} <span>${cards.length}</span></h2>
        ${cards.length ? `<ul>${cards.map((card) => `<li class="cxp-card agent-${esc(card.owner)}">
          <a href="${esc(card.href)}"><strong>${esc(card.title)}</strong></a>
          <span class="cxp-agent-name">${agentDot(card.owner)}${esc(agentLabel(card.owner))}</span>
          <small><code>${esc(card.branch || 'no branch')}</code> @ <code>${esc((card.revision || '—').slice(0, 10))}</code></small>
          <small>${card.latestCheckpoint ? `Checkpoint ${esc(ago(card.latestCheckpoint))}` : 'No checkpoint yet'}</small>
          ${card.handoffReady ? '<span class="cxp-kind tone-handoff">Ready to hand off</span>' : ''}
        </li>`).join('')}</ul>` : '<p class="cxp-empty">None</p>'}</section>`;
    }).join('')}</div></div>`;
}

function projectRecords() {
  const workspace = hub.getWorkspace();
  const workflows = workspace.directiveWorkflows || [];
  const items = workspace.hubWorkItems || [];
  const cards = [
    ['hub-directives', 'Directives', `${workflows.length} filed · approve exact revisions and record dispatch`, 'handoff'],
    ['hub-tasks', 'Assignments & checkpoints', `${items.length} assignment${items.length === 1 ? '' : 's'} · checkpoints, backup handoff, workflow trail`, 'checklist'],
    ['hub-desk', 'Director’s Desk', 'Dispositions and agent returns', 'board']
  ];
  return `<div class="cxp-page">${projectHeader('project-records')}
    <div class="cxp-record-grid">${cards.map(([view, title, text, ic]) => `<a class="cxp-record-card" href="#${view}">${icon(ic)}<strong>${title}</strong><small>${text}</small></a>`).join('')}</div>
    <section class="cxp-panel"><div class="cxp-panel-head"><h2>Agent offices</h2></div>
      <ul class="cxp-office-list">${hub.offices.map(([id, name, role]) => `<li><a href="#office-${id}">${agentDot(id)}<strong>${esc(name)}</strong><small>${esc(role)}</small><span aria-hidden="true">→</span></a></li>`).join('')}</ul></section>
  </div>`;
}

function projectGraph() {
  return `<div class="cxp-page">${projectHeader('project-graph')}
    <section class="cxp-panel cxp-placeholder"><span class="cxp-phase">Phase 3</span><h2>Work Graph</h2>
      <p>A GitKraken-style graph of this project’s branches, candidates and the agents working on them. It arrives in Phase 3.</p></section></div>`;
}

function projectSettings() {
  const project = hub.getProject();
  const manifest = project.manifest;
  const rows = [
    ['Project id', `<code>${esc(project.id)}</code>`],
    ['Manifest version', manifest ? esc(manifest.manifestVersion) : '<span class="dim">No manifest</span>'],
    ['Repository', `<a href="${esc(project.repository)}" target="_blank" rel="noopener noreferrer">${esc(project.repository)}</a>`],
    ['Default branch', `<code>${esc(project.defaultBranch)}</code>`],
    ['Owner', esc(manifest?.owner || 'Not set')],
    ['Colour', manifest?.colour ? `<span class="cxp-swatch" style="background:${esc(manifest.colour)}"></span> <code>${esc(manifest.colour)}</code>` : 'Not set'],
    ['Allowed agents', (manifest?.allowedAgents || []).map((id) => `<span class="cxp-agent-name">${agentDot(id)}${esc(agentLabel(id))}</span>`).join(' ') || 'Not set'],
    ['Standing backup', manifest?.backup ? `${esc(agentLabel(manifest.backup.agent))} · ${esc(manifest.backup.label)}` : 'None'],
    ['Health URL', project.workspaceLink?.service ? `<code>${esc(project.workspaceLink.service)}api/health</code>` : 'None'],
    ['Tracker', manifest?.tracker ? `${esc(manifest.tracker.label)} · <a href="${esc(manifest.tracker.url)}" target="_blank" rel="noopener noreferrer">${esc(manifest.tracker.url)}</a>` : 'None'],
    ['Workspace', project.workspaceLink?.path ? `<code>${esc(project.workspaceLink.path)}</code>` : 'None']
  ];
  return `<div class="cxp-page">${projectHeader('project-settings')}
    <section class="cxp-panel"><div class="cxp-panel-head"><h2>Connector manifest</h2><span class="dim">Read-only. Edit <code>local/hub-projects/${esc(project.id)}.json</code> and restart the Hub.</span></div>
      <dl class="cxp-manifest">${rows.map(([key, value]) => `<dt>${key}</dt><dd>${value}</dd>`).join('')}</dl>
      <h3>Work rules</h3>${(manifest?.workRules || []).length ? `<ul class="cxp-rules">${manifest.workRules.map((rule) => `<li>${esc(rule)}</li>`).join('')}</ul>` : '<p class="dim">None recorded.</p>'}
      <details><summary>Raw manifest fields</summary><pre class="cxp-pre">${esc(JSON.stringify({ id: project.id, name: project.name, repository: project.repository, defaultBranch: project.defaultBranch, ...manifest, workspaceLink: project.workspaceLink }, null, 2))}</pre></details>
    </section></div>`;
}

export const views = {
  'hub-home': guard(studioCommand),
  'cxp-projects': guard(projectsPage),
  'cxp-agents': guard(agentsPage),
  'cxp-builds': guard(buildsPage),
  'cxp-inbox': guard(inboxPage),
  'cxp-activity': guard(activityPage),
  'project-overview': guard(projectOverview),
  'project-board': guard(projectBoard),
  'project-records': guard(projectRecords),
  'project-graph': guard(projectGraph),
  'project-settings': guard(projectSettings)
};

export const NAV = [
  ['hub-home', 'Studio', 'gauge'], ['cxp-projects', 'Projects', 'atlas'], ['cxp-agents', 'Agents', 'spore'],
  ['cxp-builds', 'Builds', 'lineage'], ['cxp-inbox', 'Inbox', 'checklist'], ['cxp-activity', 'Activity', 'timeline']
];
export const PROJECT_NAV = TABS.filter(([id]) => id !== 'project-graph');

export const actions = {
  async 'cxp-activity-project'(el, event) {
    event.preventDefault();
    filters.agent = '';
    await setFilter('project', el.dataset.id);
    location.hash = '#cxp-activity';
  },
  async 'cxp-refresh'(button) {
    button.disabled = true;
    await Promise.all([hub.load(), load()]);
    button.disabled = false;
    toast(loadError ? `Refresh failed: ${loadError}` : 'Up to date');
    document.dispatchEvent(new CustomEvent('hub-rerender', { detail: { reloaded: true } }));
  }
};
