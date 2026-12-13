import {esc, stamp} from '../core/util.js';

export function executionForm(item) {
  const history = item.runs || [];
  const open = history[0]?.state === 'running';
  return `<details><summary>Assisted execution · ${esc(history[0]?.state || 'no run recorded')}</summary>
    <p>These are operator reports. A dispatch receipt records delivery separately.</p>
    <ol>${history.map(row => `<li>${esc(row.state)} · ${esc(row.owner)} · recorded by ${esc(row.reporter)} · ${esc(row.run_ref)} · ${esc(stamp(row.recorded))}
      <p>${esc(row.repository)} · ${esc(row.branch)}</p><p>${esc(row.evidence)}</p></li>`).join('')}</ol>
    ${item.status === 'accepted' ? '' : `<form class="hub-form" data-hub-form="runs">
    <input type="hidden" name="taskId" value="${esc(item.id)}"><input type="hidden" name="owner" value="${esc(item.owner)}">
    ${open ? `<input type="hidden" name="expectedRun" value="${history[0].id}"><label>Outcome<select name="state"><option>finished</option><option>interrupted</option><option>failed</option></select></label>` :
      `<input type="hidden" name="state" value="running"><label>Run or session reference<input required name="runRef" maxlength="200"></label><label>Working branch<input required name="branch" maxlength="200" value="${esc(item.branch || '')}"></label>`}
    <label>Recorded by<select name="recordedBy"><option value="director">Director</option><option value="${esc(item.owner)}">${esc(item.owner)}</option></select></label>
    <label>Execution evidence and next action<input required name="evidence" maxlength="1000"></label>
    <button class="btn" type="submit">Record execution ${open ? 'outcome' : 'start'}</button></form>`}</details>`;
}

export function decisionPanel(workspace) {
  const history = workspace.tasks.flatMap(task => task.history.filter(e => e.kind === 'disposition')
    .map(e => ({task, e}))).sort((a,b) => b.e.recorded.localeCompare(a.e.recorded));
  return `<section class="specimen-plate hub-plate"><h2>Decision registry</h2>
    <ul>${(workspace.decisions || []).map(d => `<li><strong>${esc(d.title)}</strong><p>${esc(d.ruling)}</p><small>${esc(d.source)} · ${esc(stamp(d.recorded))}</small></li>`).join('')}</ul>
    <details><summary>Record a decision</summary><form class="hub-form" data-hub-form="decisions">
      <label>Decision title<input required name="title" maxlength="160"></label><label>Ruling and conditions<textarea required name="ruling" maxlength="4000"></textarea></label>
      <label>Authority and source<input required name="source" maxlength="500"></label><button class="btn" type="submit">Save decision</button></form></details>
    <h2>Milestone history</h2>${history.length ? `<ol>${history.map(({task,e}) => `<li><strong>${esc(task.title)} · ${esc(e.outcome)}</strong> · ${esc(stamp(e.recorded))}
      <p><code>${esc(task.candidate)}</code> · ${esc(e.note)}</p>${e.conditionsEvidence ? esc(e.conditionsEvidence) : ''}</li>`).join('')}</ol>` : '<p>No director dispositions recorded.</p>'}</section>`;
}

export function resourcePolicy(resource) {
  return `<h3>Shared pool reserve · ${resource.threshold}% consumed</h3>
    <p>Use scripts for test runs, Git checks and evidence collection. Codex handles Studio engineering, Gemini handles research, Duet coordinates planning, and Buffy independently reviews the candidate. Confirm model availability and shared pool headroom before assigning a backup.</p>
    <ul>${resource.windows.map(w => `<li><strong>${esc(w.provider)} · ${esc(w.account)}</strong> · ${esc(w.window_label || 'window unknown')} · ${esc(w.model || 'model unknown')}
      <br>${esc(w.kind)} · ${w.usage_consumed == null ? 'usage unknown' : esc(w.usage_consumed) + ' ' + esc(w.usage_unit)} · ${esc(w.policy)} · ${esc(w.source)} · ${esc(w.observed_at)} · reset ${esc(w.resets_at || 'unknown')}</li>`).join('')}</ul>
    <h4>Models with verified short and weekly headroom</h4>
    ${resource.modelOptions?.length ? `<ul>${resource.modelOptions.map(m => `<li>${esc(m.agent)} · ${esc(m.model)} · ${esc(m.pool)}</li>`).join('')}</ul>` : '<p>None verified. Confirm the model and its account pool before a capacity-based handoff.</p>'}
    <p>Reserve applies to ${esc(resource.heldAgents.join(', ') || 'no recorded threshold breach')}. Missing or expired observations provide no verified headroom.</p>
    <details><summary>Change conservation threshold</summary><form data-hub-form="threshold" class="hub-form"><label>Percent used<input type="number" name="percent" required min="1" max="100" value="${resource.threshold}"></label>
    <label>Director decision reference<input required name="source" maxlength="500"></label><button class="btn" type="submit">Save threshold</button></form></details>`;
}
