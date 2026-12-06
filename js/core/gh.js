// GitHub link builders. Links are only rendered as anchors when the target can exist on GitHub;
// otherwise a muted, explained placeholder is shown instead of a link that would 404.

import { D, onGitHub, newestPushed } from './data.js';
import { S } from './store.js';
import { esc, icon } from './util.js';

export function repoBase() {
  const r = S.repo || D.meta.repo || {};
  if (!r.owner || !r.name) return null;
  return `${(r.host || 'https://github.com').replace(/\/$/, '')}/${r.owner}/${r.name}`;
}
const enc = (s) => String(s).split('/').map(encodeURIComponent).join('/');

export const url = {
  repo: () => repoBase(),
  branch: (br) => repoBase() && `${repoBase()}/tree/${enc(br)}`,
  commit: (sha) => repoBase() && `${repoBase()}/commit/${sha}`,
  file: (ref, path) => repoBase() && `${repoBase()}/blob/${enc(ref)}/${enc(path)}`,
  tree: (ref, path) => repoBase() && `${repoBase()}/tree/${enc(ref)}/${enc(path)}`,
  compare: (a, b) => repoBase() && `${repoBase()}/compare/${a}...${b}`,
  branches: () => repoBase() && `${repoBase()}/branches/all`,
  pulls: () => repoBase() && `${repoBase()}/pulls`,
  history: (ref, path) => repoBase() && `${repoBase()}/commits/${enc(ref)}${path ? '/' + enc(path) : ''}`
};

/** Anchor that opens GitHub in a new tab. */
export function ghA(href, label, { cls = '', title = '', ic = 'ext' } = {}) {
  if (!href) return `<span class="dim" title="Set the repository in Data & Export">${esc(label)}</span>`;
  return `<a class="${cls}" href="${esc(href)}" target="_blank" rel="noopener" title="${esc(title || 'Open on GitHub')}">${esc(label)} ${icon(ic)}</a>`;
}
/** Placeholder for something that exists only on this PC. */
export const localOnly = (label, why = 'Local only — not on GitHub until pushed') =>
  `<span class="dim" title="${esc(why)}">${esc(label)} ${icon('laptop')}</span>`;

/** Links for one build: branch, head commit, tested code commit, compare with its base. */
export function buildLinks(b) {
  const live = onGitHub(b);
  const st = b.git?.state;
  // `ahead` / `diverged`: the local head has commits GitHub has never seen, so it must not be linked.
  const headOnGH = live && st !== 'ahead' && st !== 'diverged';
  const head = b.git?.sha || b.sha;
  const remoteHead = st === 'diverged' && b.git?.remoteSha ? b.git.remoteSha : null;
  const short = (s) => String(s || '').slice(0, 7);
  const parts = [];
  parts.push(`${icon('branch')} ${live ? ghA(url.branch(b.branch), b.branch, { ic: 'ext', title: 'Branch on GitHub' }) : localOnly(b.branch)}`);
  let commitPart = `${icon('commit')} ${headOnGH ? ghA(url.commit(head), short(head), { title: 'Head commit' }) : localOnly(short(head), 'Local commit — not on GitHub until pushed')}`;
  if (remoteHead) commitPart += ` <span class="dim">GitHub:</span> ${ghA(url.commit(remoteHead), short(remoteHead), { title: 'Commit GitHub has for this branch' })}`;
  parts.push(commitPart);
  // b.code / b.base are older commits recorded in the data; they exist on GitHub whenever the branch does.
  if (b.code && b.code !== b.sha) parts.push(`code ${live ? ghA(url.commit(b.code), short(b.code), { title: 'Commit that was tested' }) : localOnly(short(b.code))}`);
  if (b.base) {
    const label = `${short(b.base)}…${short(head)}`;
    parts.push(`${icon('compare')} ${headOnGH ? ghA(url.compare(b.base, head), label, { title: 'Everything this build changed' }) : localOnly(label)}`);
  }
  return `<div class="gitline">${parts.join('<span class="dim">·</span>')}</div>`;
}

/** Link to a repository document; falls back to the newest pushed branch that holds docs. */
export function docLink(path, ref, label) {
  const r = ref || D.meta.repo?.registryBranch || newestPushed()?.branch || D.git.repo?.defaultBranch || 'main';
  return ghA(url.file(r, path), label || path.split('/').pop(), { ic: 'doc', title: `${path} on ${r}` });
}

/** Path link for systems: string path or {p, local}. */
export function pathLink(entry) {
  const p = typeof entry === 'string' ? entry : entry.p;
  if (typeof entry === 'object' && entry.local) return localOnly(p, 'Exists only on local lab branches so far');
  const ref = D.meta.repo?.registryBranch || newestPushed()?.branch || 'main';
  const isDir = p.endsWith('/');
  return ghA(isDir ? url.tree(ref, p.replace(/\/$/, '')) : url.file(ref, p), p, { ic: 'ext', title: `${p} on ${ref}` });
}

export function gitChip(b) {
  const st = b?.git?.state;
  const map = {
    'pushed': ['On GitHub', 'pushed', 'cloud'],
    'behind': ['GitHub is ahead', 'pushed', 'cloud'],
    'ahead': [`${b.git.ahead} unpushed`, 'local', 'laptop'],
    'diverged': ['Diverged', 'local', 'laptop'],
    'remote-newer': ['GitHub has newer', 'pushed', 'cloud'],
    'remote-only': ['GitHub only', 'pushed', 'cloud'],
    'local-only': ['Local only', 'local', 'laptop']
  };
  const m = map[st];
  if (!m) return `<span class="chip na" title="Run tools/sync_git.py to see push state">${icon('loop')} not synced</span>`;
  return `<span class="chip ${m[1]}" title="${esc(D.git.source || '')}">${icon(m[2])} ${m[0]}</span>`;
}
