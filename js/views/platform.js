import {presence} from './studio.js';
// Create XP platform shell (Phase 1 "See everything"): Operations Dashboard, Projects, Agents, Builds,
// Inbox, Activity and each project's Project Space. Read-only views over records the Hub already
// keeps; every action still happens on the existing record pages (Directives, Assignments, Desk).
import { ago, day, esc, icon, localDay, stamp, toast } from '../core/util.js';
import * as hub from './workspace.js';
import * as net from '../core/net.js';
import { agentRoute, officeHref } from '../core/routes.js';
import * as logo from '../core/logo.js';
import * as field from '../core/field.js';
import * as ops from '../core/ops.js';

export const CREW_ORDER = ['claude', 'copilot', 'codex', 'gemini', 'hydrogen'];
const CREW_ROLES = {
  claude: 'Principal engineer · implementation',
  copilot: 'Engineering support',
  codex: 'Coordination, architecture & QA',
  gemini: 'Research & development',
  hydrogen: 'Process coordination', buffy: 'Independent QA', duet: 'Planning and resource coordination',
  gpt: 'Design & critique'
};
const KIND = {
  blocker: ['Blocked', 'warn'],
  'approve-directive': ['Approve', 'approval'],
  'dispatch-directive': ['Dispatch', 'dispatch'],
  'dispatch-failed': ['Dispatch failed', 'warn'],
  'no-one-available': ['No one available', 'warn'],
  'handoff-ready': ['Handoff', 'handoff'],
  disposition: ['Disposition', 'approval'],
  permission: ['Permission', 'warn']
};
const CATEGORY = {
  directive: 'Directive', approval: 'Approval', dispatch: 'Dispatch', checkpoint: 'Checkpoint', completion: 'Completed',
  handoff: 'Handoff', session: 'Session', availability: 'Availability', qa: 'QA', return: 'Return'
};

let studio = null;
let roles = [];
let activity = [];
let loadError = null;
let hubHealth = null;
let agentId = null;
let office = null;
let officeError = null;
const filters = { project: '', agent: '' };

export { agentRoute, officeHref };
export function setAgent(id) {
  if (id !== agentId) { office = null; officeError = null; }
  agentId = id;
}
export const currentAgent = () => agentId;

const agentLabel = (id) => (id === 'claude' ? 'Claudius' : id === 'codex' ? 'Codex / Dot'
  : id === 'copilot' ? 'Copilot' : id === 'director' ? 'Director' : id === 'hydrogen' ? 'Hydrogen' : hub.agentName(id));
const agentDot = (id) => `<span class="cxp-dot agent-${esc(id)}" aria-hidden="true"></span>`;
const projects = () => hub.getProjects();
const projectById = (id) => projects().find((project) => project.id === id);
const projectColour = (id) => projectById(id)?.manifest?.colour || '#8a93a6';
const projectTag = (id, name) => `<span class="cxp-project-tag" style="--project:${esc(projectColour(id))}">${esc(name || projectById(id)?.name || id)}</span>`;
const waited = (iso) => { const text = ago(iso); return text === 'just now' ? 'just now' : text.replace(' ago', ''); };
const projectSpaceHref = (id, tab = 'project-overview') => `?project=${encodeURIComponent(id)}#${tab}`;

const getJson = (url) => net.getJson(url);

function activityUrl() {
  const query = new URLSearchParams({ limit: '300' });
  if (filters.project) query.set('project', filters.project);
  if (filters.agent) query.set('agent', filters.agent);
  return `/api/activity?${query}`;
}

export async function load() {
  try {
    [studio, activity, hubHealth, roles] = await Promise.all([getJson('/api/studio'), getJson(activityUrl()),
      getJson('/api/health'), getJson('/api/roles').catch(() => roles)]);
    loadError = null;
  } catch (error) {
    // While the Hub restarts, keep showing the last good data; the shell shows "Reconnecting…".
    if (!(error instanceof net.HubOffline && studio)) loadError = error.message;
    return;
  }
  // Only while an office is open: leaving it stops fetching it.
  if (agentId && agentRoute(location.hash)) await loadOffice();
}

/** Load the open agent office (#agents/<agent>). */
export async function loadOffice() {
  const id = agentId;
  if (!id) return;
  try {
    const data = await getJson(`/api/agents/${encodeURIComponent(id)}`);
    if (id === agentId) { office = data; officeError = null; }
  } catch (error) {
    if (id === agentId && !(error instanceof net.HubOffline && office)) { office = null; officeError = error.message; }
  }
}
export const officeLoaded = () => Boolean(agentId && ((office && office.agent === agentId) || officeError));

export const buildInfo = () => hubHealth?.buildInfo || null;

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

