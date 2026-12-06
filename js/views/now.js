// "This build" views: command center, dossier, checklist, tests, regression, observations.

import { esc, md, icon, day, stamp, webSvg, uid, nowIso } from '../core/util.js';
import { S, commit, getRes, setRes } from '../core/store.js';
import { D, activeBuild, getBuild, applies, decisions, issues, newestPushed, onGitHub } from '../core/data.js';
import { buildLinks, gitChip, ghA, url, docLink } from '../core/gh.js';
import { chip, epiChip, lifeChip, directorChip, counts, bar, disclaimer, testCard, launchLine, changeCard, pageHead, ST, ST_LABEL } from '../core/components.js';

/** Lineage from the oldest ancestor down to b. */
function ancestry(b, max = 9) {
  const chain = [];
  let cur = b;
  while (cur && chain.length < max) { chain.unshift(cur); cur = cur.from ? D.buildById[cur.from] : null; }
  return chain;
}

function journey(b) {
  const chain = ancestry(b);
  return `<div class="journey" aria-label="Lineage of this build">${chain.map((x, i) => `${i ? '<span class="ln"></span>' : ''}<button class="jn ${x.id === b.id ? 'cur' : ''} ${onGitHub(x) ? '' : 'lp'}" data-act="set-build" data-id="${esc(x.id)}" title="${esc(x.name)}${onGitHub(x) ? '' : ' — local only'}"><i></i>${esc(D.short[x.id])}</button>`).join('')}</div>`;
}

function nowColumn(title, cls, list, empty) {
  return `<div class="specimen-plate tight ${cls}"><div class="eyebrow">${title}</div>
    ${list.length ? list.map((b) => `<div style="margin-top:10px"><div class="row"><a href="#build" data-act="open-build" data-id="${esc(b.id)}"><b>${esc(b.name)}</b></a>${gitChip(b)}</div>
      <div class="tiny dim" style="margin-top:2px">${esc(day(b.date))} · ${esc(b.tests || '')}</div></div>`).join('') : `<p class="small dim" style="margin-top:10px">${empty}</p>`}</div>`;
}

