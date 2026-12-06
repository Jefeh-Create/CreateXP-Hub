import { esc } from '../core/util.js';

const $ = (selector) => document.querySelector(selector);
const historyLabel = (value) => ({
  'awaiting-approval': 'Awaiting approval',
  'awaiting-response': 'Waiting for response',
  'needs-disposition': 'Needs director disposition',
  'fix-first': 'Fix before playtest',
  'permission-required': 'Human permission required'
}[value] || value.replaceAll('-', ' '));

let workspace;
let token;

async function read(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Request failed');
  return data;
}

function controls(task, desk) {
  const terminal = ['accepted', 'revision-requested', 'rejected'].includes(task.state);
  if (desk && task.state !== 'needs-disposition' && !terminal) {
    return '<p>Record the handoff and independent QA in Tasks to open a disposition here.</p>';
  }
  if (!desk && (task.state === 'needs-disposition' || terminal)) {
    return '<p><a href="#desk">Open Director’s Desk →</a></p>';
  }
  const handoff = ['draft', 'awaiting-approval'].includes(task.state);
  const kind = desk ? 'disposition' : handoff ? 'handoff' : 'qa';
  const title = desk ? (terminal ? 'Amend disposition' : 'Record disposition') :
    handoff ? 'Record manual handoff' : 'Record independent QA';
  const outcomes = desk ? [['accepted','Accept'], ['revision-requested','Request revision'], ['rejected','Reject']] :
    handoff ? [['sent','Handoff recorded'], ['permission-required','Human permission required']] :
    [['pass','Pass'], ['fix-first','Fix before playtest'], ['inconclusive','Inconclusive']];
  const evidence = desk ? '' : handoff ? task.handoff : task.review;
  return `<form data-kind="${kind}">
    <h3>${title}</h3>
    <label for="outcome">Outcome</label>
    <select id="outcome" name="outcome" required>
      <option value="">Choose outcome</option>
      ${outcomes.map(([id, label]) => `<option value="${id}">${label}</option>`).join('')}
    </select>
    <label for="note">${desk ? 'Director rationale' : 'Evidence and limitations'}</label>
    <textarea id="note" name="note" rows="5" maxlength="4000" required>${esc(evidence)}</textarea>
    <button class="btn pri" type="submit">${title}</button>
  </form>`;
}

function render() {
  const view = ['tasks', 'desk'].includes(location.hash.slice(1)) ? location.hash.slice(1) : 'workspace';
  const task = workspace.tasks[0];
  document.querySelectorAll('.hub-header nav a').forEach((anchor) => {
    if (anchor.hash === '#' + view) anchor.setAttribute('aria-current', 'page');
    else anchor.removeAttribute('aria-current');
  });
  const heading = {workspace: workspace.name, tasks: 'Tasks', desk: 'Director’s Desk'}[view];
  $('#workspace').innerHTML = `<p class="hub-state">${esc(workspace.name)} · Local Phase 1</p>
   <h1>${esc(heading)}</h1>
   <article class="specimen-plate plate-corner hub-panel">
    <p class="hub-state">${esc(historyLabel(task.state))}</p>
    <h2>${esc(task.title)}</h2>
    <p>${esc(task.scope)}</p>
    <dl>
      <dt>Pinned candidate</dt><dd><code>${esc(task.candidate)}</code></dd>
      <dt>Baseline</dt><dd><code>${esc(task.baseline)}</code></dd>
      <dt>Engineering and QA</dt><dd>Claude Code · Codex independent review</dd>
      <dt>Historical evidence</dt><dd><code>${esc(task.source)}</code><br>${esc(task.review)}</dd>
      <dt>Review file SHA-256</dt><dd><code>${esc(task.reviewDigest)}</code></dd>
    </dl>
    ${view === 'workspace' ? '<p><a class="btn pri" href="#tasks">Open pilot task</a></p>' : controls(task, view === 'desk')}
   </article>
   <section class="specimen-plate hub-panel" aria-labelledby="history">
    <h2 id="history">Task history</h2>
    ${task.history.length ? `<ol class="hub-history">${task.history.map((event) =>
      `<li><strong>${esc(historyLabel(event.outcome))}</strong> · ${esc(event.attributedTo)}
        <time datetime="${esc(event.recorded)}">${esc(new Date(event.recorded).toLocaleString())}</time>
        <p>${esc(event.note)}</p></li>`).join('')}</ol>` : '<p>No workflow records have been entered.</p>'}
   </section>`;
  $('form[data-kind]')?.addEventListener('submit', (event) => submit(event, task));
}

async function submit(event, task) {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button');
  button.disabled = true;
  const payload = Object.fromEntries(new FormData(form));
  Object.assign(payload, { kind: form.dataset.kind, candidate: task.candidate, revision: task.revision });
  try {
    await read('/api/workspaces/undergrowth/tasks/' + encodeURIComponent(task.id) + '/records', {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'X-MycoHub-Session': token },
      body: JSON.stringify(payload)
    });
    await refresh();
    $('#message').textContent = 'Record saved to task history.';
    $('#main').focus();
  } catch (error) {
    $('#message').textContent = error.message;
  } finally {
    button.disabled = false;
  }
}

async function refresh() {
  workspace = await read('/api/workspaces/undergrowth');
  render();
}

window.addEventListener('hashchange', () => { if (workspace) render(); });
try {
  ({ token } = await read('/api/session'));
  await refresh();
} catch (error) {
  $('#workspace').textContent = 'Could not load MycoHub. ' + error.message;
}