function needsRow(item, index = 0) {
  const [label, tone] = KIND[item.kind] || [item.kind, 'approval'];
  return `<li class="cxp-need" style="--n:${index}">
    <a href="${esc(item.href)}" class="cxp-need-link">
      <span class="cxp-need-age" title="Waiting since ${esc(stamp(item.since))}"><small>Mission ${String(index + 1).padStart(2, '0')}</small>${esc(waited(item.since) || '—')}</span>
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
  return items.length ? `<ol class="cxp-needs">${items.map((item, index) => needsRow(item, index)).join('')}</ol>`
    : `<p class="cxp-empty">${empty}</p>`;
}

const ackBadge = '<span class="cxp-kind tone-handoff" title="Sent, but the agent has not confirmed it received it">Awaiting acknowledgement</span>';

function crewCard(member) {
  const current = member.currentAssignment;
  const availability = member.connected ? member.availability : 'not connected';
  const node = CREW_ORDER.indexOf(member.agent);
  const [state] = nodeState(member);
  return `<article class="cxp-crew agent-${esc(member.agent)} is-${state}" aria-label="${esc(member.name)}">
    <span class="cxp-micro" aria-hidden="true">${node >= 0 ? `Node ${String(node + 1).padStart(2, '0')}` : 'Crew'}</span>
    <div class="cxp-crew-top"><span class="cxp-avatar" aria-hidden="true">${esc(member.name.slice(0, 1))}</span>
      <div><h3><a class="cxp-crew-office" href="${officeHref(member.agent)}">${esc(member.name)}<span class="visually-hidden">: open office</span></a></h3><small>${esc(CREW_ROLES[member.agent] || '')}</small></div></div>
    ${member.availabilityNow ? `<p class="cxp-crew-state">${availabilityBadge(member.availabilityNow)}</p>`
    : `<p class="cxp-avail avail-${esc(availability.replace(' ', '-'))}"><span aria-hidden="true"></span>${esc(availability)}
      ${member.availabilityStale ? '<em>stale</em>' : ''}</p>`}
    ${member.availabilityNow ? `<details class="cxp-crew-update"><summary>Update availability</summary>${availabilityForm(member.agent, member.availabilityNow)}</details>` : ''}
    ${!member.connected ? '<p class="cxp-crew-line dim">No Hub records yet. Hydrogen joins the records in a later phase.</p>'
      : current ? `<p class="cxp-crew-line"><a href="${esc(current.href)}">${esc(current.title)}</a>
          <small>${esc(current.projectName)} · ${esc(hub.taskLabel(current.status))}${member.assignmentCount > 1 ? ` · +${member.assignmentCount - 1} more` : ''}</small>
          ${current.awaitingAcknowledgement ? ackBadge : ''}${current.start ? `<small class="cxp-start">Acknowledged at <code>${esc(current.start.branch || '?')}</code> @ <code>${esc((current.start.revision || '?').slice(0, 10))}</code></small>` : ''}</p>`
        : '<p class="cxp-crew-line dim">No assignment</p>'}
    <p class="cxp-crew-meta">${member.lastCheckpoint ? `Last checkpoint ${esc(ago(member.lastCheckpoint))}`
      : member.connected ? 'No checkpoint yet' : '—'}<a class="cxp-crew-go" href="${officeHref(member.agent)}" aria-hidden="true" tabindex="-1">Office →</a></p>
  </article>`;
}

function health(project) {
  const status = project.workspaceStatus;
  if (!status?.service && project.manifest?.site) return '<span class="cxp-health none">Managed in Studio</span>';
  if (!status?.service) return '<span class="cxp-health none">No linked service</span>';
  const online = status.serviceStatus?.online;
  return `<span class="cxp-health ${online ? 'up' : 'down'}"><span aria-hidden="true"></span>${esc(status.serviceLabel || 'Service')} · ${online ? 'online' : 'not responding'}</span>`;
}

function checkout(status) {
  if (!status) return '<span class="dim">No workspace linked</span>';
  if (!status.pathFound) return '<span class="dim">Workspace folder not found</span>';
  return `${icon('branch')}<code>${esc(status.branch || '?')}</code> @ <code>${esc((status.head || '?').slice(0, 10))}</code>`;
}

/** A project with its own site (MycoQuest: MycoHub): open it, see whether it is running, and build
 * its view-only friends' copy. Putting that copy online is a separate step the director approves. */
function siteActions(project) {
  const site = project.manifest?.site;
  if (!site) return '';
  if (!project.workspaceLink?.service) {
    return `<button class="btn ghost" type="button" data-act="cxp-build-site" data-project="${esc(project.id)}" data-site="${esc(site.name)}">Build friends' copy</button>`;
  }
  const online = project.workspaceStatus?.serviceStatus?.online;
  return `<span class="cxp-site-state ${online ? 'on' : 'off'}">${esc(site.name)} ${online ? 'running' : 'not running'}</span>
    <a class="btn" href="${esc(site.url)}#overview" target="_blank" rel="noopener noreferrer">Open ${esc(site.name)} ${icon('ext')}</a>
    <button class="btn ghost" type="button" data-act="cxp-build-site" data-project="${esc(project.id)}" data-site="${esc(site.name)}">Build friends' copy</button>`;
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
      if (net.connection.offline) return net.offlinePanel();
      return `<div class="banner" role="alert">Create XP Hub could not load its records. ${esc(loadError || 'Projects were not loaded.')}</div>`;
    }
    return studio ? render() : '<p role="status">Loading Create XP Hub…</p>';
  };
}

/* ------------------------------------------------------------------ availability */
// The current availability of an agent (store: operations.py), with who set it and how long ago.
const STATE_LABELS = { available: 'Available', busy: 'Busy', limit: 'At usage limit', offline: 'Offline' };
const SOURCE_LABELS = { director: 'set by the director', agent: 'reported by the agent', automatic: 'automatic' };

export function availabilityBadge(now, { compact = false } = {}) {
  if (!now || now.state === 'unknown') return '<span class="cxp-state state-unknown"><span aria-hidden="true"></span>Availability unknown</span>';
  const flags = `${now.expired ? ' <em>expired</em>' : ''}${now.stale ? ' <em>stale</em>' : ''}`;
  return `<span class="cxp-state state-${esc(now.expired || now.stale ? 'unknown' : now.state)}" title="${esc(now.note || '')}"><span aria-hidden="true"></span><b>${esc(presence(now)[1])}</b>${flags}
    ${compact ? '' : `<small>${esc(SOURCE_LABELS[now.source] || now.source || '')}${now.at ? ` · ${esc(ago(now.at))}` : ''}${now.until ? ` · until ${esc(stamp(now.until))}` : ''}</small>`}</span>`;
}

function availabilityForm(agent, current) {
  const id = `avail-${esc(agent)}`;
  return `<div class="cxp-avail-form" data-agent="${esc(agent)}">
    <label for="${id}-state">State<select id="${id}-state" name="state">
      ${Object.entries(STATE_LABELS).map(([value, label]) => `<option value="${value}"${current?.state === value ? ' selected' : ''}>${label}</option>`).join('')}</select></label>
    <label for="${id}-until">Until (optional)<input id="${id}-until" name="until" type="datetime-local"></label>
    <label for="${id}-note" class="cxp-avail-note">How do you know? (required)<input id="${id}-note" name="note" maxlength="300" required placeholder="e.g. confirmed usage in the GPT dashboard"></label>
    <button class="btn sm pri" type="button" data-act="cxp-set-availability" data-agent="${esc(agent)}">Save availability</button>
  </div>`;
}

/* ------------------------------------------------------------------ XP Core: the brand core */
// The Create XP mark as an instrument (js/core/logo.js): the CXP monogram and CREATeXP wordmark.
// One node per agent sits on the C ring and the light trail, coloured per agent and lit by its live
// state from /api/studio; each opens that agent's office. The core (the X crossing) shows the
// Needs-you count, pulses when it grows and opens the queue. It leans toward the pointer (or
// finger) and every part is a real link, reachable by keyboard.
const LAST_SEEN = 'cxp.core.lastAttention';

export function nodeState(member) {
  return presence(member.availabilityNow);
}

function xpCore() {
  const count = studio.attention;
  let previous = null;
  try { previous = Number(localStorage.getItem(LAST_SEEN)); localStorage.setItem(LAST_SEEN, String(count)); } catch { /* private mode */ }
  const surge = count > 0 && Number.isFinite(previous) && count > previous;
  const nodes = CREW_ORDER.map((id) => studio.crew.find((member) => member.agent === id)).filter(Boolean)
    .map((member) => {
      const [state, text] = nodeState(member);
      return { agent: member.agent, name: member.name, state, text, href: officeHref(member.agent) };
    });
  const oldest = studio.needsYou[0] || null;
  return `<div class="cxp-core-col"><div class="xp-core-wrap">${logo.heroCore({ nodes, count, surge, queueHref: '#cxp-inbox', oldest })}${logo.breakdownCaption()}</div>
    ${coreLabel(count, oldest)}</div>`;
}