export const views = {
  overview() {
    const b = activeBuild();
    const era = D.meta.eras.find((e) => e.id === b.era);
    const ck = counts(b.id, (t) => t.ck && t.ck[b.id] != null);
    const decs = decisions();
    const awaiting = decs.filter((d) => d.col === 'awaiting');
    const building = D.builds.filter((x) => x.lifecycle === 'in-progress');
    const waiting = D.builds.filter((x) => x.lifecycle === 'awaiting-playtest' || x.lifecycle === 'awaiting-review');
    const pushed = newestPushed();
    const unpushed = D.builds.filter((x) => x.git && x.git.state === 'local-only');
    const next = D.tests.filter((t) => t.ck && t.ck[b.id] != null && getRes(b.id, t.id).status === 'pending').sort((x, y) => x.ck[b.id] - y.ck[b.id]).slice(0, 6);
    const openIss = issues().filter((i) => i.status === 'open');
    return `<div class="stack">
      <section class="hero living-breath">${webSvg()}
        <div class="row"><span class="eyebrow res">Active build · ${esc(era?.name || '')}</span>${lifeChip(b)}${gitChip(b)}</div>
        <h1 style="margin-top:12px">${esc(b.name)}</h1>
        <div class="tag">${esc(D.meta.tagline)}</div>
        <p class="lede">${md(b.summary)}</p>
        <div style="margin-top:14px">${buildLinks(b)}</div>
        ${journey(b)}
      </section>

      <div class="grid g3">
        ${nowColumn('Being built now', 'plate-res', building, 'Nothing in progress.')}
        ${nowColumn('Built · awaiting your playtest', 'plate-amber', waiting, 'Nothing waiting on you.')}
        <div class="specimen-plate tight"><div class="eyebrow">Newest on GitHub</div>
          ${pushed ? `<div style="margin-top:10px"><a href="#build" data-act="open-build" data-id="${esc(pushed.id)}"><b>${esc(pushed.name)}</b></a><div class="tiny dim">${esc(day(pushed.date))}</div><div style="margin-top:8px">${buildLinks(pushed)}</div></div>` : '<p class="small dim">Run the sync to see push state.</p>'}
          <div class="tiny dim" style="margin-top:10px">${unpushed.length} curated build${unpushed.length === 1 ? '' : 's'} exist only on this PC. ${ghA(url.branches(), 'All branches')}</div></div>
      </div>

      <div class="grid g4">
        <div class="specimen-plate kpi"><span class="eyebrow">Your checklist · ${esc(D.short[b.id])}</span><div class="stat">${ck.total - ck.pending}<small> / ${ck.total}</small></div><div style="margin-top:10px">${bar(ck)}</div></div>
        <div class="specimen-plate kpi"><span class="eyebrow">Awaiting your decision</span><div class="stat">${awaiting.length}</div><a class="tiny" href="#decisions">Open the board →</a></div>
        <div class="specimen-plate kpi"><span class="eyebrow">Local-only builds</span><div class="stat">${unpushed.length}</div><a class="tiny" href="#branches">Branch map →</a></div>
        <div class="specimen-plate kpi"><span class="eyebrow">Open observations</span><div class="stat">${openIss.length}</div><a class="tiny" href="#observations">Review →</a></div>
      </div>

      <div class="grid g2">
        <div class="specimen-plate plate-corner"><h3>Next manual review</h3>
          <div style="margin:10px 0">${launchLine(b)}</div>
          ${next.length ? `<ol style="padding-left:20px;margin:8px 0">${next.map((t) => `<li style="margin:4px 0"><span class="idx">${String(t.ck[b.id]).padStart(2, '0')}</span> <a href="#checklist" data-act="goto-test" data-v="checklist" data-id="${esc(t.id)}">${esc(t.t)}</a> <span class="dim tiny">${esc(t.id)}</span></li>`).join('')}</ol>
          <a class="btn pri" href="#checklist">${icon('checklist')} Start the checklist</a>` : `<p class="small dim">${ck.total ? 'Every checklist item has your result.' : 'No checklist for this build — pick one awaiting playtest.'}</p>`}
        </div>
        <div class="specimen-plate"><h3>Not done on this build</h3>
          <ul style="padding-left:18px;margin:10px 0 0">${(b.notDone || ['Nothing recorded.']).map((n) => `<li class="small muted" style="margin:4px 0">${md(n)}</li>`).join('')}</ul>
          ${b.open?.length ? `<div class="eyebrow" style="margin-top:14px">Known open</div><ul style="padding-left:18px;margin:6px 0 0">${b.open.map((n) => `<li class="small muted" style="margin:4px 0">${md(n)}</li>`).join('')}</ul>` : ''}
          <div class="rule"></div><div class="small"><span class="eyebrow">Director record</span> ${directorChip(b)}<p class="small muted" style="margin-top:6px">${md(b.director?.text || '—')} <span class="dim">— ${esc(b.director?.source || '')}</span></p></div>
        </div>
      </div>
      ${disclaimer()}
    </div>`;
  },

  build() {
    const b = activeBuild();
    const prev = b.from ? D.buildById[b.from] : null;
    const nextB = D.builds.find((x) => x.from === b.id);
    const ch = D.changes.filter((x) => x.b === b.id);
    const v = S.verdict[b.id];
    const note = S.buildNote[b.id] || {};
    const rows = [['Date', esc(day(b.date))], ['Kind', esc(b.kind)], ['Tests', esc(b.tests || '—')], ['Performance', esc(b.perf || '—')], ['Saves', esc(b.saves || '—')]];
    return `<div class="stack">
      ${pageHead(`Build dossier · ${esc(D.short[b.id])}`, esc(b.name), md(b.summary), `<div class="row">${lifeChip(b)}${epiChip(b.epi)}${gitChip(b)}</div>`)}
      <div class="grid g2">
        <div class="specimen-plate plate-corner"><div class="eyebrow">Git & launch</div>
          <div style="margin-top:10px">${buildLinks(b)}</div>
          <div style="margin-top:10px">${launchLine(b)}</div>
          ${b.report ? `<div class="small" style="margin-top:10px">${icon('doc')} ${docLink(b.report, b.reportRef || b.branch, 'Build report')}</div>` : ''}
          ${b.git ? `<p class="tiny dim" style="margin-top:10px">Head: “${esc(b.git.subject)}” · ${esc(stamp(b.git.date))}</p>` : ''}
          <div class="row" style="margin-top:12px">${prev ? `<button class="btn sm" data-act="set-build" data-id="${esc(prev.id)}">← ${esc(D.short[prev.id])}</button>` : ''}${nextB ? `<button class="btn sm" data-act="set-build" data-id="${esc(nextB.id)}">${esc(D.short[nextB.id])} →</button>` : ''}<a class="btn sm ghost" href="#ledger">${icon('ledger')} All builds</a></div>
        </div>
        <div class="specimen-plate"><table><tbody>${rows.map(([k, val]) => `<tr><th style="width:130px">${k}</th><td>${val}</td></tr>`).join('')}</tbody></table></div>
      </div>
      <div class="grid g3">
        <div class="lane claude"><span class="chip claude">Claude built</span><p class="small muted" style="margin-top:8px">${ch.length} recorded change${ch.length === 1 ? '' : 's'} below. ${esc(b.tests || '')}</p></div>
        <div class="lane gpt"><span class="chip gpt">GPT / Codex review</span><p class="small muted" style="margin-top:8px">${b.review ? `${md(b.review.text)} <span class="dim">— ${esc(b.review.source)}</span>` : 'No review recorded in the files read.'}</p>
          <textarea data-buildnote="${esc(b.id)}|gpt" placeholder="Record a review: who, when, verdict…">${esc(note.gpt || '')}</textarea></div>
        <div class="lane dir"><span class="chip dir">Director</span><p class="small muted" style="margin-top:8px">${md(b.director?.text || '—')} <span class="dim">— ${esc(b.director?.source || '')}</span></p>
          <label class="tiny dim" style="display:block;margin-top:10px">Your verdict (asks to confirm)</label>
          <select data-verdict="${esc(b.id)}"><option value="">Not set</option>${['Accepted', 'Accepted with conditions', 'Needs another pass', 'Rejected'].map((o) => `<option ${v?.value === o ? 'selected' : ''}>${o}</option>`).join('')}</select>
          ${v ? `<div class="tiny dim" style="margin-top:4px">Set by you ${esc(stamp(v.at))}</div>` : ''}</div>
      </div>
      <div><div class="section-title"><span class="num">1</span><h3>What changed in this build</h3></div>
        <div class="stack-sm">${ch.map(changeCard).join('') || '<div class="empty">No itemised changes for this build — see its report or the compare link.</div>'}</div></div>
      ${(b.notDone?.length || b.open?.length) ? `<div class="grid g2"><div class="specimen-plate"><h4>Not done</h4><ul style="padding-left:18px">${(b.notDone || []).map((n) => `<li class="small muted">${md(n)}</li>`).join('')}</ul></div>
        <div class="specimen-plate"><h4>Known open</h4><ul style="padding-left:18px">${(b.open || ['—']).map((n) => `<li class="small muted">${md(n)}</li>`).join('')}</ul></div></div>` : ''}
    </div>`;
  },

  checklist() {
    const b = activeBuild();
    const all = D.tests.filter((t) => t.ck && t.ck[b.id] != null).sort((x, y) => x.ck[b.id] - y.ck[b.id]);
    const c = counts(b.id, (t) => t.ck && t.ck[b.id] != null);
    const pendingOnly = !!S.ui.ckPendingOnly;
    const firstPending = all.find((t) => getRes(b.id, t.id).status === 'pending');
    const ts = pendingOnly ? all.filter((t) => getRes(b.id, t.id).status === 'pending') : all;
    const withLists = D.builds.filter((x) => D.tests.some((t) => t.ck && t.ck[x.id] != null) && x.id !== b.id).slice(-5).reverse();
    return `<div class="stack">
      ${pageHead(`Run sheet · ${esc(b.name)}`, 'Director Checklist', 'Play in this order. Mark an item only after you have actually done it — everything stays Pending until you click.', `<div style="min-width:240px">${bar(c)}<div class="tiny dim" style="margin-top:6px">${c.total - c.pending} of ${c.total} marked · ${c.pass} pass · ${c.fail} fail</div></div>`)}
      <div class="specimen-plate tight">${launchLine(b)}</div>
      ${disclaimer()}
      ${all.length ? `<div class="specimen-plate tight"><div class="row"><label class="check"><input type="checkbox" data-ui-check="ckPendingOnly" ${pendingOnly ? 'checked' : ''}> Pending only (${c.pending})</label><span class="grow"></span>${firstPending ? `<button class="btn sm" data-act="goto-test" data-v="checklist" data-id="${esc(firstPending.id)}">${icon('checklist')} Next pending (${esc(firstPending.id)})</button>` : '<span class="tiny dim">Every item has your result.</span>'}</div></div>` : ''}
      ${ts.length ? ts.map((t) => testCard(t, b.id)).join('') : all.length ? '<div class="empty">Nothing pending — every item has your result. Untick “Pending only” to review them.</div>' : `<div class="empty">No checklist for ${esc(b.name)}.<br>Builds with one: ${withLists.map((x) => `<button class="btn sm" data-act="set-build" data-id="${esc(x.id)}">${esc(D.short[x.id])}</button>`).join(' ')}</div>`}
      ${all.length ? `<div class="specimen-plate"><h3>When you finish</h3><div class="row" style="margin-top:10px"><a class="btn pri" href="#log">${icon('log')} Add to the playtest log</a><a class="btn" href="#handoffs">${icon('handoff')} Build a handoff packet</a></div></div>` : ''}
    </div>`;
  },

  tests() {
    const b = activeBuild(), u = S.ui;
    let ts = D.tests.filter((t) => applies(t, b.id));
    if (u.testD !== 'all') ts = ts.filter((t) => t.d === u.testD);
    if (u.testS !== 'all') ts = ts.filter((t) => getRes(b.id, t.id).status === u.testS);
    if (u.testQ) { const q = u.testQ.toLowerCase(); ts = ts.filter((t) => (t.id + t.t + t.exp + t.steps.join(' ')).toLowerCase().includes(q)); }
    const doms = ['all', ...D.domainOrder, 'general'];
    return `<div class="stack">
      ${pageHead(esc(b.name), 'Test steps & expected behaviour', 'Every test applicable to this build, with steps, what should happen, and Claude’s evidence. Pass / fail / pending is yours alone.')}
      <div class="specimen-plate tight"><div class="row">
        <select data-ui="testD">${doms.map((d) => `<option value="${d}" ${u.testD === d ? 'selected' : ''}>${d === 'all' ? 'All domains' : d}</option>`).join('')}</select>
        <select data-ui="testS">${['all', ...ST].map((s) => `<option value="${s}" ${u.testS === s ? 'selected' : ''}>${s === 'all' ? 'Any status' : ST_LABEL[s]}</option>`).join('')}</select>
        <input type="search" data-ui-live="testQ" value="${esc(u.testQ)}" placeholder="Filter tests…" style="min-width:220px">
        ${(u.testD !== 'all' || u.testS !== 'all' || u.testQ) ? '<button class="btn sm ghost" data-act="clear-test-filters">Clear filters</button>' : ''}
        <span class="grow"></span><span class="tiny dim">${ts.length} shown</span></div></div>
      ${ts.map((t) => testCard(t, b.id)).join('') || '<div class="empty">No tests match.</div>'}
    </div>`;
  },

  regression() {
    const b = activeBuild(), prev = b.from ? D.buildById[b.from] : null;
    const ts = D.tests.filter((t) => applies(t, b.id) && t.reg);
    const rows = ts.map((t) => {
      const cur = getRes(b.id, t.id).status, was = prev && applies(t, prev.id) ? getRes(prev.id, t.id).status : null;
      const flag = was === 'pass' && cur === 'fail' ? chip('REGRESSION', 'fail') : was === 'fail' && cur === 'pass' ? chip('recovered', 'pass') : '';
      return `<tr><td class="mono tiny">${esc(t.id)}</td><td>${esc(t.t)}</td><td>${was ? chip(ST_LABEL[was], was) : '<span class="dim">—</span>'}</td><td>${chip(ST_LABEL[cur], cur)}</td><td>${flag}</td></tr>`;
    }).join('');
    return `<div class="stack">
      ${pageHead(`${esc(b.name)}${prev ? ' vs ' + esc(prev.name) : ''}`, 'Regression checks', 'What worked or was approved before and must still hold: adventure saves untouched by the lab, dodge-to-sprint, old creations loading. A pass → fail between builds is flagged from your own marks.')}
      <div class="specimen-plate tablewrap"><table><thead><tr><th>ID</th><th>Check</th><th>${prev ? esc(D.short[prev.id]) : 'Previous'}</th><th>${esc(D.short[b.id])}</th><th></th></tr></thead><tbody>${rows || '<tr><td colspan="5" class="dim">No regression checks apply.</td></tr>'}</tbody></table></div>
      ${ts.map((t) => testCard(t, b.id)).join('')}
    </div>`;
  },

  observations() {
    const tab = S.ui.obsTab;
    const all = issues();
    const list = all.filter((i) => tab === 'all' || i.kind === tab).sort((a, b) => (a.status === 'open' ? 0 : 1) - (b.status === 'open' ? 0 : 1) || ({ high: 0, med: 1, low: 2, info: 3 }[a.sev] - { high: 0, med: 1, low: 2, info: 3 }[b.sev]));
    const tabs = [['all', 'All'], ['movement', 'Movement'], ['combat', 'Combat'], ['readability', 'Readability']];
    return `<div class="stack">
      ${pageHead('Movement · combat · readability', 'Observations & readability issues', 'Seeded from handoffs, reports and known defects — each labelled with who recorded it and the build where it was last confirmed. Yours are labelled “You”.')}
      <div class="tabs">${tabs.map(([k, l]) => `<button class="${tab === k ? 'on' : ''}" data-act="ui" data-k="obsTab" data-v="${k}">${l} · ${all.filter((i) => k === 'all' || i.kind === k).length}</button>`).join('')}</div>
      <div class="grid split-aside">
        <div class="stack-sm">${list.map(issueCard).join('')}</div>
        <form class="specimen-plate form sticky-panel" data-form="issue"><h3>Add an observation</h3>
          <label>Kind</label><select name="kind"><option value="movement">Movement</option><option value="combat">Combat</option><option value="readability">Readability</option></select>
          <label>Domain</label><select name="domain">${D.domainOrder.map((d) => `<option>${d}</option>`).join('')}</select>
          <label>Severity</label><select name="sev"><option>low</option><option selected>med</option><option>high</option></select>
          <label>Seen on build</label><select name="b">${D.builds.slice().reverse().map((x) => `<option value="${x.id}" ${x.id === activeBuild().id ? 'selected' : ''}>${esc(x.name)}</option>`).join('')}</select>
          <label>Title</label><input type="text" name="t" required>
          <label>What you saw</label><textarea name="detail"></textarea>
          <div style="margin-top:12px"><button class="btn pri" type="submit">Add</button></div></form>
      </div></div>`;
  }
};

