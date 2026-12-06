// Loads every data/*.json file and joins them into one read-only model (D).
// Git state from data/git.json (tools/sync_git.py) is merged into each build by branch name.

import { S } from './store.js';

const FILES = ['meta', 'builds', 'changes', 'tests', 'decisions', 'issues', 'timeline', 'pillars', 'domains', 'handoffs', 'roadmap', 'systems', 'git'];
const OPTIONAL = new Set(['git']);

export const D = { errors: [] };

export async function loadAll() {
  D.errors = [];
  const results = await Promise.all(FILES.map(async (f) => {
    try {
      const r = await fetch(`data/${f}.json?t=${Date.now()}`, { cache: 'no-store' });
      if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
      return [f, await r.json()];
    } catch (e) {
      if (!OPTIONAL.has(f)) D.errors.push(`data/${f}.json — ${e.message}`);
      return [f, null];
    }
  }));
  const raw = Object.fromEntries(results);
  build(raw);
  return D;
}

/** Re-read data/git.json only (after tools/sync_git.py ran) and re-attach it to every build. */
export async function reloadGit() {
  const r = await fetch(`data/git.json?t=${Date.now()}`, { cache: 'no-store' });
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
  D.git = await r.json();
  D.refByBranch = Object.fromEntries((D.git.refs || []).map((x) => [x.branch, x]));
  D.builds.forEach((b) => { b.git = D.refByBranch[b.branch] || null; });
  return D.git;
}

function build(raw) {
  D.raw = raw;
  D.meta = raw.meta || { repo: {}, epistemic: {}, lifecycle: {}, eras: [], constraints: [], roles: [], identity: [] };
  D.git = raw.git || { refs: [], generatedAt: null, source: 'not synced' };
  D.refByBranch = Object.fromEntries((D.git.refs || []).map((r) => [r.branch, r]));

  const builds = (raw.builds?.builds || []).map((b, i) => ({ ...b, idx: i, git: D.refByBranch[b.branch] || null }));
  D.currentId = raw.builds?.current || builds.at(-1)?.id;
  D.builds = builds;
  D.buildById = Object.fromEntries(builds.map((b) => [b.id, b]));
  D.short = Object.fromEntries(builds.map((b) => [b.id, shortName(b)]));

  D.changes = raw.changes?.changes || [];
  D.tests = raw.tests?.tests || [];
  D.testById = Object.fromEntries(D.tests.map((t) => [t.id, t]));
  D.columns = raw.decisions?.columns || [];
  D.decisionsSeed = raw.decisions?.items || [];
  D.issuesSeed = (raw.issues?.issues || []).map((i) => ({ ...i, seed: true, status: 'open' }));
  D.timeline = raw.timeline?.events || [];
  D.pillars = raw.pillars?.pillars || [];
  D.domainOrder = raw.domains?.order || [];
  D.domains = raw.domains?.domains || {};
  D.handoffLanes = raw.handoffs?.lanes || [];
  D.handoffs = raw.handoffs?.items || [];
  D.roadmap = raw.roadmap || { tracks: [], gate: { criteria: [] }, stateWeights: {} };
  D.systems = raw.systems?.systems || [];
}

/** Display code for a build: the part before " · ", or the id. */
function shortName(b) {
  if (b.short) return b.short;
  const m = /^(G\d[A-Z]?(?:\.\d)?)/.exec(b.name);
  if (m) {
    const tail = b.name.includes('(day)') ? ' day' : b.name.includes('(night)') ? ' night' : b.name.includes('Save fixes') ? ' saves' : b.name.includes('Stabilise') ? ' stab' : b.name.includes('Resonant') ? ' hab' : '';
    return m[1] + tail;
  }
  return b.name.replace(/,? \d.*$/, '').replace(/ \(.*\)$/, '');
}

/* ---------------- derived accessors ---------------- */