/** The line under the mark that says what the core counts, linking the oldest item and the queue. */
function coreLabel(count, oldest) {
  if (!count) return '<p class="cxp-core-label is-clear"><span class="cxp-core-dot" aria-hidden="true"></span><b>All clear</b><span>nothing needs you</span></p>';
  const href = esc(oldest?.href || '#cxp-inbox');
  return `<div class="cxp-core-label">
    <a class="cxp-core-count" href="${href}"><span class="cxp-core-dot" aria-hidden="true"></span><b>${count} need${count === 1 ? 's' : ''} you</b></a>
    <a class="cxp-core-queue" href="#cxp-inbox">Queue →</a>
    ${oldest ? `<a class="cxp-core-what" href="${href}" title="${esc(oldest.title)}">Oldest: ${esc(oldest.title)}</a>` : ''}
  </div>`;
}

/** Called by the shell after each render: starts the dashboard's background field. */
export function afterRender() {
  field.mount(document.querySelector('.xp-field'));
}

// Long-press (touch) on the monogram shows the icon breakdown caption for a few seconds.
let pressTimer = 0;
document.addEventListener('pointerdown', (event) => {
  const wrap = event.target.closest?.('.xp-core-wrap');
  if (!wrap || event.pointerType === 'mouse') return;
  clearTimeout(pressTimer);
  pressTimer = setTimeout(() => {
    wrap.classList.add('show-breakdown');
    setTimeout(() => wrap.classList.remove('show-breakdown'), 3500);
  }, 550);
}, { passive: true });
for (const type of ['pointerup', 'pointercancel']) document.addEventListener(type, () => clearTimeout(pressTimer), { passive: true });

let tiltFrame = 0;
function tilt(event) {
  const svg = document.querySelector('.xp-core');
  if (!svg || tiltFrame) return;
  tiltFrame = requestAnimationFrame(() => {
    tiltFrame = 0;
    const box = svg.getBoundingClientRect();
    const px = Math.max(-1, Math.min(1, (event.clientX - box.left - box.width / 2) / (box.width / 1.2)));
    const py = Math.max(-1, Math.min(1, (event.clientY - box.top - box.height / 2) / (box.height / 1.2)));
    const host = svg.closest('.xp-art') || svg; // the artwork and its overlay lean together
    host.style.setProperty('--px', px.toFixed(3));
    host.style.setProperty('--py', py.toFixed(3));
  });
}
if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
  document.addEventListener('pointermove', tilt, { passive: true });
  document.addEventListener('pointerdown', tilt, { passive: true });
}

/* ------------------------------------------------------------------ Operations Dashboard */
// The director's working view (#hub-home, alias #operations). Functional first: every number is a
// value the Hub reports (/api/studio, /api/health, /api/activity, the project list); nothing is
// estimated. Actions the Hub already supports (approve a directive, record a dispatch) run inline
// with a confirmation; everything else links to the record page where it is handled.
const FEED_FILTERS = ops.FEED_FILTERS;
let feedFilter = 'all';
const { kpis, boardTotals } = ops;

// Short labels for the build tile; the Settings page carries the full explanation.
const BUILD_KPI = { clean: 'exact build', stale: 'restart to update', dirty: 'uncommitted', unknown: 'unknown' };

function kpiStrip(k) {
  const tile = (label, value, href, { hot = false, small = '', tone = '' } = {}) => `<a class="cxp-kpi${hot ? ' hot' : ''}${tone ? ` tone-${tone}` : ''}" href="${esc(href)}">
      <span class="cxp-kpi-label">${esc(label)}</span><span class="cxp-kpi-value">${value}${small ? `<small>${small}</small>` : ''}</span></a>`;
  const build = k.build ? `<span class="cxp-kpi-build">${esc(k.build.short)}</span>` : '—';
  return `<nav class="cxp-kpis" aria-label="Key figures">
    ${tile('Needs you', k.needsYou, '#cxp-inbox', { hot: k.needsYou > 0 })}
    ${tile('Active assignments', k.activeAssignments, '#project-board')}
    ${tile('Crew assigned', k.crewWorking, '#cxp-agents', { small: ` / ${k.crewConnected} connected` })}
    ${tile('Open directives', k.openDirectives, '#cxp-inbox')}
    ${tile('Services online', k.online, '#cxp-projects', { small: ` / ${k.services}` })}
    ${tile('Hub build', build, '#project-settings', { small: k.build ? ` ${esc(BUILD_KPI[k.build.state] || k.build.state)}` : '', tone: k.build?.state === 'clean' ? 'ok' : 'warn' })}
  </nav>`;
}

/** Routing on a mission: why it went to a backup (or to no one), with undo / assign / re-check. */
function routingControls(item) {
  if (!item.routing || item.directive == null) return '';
  const r = item.routing;
  const data = `data-project="${esc(item.project)}" data-directive="${esc(item.directive)}" data-revision="${esc(item.revision)}"`;
  const choices = CREW_ORDER.map((id) => `<option value="${id}">${esc(agentLabel(id))}</option>`).join('');
  const label = { auto: 'Routed automatically', director: 'Assigned by you', undo: 'Routing undone', none: 'No one available' }[r.kind];
  return `<div class="cxp-routing kind-${esc(r.kind)}"><span class="cxp-kind tone-${r.kind === 'none' ? 'warn' : 'dispatch'}">${esc(label)}</span>
      <small>${esc(r.reason)}</small>
      <span class="cxp-routing-actions">
        ${r.kind === 'auto' || r.kind === 'director' ? `<button class="btn sm ghost" type="button" data-act="cxp-route" data-action="undo" ${data}>Undo</button>` : ''}
        <button class="btn sm ghost" type="button" data-act="cxp-route" data-action="recheck" ${data}>Re-check</button>
        <label class="visually-hidden" for="assign-${esc(item.project)}-${esc(item.directive)}">Assign to</label>
        <select id="assign-${esc(item.project)}-${esc(item.directive)}" class="cxp-assign">${choices}</select>
        <button class="btn sm ghost" type="button" data-act="cxp-route" data-action="assign" ${data}>Assign</button>
      </span></div>`;
}

