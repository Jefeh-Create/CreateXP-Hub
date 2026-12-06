// Builds & Git: ledger with a lineage graph, branch map (live git state), and build comparison.

import { esc, md, icon, day, stamp, ago } from '../core/util.js';
import { S, commit, getRes } from '../core/store.js';
import { D, activeBuild, getBuild, applies, onGitHub, bIdx } from '../core/data.js';
import { ghA, url, gitChip, buildLinks, localOnly } from '../core/gh.js';
import { chip, epiChip, lifeChip, directorChip, buildCard, launchLine, pageHead, ST_LABEL } from '../core/components.js';

/* ------------------------------------------------------------------ lineage graph */
function lineageSvg(selId) {
  const builds = D.builds;
  const main = new Set();
  for (let cur = D.buildById[D.currentId]; cur; cur = cur.from ? D.buildById[cur.from] : null) main.add(cur.id);
  const step = 58, x0 = 36, yMain = 118, ySide = 170;
  const pos = {};
  builds.forEach((b, i) => { pos[b.id] = { x: x0 + i * step, y: main.has(b.id) ? yMain : ySide }; });
  const w = x0 * 2 + (builds.length - 1) * step;
  const curve = (a, b) => { const dx = (b.x - a.x) / 2; return `M${a.x} ${a.y} C${a.x + dx} ${a.y} ${b.x - dx} ${b.y} ${b.x} ${b.y}`; };
  let edges = '', eras = '', nodes = '';
  let lastEra = null, eraN = 0;
  builds.forEach((b) => {
    const p = pos[b.id];
    if (b.era !== lastEra) {
      const era = D.meta.eras.find((e) => e.id === b.era);
      const yLab = eraN++ % 2 ? 40 : 26; // stagger so short eras never collide
      eras += `<line x1="${p.x - step / 2}" y1="16" x2="${p.x - step / 2}" y2="204" stroke="rgba(237,230,214,.09)"/><text class="era" x="${p.x - step / 2 + 6}" y="${yLab}">${esc(era?.short || era?.name || b.era)}</text>`;
      lastEra = b.era;
    }
    if (b.from && pos[b.from]) edges += `<path class="edge ${b.lifecycle === 'historical' ? 'hist' : ''}" d="${curve(pos[b.from], p)}"/>`;
    (b.absorbs || []).forEach((a) => { if (pos[a]) edges += `<path class="edge absorb" d="${curve(pos[a], p)}"><title>cherry-picked into ${esc(b.name)}</title></path>`; });
    const cls = [b.lifecycle, onGitHub(b) ? '' : 'local', b.id === selId ? 'sel' : ''].join(' ');
    const label = D.short[b.id];
    nodes += `<g class="node ${cls}" data-act="set-build" data-id="${esc(b.id)}" tabindex="0" role="button" aria-label="${esc(b.name)}">
      <title>${esc(b.name)} — ${esc(day(b.date))}${onGitHub(b) ? '' : ' (local only)'}</title>
      <circle class="halo" cx="${p.x}" cy="${p.y}" r="12"/>
      <circle class="core" cx="${p.x}" cy="${p.y}" r="${b.lifecycle === 'in-progress' ? 7 : 6}"/>
      ${b.lifecycle === 'in-progress' ? `<circle class="resonance-orb" cx="${p.x}" cy="${p.y}" r="11" fill="none" stroke="var(--res-400)" stroke-width="1" opacity=".6"/>` : ''}
      <text x="${p.x}" y="${p.y - 18}" transform="rotate(-38 ${p.x} ${p.y - 18})">${esc(label)}</text></g>`;
  });
  return `<svg width="${w}" height="214" viewBox="0 0 ${w} 214" role="img" aria-label="Build lineage">${eras}${edges}${nodes}</svg>`;
}

function lineageLegend() {
  return `<div class="row tiny dim" style="margin-top:10px">
    <span><svg width="14" height="14"><circle cx="7" cy="7" r="5" fill="var(--res-400)"/></svg> being built</span>
    <span><svg width="14" height="14"><circle cx="7" cy="7" r="5" fill="none" stroke="var(--amber-400)" stroke-width="2"/></svg> awaiting you</span>
    <span><svg width="14" height="14"><circle cx="7" cy="7" r="5" fill="rgba(115,169,139,.25)" stroke="var(--moss-300)" stroke-width="2"/></svg> director reviewed</span>
    <span><svg width="14" height="14"><circle cx="7" cy="7" r="5" fill="none" stroke="var(--bark-300)" stroke-width="2"/></svg> historical</span>
    <span><svg width="14" height="14"><circle cx="7" cy="7" r="5" fill="none" stroke="var(--parchment-400)" stroke-width="2" stroke-dasharray="3 2"/></svg> dashed = only on this PC</span>
    <span><svg width="26" height="10"><path d="M1 5h24" stroke="rgba(229,154,60,.6)" stroke-dasharray="4 4"/></svg> cherry-picked</span>
    <span>Upper row: the line that leads to today’s build.</span></div>`;
}

