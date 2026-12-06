// Domain pages: fungal anatomy, morphology, locomotion, combat, editor behaviour, save integrity.

import { esc, md, icon } from '../core/util.js';
import { D, activeBuild, applies, issues } from '../core/data.js';
import { chip, epiChip, counts, bar, testCard, pageHead, decisionRefs } from '../core/components.js';
import { pathLink } from '../core/gh.js';

function domainView(key) {
  const d = D.domains[key];
  if (!d) return '<div class="empty">Unknown domain.</div>';
  const b = activeBuild();
  const ts = D.tests.filter((t) => applies(t, b.id) && t.d === key);
  const c = counts(b.id, (t) => t.d === key);
  const sys = (d.systems || []).map((id) => D.systems.find((s) => s.id === id)).filter(Boolean);
  const iss = issues().filter((i) => i.domain === key && i.status === 'open');
  const changes = D.changes.filter((x) => x.area === key).slice(-6).reverse();
  return `<div class="stack">
    ${pageHead(`Domain · ${esc(b.name)}`, esc(d.name), md(d.intro), c.total ? `<div style="min-width:220px">${bar(c)}<div class="tiny dim" style="margin-top:6px">${c.total - c.pending}/${c.total} marked by you</div></div>` : chip('no tests on this build', 'na'))}
    <div class="grid g2">
      <div class="specimen-plate plate-corner"><div class="eyebrow">Systems in code</div>
        ${sys.map((s) => `<div class="lock"><div class="grow"><b class="small">${esc(s.name)}</b> ${chip(s.status)}<div class="tiny muted" style="margin-top:3px">${md(s.summary)}</div>${s.paths?.length ? `<div class="gitline" style="margin-top:5px">${s.paths.map(pathLink).join(' · ')}</div>` : ''}</div></div>`).join('') || '<p class="small dim">None mapped.</p>'}</div>
      <div class="specimen-plate"><div class="eyebrow">Latest changes here</div>
        ${changes.map((x) => `<div class="lock"><button class="chip" style="cursor:pointer;background:none" data-act="open-build" data-id="${esc(x.b)}">${esc(D.short[x.b])}</button><div class="small grow">${esc(x.t)}<div class="tiny dim">${md(x.ev)}</div></div></div>`).join('') || '<p class="small dim">No recorded changes.</p>'}</div>
    </div>
    <div class="grid g2">
      <div class="specimen-plate plate-amber"><div class="eyebrow">Constraint lens</div><ul style="padding-left:18px;margin:8px 0 0">${d.lens.map((x) => `<li class="small muted" style="margin:4px 0">${md(x)}</li>`).join('')}</ul></div>
      <div class="specimen-plate"><div class="eyebrow">Decisions that govern this</div>${decisionRefs(d.dec)}</div>
    </div>
    ${iss.length ? `<div class="specimen-plate"><div class="eyebrow">Open observations · ${iss.length}</div>${iss.map((i) => `<div class="lock">${chip(i.kind, 'amber')}<div class="small grow"><b>${esc(i.t)}</b> <span class="dim">${md(i.detail || '')}</span></div>${chip(i.sev)}</div>`).join('')}</div>` : ''}
    <div class="section-title"><h3>Tests on this build</h3><span class="tiny dim">${ts.length}</span></div>
    ${ts.map((t) => testCard(t, b.id)).join('') || '<div class="empty">Nothing in this domain is testable on this build. Observations can still go in the playtest log.</div>'}
  </div>`;
}

export const views = Object.fromEntries(['anatomy', 'morphology', 'locomotion', 'combat', 'editor', 'save'].map((k) => [`d-${k}`, () => domainView(k)]));
export const actions = {};
