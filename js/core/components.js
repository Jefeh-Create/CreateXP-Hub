// Reusable fragments. Every component returns an HTML string; behaviour is wired by data-act attributes in app.js.

import { esc, md, icon, day, stamp } from './util.js';
import { S, getRes } from './store.js';
import { D, applies, getBuild, decisionById, onGitHub } from './data.js';
import { buildLinks, gitChip, docLink, ghA, url, localOnly } from './gh.js';

export const chip = (txt, cls = '', title = '') => `<span class="chip ${cls}"${title ? ` title="${esc(title)}"` : ''}>${esc(txt)}</span>`;

export function epiChip(k) {
  const e = D.meta.epistemic?.[k];
  return e ? `<span class="chip ${e.cls}" title="${esc(e.def)}">${esc(e.glyph)} ${esc(e.label)}</span>` : '';
}
export function lifeChip(b) {
  const l = D.meta.lifecycle?.[b.lifecycle];
  if (!l) return '';
  return b.lifecycle === 'in-progress'
    ? `<span class="chip live"><span class="pulse"></span> ${esc(l.label)}</span>`
    : `<span class="chip ${l.cls}">${esc(l.label)}</span>`;
}
const DIR_STATE = { reviewed: ['Director reviewed', 'done'], partial: ['Partly recorded', 'await'], pending: ['Awaiting you', 'await'], none: ['No director record', 'na'], played: ['Played', 'done'] };
export function directorChip(b) {
  const v = S.verdict[b.id];
  if (v) return `<span class="chip dir" title="Set by you ${esc(stamp(v.at))}">${icon('eye')} You: ${esc(v.value)}</span>`;
  const m = DIR_STATE[b.director?.state] || DIR_STATE.none;
  return `<span class="chip ${m[1]}" title="${esc(b.director?.source || '')}">${esc(m[0])}</span>`;
}

export const ST = ['pending', 'pass', 'fail', 'blocked'];
export const ST_LABEL = { pending: 'Pending', pass: 'Pass', fail: 'Fail', blocked: 'Blocked', na: 'N/A' };

export function counts(bid, filter) {
  const ts = D.tests.filter((t) => applies(t, bid) && (!filter || filter(t)));
  const c = { pass: 0, fail: 0, blocked: 0, pending: 0, total: ts.length };
  ts.forEach((t) => { c[getRes(bid, t.id).status]++; });
  return c;
}
export function bar(c) {
  const p = c.total || 1;
  return `<div class="bar" title="${c.pass} pass · ${c.fail} fail · ${c.blocked} blocked · ${c.pending} pending"><i class="p" style="width:${(c.pass / p) * 100}%"></i><i class="f" style="width:${(c.fail / p) * 100}%"></i><i class="b" style="width:${(c.blocked / p) * 100}%"></i></div>`;
}

export function disclaimer() {
  return `<div class="banner">${icon('lock')}<div>Nothing here is approved, accepted or <b>personally playtested</b> until you mark it. Blue “Claude evidence” is automated or read from code — never your verification.</div></div>`;
}

export function testCard(t, bid, { open = false } = {}) {
  const r = getRes(bid, t.id);
  const order = t.ck && t.ck[bid] != null ? `<span class="idx">${String(t.ck[bid]).padStart(2, '0')}</span> ` : '';
  return `<article class="tcard s-${r.status}" id="t-${esc(t.id)}">
    <div class="row top"><h4 class="grow">${order}${esc(t.t)}</h4>${chip(ST_LABEL[r.status], r.status)}</div>
    <div class="meta">${chip(t.id)}${chip(t.d, 'amber')}${t.reg ? chip('regression', 'claude') : ''}${(t.c || []).map((c) => chip(c)).join('')}</div>
    <details${open ? ' open' : ''}><summary>Steps · expected · evidence</summary>
      <ol>${t.steps.map((s) => `<li>${md(s)}</li>`).join('')}</ol>
      <div class="exp"><span class="eyebrow">Expected</span><br>${md(t.exp)}</div>
      <div class="ev"><span class="eyebrow" style="color:var(--hyph-300)">Claude evidence — not your verification</span><br>${md(t.ev)}</div>
    </details>
    <div class="row" style="margin-top:10px"><div class="seg" role="group" aria-label="Your result">${ST.map((s) => `<button class="${r.status === s ? 'on-' + s : ''}" data-act="status" data-b="${esc(bid)}" data-id="${esc(t.id)}" data-v="${s}">${ST_LABEL[s]}</button>`).join('')}</div>
      <span class="tiny dim">${r.at ? `Marked by you ${esc(stamp(r.at))}` : 'Not tested by you yet'}</span></div>
    <div class="row" style="margin-top:6px"><button class="btn sm ghost" data-act="log-test" data-b="${esc(bid)}" data-id="${esc(t.id)}" data-area="${esc(t.d)}" title="Open the playtest log with this build, area and test filled in">${icon('log')} Log finding</button></div>
    <textarea data-note="${esc(bid)}|${esc(t.id)}" placeholder="What did you actually see? Saved as you type.">${esc(r.note)}</textarea>
  </article>`;
}