/** A Needs-you item as a mission card, with an inline action where the Hub supports one. */
function missionCard(item, index) {
  const [label, tone] = KIND[item.kind] || [item.kind, 'approval'];
  const data = `data-project="${esc(item.project)}" data-directive="${esc(item.directive)}" data-revision="${esc(item.revision)}" data-recipient="${esc(item.agent)}" data-title="${esc(item.title)}"`;
  let action = `<a class="btn sm" href="${esc(item.href)}">${esc(item.action)} →</a>`;
  const inline = ops.inlineAction(item);
  if (inline?.kind === 'approve') {
    action = `<button class="btn sm pri" type="button" data-act="cxp-approve" ${data}>Approve revision ${esc(item.revision)}</button>
      <a class="btn sm ghost" href="${esc(item.href)}">Review</a>`;
  } else if (inline?.kind === 'dispatch') {
    const id = `dispatch-${esc(item.project)}-${esc(item.directive)}`;
    action = `<span class="cxp-inline-dispatch"><label class="visually-hidden" for="${id}">How was directive #${esc(item.directive)} sent?</label>
        <input id="${id}" type="text" maxlength="500" placeholder="How was it sent? e.g. pasted into the ${esc(agentLabel(item.agent))} session">
        <button class="btn sm pri" type="button" data-act="cxp-dispatch" ${data}>Record manual delivery</button></span>
      <a class="btn sm ghost" href="${esc(item.href)}">Open</a>`;
  }
  return `<li class="cxp-mission" style="--n:${index}">
    <div class="cxp-mission-meta"><span class="cxp-mission-no">Mission ${String(index + 1).padStart(2, '0')}</span>
      <span class="cxp-need-age" title="Waiting since ${esc(stamp(item.since))}">${esc(waited(item.since) || '—')}</span></div>
    <div class="cxp-mission-main">
      <span class="cxp-need-top"><span class="cxp-kind tone-${tone}">${esc(label)}</span>${projectTag(item.project, item.projectName)}
        ${item.agent ? `<a class="cxp-agent-name" href="${officeHref(item.agent)}">${agentDot(item.agent)}${esc(agentLabel(item.agent))}</a>` : ''}</span>
      <a class="cxp-mission-title" href="${esc(item.href)}">${esc(item.title)}</a>
      <small>${esc(item.detail)}</small>
    </div>
    ${routingControls(item)}
    <div class="cxp-mission-actions">${action}</div>
  </li>`;
}

function assignmentBar(totals) {
  const entries = Object.entries(totals).filter(([, count]) => count > 0);
  const total = entries.reduce((sum, [, count]) => sum + count, 0);
  if (!total) return '<p class="cxp-empty">No assignments yet. They appear here when a directive is dispatched.</p>';
  return `<div class="cxp-status-bar" role="img" aria-label="${esc(entries.map(([status, count]) => `${count} ${hub.taskLabel(status)}`).join(', '))}">
      ${entries.map(([status, count]) => `<span class="cxp-status-seg status-${esc(status)}" style="flex:${count}"></span>`).join('')}</div>
    <ul class="cxp-status-legend">${entries.map(([status, count]) => `<li class="status-${esc(status)}"><span aria-hidden="true"></span><b>${count}</b> ${esc(hub.taskLabel(status))}</li>`).join('')}</ul>`;
}

function assignmentCard(item) {
  const checkpoint = item.checkpoint;
  const state = item.recordIssue ? 'Record needs review'
    : item.awaitingAcknowledgement ? 'Awaiting acknowledgement'
    : checkpoint?.blocker ? 'Blocked'
    : item.status === 'checkpointed' ? 'Checkpoint recorded'
    : item.status === 'awaiting-qa' ? 'Awaiting QA'
    : 'Assigned · no checkpoint';
  const next = item.recordIssue || checkpoint?.blocker || checkpoint?.next_action
    || (item.awaitingAcknowledgement ? 'Confirm the agent received the directive.'
      : 'Record a checkpoint to show what has started and what comes next.');
  return `<li class="cxp-focus-card agent-${esc(item.owner)}">
    <div class="cxp-focus-meta">${projectTag(item.project, item.projectName)}
      <span class="cxp-focus-state">${esc(state)}</span></div>
    <a class="cxp-focus-title" href="${esc(item.href)}">${esc(item.title)}</a>
    <p class="cxp-focus-next"><b>Next</b> ${esc(next)}</p>
    ${checkpoint?.completed ? `<p class="cxp-focus-done"><b>Recorded progress</b> ${esc(checkpoint.completed)}</p>` : ''}
    <div class="cxp-focus-foot"><span>${agentDot(item.owner)}${esc(agentLabel(item.owner))}</span>
      <span>${item.updatedAt ? `Updated ${esc(ago(item.updatedAt))}` : 'No update recorded'}</span></div>
  </li>`;
}

function focusBoard() {
  const assignments = studio.assignments || [];
  const open = assignments.filter((item) => !item.finalized && item.status === 'active');
  const review = assignments.filter((item) => !item.finalized && item.status !== 'active');
  const finalized = assignments.filter((item) => item.finalized);
  const byUpdate = (a, b) => (b.updatedAt || '').localeCompare(a.updatedAt || '');
  open.sort(byUpdate);
  review.sort(byUpdate);
  finalized.sort(byUpdate);
  return `<section class="cxp-section cxp-focus" aria-labelledby="focus-title">
    <div class="cxp-panel-head"><h2 id="focus-title">Work in focus</h2>
      <span class="dim">Recorded assignments and checkpoints. Assignment alone does not mean an agent is running.</span>
      <a class="cxp-more" href="#project-board">Project boards →</a></div>
    <div class="cxp-focus-columns">
      <div class="cxp-focus-group"><h3>Assigned <span>${open.length}</span></h3>
        ${open.length ? `<ul class="cxp-focus-list">${open.map(assignmentCard).join('')}</ul>`
          : '<p class="cxp-empty">No assignments waiting for a first checkpoint.</p>'}</div>
      <div class="cxp-focus-group"><h3>Review and next steps <span>${review.length}</span></h3>
        ${review.length ? `<ul class="cxp-focus-list">${review.map(assignmentCard).join('')}</ul>`
          : '<p class="cxp-empty">No work awaiting a recorded next step.</p>'}</div>
    </div>
    <details class="cxp-finalized"><summary>Finalized work <b>${finalized.length}</b></summary>
      ${finalized.length ? `<ul>${finalized.map((item) => `<li>${projectTag(item.project, item.projectName)}
        <a href="${esc(item.href)}">${esc(item.title)}</a>
        <small>${esc(item.status === 'accepted' ? 'Director accepted the candidate'
          : item.completion?.outcome || 'Director completion recorded')}${item.completion?.recorded
          ? ` · ${esc(stamp(item.completion.recorded))}` : ''}</small></li>`).join('')}</ul>`
        : '<p class="cxp-empty">No assignments have a final acceptance or completion receipt yet.</p>'}
    </details>
  </section>`;
}

function quickActions() {
  const current = hub.getProject();
  return `<div class="cxp-quick">
    <a class="cxp-quick-btn" href="${current ? `?project=${encodeURIComponent(current.id)}` : ''}#hub-directives">${icon('handoff')}<span><b>New directive</b><small>${esc(current?.name || 'Current project')}</small></span></a>
    <a class="cxp-quick-btn" href="${current ? `?project=${encodeURIComponent(current.id)}` : ''}#hub-tasks">${icon('checklist')}<span><b>File a checkpoint</b><small>Assignments &amp; checkpoints</small></span></a>
    ${projects().map((project) => `<a class="cxp-quick-btn" href="${esc(projectSpaceHref(project.id))}">${icon('atlas')}<span><b>Open ${esc(project.name)}</b><small>Project Space</small></span></a>`).join('')}
  </div>`;
}

