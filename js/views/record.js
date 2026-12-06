// Record: playtest log, decision board, open questions, handoffs (with packet generator), data & export.

import { esc, md, icon, day, stamp, uid, nowIso, localDay, copyText, downloadText, toast } from '../core/util.js';
import { S, commit, getRes, replaceAll, blank } from '../core/store.js';
import { D, activeBuild, getBuild, applies, decisions, issues, onGitHub, dataDiagnostics } from '../core/data.js';
import { url, repoBase } from '../core/gh.js';
import { chip, epiChip, pageHead, ST_LABEL } from '../core/components.js';

/** Ephemeral pre-fill for the next render of #log (from a test card). Deliberately not persisted. */
let logDraft = null;
export function setLogDraft(d) { logDraft = d; }

function linkFor(token) {
  const [kind, id] = String(token).split(':');
  if (kind === 'build' && D.buildById[id]) return `<button class="chip" style="cursor:pointer;background:none" data-act="open-build" data-id="${esc(id)}">${esc(D.short[id])}</button>`;
  if (kind === 'view') return `<a class="chip" href="#${esc(id)}">${esc(id)} →</a>`;
  return '';
}

function decisionCard(d) {
  return `<div class="dcard">
    <div class="row"><b class="mono small" style="color:var(--amber-300)">${esc(d.id)}</b><span class="grow"></span>${epiChip(d.epi)}</div>
    <p>${md(d.t)}</p>
    <div class="row tiny dim">${d.date ? esc(day(d.date)) + ' · ' : ''}${esc(d.src)}${d.custom ? ' · added by you' : ''}</div>
    ${(d.links || []).length ? `<div class="row" style="margin-top:6px">${d.links.map(linkFor).join('')}</div>` : ''}
    ${d.moved ? `<div class="tiny" style="margin-top:6px;color:var(--res-300)">Moved by you ${esc(stamp(d.moved.at))}</div>` : ''}
    ${d.custom ? `<button class="btn sm danger" style="margin-top:8px" data-act="dec-del" data-id="${esc(d.id)}">delete</button>` : ''}
    <select data-move="${esc(d.id)}" style="margin-top:8px"><option value="">Move to…</option>${D.columns.filter((c) => c[0] !== d.col).map((c) => `<option value="${c[0]}">${esc(c[1])}</option>`).join('')}</select>
  </div>`;
}

