import {esc, stamp} from '../core/util.js';

export function presence(now) {
  if (!now || now.stale || now.expired) return ['idle', 'Availability unknown'];
  return ({
    available: ['ready', 'Available'], busy: ['working', 'Working · reported busy'],
    limit: ['blocked', 'Limited · usage limit'], offline: ['offline', 'Unavailable · offline']
  })[now.state] || ['idle', 'Availability unknown'];
}

export function usageText(row) {
  if (row.usage_consumed == null || row.kind === 'unknown') return 'Usage and remaining quota unknown';
  const remaining = row.usage_unit === '%' ? Number((100 - row.usage_consumed).toFixed(4)) + '%' : 'unknown';
  return `${row.usage_consumed} ${row.usage_unit} consumed · ${remaining} remaining at observation`;
}

export function deskBlockers(workspace) {
  const rows = workspace.hubWorkItems.filter(item => !['completed', 'accepted'].includes(item.status) &&
    item.latestCheckpoint?.blocker && item.latestCheckpoint.owner === item.owner &&
    !item.transfers.some(t => t.checkpoint_id === item.latestCheckpoint.id));
  if (!rows.length) return '';
  return `<section class="specimen-plate hub-plate"><h2>Checkpoint blockers · ${esc(workspace.name)}</h2>
    ${rows.map(item => `<article><h3>${esc(item.title)} · ${esc(item.owner)}</h3>
      <p><strong>Blocked</strong> · ${esc(item.latestCheckpoint.blocker)}</p>
      <p>Director decision · resolve the dependency, defer work or review an authorized transfer.</p>
      <p>Next · ${esc(item.latestCheckpoint.next_action)}</p>
      <a href="?project=${encodeURIComponent(workspace.id)}&amp;work=${encodeURIComponent(item.id)}#hub-tasks">Review checkpoint and ownership →</a></article>`).join('')}</section>`;
}

export function executionForm(item) {
  const history = item.runs || [];
  const open = history[0]?.state === 'running';
  return `<details><summary>Assisted execution · ${esc(history[0]?.state || 'no run recorded')}</summary>
    <p>These are operator reports. A dispatch receipt records delivery separately.</p>
    <ol>${history.map(row => `<li>${esc(row.state)} · ${esc(row.owner)} · recorded by ${esc(row.reporter)} · ${esc(row.run_ref)} · ${esc(stamp(row.recorded))}
      <p>${esc(row.repository)} · ${esc(row.branch)}</p><p>${esc(row.evidence)}</p></li>`).join('')}</ol>
    ${['completed', 'accepted'].includes(item.status) ? '' : `<form class="hub-form" data-hub-form="runs">
    <input type="hidden" name="taskId" value="${esc(item.id)}"><input type="hidden" name="owner" value="${esc(item.owner)}">
    ${open ? `<input type="hidden" name="expectedRun" value="${history[0].id}"><label>Outcome<select name="state"><option>finished</option><option>interrupted</option><option>failed</option></select></label>` :
      `<input type="hidden" name="state" value="running"><label>Run or session reference<input required name="runRef" maxlength="200"></label><label>Working branch<input required name="branch" maxlength="200" value="${esc(item.branch || '')}"></label>`}
    <label>Recorded by<select name="recordedBy"><option value="director">Director</option><option value="${esc(item.owner)}">${esc(item.owner)}</option></select></label>
    <label>Execution evidence and next action<input required name="evidence" maxlength="1000"></label>
    <button class="btn" type="submit">Record execution ${open ? 'outcome' : 'start'}</button></form>`}</details>`;
}

export function decisionPanel(workspace, link) {
  const history = workspace.tasks.flatMap(task => task.history.filter(e => e.kind === 'disposition')
    .map(e => ({task, e}))).sort((a,b) => b.e.recorded.localeCompare(a.e.recorded));
  return `<section class="specimen-plate hub-plate"><h2>Decision registry</h2>
    <ul>${(workspace.decisions || []).map(d => `<li><strong>${esc(d.title)}</strong><p>${esc(d.ruling)}</p><small>${esc(d.source)} · ${esc(stamp(d.recorded))}</small></li>`).join('')}</ul>
    <details><summary>Record a decision</summary><form class="hub-form" data-hub-form="decisions">
      <label>Decision title<input required name="title" maxlength="160"></label><label>Ruling and conditions<textarea required name="ruling" maxlength="4000"></textarea></label>
      <label>Authority and source<input required name="source" maxlength="500"></label><button class="btn" type="submit">Save decision</button></form></details>
    <h2>Milestone history</h2>${history.length ? `<ol>${history.map(({task,e}) => `<li><strong>${esc(task.title)} · ${esc(e.outcome)}</strong> · ${esc(stamp(e.recorded))}
      <p><a href="${esc(link(task, 'hub-desk'))}">Review engineering and independent QA evidence →</a></p><p><code>${esc(task.candidate)}</code> · ${esc(e.note)}</p>${e.conditionsEvidence ? esc(e.conditionsEvidence) : ''}</li>`).join('')}</ol>` : '<p>No director dispositions recorded.</p>'}</section>`;
}

export function resourcePolicy(resource) {
  return `<h3>Shared pool reserve begins at ${resource.threshold}% consumed</h3>
    <p>Use scripts for test runs, Git checks and evidence collection. Codex handles Studio engineering, Gemini handles research, Duet coordinates planning, and Buffy independently reviews the candidate. Confirm model availability and shared pool headroom before assigning a backup.</p>
    <p>Recorded observations only. Percentages describe the observation time. Stale or expired data cannot establish current headroom.</p>
    <ul>${resource.windows.map(w => `<li><strong>${esc(w.provider)} · ${esc(w.account)}</strong> · ${esc(w.window_label || 'window unknown')} · ${esc(w.model || 'model unknown')}
      <br>Pool members · ${esc(w.members.join(', '))}<br>${esc(w.kind)} · ${esc(w.freshness)} · ${esc(usageText(w))} · ${esc(w.policy)} · ${esc(w.source)} · ${esc(w.observed_at)} · reset ${esc(w.resets_at || 'unknown')}
      ${(w.reserveEvidence || []).map(e => `<br>Reserve retained from ${esc(e.kind)} · ${esc(e.freshness)} · ${esc(usageText(e))} · ${esc(e.source)} · ${esc(e.observed_at)} · reset ${esc(e.resets_at)}`).join('')}</li>`).join('')}</ul>
    <h4>Models with verified short and weekly headroom</h4>
    ${resource.modelOptions?.length ? `<ul>${resource.modelOptions.map(m => `<li>${esc(m.agent)} · ${esc(m.model)} · ${esc(m.pool)}</li>`).join('')}</ul>` : '<p>None verified. Confirm the model and its account pool before a capacity-based handoff.</p>'}
    <p>Reserve applies to ${esc(resource.heldAgents.join(', ') || 'no recorded threshold breach')}. Missing or expired observations provide no verified headroom.</p>
    <details><summary>Change conservation threshold</summary><form data-hub-form="threshold" class="hub-form"><label>Percent used<input type="number" name="percent" required min="1" max="100" value="${resource.threshold}"></label>
    <label>Director decision reference<input required name="source" maxlength="500"></label><button class="btn" type="submit">Save threshold</button></form></details>`;
}
