// Release Progression & R&D Matrix (data/roadmap.json) and the Systems Atlas (data/systems.json).
//
// Two numbers are always kept apart:
//   BUILT    — derived from what Claude's reports say exists (item.state), never typed in.
//   VERIFIED — your own checkbox per item, stored in localStorage (S.verify).

import { esc, md, icon, stamp, pct, nowIso } from './core/util.js';
import { S, commit } from './core/store.js';
import { D, decisionById } from './core/data.js';
import { chip, epiChip, pageHead, decisionRefs } from './core/components.js';
import { pathLink } from './core/gh.js';

const STATE_LABEL = { built: 'Built', partial: 'Partly built', 'not-started': 'Not started', blocked: 'Blocked', deferred: 'Deferred' };
const STATE_CLS = { built: 'pass', partial: 'amber', 'not-started': 'pending', blocked: 'fail', deferred: 'historical' };
const MS_CLS = { done: 'done', active: 'live', next: 'amber', planned: 'pending' };
const MS_LABEL = { done: 'Done', active: 'Active', next: 'Next', planned: 'Planned' };

function weight(state) {
  const w = D.roadmap.stateWeights || {};
  return state in w ? w[state] : state === 'built' ? 1 : state === 'partial' ? 0.5 : 0;
}

/** Readiness for a list of items: deferred items are excluded from the denominator. */
export function readiness(items) {
  const counted = items.filter((i) => weight(i.state) !== null);
  const n = counted.length || 1;
  const built = counted.reduce((s, i) => s + weight(i.state), 0) / n;
  const verified = counted.filter((i) => S.verify[i.id]).length / n;
  return {
    built, verified, total: counted.length,
    blocked: items.filter((i) => i.state === 'blocked').length,
    deferred: items.filter((i) => i.state === 'deferred').length,
    notStarted: items.filter((i) => i.state === 'not-started').length
  };
}

function meter(label, v, cls) {
  return `<div class="meter"><div class="lab"><span>${label}</span><span>${pct(v)}</span></div><div class="bar"><i class="${cls}" style="width:${v * 100}%"></i></div></div>`;
}

function readout(r, label) {
  return `<div class="readout" aria-live="polite"><span class="dim">${esc(label)} ▸</span> BUILT <b>${pct(r.built)}</b><span class="sep">·</span>VERIFIED BY YOU <b>${pct(r.verified)}</b><span class="sep">·</span>BLOCKED <b>${r.blocked}</b><span class="sep">·</span>DEFERRED <b>${r.deferred}</b><span class="sep">·</span>ITEMS <b>${r.total}</b></div>`;
}

function buildChips(ids = []) {
  return ids.map((id) => D.buildById[id] ? `<button class="chip" style="cursor:pointer;background:none" data-act="open-build" data-id="${esc(id)}">${esc(D.short[id])}</button>` : '').join('');
}

function milestone(ms) {
  const r = readiness(ms.items);
  const deps = (ms.depends || []).map((d) => chip('after ' + d)).join('');
  const dec = ms.decision ? ms.decision.split(/,\s*/).map((id) => { const d = decisionById(id); return d ? `<span class="chip" title="${esc(d.t)}">${esc(id)}</span>` : chip(id); }).join('') : '';
  return `<article class="specimen-plate ms ${ms.status}">
    <div class="ms-id">${esc(ms.id)}</div>
    <div>
      <div class="row"><h3 class="grow">${esc(ms.name)}</h3>${chip(MS_LABEL[ms.status] || ms.status, MS_CLS[ms.status])}${dec}${deps}</div>
      ${ms.playtest ? `<p class="small muted" style="margin-top:6px">${icon('eye')} ${md(ms.playtest)}</p>` : ''}
      <div class="ms-items">${ms.items.map((it) => {
        const v = S.verify[it.id];
        return `<div class="it">
          <span class="statedot ${it.state}" title="${esc(STATE_LABEL[it.state])}"></span>
          <div><div class="small">${esc(it.t)}</div>
            <div class="row" style="margin-top:4px">${chip(STATE_LABEL[it.state], STATE_CLS[it.state])}${buildChips(it.builds)}${it.note ? `<span class="tiny dim">${md(it.note)}</span>` : ''}</div></div>
          <label class="check" title="${v ? 'Verified by you ' + esc(stamp(v.at)) : 'Tick only after you have checked it in play'}"><input type="checkbox" data-verify="${esc(it.id)}" ${v ? 'checked' : ''} ${it.state === 'not-started' || it.state === 'deferred' ? 'disabled' : ''}> verified</label>
        </div>`;
      }).join('')}</div>
    </div>
    <div class="stack-sm">
      ${meter('Built (Claude-reported)', r.built, 'h')}
      ${meter('Verified by you', r.verified, 'p')}
      <div class="tiny dim">${r.total} items · ${r.notStarted} not started${r.blocked ? ` · ${r.blocked} blocked` : ''}${r.deferred ? ` · ${r.deferred} deferred` : ''}</div>
      ${ms.builds?.length ? `<div class="row" style="gap:5px">${buildChips(ms.builds.slice(-4))}${ms.builds.length > 4 ? `<span class="tiny dim">+${ms.builds.length - 4}</span>` : ''}</div>` : ''}
    </div>
  </article>`;
}