export const allBuilds = () => D.builds;
export const bIdx = (id) => D.builds.findIndex((b) => b.id === id);
export const getBuild = (id) => D.buildById[id] || D.buildById[D.currentId];
export const activeBuild = () => getBuild(S.active || D.currentId);
export const prevBuild = (id) => { const b = getBuild(id); return b?.from ? D.buildById[b.from] : null; };

export function applies(t, buildId) {
  const i = bIdx(buildId);
  if (i < 0) return false;
  if (t.from && i < bIdx(t.from)) return false;
  if (t.until && i > bIdx(t.until)) return false;
  return true;
}

export function decisions() {
  const seed = D.decisionsSeed.concat(S.customDec);
  const byCol = { confirmed: 'approved', baseline: 'baseline', proposed: 'proposed', deferred: 'open', unresolved: 'open', awaiting: 'open', blocked: 'open' };
  return seed.map((d) => {
    const moved = S.dec[d.id];
    const col = moved ? moved.col : d.col;
    const epi = moved ? byCol[col] : (d.epi || byCol[col]);
    return { ...d, col, epi, moved: moved || null };
  });
}
export const decisionById = (id) => decisions().find((d) => d.id === id);

export function issues() {
  return D.issuesSeed.concat(S.issues).map((i) => ({ ...i, ...(S.issueMeta[i.id] || {}) }));
}

/** Is this build's head commit reachable on GitHub? */
export function gitState(b) {
  if (!b) return 'unknown';
  if (!b.git) return D.git.refs?.length ? 'missing' : 'unknown';
  return b.git.state;
}
export const onGitHub = (b) => ['pushed', 'behind', 'remote-newer', 'remote-only', 'diverged'].includes(gitState(b));

/** Newest curated build whose branch is on GitHub — the safest ref for doc links. */
export function newestPushed() {
  for (let i = D.builds.length - 1; i >= 0; i--) if (onGitHub(D.builds[i])) return D.builds[i];
  return null;
}

/** Read-only cross-reference check over data/*.json: IDs that are referenced but defined nowhere. */
export function dataDiagnostics() {
  const out = [];
  const decIds = new Set(D.decisionsSeed.map((d) => d.id));
  const chIds = new Set(D.changes.map((c) => c.id));
  const seen = new Map();
  const ref = (kind, id, where) => {
    const key = `${kind}|${id}`;
    if (!seen.has(key)) seen.set(key, { kind, id, where: [] });
    const e = seen.get(key);
    if (!e.where.includes(where)) e.where.push(where);
  };
  const decs = (ids, where) => (ids || []).forEach((id) => { if (id && !decIds.has(id)) ref('decision', id, where); });
  D.systems.forEach((s) => decs(s.decisions, `systems.json › ${s.name || s.id}`));
  Object.entries(D.domains).forEach(([k, d]) => decs(d.dec, `domains.json › ${k}`));
  D.pillars.forEach((p) => decs(p.dec, `pillars.json › ${p.name || p.n}`));
  D.timeline.forEach((e) => { if (e.decision) decs(String(e.decision).split(/,\s*/), `timeline.json › ${e.t}`); });
  (D.roadmap.tracks || []).forEach((t) => {
    if (t.decision) decs(String(t.decision).split(/,\s*/), `roadmap.json › track ${t.name}`);
    (t.milestones || []).forEach((m) => { if (m.decision) decs(String(m.decision).split(/,\s*/), `roadmap.json › ${m.id}`); });
  });
  D.handoffs.forEach((h) => { if (h.cond) decs([h.cond], `handoffs.json › ${h.t}`); });
  D.tests.forEach((t) => (t.cov || []).forEach((c) => { if (!chIds.has(c)) ref('change', c, `tests.json › ${t.id}`); }));
  D.changes.forEach((c) => { if (!D.buildById[c.b]) ref('build', c.b, `changes.json › ${c.id}`); });
  seen.forEach((e) => out.push(e));
  return out.sort((a, b) => a.kind.localeCompare(b.kind) || a.id.localeCompare(b.id, undefined, { numeric: true }));
}