export function buildPacket(to) {
  const b = activeBuild();
  const live = onGitHub(b);
  const head = b.git?.sha || b.sha;
  const L = [];
  const audience = { claude: 'Claude Code (implementation)', gpt: 'GPT / Codex (independent review — read-only; do not push or merge, per D-196)', gemini: 'Gemini (research and design proposals only — no code edits, no roadmap changes)' }[to];
  L.push(`# Director playtest packet — ${b.name}`);
  L.push(`For: ${audience}`, `Generated: ${stamp(nowIso())} from the Playtest Command Center`, '');
  L.push('## Build');
  L.push(`- Branch: \`${b.branch}\` — ${live ? `${url.branch(b.branch)}` : 'LOCAL ONLY (not pushed; no GitHub page)'}`);
  L.push(`- Head: \`${String(head).slice(0, 10)}\`${live ? ` — ${url.commit(head)}` : ''}`);
  if (b.base) L.push(`- Changes since \`${b.base}\`: ${live ? url.compare(b.base, head) : `git diff ${b.base}..${String(head).slice(0, 7)}`}`);
  if (b.git?.worktree) L.push(`- Folder on the director's PC: \`${b.git.worktree.path}\``);
  L.push(`- Claude's tests: ${b.tests || '—'}`);
  L.push(`- Director verdict: ${S.verdict[b.id] ? `${S.verdict[b.id].value} (${stamp(S.verdict[b.id].at)})` : 'NOT SET — do not treat this build as accepted'}`, '');
  L.push('Only what the director clicked or typed is reported below. “Not tested” means not tested.', '');
  if (to !== 'gemini') {
    const ts = D.tests.filter((t) => applies(t, b.id));
    const g = (s) => ts.filter((t) => getRes(b.id, t.id).status === s);
    L.push(`## Results — ${g('pass').length} pass · ${g('fail').length} fail · ${g('blocked').length} blocked · ${g('pending').length} not tested`);
    [['fail', 'FAIL'], ['blocked', 'BLOCKED'], ['pass', 'PASS']].forEach(([s, n]) => g(s).forEach((t) => { const r = getRes(b.id, t.id); L.push(`- [${n}] ${t.id} ${t.t}${r.note ? ` — “${r.note.replace(/\s+/g, ' ')}”` : ''}`); }));
    const untested = g('pending').filter((t) => t.ck && t.ck[b.id] != null);
    if (untested.length) { L.push('', '### Checklist items not tested'); untested.forEach((t) => L.push(`- ${t.id} ${t.t}`)); }
    const vals = D.changes.filter((x) => x.b === b.id && S.itemVal[x.id] && S.itemVal[x.id].status !== 'unvalidated');
    if (vals.length) { L.push('', '## Changes the director validated or rejected'); vals.forEach((x) => L.push(`- ${S.itemVal[x.id].status.toUpperCase()}: ${x.t}`)); }
  }
  const gptBuild = (S.buildNote[b.id]?.gpt || '').trim();
  const gptItems = D.changes.filter((x) => x.b === b.id && (S.gptNote[x.id] || '').trim());
  if (gptBuild || gptItems.length) {
    L.push('', '## GPT / Codex review notes the director recorded');
    if (gptBuild) L.push(`- Build review: ${gptBuild.replace(/\s+/g, ' ')}`);
    gptItems.forEach((x) => L.push(`- On “${x.t}” (${x.id}): ${S.gptNote[x.id].trim().replace(/\s+/g, ' ')}`));
  }
  const le = S.log.filter((e) => e.build === b.id).sort((x, y) => x.at.localeCompare(y.at));
  L.push('', '## Director log'); le.forEach((e) => L.push(`- ${stamp(e.at)} [${e.type} / ${e.area}${e.test ? ' / ' + e.test : ''}]${e.rating ? ` ${e.rating}/10` : ''} ${e.text.replace(/\s+/g, ' ')}${e.ctx ? ` (${e.ctx})` : ''}`)); if (!le.length) L.push('- (none)');
  const mineIss = issues().filter((i) => !i.seed && i.status === 'open');
  L.push('', '## Director-reported observations'); mineIss.forEach((i) => L.push(`- [${i.kind} / ${i.sev} / ${D.short[i.b] || i.b || 'no build'}] ${i.t}${i.detail ? ': ' + i.detail : ''}`)); if (!mineIss.length) L.push('- (none)');
  const triaged = issues().filter((i) => i.seed && S.issueMeta[i.id]?.status);
  if (triaged.length) { L.push('', '## Seeded observations the director triaged'); triaged.forEach((i) => L.push(`- ${i.id} → ${S.issueMeta[i.id].status} [${i.kind} / ${i.sev} / ${D.short[i.b] || i.b || '—'}]: ${i.t}`)); }
  const moved = decisions().filter((d) => d.moved);
  L.push('', '## Decisions the director changed here'); moved.forEach((d) => L.push(`- ${d.id} → ${d.col} (${stamp(d.moved.at)}): ${d.t}`)); if (!moved.length) L.push('- (none — the registry stands as written)');
  const aw = decisions().filter((d) => d.col === 'awaiting');
  L.push('', '## Still awaiting the director'); aw.forEach((d) => L.push(`- ${d.id}: ${d.t}`));
  if (to === 'gemini') { L.push('', '## Ask', 'Return findings with sources and confidence labels, two or three original options with trade-offs, the smallest playable experiment, and the questions only the director can answer.'); }
  return L.join('\n');
}