export function launchLine(b) {
  const wt = b.git?.worktree;
  if (wt && wt.launchers?.length) {
    const prefer = wt.launchers.find((l) => (b.kind === 'lab' ? /Creator/ : /Play\.cmd$/).test(l)) || wt.launchers[0];
    const full = `${wt.path}/${prefer}`.replace(/\//g, '\\');
    return `<div class="copyline">${icon('play')}<span title="${esc(full)}">${esc(full)}</span><button class="btn sm ghost" data-act="copy" data-v="${esc(full)}" title="Copy path">${icon('copy')}</button></div>`;
  }
  if (b.launch) {
    // Notes such as "(no worktree — …)" are explanations, not something a person can run.
    const runnable = !b.launch.trim().startsWith('(') && /[\\/]|\.(cmd|bat|exe)$/i.test(b.launch);
    if (!runnable) return `<div class="tiny dim launch-note">${icon('laptop')} ${esc(b.launch)}</div>`;
    return `<div class="copyline">${icon('play')}<span>${esc(b.launch)}</span></div>`;
  }
  return `<div class="tiny dim">No folder on this PC holds this branch.</div>`;
}

export function buildCard(b, { current = false } = {}) {
  return `<article class="bcard${current ? ' cur' : ''}" id="b-${esc(b.id)}">
    <div>
      <div class="row"><span class="eyebrow">${esc(day(b.date))} · ${esc(D.short[b.id])}</span>${lifeChip(b)}${gitChip(b)}${directorChip(b)}</div>
      <div class="t" style="margin-top:6px">${esc(b.name)}</div>
      <p class="small muted" style="margin-top:4px">${md(b.summary)}</p>
      <div style="margin-top:8px">${buildLinks(b)}</div>
    </div>
    <div class="stack-sm" style="text-align:right;min-width:150px">
      <button class="btn sm" data-act="open-build" data-id="${esc(b.id)}">${icon('dossier')} Dossier</button>
      ${b.report ? `<div class="tiny">${docLink(b.report, b.reportRef || b.branch, 'Report')}</div>` : ''}
      <div class="tiny dim">${esc(b.tests || '')}</div>
    </div>
  </article>`;
}

export function changeCard(x) {
  const v = S.itemVal[x.id] || { status: 'unvalidated' };
  const b = getBuild(x.b);
  const covered = D.tests.filter((t) => (t.cov || []).includes(x.id));
  const passed = covered.filter((t) => getRes(S.active || D.currentId, t.id).status === 'pass').length;
  const vChip = v.status === 'validated' ? chip('Validated by you', 'pass') : v.status === 'rejected' ? chip('Rejected by you', 'fail') : chip('Not validated', 'pending');
  const sha = x.sha ? `<div class="gitline" style="margin-top:8px">${icon('commit')} ${onGitHub(b) ? ghA(url.commit(x.sha), x.sha, { title: 'Commit on GitHub' }) : localOnly(x.sha)}</div>` : '';
  return `<div class="specimen-plate tight">
    <div class="row"><b class="grow">${esc(x.t)}</b>${chip(x.area, 'amber')}${chip(x.id)}</div>
    <div class="grid g3" style="margin-top:10px">
      <div class="lane claude"><span class="chip claude">Claude implemented</span><p class="small muted" style="margin-top:7px">${md(x.ev)}</p>${sha}</div>
      <div class="lane gpt"><span class="chip gpt">GPT / Codex reviewed</span>${b?.review ? `<p class="small muted" style="margin-top:7px">${md(b.review.text)} <span class="dim">— ${esc(b.review.source)}</span></p>` : ''}
        <textarea data-gptitem="${esc(x.id)}" placeholder="${b?.review ? 'Add what GPT said about this change…' : 'No review recorded. Type what GPT/Codex said.'}">${esc(S.gptNote[x.id] || '')}</textarea></div>
      <div class="lane dir"><span class="chip dir">You</span><div style="margin:8px 0">${vChip}</div>
        <div class="row"><button class="btn sm" data-act="itemval" data-id="${esc(x.id)}" data-v="validated">Validate</button><button class="btn sm danger" data-act="itemval" data-id="${esc(x.id)}" data-v="rejected">Reject</button><button class="btn sm ghost" data-act="itemval" data-id="${esc(x.id)}" data-v="unvalidated">Reset</button></div>
        <div class="tiny dim" style="margin-top:6px">${covered.length ? `${passed}/${covered.length} linked tests passed by you (${covered.map((t) => `<button class="linkbtn" data-act="goto-test" data-v="tests" data-id="${esc(t.id)}" title="Jump to this test">${esc(t.id)}</button>`).join(', ')})` : 'No linked test.'}${v.at ? ` · marked ${esc(stamp(v.at))}` : ''}</div></div>
    </div></div>`;
}

export function decisionRefs(ids) {
  return ids.map((id) => {
    const d = decisionById(id);
    if (!d) return `<div class="lock unseeded"><span class="mono tiny" style="min-width:78px;color:var(--parchment-500)">${esc(id)}</span><div class="small dim grow">Referenced here, but not in <code>data/decisions.json</code>.</div>${chip('unseeded', 'na', 'No record for this ID in the decision registry data')}</div>`;
    return `<div class="lock"><span class="mono tiny" style="min-width:78px;color:var(--amber-300)">${esc(d.id)}</span><div class="small muted grow">${md(d.t)}</div>${epiChip(d.epi)}</div>`;
  }).join('');
}

export function pageHead(eyebrow, title, lede, right = '') {
  return `<div class="pagehead"><div><div class="eyebrow">${eyebrow}</div><h2 style="margin-top:6px">${title}</h2>${lede ? `<p>${lede}</p>` : ''}</div>${right ? `<div>${right}</div>` : ''}</div>`;
}