/* ------------------------------------------------------------------ views */
export const views = {
  ledger() {
    const era = S.ui.ledgerEra;
    const eras = D.meta.eras.slice().reverse();
    const sel = activeBuild();
    const groups = eras.filter((e) => era === 'all' || e.id === era).map((e) => {
      const list = D.builds.filter((b) => b.era === e.id).slice().reverse();
      if (!list.length) return '';
      return `<section><div class="section-title"><span class="eyebrow">${esc(e.span)}</span><h3>${esc(e.name)}</h3></div>
        <p class="small dim" style="margin:-4px 0 10px">${esc(e.note)}</p>
        <div class="stack-sm">${list.map((b) => buildCard(b, { current: b.id === sel.id })).join('')}</div></section>`;
    }).join('');
    const live = D.builds.filter((b) => b.lifecycle === 'in-progress').length;
    const waiting = D.builds.filter((b) => b.lifecycle.startsWith('awaiting')).length;
    const local = D.builds.filter((b) => b.git && !onGitHub(b)).length;
    return `<div class="stack">
      ${pageHead('Builds & Git', 'Build ledger', `Every build from the 2D Grove to today, oldest at the left of the lineage, newest at the top of the list. <b>${live}</b> being built · <b>${waiting}</b> awaiting you · <b>${local}</b> only on this PC.`, `<div class="row">${ghA(url.repo(), 'Repository', { cls: 'btn sm' })}${ghA(url.branches(), 'Branches', { cls: 'btn sm' })}${ghA(url.pulls(), 'Pull requests', { cls: 'btn sm' })}</div>`)}
      <div class="specimen-plate plate-corner"><div class="row"><h3 class="grow">Lineage</h3><span class="tiny dim">Click a node to make it the active build.</span></div>
        <div class="lineage" style="margin-top:8px">${lineageSvg(sel.id)}</div>${lineageLegend()}</div>
      <div class="tabs"><button class="${era === 'all' ? 'on' : ''}" data-act="ui" data-k="ledgerEra" data-v="all">All eras</button>${eras.map((e) => `<button class="${era === e.id ? 'on' : ''}" data-act="ui" data-k="ledgerEra" data-v="${e.id}">${esc(e.name.split(' — ')[0])}</button>`).join('')}</div>
      ${groups}
    </div>`;
  },

  branches() {
    const refs = D.git.refs || [];
    const curated = Object.fromEntries(D.builds.map((b) => [b.branch, b]));
    const f = S.ui.branchF;
    const filt = {
      curated: (r) => curated[r.branch],
      all: () => true,
      local: (r) => r.state === 'local-only' || r.state === 'ahead' || r.state === 'diverged',
      github: (r) => ['pushed', 'behind', 'remote-newer', 'remote-only'].includes(r.state),
      folder: (r) => r.worktree
    };
    const list = refs.filter(filt[f] || filt.all);
    const n = (k) => refs.filter(filt[k]).length;
    const synced = D.git.generatedAt;
    const row = (r) => {
      const b = curated[r.branch];
      const onGH = ['pushed', 'behind', 'remote-newer', 'remote-only', 'diverged'].includes(r.state);
      // ahead / diverged: the local sha has commits GitHub has not seen — never link it.
      const localHead = r.state === 'ahead' || r.state === 'diverged';
      const remoteLink = r.state === 'diverged' && r.remoteSha ? ` <span class="dim">GitHub:</span> ${ghA(url.commit(r.remoteSha), r.remoteSha.slice(0, 7))}` : '';
      const wt = r.worktree;
      const launch = wt?.launchers?.length ? `${wt.path}/${wt.launchers[0]}`.replace(/\//g, '\\') : null;
      return `<tr>
        <td><div class="mono small">${onGH ? ghA(url.branch(r.branch), r.branch, { ic: 'ext' }) : localOnly(r.branch)}</div>${b ? `<button class="chip" style="margin-top:5px;cursor:pointer;background:none" data-act="open-build" data-id="${esc(b.id)}">${esc(b.name)}</button>` : ''}</td>
        <td>${gitChip({ git: r })}</td>
        <td class="tiny"><div class="mono">${onGH && !localHead ? ghA(url.commit(r.sha), r.sha.slice(0, 7)) : localOnly(r.sha.slice(0, 7), 'Local commit — not on GitHub until pushed')}${remoteLink} <span class="dim">${esc(day(r.date))}</span></div><div class="muted" style="margin-top:3px">${esc(r.subject)}</div></td>
        <td class="tiny">${wt ? `<div class="mono dim" title="${esc(wt.path)}">${esc(wt.path.split('/').slice(-2).join('/'))}</div>${launch ? `<button class="btn sm ghost" style="margin-top:4px" data-act="copy" data-v="${esc(launch)}">${icon('copy')} launch path</button>` : ''}` : '<span class="dim">—</span>'}</td></tr>`;
    };
    return `<div class="stack">
      ${pageHead('Builds & Git', 'Branch map', `Live state of every branch, read from the repository by <code>tools/sync_git.py</code>. Dashed laptop marks mean the work exists only on this PC — it has no GitHub page until it is pushed.`)}
      ${document.documentElement.classList.contains('public')
        ? `<div class="banner res">${icon('cloud')}<div>Last update from Jefeh's PC: ${synced ? `${esc(stamp(synced))} (${esc(ago(synced))})` : 'not yet'}. This page checks for new updates every 2 minutes, or press <button class="btn sm" data-act="sync-git">${icon('loop')} Refresh</button>.</div></div>`
        : `<div class="banner ${synced ? 'res' : ''}">${icon(synced ? 'cloud' : 'warn')}<div>${synced ? `Synced ${esc(stamp(synced))} (${esc(ago(synced))}) from <code>${esc(D.git.repo?.localPath || '')}</code> — ${esc(D.git.source)}.` : 'Not synced yet.'} Refresh with <button class="btn sm" data-act="sync-git">${icon('loop')} Sync Git</button> (needs <code>tools/serve.py</code>), <b>Open Command Center.cmd</b>, or <code>python tools/sync_git.py --online</code>.</div></div>`}
      <div class="tabs">${[['curated', 'Builds in the ledger'], ['all', 'All branches'], ['local', 'Only on this PC'], ['github', 'On GitHub'], ['folder', 'Has a folder here']].map(([k, l]) => `<button class="${f === k ? 'on' : ''}" data-act="ui" data-k="branchF" data-v="${k}">${l} · ${n(k)}</button>`).join('')}</div>
      <div class="specimen-plate tablewrap"><table><thead><tr><th>Branch</th><th>Where it lives</th><th>Last commit</th><th>Folder on this PC</th></tr></thead><tbody>${list.map(row).join('') || '<tr><td colspan="4" class="dim">No branches match.</td></tr>'}</tbody></table></div>
    </div>`;
  },

  compare() {
    let a = S.cmp.a || D.buildById[activeBuild().from]?.id || D.builds.at(-2)?.id;
    let b = S.cmp.b || activeBuild().id;
    if (bIdx(a) > bIdx(b)) [a, b] = [b, a];
    const A = getBuild(a), B = getBuild(b);
    const between = D.builds.filter((x) => x.idx > A.idx && x.idx <= B.idx);
    const ch = D.changes.filter((x) => between.some((y) => y.id === x.b));
    const opts = (sel) => D.builds.slice().reverse().map((x) => `<option value="${x.id}" ${x.id === sel ? 'selected' : ''}>${esc(x.name)} · ${esc(day(x.date))}</option>`).join('');
    const pushedHead = (x) => onGitHub(x) && x.git?.state !== 'ahead' && x.git?.state !== 'diverged';
    const both = pushedHead(A) && pushedHead(B);
    const ghCompare = both ? ghA(url.compare(A.git?.sha || A.sha, B.git?.sha || B.sha), 'Open the full diff on GitHub', { cls: 'btn res', ic: 'compare' })
      : `<span class="btn disabled" title="One side is only on this PC">${icon('laptop')} Diff needs both builds on GitHub</span>`;
    const metric = (label, f) => `<tr><th style="width:170px">${label}</th><td class="small">${f(A)}</td><td class="small">${f(B)}</td></tr>`;
    const tests = D.tests.filter((t) => applies(t, a) || applies(t, b));
    const un = ch.filter((x) => (S.itemVal[x.id] || {}).status !== 'validated');
    const nextT = D.tests.filter((t) => applies(t, B.id) && getRes(B.id, t.id).status === 'pending')
      .sort((x, y) => ((x.cov || []).some((c) => un.some((u) => u.id === c)) ? 0 : 1) - ((y.cov || []).some((c) => un.some((u) => u.id === c)) ? 0 : 1) || ((x.ck?.[B.id] ?? 99) - (y.ck?.[B.id] ?? 99))).slice(0, 8);
    return `<div class="stack">
      ${pageHead('Builds & Git', 'Compare builds', 'What Claude implemented, what GPT/Codex reviewed, what you have validated, and what to test next — between any two builds.', `<div class="row"><select data-cmp="a">${opts(a)}</select><span class="dim">→</span><select data-cmp="b">${opts(b)}</select></div>`)}
      <div class="row">${ghCompare}<span class="tiny dim">${between.length} build${between.length === 1 ? '' : 's'} in range · ${ch.length} recorded changes</span></div>
      <div class="specimen-plate tablewrap"><table><thead><tr><th></th><th>${esc(A.name)}</th><th>${esc(B.name)}</th></tr></thead><tbody>
        ${metric('Date', (x) => esc(day(x.date)))}
        ${metric('State', (x) => `${lifeChip(x)} ${gitChip(x)}`)}
        ${metric('Git', (x) => buildLinks(x))}
        ${metric('Tests', (x) => esc(x.tests || '—'))}
        ${metric('Performance', (x) => esc(x.perf || '—'))}
        ${metric('Director record', (x) => `${directorChip(x)}<div class="tiny muted" style="margin-top:4px">${md(x.director?.text || '')}</div>`)}
        ${metric('GPT / Codex', (x) => x.review ? md(x.review.text) : '<span class="dim">none recorded</span>')}
      </tbody></table></div>
      <div class="specimen-plate tablewrap"><h3>Changes in range</h3><table style="margin-top:8px"><thead><tr><th>Build</th><th>Change</th><th><span class="chip claude">Claude</span></th><th><span class="chip gpt">GPT / Codex</span></th><th><span class="chip dir">You</span></th></tr></thead><tbody>
        ${ch.map((x) => { const v = (S.itemVal[x.id] || {}).status || 'unvalidated'; const bb = D.buildById[x.b]; return `<tr><td class="tiny mono">${esc(D.short[x.b])}</td><td><b>${esc(x.t)}</b></td><td class="tiny muted">${md(x.ev)}</td><td class="tiny muted">${S.gptNote[x.id] ? md(S.gptNote[x.id]) : bb?.review ? md(bb.review.text) : '<span class="dim">none recorded</span>'}</td><td>${chip(v === 'validated' ? 'validated' : v === 'rejected' ? 'rejected' : 'not validated', v === 'validated' ? 'pass' : v === 'rejected' ? 'fail' : 'pending')}</td></tr>`; }).join('') || '<tr><td colspan="5" class="dim">Pick two different builds.</td></tr>'}
      </tbody></table></div>
      <div class="grid g2">
        <div class="specimen-plate plate-amber"><h3>Still needs your validation · ${un.length}</h3><ul style="padding-left:18px;margin-top:8px">${un.map((x) => `<li class="small" style="margin:4px 0"><b>${esc(D.short[x.b])}</b> ${esc(x.t)}</li>`).join('') || '<li class="small">All validated.</li>'}</ul></div>
        <div class="specimen-plate plate-res"><h3>Test next in ${esc(B.name)}</h3><ol style="padding-left:20px;margin-top:8px">${nextT.map((t) => `<li class="small" style="margin:4px 0"><a href="#tests" data-act="goto-test" data-v="tests" data-id="${esc(t.id)}">${esc(t.t)}</a> ${(t.cov || []).some((c) => un.some((u) => u.id === c)) ? chip('covers an unvalidated change', 'amber') : ''}</li>`).join('') || '<li class="small">Nothing pending.</li>'}</ol></div>
      </div>
      <div class="specimen-plate tablewrap"><h3>Your results across both</h3><table style="margin-top:8px"><thead><tr><th>Test</th><th>${esc(D.short[a])}</th><th>${esc(D.short[b])}</th><th></th></tr></thead><tbody>
        ${tests.map((t) => { const sa = applies(t, a) ? getRes(a, t.id).status : 'na', sb = applies(t, b) ? getRes(b, t.id).status : 'na'; const fl = sa === 'pass' && sb === 'fail' ? chip('REGRESSION', 'fail') : sa === 'fail' && sb === 'pass' ? chip('recovered', 'pass') : ''; return `<tr><td class="small"><span class="mono tiny dim">${esc(t.id)}</span> ${esc(t.t)}</td><td>${chip(ST_LABEL[sa], sa)}</td><td>${chip(ST_LABEL[sb], sb)}</td><td>${fl}</td></tr>`; }).join('')}
      </tbody></table></div>
    </div>`;
  }
};

export const actions = {};