function feed() {
  const entries = ops.filterFeed(activity, feedFilter).slice(0, 8);
  return `<div class="cxp-chips" role="group" aria-label="Filter activity">${FEED_FILTERS.map(([id, label]) =>
    `<button type="button" class="cxp-chip${feedFilter === id ? ' on' : ''}" data-act="cxp-feed-filter" data-id="${id}" aria-pressed="${feedFilter === id}">${esc(label)}</button>`).join('')}</div>
    ${activityStream(entries, 'Nothing recorded in this category yet.')}`;
}

/** A compact live activity ticker. The track is drawn twice so the loop is seamless; the copy is
 *  hidden from assistive tech and the keyboard. Reduced motion: a still, scrollable row. */
function ticker(entries) {
  if (!entries.length) return '';
  const item = (entry, copy) => `<li class="cxp-tick cat-${esc(entry.category)}"><span class="cxp-event-dots">${entry.agents.filter((id) => id !== 'director').slice(0, 2).map(agentDot).join('') || agentDot('director')}</span>
      <span class="cxp-cat">${esc(CATEGORY[entry.category] || entry.category)}</span>
      <a href="${esc(entry.href)}"${copy ? ' tabindex="-1"' : ''}>${esc(entry.title)}</a><time datetime="${esc(entry.at)}">${esc(waited(entry.at))}</time></li>`;
  return `<section class="cxp-ticker" aria-label="Live activity">
    <span class="cxp-ticker-label"><span class="cxp-live-dot" aria-hidden="true"></span>Live</span>
    <div class="cxp-ticker-window"><div class="cxp-ticker-track">
      <ul>${entries.map((entry) => item(entry, false)).join('')}</ul>
      <ul aria-hidden="true">${entries.map((entry) => item(entry, true)).join('')}</ul>
    </div></div>
    <a class="cxp-more" href="#cxp-activity">All →</a>
  </section>`;
}

function operationsDashboard() {
  const needs = studio.needsYou;
  const k = kpis(studio, hubHealth, projects());
  const today = new Date().toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' });
  const handovers = activity.filter((entry) => ['checkpoint', 'handoff'].includes(entry.category)).slice(0, 5);
  return `<div class="cxp-page cxp-ops">
    <section class="cxp-ops-head" aria-labelledby="ops-title">
      <canvas class="xp-field" aria-hidden="true"></canvas>
      ${xpCore()}
      <div class="cxp-ops-title">
        <div class="cxp-hero-badges">${logo.pillBadge({ label: 'Create XP' })}<span class="cxp-eyebrow">Create XP · Operations</span></div>
        <h1 id="ops-title">Operations Dashboard</h1>
        <p class="cxp-ops-sub">${esc(today)} · every project, agent and decision, live from the Hub.</p>
        ${kpiStrip(k)}
      </div>
    </section>
    ${ticker(activity.slice(0, 10))}
    ${focusBoard()}
    <div class="cxp-ops-grid">
      <section class="cxp-panel cxp-queue" aria-labelledby="needs-title">
        <div class="cxp-panel-head"><h2 id="needs-title">Needs you</h2><span class="dim">Mission queue, oldest first, across all projects</span>
          <a class="cxp-more" href="#cxp-inbox">Inbox →</a></div>
        ${needs.length ? `<ol class="cxp-missions">${needs.slice(0, 6).map(missionCard).join('')}</ol>`
    : '<p class="cxp-empty">Nothing is waiting on you. Directives, handoffs and dispositions appear here the moment they do.</p>'}
        ${needs.length > 6 ? `<p class="cxp-more-line"><a href="#cxp-inbox">${needs.length - 6} more in the Inbox →</a></p>` : ''}
      </section>
      <div class="cxp-ops-side">
        <section class="cxp-panel" aria-labelledby="quick-title">
          <div class="cxp-panel-head"><h2 id="quick-title">Quick actions</h2></div>
          ${quickActions()}
        </section>
        <section class="cxp-panel" aria-labelledby="status-title">
          <div class="cxp-panel-head"><h2 id="status-title">Assignments by status</h2><a class="cxp-more" href="#project-board">Board →</a></div>
          ${assignmentBar(boardTotals(studio))}
        </section>
      </div>
    </div>
    <section class="cxp-section" aria-labelledby="crew-title">
      <div class="cxp-panel-head"><h2 id="crew-title">Crew roster</h2><span class="dim">Reported availability and assignments. Opening an assignment does not confirm live execution.</span>
        <a class="cxp-more" href="#cxp-agents">Agents & resource intelligence →</a></div>
      <div class="cxp-crew-strip">${studio.crew.map(crewCard).join('')}</div>
    </section>
    <section class="cxp-section" aria-labelledby="portfolio-title">
      <div class="cxp-panel-head"><h2 id="portfolio-title">Experiences in production</h2><a class="cxp-more" href="#cxp-projects">Projects →</a></div>
      <div class="cxp-portfolio">${projects().map(portfolioTile).join('')}</div>
    </section>
    <div class="cxp-ops-grid cxp-ops-grid-even">
      <section class="cxp-panel" aria-labelledby="handover-title">
        <div class="cxp-panel-head"><h2 id="handover-title">Checkpoints &amp; handoffs</h2><a class="cxp-more" href="#cxp-activity">All →</a></div>
        ${activityStream(handovers, 'No checkpoints or handoffs recorded yet.')}
      </section>
      <section class="cxp-panel" aria-labelledby="feed-title">
        <div class="cxp-panel-head"><h2 id="feed-title">Activity</h2><a class="cxp-more" href="#cxp-activity">Full activity →</a></div>
        ${feed()}
      </section>
    </div>
  </div>`;
}

/* ------------------------------------------------------------------ top-level pages */
function projectsPage() {
  return `<div class="cxp-page">${head('Create XP · Projects', 'Projects',
    'Every project Create XP manages. Each one plugs in through its connector manifest in <code>local/hub-projects/</code>.')}
    <div class="cxp-portfolio">${projects().map(portfolioTile).join('')}</div></div>`;
}