function diagnosticsCard() {
  const rows = dataDiagnostics();
  return `<div class="specimen-plate ${rows.length ? 'plate-amber' : 'plate-res'}"><div class="row"><h3 class="grow">Data cross-reference check</h3>${chip(rows.length ? `${rows.length} unresolved` : 'all resolved', rows.length ? 'amber' : 'pass')}</div>
    <p class="small muted" style="margin-top:6px">Read-only. Lists IDs that a data file mentions but no file defines. Nothing is changed; an unresolved decision shows as <span class="chip na">unseeded</span> wherever it is cited.</p>
    ${rows.length ? `<div class="tablewrap" style="margin-top:10px"><table><thead><tr><th>Kind</th><th>ID</th><th>Referenced from</th></tr></thead><tbody>${rows.map((r) => `<tr><td class="small">${esc(r.kind)}</td><td class="mono small">${esc(r.id)}</td><td class="tiny muted">${r.where.map(esc).join('<br>')}</td></tr>`).join('')}</tbody></table></div>` : '<p class="small dim" style="margin-top:8px">Every decision, change and build reference resolves.</p>'}</div>`;
}

export const views = {
  log() {
    const draft = logDraft; logDraft = null;
    const b = (draft?.build && D.buildById[draft.build]) || activeBuild(), f = S.ui.logB;
    const types = ['observation', 'problem', 'works well', 'question', 'idea'];
    const lt = S.ui.logType || 'all', lq = (S.ui.logQ || '').toLowerCase();
    let es = S.log.slice().sort((x, y) => y.at.localeCompare(x.at));
    if (f !== 'all') es = es.filter((e) => e.build === f);
    if (lt !== 'all') es = es.filter((e) => e.type === lt);
    if (lq) es = es.filter((e) => [e.text, e.ctx, e.area, e.test, e.type, D.short[e.build]].join(' ').toLowerCase().includes(lq));
    const promoted = new Set(S.issues.map((i) => i.fromLog).filter(Boolean));
    const quoted = D.builds.filter((x) => ['reviewed', 'played', 'partial'].includes(x.director?.state)).slice().reverse();
    return `<div class="stack">
      ${pageHead('Your words', 'Playtest log', 'Record what you actually observed. Nothing here is pre-filled or generated — every entry is yours, timestamped, and woven into the chronicle.')}
      <div class="grid split-form">
        <form class="specimen-plate form plate-corner sticky-panel" data-form="log"><h3>New entry</h3>${draft?.test ? `<p class="tiny dim">Pre-filled from test ${esc(draft.test)}. Nothing is saved until you add the entry.</p>` : ''}
          <label>Build</label><select name="build">${D.builds.slice().reverse().map((x) => `<option value="${x.id}" ${x.id === b.id ? 'selected' : ''}>${esc(x.name)}</option>`).join('')}</select>
          <label>Area</label><select name="area">${[...D.domainOrder, 'general'].map((d) => `<option ${draft?.area === d ? 'selected' : ''}>${d}</option>`).join('')}</select>
          <label>Linked test (optional)</label><select name="test"><option value="">—</option>${D.tests.filter((t) => applies(t, b.id)).map((t) => `<option value="${t.id}" ${draft?.test === t.id ? 'selected' : ''}>${t.id} · ${esc(t.t.slice(0, 46))}</option>`).join('')}</select>
          <label>Type</label><select name="type">${types.map((t) => `<option>${t}</option>`).join('')}</select>
          <label>Rating 0–10 (optional)</label><input type="number" name="rating" min="0" max="10">
          <label>What happened</label><textarea name="text" required style="min-height:120px" placeholder="What did you see, feel or measure?"></textarea>
          <label>Context (optional)</label><input type="text" name="ctx" placeholder="creature, view, minutes played…">
          <div style="margin-top:12px"><button class="btn pri" type="submit">${icon('log')} Add to log</button></div></form>
        <div class="stack-sm">
          <div class="row"><span class="label-mono">Show</span><select data-ui="logB"><option value="all">All builds</option>${D.builds.slice().reverse().map((x) => `<option value="${x.id}" ${f === x.id ? 'selected' : ''}>${esc(x.name)}</option>`).join('')}</select><select data-ui="logType"><option value="all">All types</option>${types.map((t) => `<option ${lt === t ? 'selected' : ''}>${t}</option>`).join('')}</select><input type="search" data-ui-live="logQ" value="${esc(S.ui.logQ || '')}" placeholder="Search the log…" style="min-width:180px"><span class="grow"></span><span class="tiny dim">${es.length} of ${S.log.length} entries</span></div>
          ${es.map((e) => `<div class="specimen-plate tight"><div class="row"><b>${esc(e.type)}</b>${chip(D.short[e.build] || e.build, 'dir')}${chip(e.area, 'amber')}${e.test ? chip(e.test, 'claude') : ''}${e.rating !== '' && e.rating != null ? chip(e.rating + '/10', 'pass') : ''}<span class="grow"></span><span class="tiny dim">${esc(stamp(e.at))}</span></div>
            <p style="margin-top:8px;white-space:pre-wrap">${esc(e.text)}</p>${e.ctx ? `<div class="tiny dim" style="margin-top:4px">${esc(e.ctx)}</div>` : ''}
            <div class="row" style="margin-top:8px">${['problem', 'observation'].includes(e.type) ? (promoted.has(e.id) ? chip('promoted to observation', 'na') : `<button class="btn sm" data-act="log-promote" data-id="${esc(e.id)}" title="Add this to Observations & readability issues">Promote to observation</button>`) : ''}<button class="btn sm danger" data-act="log-del" data-id="${esc(e.id)}">delete</button></div></div>`).join('') || '<div class="empty">No entries yet. Your first one goes here.</div>'}
          <div class="specimen-plate"><h4>Already recorded in reports (read-only)</h4><p class="tiny dim">Your past verdicts as Claude's reports and the registry quote them. Not entries in this log.</p>
            ${quoted.map((x) => `<div class="lock"><button class="chip" style="cursor:pointer;background:none" data-act="open-build" data-id="${esc(x.id)}">${esc(D.short[x.id])}</button><div class="small muted grow">${md(x.director.text)} <span class="dim">— ${esc(x.director.source)}</span></div></div>`).join('')}</div>
        </div>
      </div></div>`;
  },

  decisions() {
    const all = decisions();
    const ds = all.filter((d) => S.ui.epi === 'all' || d.epi === S.ui.epi);
    return `<div class="stack">
      ${pageHead('Seven states, never blurred', 'Decision board', 'Every card carries an epistemic tag. Moving anything into <b>Confirmed</b> asks you first and stamps the time. Registry decisions cite their source.', `<div class="row"><span class="label-mono">Tag</span><select data-ui="epi"><option value="all">All tags</option>${Object.entries(D.meta.epistemic).map(([k, e]) => `<option value="${k}" ${S.ui.epi === k ? 'selected' : ''}>${esc(e.label)}</option>`).join('')}</select>${repoBase() ? `<a class="btn sm" target="_blank" rel="noopener" href="${esc(url.file(D.meta.repo.registryBranch, D.meta.repo.registryPath))}">${icon('doc')} Registry on GitHub</a>` : ''}</div>`)}
      <div class="board">${D.columns.map(([k, label, hint]) => { const list = ds.filter((d) => d.col === k).sort((a, b) => (b.date || '').localeCompare(a.date || '')); return `<section class="col ${k}"><header><h4>${esc(label)}</h4>${chip(String(list.length))}</header><div class="tiny dim" style="margin-top:4px">${esc(hint)}</div>${list.map(decisionCard).join('')}</section>`; }).join('')}</div>
      <form class="specimen-plate form" data-form="dec"><h3>Add an item</h3><div class="grid g3"><div><label>Question or decision</label><input type="text" name="t" required></div><div><label>Starts in</label><select name="col">${D.columns.filter((c) => c[0] !== 'confirmed').map((c) => `<option value="${c[0]}">${esc(c[1])}</option>`).join('')}</select></div><div><label>Source</label><input type="text" name="src" placeholder="my playtest, today"></div></div><div style="margin-top:12px"><button class="btn pri" type="submit">Add</button></div></form>
    </div>`;
  },

  openq() {
    const ds = decisions();
    const group = (title, cls, list, hint) => `<section class="col ${cls}"><header><h4>${title}</h4>${chip(String(list.length))}</header><div class="tiny dim" style="margin-top:4px">${hint}</div>${list.map(decisionCard).join('') || '<div class="empty" style="margin-top:10px">None.</div>'}</section>`;
    return `<div class="stack">
      ${pageHead('Tracking', 'Open questions', 'Everything unsettled, grouped by theme. Nothing here is decided — answer on the board.', '<a class="btn" href="#decisions">Open the board</a>')}
      <div class="board">
        ${group('Awaiting you', 'awaiting', ds.filter((d) => d.col === 'awaiting'), 'A concrete yes/no or choice.')}
        ${group('Blocked', 'blocked', ds.filter((d) => d.col === 'blocked'), 'Waiting on something else.')}
        ${group('Registry open (“?”)', 'unresolved', ds.filter((d) => d.col === 'unresolved' && !d.grp), 'Current design questions.')}
        ${group('Mechanics &amp; polish', 'unresolved', ds.filter((d) => d.col === 'unresolved' && d.grp === 'mechanics'), 'Depth travel, recovery, reshaping, colours.')}
        ${group('Narrative &amp; beyond', 'unresolved', ds.filter((d) => d.col === 'unresolved' && d.grp === 'narrative'), 'Story, villages, naming, the route.')}
        ${group('Carried from Clean Hits', 'deferred', ds.filter((d) => d.grp === 'history'), 'Questions the work moved past without an answer.')}
      </div></div>`;
  },

  handoffs() {
    const ds = decisions();
    const colOf = (id) => ds.find((d) => d.id === id)?.col;
    return `<div class="stack">
      ${pageHead('Next', 'Handoffs', 'Suggested next steps per lane, derived from the latest handoff entries. Blocked items release when the decision they wait on is Confirmed on your board.')}
      <div class="grid g4">${D.handoffLanes.map(([lane, label, cls]) => `<div class="specimen-plate tight role ${lane}"><div class="row"><span class="chip ${cls}">${esc(label)}</span></div>
        ${D.handoffs.map((h, i) => ({ h, i })).filter(({ h }) => h.to === lane).map(({ h, i }) => { const key = `${lane}-${i}`; const ready = !h.cond || colOf(h.cond) === 'confirmed'; return `<div class="lock">
          <label class="check"><input type="checkbox" data-hd="${key}" ${S.handoffDone[key] ? 'checked' : ''}><span class="sr">done</span></label>
          <div class="grow" style="${S.handoffDone[key] ? 'opacity:.5' : ''}"><b class="small">${esc(h.t)}</b><div class="tiny muted" style="margin-top:3px">${md(h.d)}</div>
            <div class="row" style="margin-top:5px">${h.cond ? (ready ? chip('released', 'pass') : chip('waits on ' + h.cond, 'blocked')) : ''}${h.link ? `<a class="tiny" href="#${esc(h.link)}">open →</a>` : ''}</div></div></div>`; }).join('')}</div>`).join('')}</div>
      <div class="specimen-plate plate-corner"><div class="row"><h3 class="grow">Handoff packet · ${esc(activeBuild().name)}</h3>
        <button class="btn" data-act="packet" data-v="claude">For Claude</button><button class="btn" data-act="packet" data-v="gpt">For GPT / Codex</button><button class="btn" data-act="packet" data-v="gemini">For Gemini</button><button class="btn pri" data-act="copy-packet">${icon('copy')} Copy</button><button class="btn" data-act="dl-packet">${icon('save')} Download .md</button></div>
        <p class="small dim" style="margin-top:6px">Markdown built only from what you entered, with GitHub links when the build is pushed — or an explicit “local only” when it is not.</p>
        <pre class="out" id="packet" style="margin-top:10px">Choose a recipient.</pre></div>
    </div>`;
  },

  data() {
    const r = S.repo || D.meta.repo;
    const files = [['meta.json', 'Project, repository, epistemic tags, eras, roles, constraints'], ['builds.json', 'The build ledger — add a new build here (id, branch, from, lifecycle)'], ['changes.json', 'What Claude implemented per build'], ['tests.json', 'Test library and each build’s checklist order'], ['decisions.json', 'Board columns and items'], ['issues.json', 'Seeded observations'], ['timeline.json', 'Chronicle events'], ['roadmap.json', 'Milestones and item states (drives the tracker)'], ['systems.json', 'Systems atlas'], ['pillars.json', 'Research pillars'], ['domains.json', 'Domain pages'], ['handoffs.json', 'Suggested handoffs'], ['git.json', 'Generated by tools/sync_git.py — do not edit']];
    return `<div class="stack">
      ${pageHead('Persistence', 'Data & export', 'Your marks live in this browser. The project’s facts live in <code>data/*.json</code> — edit those to update the site; no code changes needed.')}
      <div class="grid g2">
        <div class="specimen-plate plate-corner"><h3>Your data</h3><p class="small muted" style="margin-top:6px">Export before clearing browser data or moving to another machine. Imports accept files from this site and from the earlier single-file command center.</p>
          <div class="row" style="margin-top:12px"><button class="btn pri" data-act="export">${icon('save')} Export JSON</button><label class="btn">${icon('data')} Import JSON<input type="file" id="imp" accept="application/json" hidden></label><button class="btn danger" data-act="reset">Reset my data</button></div>
          <div class="tiny dim" style="margin-top:10px">${Object.keys(S.res).reduce((n, b) => n + Object.values(S.res[b]).filter((x) => x.status !== 'pending').length, 0)} test marks · ${S.log.length} log entries · ${Object.keys(S.dec).length} decision moves · ${Object.keys(S.verify).length} verifications</div></div>
        <div class="specimen-plate"><h3>Repository</h3><p class="small muted" style="margin-top:6px">Every GitHub link is built from this. Change it if the repository moves or is renamed.</p>
          <form class="form" data-form="repo"><div class="grid g2"><div><label>Owner</label><input type="text" name="owner" value="${esc(r.owner || '')}"></div><div><label>Name</label><input type="text" name="name" value="${esc(r.name || '')}"></div></div>
          <div class="row" style="margin-top:12px"><button class="btn" type="submit">Save</button>${S.repo ? '<button class="btn ghost" type="button" data-act="repo-reset">Use data/meta.json</button>' : ''}${repoBase() ? `<a class="btn ghost" target="_blank" rel="noopener" href="${esc(repoBase())}">${icon('ext')} Open</a>` : ''}</div></form>
          <p class="tiny dim" style="margin-top:10px">${esc(D.meta.repo.note || '')}</p></div>
      </div>
      ${diagnosticsCard()}
      <div class="specimen-plate"><h3>How to keep this current</h3>
        <ol class="small muted" style="padding-left:18px;line-height:1.9;margin-top:8px">
          <li><b>Git state</b> refreshes itself: <code>Open Command Center.cmd</code> runs <code>tools/sync_git.py --online</code> before serving. Push state, worktree folders and launch paths update automatically.</li>
          <li><b>A new build</b>: add one object to <code>data/builds.json</code> (copy the last one; set <code>id</code>, <code>branch</code>, <code>from</code>, <code>lifecycle</code>) and change <code>"current"</code>. Its git links appear on the next sync.</li>
          <li><b>Its checklist</b>: add tests to <code>data/tests.json</code> with <code>"ck": { "your-build-id": 1 }</code>.</li>
          <li><b>Progress</b>: change item <code>state</code> values in <code>data/roadmap.json</code>; percentages recompute.</li></ol>
        <div class="tablewrap" style="margin-top:10px"><table><thead><tr><th>File</th><th>Holds</th></tr></thead><tbody>${files.map(([f, h]) => `<tr><td class="mono small">data/${f}</td><td class="small muted">${h}</td></tr>`).join('')}</tbody></table></div></div>
    </div>`;
  }
};