export const views = {
  tracker() {
    const tracks = D.roadmap.tracks || [];
    const track = tracks.find((t) => t.id === S.ui.track) || tracks[0];
    if (!track) return '<div class="empty">data/roadmap.json has no tracks.</div>';
    const f = S.ui.msF;
    const shown = track.milestones.filter((m) => f === 'all' || m.status === f);
    const all = track.milestones.flatMap((m) => m.items);
    const r = readiness(all);
    const gate = D.roadmap.gate || { criteria: [] };
    const gv = gate.criteria.filter((c) => S.verify['gate-' + c[0]]).length;
    return `<div class="stack">
      ${pageHead('Progress', 'Release progression & R&D matrix', 'What Claude reports as built is measured separately from what you have verified in play. Completion is computed from item states in <code>data/roadmap.json</code> — never typed in.')}
      <div class="specimen-plate plate-corner living-breath">
        <div class="row"><div class="tabs">${tracks.map((t) => `<button class="${t.id === track.id ? 'on' : ''}" data-act="ui" data-k="track" data-v="${t.id}">${esc(t.name)}</button>`).join('')}</div><span class="grow"></span>${epiChip(track.epi)}${track.decision ? chip(track.decision) : ''}</div>
        <p class="small muted" style="margin-top:10px">${md(track.note || '')}</p>
        <div style="margin-top:12px">${readout(r, track.name.toUpperCase())}</div>
        <div class="grid g2" style="margin-top:12px">${meter('Built (Claude-reported)', r.built, 'h')}${meter('Verified by you', r.verified, 'p')}</div>
      </div>
      <div class="tabs">${['all', 'done', 'active', 'next', 'planned'].map((k) => `<button class="${f === k ? 'on' : ''}" data-act="ui" data-k="msF" data-v="${k}">${k === 'all' ? 'All milestones' : MS_LABEL[k]}</button>`).join('')}</div>
      ${shown.map(milestone).join('') || '<div class="empty">No milestones with that status.</div>'}

      <div class="specimen-plate"><div class="row"><h3 class="grow">Core Mechanics Quality Gate</h3>${chip('D-413', 'approved')}<span class="readout">VERIFIED BY YOU <b>${gv}</b> / ${gate.criteria.length}</span></div>
        <p class="small muted" style="margin-top:6px">${md(gate._doc || '')} <b>Verified</b> needs technical evidence <i>and</i> your gameplay judgement.</p>
        <div class="gate-grid" style="margin-top:12px">${gate.criteria.map(([n, t, st, stage]) => {
          const cls = st === 'Not implemented' ? 'pending' : st.startsWith('Implemented') ? 'claude' : 'amber';
          const v = S.verify['gate-' + n];
          return `<div class="gate-cell"><div class="row top"><span class="no">${n}</span><span class="small grow">${esc(t)}</span></div>
            <div class="row" style="margin-top:8px">${chip(st, cls)}${chip('stage ' + stage)}<span class="grow"></span><label class="check"><input type="checkbox" data-verify="gate-${n}" ${v ? 'checked' : ''}> verified</label></div></div>`;
        }).join('')}</div></div>
    </div>`;
  },

  systems() {
    const layers = [['adventure', 'Adventure'], ['laboratory', 'Laboratory'], ['shared', 'Shared engine'], ['tooling', 'Tooling']];
    const SCLS = { operational: 'pass', prototype: 'claude', frozen: 'historical', direction: 'open', 'not-started': 'pending' };
    const sf = S.ui.sysF || 'all';
    return `<div class="stack">
      ${pageHead('Progress', 'Systems atlas', 'Every game system in the Godot project: what exists in code today, where it lives, which decisions govern it, and its main risk. Paths open on GitHub at the newest pushed branch.')}
      <div class="tabs">${[['all', 'All']].concat(Object.keys(SCLS).map((k) => [k, k.replace('-', ' ')])).map(([k, l]) => `<button class="${sf === k ? 'on' : ''}" data-act="ui" data-k="sysF" data-v="${k}">${esc(l)} · ${D.systems.filter((s) => k === 'all' || s.status === k).length}</button>`).join('')}</div>
      ${layers.map(([k, label]) => {
        const list = D.systems.filter((s) => s.layer === k && (sf === 'all' || s.status === sf));
        if (!list.length) return '';
        return `<section><div class="section-title"><h3>${label}</h3><span class="tiny dim">${list.length} systems</span></div><div class="grid g2">${list.map((s) => `
          <article class="specimen-plate tight">
            <div class="row"><h4 class="grow">${esc(s.name)}</h4>${chip(s.status.replace('-', ' '), SCLS[s.status])}${epiChip(s.epi)}</div>
            <p class="small muted" style="margin-top:6px">${md(s.summary)}</p>
            ${s.paths?.length ? `<div class="gitline" style="margin-top:8px">${s.paths.map(pathLink).join('<span class="dim">·</span>')}</div>` : ''}
            <div class="row" style="margin-top:8px">${s.since && D.buildById[s.since] ? `<span class="tiny dim">since</span>${buildChips([s.since])}` : ''}${(s.gate || []).map((g) => chip('gate ' + g)).join('')}</div>
            ${s.risk ? `<div class="ev" style="margin-bottom:0">${md(s.risk)}</div>` : ''}
            <details style="margin-top:6px"><summary class="tiny">Governing decisions (${s.decisions.length})</summary>${decisionRefs(s.decisions)}</details>
          </article>`).join('')}</div></section>`;
      }).join('')}
    </div>`;
  }
};

export const actions = {};
export const changes = {
  verify(el) { commit((s) => { if (el.checked) s.verify[el.dataset.verify] = { at: nowIso() }; else delete s.verify[el.dataset.verify]; }); }
};