function agentsPage() {
  return `<div class="cxp-page">${head('Create XP · Agents', 'Agents & resource intelligence',
    'The crew, their availability and the work they own. Each agent keeps an office in every project for its correspondence.')}
    <div class="cxp-crew-strip">${studio.crew.map(crewCard).join('')}</div>
    <section class="cxp-panel"><div class="cxp-panel-head"><h2>Agent offices in ${esc(hub.getWorkspace()?.name || 'this project')}</h2>
      <span class="dim">Switch project at the top to see another project’s offices.</span></div>
      <ul class="cxp-office-list">${hub.offices.map(([id, name, role]) => `<li><a href="#office-${id}">${agentDot(id)}<strong>${esc(agentLabel(id) === name ? name : `${agentLabel(id)} · ${name}`)}</strong><small>${esc(role)}</small><span aria-hidden="true">→</span></a></li>`).join('')}</ul>
    </section>
    <section class="cxp-panel"><h2>Review and planning offices</h2><a href="#agents/buffy">Buffy · Independent QA</a> · <a href="#agents/duet">Duet · Resource planning</a></section>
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
    <div class="cxp-space-actions">${siteActions(project) || trackerButton(project, 'btn')}</div>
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
          <a class="cxp-agent-name" href="${officeHref(card.owner)}">${agentDot(card.owner)}${esc(agentLabel(card.owner))}</a>
          <small><code>${esc(card.branch || 'no branch')}</code> @ <code>${esc((card.revision || '—').slice(0, 10))}</code></small>
          <small>${card.latestCheckpoint ? `Checkpoint ${esc(ago(card.latestCheckpoint))}` : 'No checkpoint yet'}</small>
          ${card.awaitingAcknowledgement ? ackBadge : ''}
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

const BUILD_STATE = {
  clean: ['Clean', 'up'], dirty: ['Uncommitted changes', 'warn'], stale: ['Stale: restart needed', 'down'],
  unknown: ['Unknown', 'none']
};

/** One line for the footer: the exact git HEAD being served and whether it still matches. */
export function buildLine() {
  const build = buildInfo();
  if (!build) return '';
  const [label] = BUILD_STATE[build.state] || [build.state];
  return `Build <code>${esc(build.short)}</code> · ${esc(build.branch || '?')} · <span class="cxp-build-${esc(build.state)}">${esc(label)}</span>`;
}

function buildPanel() {
  const build = buildInfo();
  if (!build) return '';
  const [label, tone] = BUILD_STATE[build.state] || [build.state, 'none'];
  return `<section class="cxp-panel" aria-labelledby="build-title"><div class="cxp-panel-head"><h2 id="build-title">Hub build</h2>
      <span class="dim">The exact revision this Create XP Hub service is serving.</span></div>
    <dl class="cxp-manifest">
      <dt>State</dt><dd><span class="cxp-health ${tone}"><span aria-hidden="true"></span>${esc(label)}</span> ${esc(build.message)}</dd>
      <dt>Commit</dt><dd><code>${esc(build.commit || 'unknown')}</code></dd>
      <dt>Branch</dt><dd><code>${esc(build.branch || 'unknown')}</code></dd>
      <dt>Started</dt><dd>${esc(stamp(build.startedAt))}${build.dirtyAtStart ? ' · with uncommitted changes' : ''}</dd>
      ${build.state === 'stale' ? `<dt>Checkout now</dt><dd><code>${esc(build.current.commit || '?')}</code>${build.current.dirty ? ' · uncommitted changes' : ''}</dd>` : ''}
    </dl></section>`;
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
    ${rolesPanel()}
    ${buildPanel()}
    <section class="cxp-panel"><div class="cxp-panel-head"><h2>Connector manifest</h2><span class="dim">Read-only. Edit <code>local/hub-projects/${esc(project.id)}.json</code> and restart the Hub.</span></div>
      <dl class="cxp-manifest">${rows.map(([key, value]) => `<dt>${key}</dt><dd>${value}</dd>`).join('')}</dl>
      <h3>Work rules</h3>${(manifest?.workRules || []).length ? `<ul class="cxp-rules">${manifest.workRules.map((rule) => `<li>${esc(rule)}</li>`).join('')}</ul>` : '<p class="dim">None recorded.</p>'}
      <details><summary>Raw manifest fields</summary><pre class="cxp-pre">${esc(JSON.stringify({ id: project.id, name: project.name, repository: project.repository, defaultBranch: project.defaultBranch, ...manifest, workspaceLink: project.workspaceLink }, null, 2))}</pre></details>
    </section></div>`;
}

/** Crew roles and backup routing (all projects): lead, ordered backups, automatic routing on/off. */
function rolesPanel() {
  if (!roles.length) return '';
  const crew = CREW_ORDER.map((id) => [id, agentLabel(id)]);
  const pick = (name, value, label, allowNone) => `<label>${label}<select name="${name}">${allowNone ? '<option value="">None</option>' : ''}${crew.map(([id, n]) =>
    `<option value="${id}"${value === id ? ' selected' : ''}>${esc(n)}</option>`).join('')}</select></label>`;
  return `<section class="cxp-panel" aria-labelledby="roles-title"><div class="cxp-panel-head"><h2 id="roles-title">Crew roles &amp; backup routing</h2>
      <span class="dim">When a directive is approved and its role's lead is at its usage limit or offline, the Hub routes it to the first available backup. It never routes to an agent who isn't available. All projects.</span></div>
    <div class="cxp-roles">${roles.map((role) => `<div class="cxp-role" data-role="${esc(role.role)}">
      <h3>${esc(role.label)}</h3>
      <p class="cxp-role-lead">${availabilityBadge(role.leadAvailability, { compact: true })}</p>
      ${pick('lead', role.lead, 'Lead')}
      ${pick('backup1', role.backups[0] || '', 'First backup', true)}
      ${pick('backup2', role.backups[1] || '', 'Second backup', true)}
      <label class="cxp-check"><input type="checkbox" name="auto"${role.auto ? ' checked' : ''}> Route automatically</label>
      <button class="btn sm" type="button" data-act="cxp-save-role" data-role="${esc(role.role)}">Save ${esc(role.label)}</button>
    </div>`).join('')}</div></section>`;
}

/* ------------------------------------------------------------------ Agent office (#agents/<agent>) */
function officeAssignment(item) {
  return `<li class="cxp-card agent-${esc(office.agent)}">
    <a href="${esc(item.href)}"><strong>${esc(item.title)}</strong></a>
    <span class="cxp-need-top">${projectTag(item.project, item.projectName)}<span class="dim">${esc(hub.taskLabel(item.status))}${item.role === 'owner' ? '' : ' · previous owner'}</span></span>
    <small><code>${esc(item.branch || 'no branch')}</code> @ <code>${esc((item.revision || '—').slice(0, 10))}</code></small>
    ${item.start ? `<small class="cxp-start">Acknowledged at <code>${esc(item.start.branch || '?')}</code> @ <code>${esc((item.start.revision || '?').slice(0, 10))}</code></small>` : ''}
    <small>${item.dispatchedAt ? `Dispatched ${esc(ago(item.dispatchedAt))}` : 'Seeded assignment'}${item.acknowledgedAt ? ` · acknowledged ${esc(ago(item.acknowledgedAt))}` : ''}${item.latestCheckpoint ? ` · checkpoint ${esc(ago(item.latestCheckpoint))}` : ''}</small>
    ${item.reportedRun ? `<small>Reported execution · ${esc(item.reportedRun.state)} · ${esc(item.reportedRun.run_ref)}</small>` : ''}
    ${item.awaitingAcknowledgement ? ackBadge : ''}${item.handoffReady ? '<span class="cxp-kind tone-handoff">Ready to hand off</span>' : ''}
  </li>`;
}