export const actions = {
  'log-test'(el) {
    setLogDraft({ build: el.dataset.b, area: el.dataset.area, test: el.dataset.id });
    if (location.hash.slice(1) === 'log') commit(() => {}); else location.hash = 'log';
  },
  'log-promote'(el) {
    const e = S.log.find((x) => x.id === el.dataset.id);
    if (!e || S.issues.some((i) => i.fromLog === e.id)) return;
    const kind = e.area === 'combat' ? 'combat' : e.area === 'locomotion' ? 'movement' : 'readability';
    const domain = D.domainOrder.includes(e.area) ? e.area : D.domainOrder[0];
    const first = e.text.trim().split(/\n/)[0];
    commit((s) => { s.issues.push({ id: uid('o'), fromLog: e.id, kind, domain, sev: e.type === 'problem' ? 'med' : 'low', b: e.build, t: first.length > 90 ? first.slice(0, 87) + '…' : first, detail: e.text.trim().split(/\n/).slice(1).join('\n').trim() || '', src: 'You', status: 'open', at: nowIso() }); });
    toast('Promoted — see Observations');
  },
  'dec-del'(el) { if (confirm(`Delete your item ${el.dataset.id}?`)) commit((s) => { s.customDec = s.customDec.filter((d) => d.id !== el.dataset.id); delete s.dec[el.dataset.id]; }); },
  'dl-packet'() {
    const p = document.getElementById('packet');
    if (!p || !p.dataset.to) return toast('Choose a recipient first');
    downloadText(`playtest-packet-${p.dataset.to}-${activeBuild().id}-${localDay()}.md`, p.textContent);
  },
  'log-del'(el) { if (confirm('Delete this log entry?')) commit((s) => { s.log = s.log.filter((x) => x.id !== el.dataset.id); }); },
  packet(el) { const p = document.getElementById('packet'); if (p) { p.textContent = buildPacket(el.dataset.v); p.dataset.to = el.dataset.v; } },
  async 'copy-packet'() { const p = document.getElementById('packet'); if (p && p.dataset.to) toast((await copyText(p.textContent)) ? 'Packet copied' : 'Select and copy manually'); else toast('Choose a recipient first'); },
  export() {
    const blob = new Blob([JSON.stringify(S, null, 2)], { type: 'application/json' });
    const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(blob), download: `mycoquest-playtest-${localDay()}.json` });
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  },
  reset() { if (confirm('Delete all your marks, logs, verdicts and decision moves in this browser? Export first if unsure.')) { replaceAll(blank()); toast('Reset'); } },
  'repo-reset'() { commit((s) => { s.repo = null; }); }
};

export const forms = {
  log(d) { commit((s) => { s.log.push({ id: uid('l'), at: nowIso(), build: d.build, area: d.area, test: d.test, type: d.type, rating: d.rating, text: d.text, ctx: d.ctx }); }); toast('Logged'); },
  dec(d) {
    commit((s) => {
      const max = s.customDec.reduce((m, x) => Math.max(m, +/^U-(\d+)$/.exec(x.id)?.[1] || 0), 0);
      s.customDec.push({ id: `U-${max + 1}`, col: d.col, t: d.t, src: d.src || 'added by you', date: localDay(), custom: true });
    });
  },
  repo(d) {
    const owner = (d.owner || '').trim(), name = (d.name || '').trim();
    if (!owner || !name) return toast('Owner and name are both required');
    commit((s) => { s.repo = { owner, name }; }); toast('Repository saved');
  }
};

export function importFile(file) {
  const r = new FileReader();
  r.onload = () => {
    try {
      const obj = JSON.parse(r.result);
      if (!obj || ![1, 2].includes(obj.v)) throw new Error('not an export');
      if (confirm('Replace ALL your workspace data with this file?')) { replaceAll(obj); toast('Imported'); }
    } catch { toast('Not a valid export'); }
  };
  r.readAsText(file);
}
