// Orient: who we are (studio), what we research (pillars), how we got here (chronicle).

import { esc, md, icon, day, stamp, webSvg, localDay } from '../core/util.js';
import { S } from '../core/store.js';
import { D, decisions } from '../core/data.js';
import { chip, epiChip, pageHead, decisionRefs } from '../core/components.js';
import { docLink, ghA, url } from '../core/gh.js';

export const views = {
  studio() {
    const m = D.meta;
    return `<div class="stack">
      <section class="hero">${webSvg()}
        <div class="eyebrow res">${esc(m.project)} · Godot 4 · ${esc(m.workspace)}</div>
        <h1 style="margin-top:12px">Step into the fungal realm</h1>
        <div class="tag">${esc(m.tagline)}</div>
        <p class="lede">${esc(m.premise)}</p>
        <div class="row" style="margin-top:18px">${ghA(url.repo(), `${m.repo.owner}/${m.repo.name}`, { cls: 'btn sm', title: m.repo.note })}<a class="btn sm" href="#overview">${icon('gauge')} Today's build</a><a class="btn sm" href="#timeline">${icon('timeline')} The chronicle</a></div>
      </section>

      <div><div class="section-title"><span class="num">1</span><h3>Core identity &amp; guiding principles</h3></div>
        <p class="small dim" style="margin:-4px 0 12px">Each principle cites the registry decision it rests on, with its epistemic tag.</p>
        <div class="grid g2">${m.identity.map(([t, k, body, basis]) => `<div class="specimen-plate tight" style="border-left:3px solid var(--res-400)">
          <div class="row"><h4 class="grow serif" style="font-size:19px;font-weight:600">${esc(t)}</h4>${epiChip(k)}</div>
          <p class="small muted" style="margin-top:6px">${md(body)}</p><div class="tiny dim" style="margin-top:6px">Basis: ${esc(basis)}</div></div>`).join('')}</div></div>

      <div><div class="section-title"><span class="num">2</span><h3>Studio roles</h3></div>
        <div class="grid g4">${m.roles.map((r) => `<div class="specimen-plate tight role ${r.id}"><div class="eyebrow">${esc(r.lane)}</div><h4 style="margin-top:6px">${esc(r.name)}</h4><p class="small muted" style="margin-top:6px">${md(r.text)}</p><div class="tiny dim" style="margin-top:6px">${esc(r.basis)}</div></div>`).join('')}</div></div>

      <div><div class="section-title"><span class="num">3</span><h3>How every entry is tagged</h3></div>
        <div class="legend">${Object.keys(m.epistemic).map((k) => `<div>${epiChip(k)}<p>${esc(m.epistemic[k].def)}</p></div>`).join('')}</div></div>

      <div class="grid g2">
        <div class="specimen-plate plate-amber"><div class="section-title"><span class="num">4</span><h3>Standing constraints</h3></div>
          ${m.constraints.map(([t, d]) => `<div class="lock"><span class="gl">◆</span><div><b class="small">${esc(t)}</b><div class="tiny muted">${md(d)}</div></div></div>`).join('')}</div>
        <div class="specimen-plate"><div class="section-title"><span class="num">5</span><h3>How to use this workspace</h3></div>
          <ol class="small muted" style="padding-left:18px;line-height:1.8">
            <li>Pick the build from the header — the newest is selected by default.</li>
            <li>Open <a href="#checklist">Director Checklist</a> and play; mark only what you actually did.</li>
            <li>Write what you saw in the <a href="#log">Playtest Log</a>.</li>
            <li>Answer what's <a href="#decisions">awaiting you</a>; Confirmed always asks first.</li>
            <li>Send a <a href="#handoffs">handoff packet</a> to Claude, GPT/Codex or Gemini.</li>
            <li>Press <kbd>/</kbd> anywhere to search builds, tests, decisions and systems.</li></ol>
          <p class="tiny dim" style="margin-top:10px">${esc(m.separation)}</p></div>
      </div>
    </div>`;
  },

  pillars() {
    return `<div class="stack">
      ${pageHead('Research & design', 'Research pillars', 'Five pillars from your notebook, joined to what the repository actually holds today — and what is still only an idea.')}
      ${D.pillars.map((p) => `<article class="specimen-plate pillar plate-corner"><div class="pn">${p.n}</div>
        <div class="row"><h3 class="grow">${esc(p.name)}</h3>${epiChip(p.epi)}${p.domain ? `<a class="chip amber" href="#d-${esc(p.domain)}">${esc(p.domain)} page →</a>` : ''}</div>
        <p class="muted" style="margin-top:8px">${md(p.sum)}</p>
        <div class="grid g2" style="margin-top:14px">
          <div><div class="eyebrow">In the build today</div><p class="small muted" style="margin-top:6px">${md(p.today)}</p>
            <div class="eyebrow" style="margin-top:12px">Next</div><p class="small muted" style="margin-top:6px">${md(p.next)}</p>
            ${p.docs?.length ? `<div class="small" style="margin-top:10px">${p.docs.map((d) => `${icon('doc')} ${docLink(d)}`).join(' · ')}</div>` : ''}</div>
          <div><div class="eyebrow">Governing decisions</div>${decisionRefs(p.dec)}</div></div>
        ${p.route ? `<div style="margin-top:16px"><div class="eyebrow">First playable route — notebook only, unverified</div>
          <div class="route" style="margin-top:8px">${p.route.map((r, i) => `${i ? `<div class="ra">${icon('handoff')}</div>` : ''}<div class="rn"><b class="serif" style="font-size:18px">${esc(r)}</b><div class="tiny muted">${esc(p.routeNotes?.[i] || '')}</div></div>`).join('')}</div></div>` : ''}
      </article>`).join('')}
    </div>`;
  },

  timeline() {
    const seed = D.timeline.map((e) => ({ ...e, key: `${e.d}T00:00`, mine: false }));
    const mine = [];
    S.log.filter((e) => e?.at).forEach((e) => mine.push({ key: e.at, d: localDay(e.at), k: 'approved', mine: true, t: `Log · ${e.type} · ${D.short[e.build] || e.build}`, b: e.text }));
    Object.entries(S.verdict).filter(([, v]) => v?.at).forEach(([b, v]) => mine.push({ key: v.at, d: localDay(v.at), k: 'approved', mine: true, t: `Your verdict on ${D.buildById[b]?.name || b}: ${v.value}`, b: '' }));
    decisions().filter((d) => d.moved?.at).forEach((d) => mine.push({ key: d.moved.at, d: localDay(d.moved.at), k: d.epi, mine: true, t: `You moved ${d.id} → ${d.col}`, b: d.t }));
    const all = seed.concat(mine).sort((a, b) => a.key.localeCompare(b.key));
    let lastDay = '';
    const items = all.map((e) => {
      const showDay = e.d !== lastDay; lastDay = e.d;
      const bb = e.build ? D.buildById[e.build] : null;
      return `<div class="ev2 k-${e.k} ${e.now ? 'now' : ''}">${showDay ? `<div class="dt">${esc(day(e.d))}</div>` : ''}
        <div class="specimen-plate tight ${e.now ? 'plate-res' : ''} ${e.mine ? 'plate-amber' : ''}">
          <div class="row"><b class="grow">${esc(e.t)}</b>${e.mine ? chip('You', 'dir') : ''}${epiChip(e.k)}${e.kind ? chip(e.kind) : ''}</div>
          ${e.b ? `<p class="small muted" style="margin-top:6px">${md(e.b)}</p>` : ''}
          <div class="row" style="margin-top:8px">${bb ? `<button class="btn sm" data-act="open-build" data-id="${esc(bb.id)}">${icon('dossier')} ${esc(bb.name)}</button>` : ''}${e.decision ? `<a class="chip" href="#decisions">${esc(e.decision)}</a>` : ''}${e.sha ? `<span class="chip">${esc(e.sha)}</span>` : ''}${e.mine ? `<span class="tiny dim">${esc(stamp(e.key))}</span>` : ''}</div></div></div>`;
    }).join('');
    return `<div class="stack">
      ${pageHead('Chronology', 'The chronicle', 'From the 2D Grove to the build being made today. Marker colour is the epistemic tag; amber-edged cards are your own actions, woven in at the moment you took them.')}
      <div class="tl">${items}</div>
    </div>`;
  }
};

export const actions = {};