function officeDirective(item) {
  return `<li class="cxp-card agent-${esc(office.agent)}">
    <a href="${esc(item.href)}"><strong>${esc(item.title)}</strong></a>
    <span class="cxp-need-top">${projectTag(item.project, item.projectName)}<span class="dim">Directive #${item.id}, revision ${item.revision} · ${esc(hub.taskLabel(item.status))}</span></span>
    <small>${item.acknowledgedAt ? `Delivered: acknowledged ${esc(stamp(item.acknowledgedAt))}`
      : item.dispatchedAt ? `Sent ${esc(stamp(item.dispatchedAt))} · not yet acknowledged` : 'Not dispatched yet'}</small>
  </li>`;
}

function officeCheckpoint(item) {
  return `<li class="cxp-event cat-checkpoint">
    <time datetime="${esc(item.recorded_at)}">${esc(ago(item.recorded_at))}</time>
    <span class="cxp-event-dots">${agentDot(item.owner)}</span>
    <div class="cxp-event-body"><div class="cxp-event-top">${projectTag(item.project, item.projectName)}<code>${esc(item.branch)} @ ${esc(item.revision.slice(0, 10))}</code></div>
      <a href="${esc(item.href)}"><strong>${esc(item.title)}</strong></a>
      <small>Done: ${esc(item.completed)}</small><small>Next: ${esc(item.next_action)}</small></div></li>`;
}

function crewSwitcher(active) {
  return `<nav class="cxp-crew-switch" aria-label="Agent offices">${CREW_ORDER.map((id) =>
    `<a class="agent-${id}" href="${officeHref(id)}"${id === active ? ' aria-current="page"' : ''}>${agentDot(id)}${esc(agentLabel(id))}</a>`).join('')}</nav>`;
}

function agentOffice() {
  if (!agentId) return agentsPage();
  if (officeError) {
    return `<div class="cxp-page">${crewSwitcher(null)}<div class="banner" role="alert">${esc(officeError === 'Agent not found'
      ? `There is no agent called “${agentId}”. Choose one of the crew above.` : officeError)}</div></div>`;
  }
  if (!office || office.agent !== agentId) return `<div class="cxp-page">${crewSwitcher(agentId)}<p role="status">Opening ${esc(agentLabel(agentId))}’s office…</p></div>`;
  const availability = office.connected ? office.availability : 'not connected';
  const awaiting = office.assignments.filter((item) => item.awaitingAcknowledgement).length;
  const projectOffice = hub.offices.some(([id]) => id === office.agent);
  return `<div class="cxp-page">
    ${crewSwitcher(office.agent)}
    <header class="cxp-office-head agent-${esc(office.agent)}">
      <span class="cxp-avatar big" aria-hidden="true">${esc(office.name.slice(0, 1))}</span>
      <div><div class="cxp-eyebrow">Agent office</div><h1>${esc(office.name)}</h1>
        <p class="dim">${esc(CREW_ROLES[office.agent] || '')}</p>
        ${office.availabilityNow ? `<p class="cxp-crew-state">${availabilityBadge(office.availabilityNow)}</p>`
    : `<p class="cxp-avail avail-${esc(availability.replace(' ', '-'))}"><span aria-hidden="true"></span>${esc(availability)}
          ${office.availabilityStale ? '<em>stale</em>' : ''}${office.availabilityObserved ? ` <small class="dim">as of ${esc(stamp(office.availabilityObserved))}</small>` : ''}</p>`}</div>
    </header>
    ${office.availabilityNow ? `<section class="cxp-panel" aria-labelledby="office-set-availability"><div class="cxp-panel-head"><h2 id="office-set-availability">Set availability</h2>
        <span class="dim">Confirm usage and keep everyone on the same page. Replies to a test still set it automatically.</span></div>
        ${availabilityForm(office.agent, office.availabilityNow)}
        ${office.availabilityEvents?.length ? `<ul class="cxp-avail-list">${office.availabilityEvents.slice(0, 8).map((row) => `<li>
          ${availabilityBadge({ ...row, label: STATE_LABELS[row.state] || row.state, at: row.recorded_at }, { compact: true })}
          <small>${esc(row.note)} · ${esc(SOURCE_LABELS[row.source] || row.source)} · ${esc(stamp(row.recorded_at))}${row.until ? ` · until ${esc(stamp(row.until))}` : ''}</small></li>`).join('')}</ul>` : ''}
      </section>` : ''}
    ${!office.connected ? '<p class="cxp-empty">Direct execution integration is unavailable. This office shows recorded responsibilities and evidence.</p>' : ''}
    <section class="cxp-panel"><h2>Submissions and reviews</h2>${office.submissions?.length ? `<ul>${office.submissions.map(t => `<li><a href="${esc(t.href)}">${esc(t.title)}</a> · ${esc(t.duty)} · ${esc(t.state)} · <code>${esc(t.candidate)}</code></li>`).join('')}</ul>` : '<p>No submissions linked to this office.</p>'}</section>
    <dl class="cxp-stats wide">
      <div><dt>Assignments</dt><dd>${office.assignments.length}</dd></div>
      <div class="${awaiting ? 'hot' : ''}"><dt>Awaiting acknowledgement</dt><dd>${awaiting}</dd></div>
      <div><dt>Checkpoints</dt><dd>${office.checkpoints.length}</dd></div>
      <div><dt>Directives</dt><dd>${office.directives.length}</dd></div>
    </dl>
    <div class="cxp-grid-home">
      <section class="cxp-panel" aria-labelledby="office-assignments"><div class="cxp-panel-head"><h2 id="office-assignments">Assignments</h2><span class="dim">Across all projects</span></div>
        ${office.assignments.length ? `<ul class="cxp-office-cards">${office.assignments.map(officeAssignment).join('')}</ul>` : '<p class="cxp-empty">No assignments.</p>'}</section>
      <section class="cxp-panel" aria-labelledby="office-directives"><div class="cxp-panel-head"><h2 id="office-directives">Directives addressed here</h2></div>
        ${office.directives.length ? `<ul class="cxp-office-cards">${office.directives.map(officeDirective).join('')}</ul>` : '<p class="cxp-empty">No directives.</p>'}</section>
    </div>
    <section class="cxp-panel" aria-labelledby="office-checkpoints"><div class="cxp-panel-head"><h2 id="office-checkpoints">Checkpoints</h2><span class="dim">Newest first</span></div>
      ${office.checkpoints.length ? `<ol class="cxp-events">${office.checkpoints.map(officeCheckpoint).join('')}</ol>` : '<p class="cxp-empty">No checkpoints yet.</p>'}</section>
    <section class="cxp-panel" aria-labelledby="office-availability"><div class="cxp-panel-head"><h2 id="office-availability">Availability</h2><span class="dim">Recorded observations, newest first</span></div>
      ${office.availabilityHistory.length ? `<ul class="cxp-avail-list">${office.availabilityHistory.map((row) => `<li>
        <span class="cxp-avail avail-${esc(row.availability)}"><span aria-hidden="true"></span>${esc(row.availability)}${row.stale ? ' <em>stale</em>' : ''}</span>
        ${projectTag(row.project, row.projectName)}<small>${esc(row.assignment)} · ${esc(row.source)} · ${esc(stamp(row.observed_at))}</small></li>`).join('')}</ul>`
        : '<p class="cxp-empty">No availability recorded.</p>'}</section>
    <section class="cxp-panel cxp-activity" aria-labelledby="office-history"><div class="cxp-panel-head"><h2 id="office-history">History</h2>
      ${projectOffice ? `<a class="cxp-more" href="#office-${esc(office.agent)}">${esc(hub.getWorkspace()?.name || 'Project')} correspondence →</a>` : ''}</div>
      ${activityStream(office.history, 'Nothing recorded for this agent yet.')}</section>
  </div>`;
}