function issueCard(i) {
  const sevCls = { high: 'fail', med: 'blocked', low: 'pending', info: 'baseline' }[i.sev] || 'pending';
  const b = D.buildById[i.b];
  return `<div class="specimen-plate tight" style="${i.status !== 'open' ? 'opacity:.55' : ''}">
    <div class="row"><b class="grow">${esc(i.t)}</b>${chip(i.kind, 'amber')}${chip(i.domain)}${chip(i.sev, sevCls)}</div>
    ${i.detail ? `<p class="small muted" style="margin-top:6px">${md(i.detail)}</p>` : ''}
    <div class="row" style="margin-top:8px">${chip(i.seed ? i.src : 'You', i.seed ? 'claude' : 'dir')}${b ? `<button class="chip" data-act="open-build" data-id="${esc(b.id)}" style="cursor:pointer;background:none">${esc(D.short[b.id])}</button>` : ''}<span class="grow"></span>
      ${['open', 'resolved', 'dismissed'].map((s) => `<button class="btn sm ${i.status === s ? '' : 'ghost'}" data-act="issue-st" data-id="${esc(i.id)}" data-v="${s}">${s}</button>`).join('')}
      ${i.seed ? '' : `<button class="btn sm danger" data-act="issue-del" data-id="${esc(i.id)}">delete</button>`}</div></div>`;
}

export const actions = {
  status(el) { commit((s) => { setRes(el.dataset.b, el.dataset.id, { status: el.dataset.v, at: el.dataset.v === 'pending' ? null : nowIso() }); }); },
  itemval(el) { commit((s) => { s.itemVal[el.dataset.id] = { status: el.dataset.v, at: el.dataset.v === 'unvalidated' ? null : nowIso() }; }); },
  'issue-st'(el) { commit((s) => { s.issueMeta[el.dataset.id] = { ...(s.issueMeta[el.dataset.id] || {}), status: el.dataset.v }; }); },
  'clear-test-filters'() { commit((s) => { s.ui.testD = 'all'; s.ui.testS = 'all'; s.ui.testQ = ''; }); },
  'issue-del'(el) { commit((s) => { s.issues = s.issues.filter((i) => i.id !== el.dataset.id); }); }
};

export const forms = {
  issue(d) { commit((s) => { s.issues.push({ id: uid('o'), kind: d.kind, domain: d.domain, sev: d.sev, b: d.b, t: d.t, detail: d.detail, src: 'You', status: 'open', at: nowIso() }); }); }
};