export const views = {
  'cxp-agent': guard(agentOffice),
  'hub-home': guard(operationsDashboard),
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
  ['hub-home', 'Operations', 'gauge'], ['cxp-projects', 'Projects', 'atlas'], ['cxp-agents', 'Agents', 'spore'],
  ['cxp-builds', 'Builds', 'lineage'], ['cxp-inbox', 'Inbox', 'checklist'], ['cxp-activity', 'Activity', 'timeline']
];
export const PROJECT_NAV = TABS.filter(([id]) => id !== 'project-graph');

async function afterWrite(message) {
  await Promise.all([hub.load(), load()]);
  toast(message);
  document.dispatchEvent(new CustomEvent('hub-rerender', { detail: { reloaded: true } }));
}

export const actions = {
  async 'cxp-approve'(button) {
    const { project, directive, revision, title } = button.dataset;
    if (!confirm(`Approve directive #${directive}, revision ${revision}?\n\n${title}\n\nThis records your approval of this exact revision.`)) return;
    button.disabled = true;
    try {
      const action = ops.inlineAction({ kind: 'approve-directive', project, directive, revision });
      await net.postJson(action.url, action.payload);
      await afterWrite(`Approved directive #${directive}, revision ${revision}`);
    } catch (error) {
      button.disabled = false;
      toast(error.message, 7000);
    }
  },
  async 'cxp-dispatch'(button) {
    const { project, directive, revision, title } = button.dataset;
    const input = button.closest('.cxp-inline-dispatch')?.querySelector('input');
    const method = input?.value.trim() || '';
    if (!method) { toast('Say how the directive was sent, for example "pasted into the Codex session".', 6000); input?.focus(); return; }
    if (!confirm(`Record that directive #${directive}, revision ${revision} was sent?\n\n${title}\nHow: ${method}\n\nThe agent still has to acknowledge it.`)) return;
    button.disabled = true;
    try {
      const action = ops.inlineAction({ kind: 'dispatch-directive', project, directive, revision });
      await net.postJson(action.url, { ...action.payload, method, recipient: button.dataset.recipient });
      await afterWrite(`Dispatch recorded for directive #${directive}. Awaiting acknowledgement.`);
    } catch (error) {
      button.disabled = false;
      toast(error.message, 7000);
    }
  },
  async 'cxp-set-availability'(button) {
    const form = button.closest('.cxp-avail-form');
    const agent = button.dataset.agent;
    const state = form.querySelector('[name=state]').value;
    const until = form.querySelector('[name=until]').value;
    const note = form.querySelector('[name=note]').value.trim();
    if (!note) { toast('Add a short note saying how you know, e.g. "confirmed usage in the GPT dashboard".', 6000); form.querySelector('[name=note]').focus(); return; }
    if (!confirm(`Set ${agentLabel(agent)} to "${STATE_LABELS[state]}"${until ? ` until ${new Date(until).toLocaleString()}` : ''}?\n\nNote: ${note}`)) return;
    button.disabled = true;
    try {
      await net.postJson(`/api/agents/${encodeURIComponent(agent)}/availability`, { state, note, until: until ? new Date(until).toISOString() : null });
      await afterWrite(`${agentLabel(agent)}: ${STATE_LABELS[state]}`);
    } catch (error) {
      button.disabled = false;
      toast(error.message, 7000);
    }
  },
  async 'cxp-build-site'(button) {
    const name = button.dataset.site;
    if (!confirm(`Build ${name}'s friends' copy on this computer? It leaves out your verdicts, notes and the Hub's records, and checks for anything private. Nothing goes online: publishing waits for your go.`)) return;
    button.disabled = true;
    try {
      const response = await net.postJson(`/api/projects/${encodeURIComponent(button.dataset.project)}/site/build`, { confirm: true });
      toast(`${name}'s friends' copy is built. It is not online yet.`, 6000);
      button.textContent = 'Built · not online yet';
      void response;
    } catch (error) {
      toast(error.message, 8000);
    } finally {
      button.disabled = false;
    }
  },
  async 'cxp-save-role'(button) {
    const box = button.closest('.cxp-role');
    const value = (name) => box.querySelector(`[name=${name}]`).value;
    const backups = [value('backup1'), value('backup2')].filter(Boolean);
    const auto = box.querySelector('[name=auto]').checked;
    if (!confirm(`Save ${box.querySelector('h3').textContent}: lead ${agentLabel(value('lead'))}, backups ${backups.map(agentLabel).join(', ') || 'none'}, automatic routing ${auto ? 'on' : 'off'}?`)) return;
    button.disabled = true;
    try {
      await net.postJson(`/api/roles/${encodeURIComponent(button.dataset.role)}`, { lead: value('lead'), backups, auto });
      await afterWrite('Role saved');
    } catch (error) {
      button.disabled = false;
      toast(error.message, 7000);
    }
  },
  async 'cxp-route'(button) {
    const { project, directive, revision, action } = button.dataset;
    const agent = action === 'assign' ? button.closest('.cxp-routing').querySelector('.cxp-assign').value : undefined;
    const question = { undo: `Undo the routing of directive #${directive} and send it back to its addressed lead?`,
      recheck: `Re-check availability and route directive #${directive} again?`,
      assign: `Assign directive #${directive} to ${agentLabel(agent)}?` }[action];
    if (!confirm(question)) return;
    button.disabled = true;
    try {
      await net.postJson(`/api/workspaces/${encodeURIComponent(project)}/directives/${encodeURIComponent(directive)}/routing`,
        { action, revision: Number(revision), agent });
      await afterWrite('Routing updated');
    } catch (error) {
      button.disabled = false;
      toast(error.message, 7000);
    }
  },
  'cxp-feed-filter'(button) {
    feedFilter = button.dataset.id;
    document.dispatchEvent(new CustomEvent('hub-rerender', { detail: { reloaded: true } }));
  },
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
