import { copyText, day, esc, localDay, stamp, toast, webSvg } from '../core/util.js';
import { D } from '../core/data.js';
import {decisionPanel, deskBlockers, executionForm, presence, resourcePolicy, usageText} from './studio.js';
import * as net from '../core/net.js';

export const offices = [
  ['claude', 'Claude Code', 'Implementation', 'Build slices, benchmarks and handoffs.'],
  ['codex', 'Codex', 'Engineering and architecture', 'Review a pinned change and record findings.'],
  ['gemini', 'Gemini', 'Research', 'Gather sources and propose experiments.'],
  ['copilot', 'GitHub Copilot', 'Engineering support', 'Prepare bounded implementation assignments.'],
  ['gpt', 'GPT', 'Design & critique', 'Draft directives and review design trade-offs.']
];

let workspace;
let token;
let loadError;
let selectedTaskId;
let githubSyncError = null;
let previewHidden = false;
let projectId = 'undergrowth';
let projects = [];
let assignments = [];
// Create XP Hub manages several projects; the original MycoHub service opens UnderGrowth by default.
const CXP = Boolean(document.querySelector('meta[name="createxp-hub"]'));
const defaultProject = () => (CXP ? projects[0]?.id : 'undergrowth');

let base = '/api/workspaces/undergrowth';
const selectedTaskKey = () => `mycohub.${projectId}.selected-task`;
const legacyG1D4Sha = '230d0a572e098f58c711957ed6ab01076eedf07d';
const g1d5Sha = '370c438c19c3c40674e6ee1ffa4afe11e37e1d50';
const label = (value) => ({
  'awaiting-approval': 'Awaiting approval',
  'awaiting-response': 'Awaiting independent QA',
  'needs-disposition': 'Needs director disposition',
  'fix-first': 'Fix before playtest',
  'permission-required': 'Human permission required',
  'sent': 'Handoff recorded',
  'pass': 'Pass',
  'completed': 'Completed',
  'accepted': 'Accepted',
  'revision-requested': 'Revision requested',
  'rejected': 'Rejected',
  'approved-awaiting-dispatch': 'Approved · awaiting dispatch',
  'needs-approval': 'Revision needs approval',
  'manually-dispatched': 'Manually dispatched · awaiting acknowledgement',
  'acknowledged': 'Acknowledged by recipient',
  'awaiting-qa': 'Awaiting independent QA',
  'awaiting-director': 'Awaiting director decision',
  'active': 'Active',
  'checkpointed': 'Checkpointed',
  'transferred': 'Transferred',
  'dispatch-failed': 'Dispatch failed'
}[value] || value.replaceAll('-', ' '));
export const agentName = (id) => offices.find(([key]) => key === id)?.[1] || id;
// Who wrote a record: the director, Claudius, or another agent's office name.
const actorName = (id) => id === 'director' ? 'Director' : id === 'claude' ? 'Claudius' : agentName(id);
export const taskTitle = (task) => task.candidate === legacyG1D4Sha
  ? 'G1D.4 · historical MycoHub label: G1D.5'
  : task.candidate === g1d5Sha ? 'G1D.5 Functional Anatomy' : task.title;
export const taskLabel = (value) => label(value);
export const latestQa = (task) => task.history.filter((event) => event.kind === 'qa').at(-1);

export function qaReportUrl(task, qa) {
  const reference = qa?.evidence || qa?.source;
  if (qa?.kind !== 'qa' || qa.candidate !== task.candidate
      || !Number.isInteger(qa.revision) || typeof reference !== 'string') return null;
  try {
    const url = new URL(reference);
    if (!['http:', 'https:'].includes(url.protocol)) return null;
    const reportCandidate = ['candidate', 'candidateSha', 'sha', 'commit']
      .map((key) => url.searchParams.get(key)).find(Boolean);
    const reportRevision = url.searchParams.get('qaRevision');
    if ((reportCandidate && reportCandidate !== task.candidate)
        || (reportRevision && reportRevision !== String(qa.revision))) return null;
    return url.href;
  } catch {
    return null;
  }
}

export function qaEvidenceReference(task, qa) {
  const reference = qa?.evidence || qa?.source || 'Not recorded';
  const url = qaReportUrl(task, qa);
  return url
    ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer"
        data-qa-candidate="${esc(qa.candidate)}" data-qa-revision="${qa.revision}">${esc(reference)}</a>`
    : esc(reference);
}

export const candidateRecordHref = (task, view = 'hub-desk') =>
  `?${projectId === defaultProject() ? '' : `project=${encodeURIComponent(projectId)}&`}` +
  `candidate=${encodeURIComponent(task.id)}#${view}`;

export function projectSelector() {
  if (!projects.length) return '';
  return `<label class="hub-project-picker" for="hubProjectSelect"><span>Project</span>
    <select id="hubProjectSelect" aria-label="Select project">
      ${projects.map((project) => `<option value="${esc(project.id)}"${project.id === projectId ? ' selected' : ''}>
        ${esc(project.name)}</option>`).join('')}
    </select></label>`;
}

export async function selectProject(id) {
  if (!projects.some((project) => project.id === id)) throw new Error('Choose a configured project');
  projectId = id;
  const url = new URL(location.href);
  if (id === defaultProject()) url.searchParams.delete('project');
  else url.searchParams.set('project', id);
  url.searchParams.delete('candidate');
  history.pushState(null, '', url);
  selectedTaskId = null;
  previewHidden = false;
  githubSyncError = null;
  await load();
}

function directiveWorkflow(id) {
  return workspace.directiveWorkflows?.find((item) => item.id === id);
}

function currentDirectiveRevision(workflow) {
  return workflow?.revisions.find((item) => item.revision === workflow.currentRevision);
}

function evidenceList(references) {
  if (!references?.length) return '<span class="dim">No evidence references recorded.</span>';
  return `<ul class="hub-directive-evidence">${references.map((reference) => {
    try {
      const url = new URL(reference);
      if (['http:', 'https:'].includes(url.protocol)) {
        return `<li><a href="${esc(url.href)}" target="_blank" rel="noopener noreferrer">${esc(reference)}</a></li>`;
      }
    } catch { /* Non-URL references remain readable text. */ }
    return `<li>${esc(reference)}</li>`;
  }).join('')}</ul>`;
}

function directiveApprovalForm(id, revision) {
  return `<form data-hub-form="approve-directive" class="hub-action-form">
    <input type="hidden" name="directiveId" value="${id}">
    <input type="hidden" name="revision" value="${revision}">
    <button class="btn pri" type="submit">Approve directive</button>
  </form>`;
}

function directiveDispatchForm(id, revision, recipient, start) {
  if (CXP) {
    return `<form data-hub-form="dispatch-directive" class="hub-form hub-dispatch-form">
      <input type="hidden" name="directiveId" value="${id}">
      <input type="hidden" name="revision" value="${revision}">
      <input type="hidden" name="recipient" value="${esc(recipient)}">
      ${workspace.resources.heldAgents.includes(recipient) ? '<label>Reserve reached · only send with a Director exception. Record the reason<input required name="directorOverride" maxlength="500"></label>' : ''}
      <label>Where did you send the approved packet?<input name="method" required maxlength="500"
        placeholder="e.g. Packet pasted into the Copilot Chat session in VS Code"></label>
      <label>Working branch, if known<input name="branch" maxlength="200"></label>
      <label>Starting code commit (optional, confirm any linked SHA)<input name="startRevision" value="${esc(start)}" maxlength="160"></label>
      <button class="btn" type="submit">Record manual delivery and open assignment</button>
    </form>`;
  }
  return `<form data-hub-form="dispatch-directive" class="hub-action-form">
    <input type="hidden" name="directiveId" value="${id}">
    <input type="hidden" name="revision" value="${revision}">
    <button class="btn" type="submit">Record manual dispatch</button>
  </form>`;
}

function directiveAcknowledgeForm(id, revision, recipient = revision.agent) {
  const assigned = workspace.hubWorkItems?.find(i => i.source_directive_id === id && i.source_revision === revision.revision);
  return `<form data-hub-form="acknowledge-directive" class="hub-form hub-ack-form">
    <input type="hidden" name="directiveId" value="${id}">
    <input type="hidden" name="revision" value="${revision.revision}">
    <input type="hidden" name="agent" value="${esc(recipient)}">
    <p class="hub-ack-wait"><strong>Sent, not yet delivered.</strong> Waiting for ${esc(agentName(recipient))} to confirm it received this revision${recipient !== revision.agent ? ` (routed from ${esc(agentName(revision.agent))})` : ''}.</p>
    <label>How did it confirm? (optional)<input name="note" maxlength="500"
      placeholder="e.g. Replied in its session: “Received, starting now”"></label>
    ${CXP ? `<label>Starting branch (optional)<input name="startBranch" value="${esc(assigned?.branch)}" maxlength="200" placeholder="e.g. fix/hollow-wood"></label>
    <label>Starting code commit (optional)<input name="startRevision" value="${esc(assigned?.revision)}" maxlength="160" placeholder="commit SHA the agent starts from"></label>` : ''}
    <button class="btn pri" type="submit">Acknowledged by ${esc(agentName(recipient))}</button>
  </form>`;
}

function directiveEditForm(entry, revision) {
  return `<details class="hub-revision-editor"><summary>Create a new directive revision</summary>
    <p class="dim">The current revision and its approval remain in history. This revision needs fresh approval.</p>
    <form data-hub-form="edit-directive" class="hub-form">
      <input type="hidden" name="directiveId" value="${entry.id}">
      <input type="hidden" name="revision" value="${revision.revision}">
      <label>Recipient<select name="agent" required>
        ${offices.map(([id, name]) => `<option value="${id}"${revision.agent === id ? ' selected' : ''}>${name}</option>`).join('')}
      </select></label>
      <label>Directive title<input name="title" required maxlength="160" value="${esc(revision.title)}"></label>
      <label>Scope<textarea name="scope" required maxlength="4000" rows="3">${esc(revision.scope)}</textarea></label>
      <label>Candidate SHA (if applicable)<input name="candidateSha" maxlength="40" pattern="[a-f0-9]{40}" value="${esc(revision.candidate_sha || '')}"></label>
      <label>Evidence references<textarea name="evidence" maxlength="3000" rows="3">${esc((revision.evidence || []).join('\n'))}</textarea></label>
      <label>Directive instructions<textarea name="body" required maxlength="12000" rows="7">${esc(revision.body)}</textarea></label>
      <label>Source<input name="source" maxlength="500" value="${esc(revision.source || '')}"></label>
      <button class="btn pri" type="submit">Save new revision</button>
    </form>
  </details>`;
}

function candidateQaSummary(task) {
  const qa = latestQa(task);
  if (!qa) return task.state === 'awaiting-response' ? 'Awaiting independent QA' : 'No QA recorded';
  return `${label(qa.outcome)} · ${agentName(qa.attributedTo)} · ${stamp(qa.recorded)} · ${qaEvidenceReference(task, qa)}`;
}

function directiveHistory(entry, workflow, revision) {
  const history = workflow.revisions.map((item) => ({
    recorded: item.recorded, markup: `<li><strong>Revision ${item.revision} filed</strong>
      · ${esc(item.actor === 'director' ? 'Director' : item.actor)} · ${esc(stamp(item.recorded))}</li>`
  }));
  const delivered = new Set(workflow.events.filter(e => e.kind === 'acknowledged').map(e => e.revision));
  for (const event of workflow.events) {
    const actor = actorName(event.actor);
    let text;
    if (event.kind === 'approved') text = `Approved by ${actor} · revision ${event.revision}`;
    else if (event.kind === 'manual-dispatch') text = CXP
      ? `Manually dispatched by ${actor} · revision ${event.revision} · ${delivered.has(event.revision) ? dispatchSummary(event) : event.detail} · dispatch ID ${event.dispatch_id}`
      : `Manually dispatched by ${actor} · revision ${event.revision} · dispatch ID ${event.dispatch_id} · awaiting Claudius acknowledgement`;
    else if (event.kind === 'acknowledged') text = CXP
      ? `Delivered · acknowledged by ${actor} · revision ${event.revision} · ${event.detail}`
      : `Acknowledged by ${actor} · revision ${event.revision}`;
    else if (event.kind === 'engineering-handoff') {
      const task = workspace.tasks.find((candidate) => candidate.id === event.candidate_id);
      text = `Claudius handoff · ${task?.candidate || event.detail} · awaiting independent QA`;
    } else text = `Dispatch failed · ${event.detail}`;
    history.push({recorded: event.recorded, markup: `<li><strong>${esc(text)}</strong>
      · ${esc(stamp(event.recorded))}</li>`});
  }
  for (const receipt of workflow.legacyDispatches || []) {
    history.push({recorded: receipt.recorded, markup: `<li><strong>Legacy manual dispatch record</strong>
      · ${esc(stamp(receipt.recorded))} · ${esc(receipt.source || receipt.body)}</li>`});
  }
  const baseCandidate = workspace.tasks.find((task) => task.candidate === revision.candidate_sha);
  if (baseCandidate) {
    history.push({recorded: '', markup: `<li><strong>Bug-containing candidate</strong>
      · <a href="${esc(candidateRecordHref(baseCandidate))}">${esc(taskTitle(baseCandidate))}</a>
      · <code>${esc(baseCandidate.candidate)}</code>
      · Independent QA: ${candidateQaSummary(baseCandidate)}</li>`});
  }
  const linkedCandidates = workspace.tasks.filter((task) =>
    task.directiveId === entry.id && task.directiveRevision === revision.revision);
  for (const candidate of linkedCandidates) {
    history.push({recorded: candidate.history[0]?.recorded || '', markup: `<li><strong>Engineering handoff</strong>
      · Claudius · <a href="${esc(candidateRecordHref(candidate))}">${esc(taskTitle(candidate))}</a>
      · <code>${esc(candidate.candidate)}</code> · Independent QA: ${candidateQaSummary(candidate)}</li>`});
  }
  // Create XP Hub: routing decisions (automatic backup routing, the director's undo / assign).
  for (const route of (CXP && workflow.routes) || []) {
    const label = { auto: 'Routed automatically', director: 'Assigned by the director', undo: 'Routing undone', none: 'No one available' }[route.kind];
    history.push({ recorded: route.recorded, markup: `<li><strong>${esc(label)}</strong> · revision ${route.revision}
      ${route.to_agent ? `· to ${esc(agentName(route.to_agent))}` : ''} · ${esc(route.reason)} · ${esc(stamp(route.recorded))}</li>` });
  }
  for (const run of (CXP && workspace.geminiRuns?.[String(entry.id)]) || []) {
    const state = run.status === 'completed' ? 'Gemini returned a response' : 'Gemini run failed';
    const usage = run.usage?.total_tokens == null ? 'usage unavailable' : `${run.usage.total_tokens} tokens`;
    history.push({recorded: run.recorded, markup: `<li><strong>${esc(state)}</strong>
      · revision ${esc(run.revision)} · ${esc(usage)} · run <code>${esc(run.runId)}</code>
      <details><summary>Run receipt</summary>
        ${run.deniedActions?.length ? `<p>Denied actions: ${esc(JSON.stringify(run.deniedActions))}</p>` : ''}
        ${run.stderr ? `<p>CLI output: ${esc(run.stderr)}</p>` : ''}
        <pre>${esc(run.response || 'No response')}</pre>
      </details></li>`});
  }
  history.sort((a, b) => (a.recorded || '').localeCompare(b.recorded || ''));
  return `<ol class="hub-directive-history">${history.map((item) => item.markup).join('') || '<li>Draft filed; no approval or dispatch yet.</li>'}</ol>`;
}

function permissionForm(workflow, recipient) {
  const office = offices.find(([id]) => id === recipient);
  if (!office) return '<p>This agent cannot own assignments. Choose a qualified registered recipient.</p>';
  if (!workspace.localPermissions) return '<p>Director authorization is disabled on remote-enabled instances. Choose a standing recipient or review on a local-only instance of this database.</p>';
  return `<form class="hub-form" data-hub-form="permission">
    <input type="hidden" name="directiveId" value="${workflow.id}">
    <input type="hidden" name="revision" value="${workflow.currentRevision}">
    <input type="hidden" name="agent" value="${esc(recipient)}">
    <p>${esc(office[1])} · ${esc(office[2])}. Confirm the work fits this role. Otherwise revise the recipient.</p>
    <label>Director qualification evidence and reason<input required name="qualification" maxlength="500"></label>
    <button class="btn" type="submit">Authorize only this recipient and revision</button></form>`;
}

function directiveActions(entry, workflow, revision) {
  const recipient = workflow.recipient || revision.agent;
  const approved = workflow.status === 'approved-awaiting-dispatch';
  const restricted = CXP && workflow.restricted;
  const next = {
    draft: 'Check the scope and approve this version to allow delivery.',
    'needs-approval': 'Changes require fresh approval.',
    'approved-awaiting-dispatch': restricted ? 'Check qualifications and authorize the recipient before sending.'
      : workspace.resources?.heldAgents.includes(recipient) ? 'Reserve reached. Review capacity before sending.'
      : recipient === 'gemini' ? 'Run the approved packet with local Gemini, or send it manually and record delivery.'
        : 'Copy once, send in the recipient’s session, then record delivery here. No automated launch.',
    'manually-dispatched': 'Wait for confirmation. Record acknowledgment only when received.',
    acknowledged: 'Follow the assignment for execution reports and checkpoints.',
    deferred: 'Paused. File a new revision to resume.',
    rejected: 'Closed for this revision. Revise only if the scope changes.',
    'dispatch-failed': 'Check delivery before retrying.'
  };
  const controls = [];
  if (CXP) controls.push(`<div class="cxp-step"><strong>${esc(workspace.name)} · #${entry.id} r${revision.revision} · ${esc(label(workflow.status))}</strong>
    <p>${esc(agentName(recipient))} · ${esc(presence(workspace.availability?.[recipient])[1])}</p>
    <p>Next · ${esc(next[workflow.status])}</p>
    ${restricted ? '<p>Outside the project’s standing list. The Director must authorize this exact recipient after approval or select an allowed agent in a new revision.</p>' : ''}
    </div>`);
  if (!CXP || (approved && !restricted)) controls.push(`<button class="btn res sm" type="button" data-act="hub-copy-packet" data-id="${entry.id}">Copy directive packet</button>`);
  if (workflow.status === 'draft' || workflow.status === 'needs-approval') {
    controls.push(directiveApprovalForm(entry.id, revision.revision));
  } else if (workflow.status === 'approved-awaiting-dispatch') {
    controls.push(restricted ? permissionForm(workflow, recipient) : directiveDispatchForm(entry.id, revision.revision, recipient, revision.candidate_sha));
    if (CXP && !restricted && recipient === 'gemini') {
      controls.push(`<form data-hub-form="launch-gemini" class="hub-action-form">
        <input type="hidden" name="directiveId" value="${entry.id}">
        <input type="hidden" name="revision" value="${revision.revision}">
        <button class="btn pri" type="submit">Run with Gemini</button>
      </form>`);
    }
  } else if (CXP && workflow.status === 'manually-dispatched') {
    controls.push(directiveAcknowledgeForm(entry.id, revision, workflow.recipient || revision.agent));
  }
  if (CXP && ['draft','needs-approval','approved-awaiting-dispatch'].includes(workflow.status)) {
    controls.push(`<details><summary>Pause or reject this revision</summary><form data-hub-form="hold" class="hub-form"><input type="hidden" name="directiveId" value="${entry.id}">
      <input type="hidden" name="revision" value="${revision.revision}"><label>Decision<select required name="state"><option value="">Choose a decision</option><option value="deferred">Defer until revised</option><option value="rejected">Reject this revision</option></select></label>
      <label>Why should this revision stop?<input required maxlength="1000" name="reason"></label><button class="btn" type="submit">Record decision without sending</button></form></details>`);
  }
  return `<div class="row hub-directive-actions">${controls.join('')}
    <span class="tiny dim">Copying the packet does not dispatch it. Approval does not accept or authorize a candidate.</span>
  </div>`;
}

function directiveDetails(entry, expanded = false) {
  const workflow = directiveWorkflow(entry.id);
  const revision = currentDirectiveRevision(workflow);
  if (!workflow || !revision) return '';
  return `<details class="hub-directive-detail" id="directive-${entry.id}"${expanded ? ' open' : ''}>
    <summary><span><strong>${esc(revision.title)}</strong>
      <small>${esc(agentName(revision.agent))} · revision ${revision.revision} · ${esc(label(workflow.status))}</small></span></summary>
    <div class="hub-directive-content">
      <dl class="hub-references">
        <dt>Recipient</dt><dd>${esc(agentName(workflow.recipient || revision.agent))}</dd>
        <dt>Scope</dt><dd>${esc(revision.scope)}</dd>
        <dt>Candidate SHA</dt><dd>${revision.candidate_sha ? `<code>${esc(revision.candidate_sha)}</code>` : 'Not linked'}</dd>
        <dt>Evidence</dt><dd>${evidenceList(revision.evidence)}</dd>
        <dt>Dispatch mode</dt><dd>${CXP ? 'Assisted delivery. Send only after approval and recipient clearance. Recording delivery opens the assignment.'
          : 'Manual packet; no supported UnderGrowth runner intake is available.'}</dd>
      </dl>
      <h4>Directive instructions</h4><div class="hub-prose">${esc(revision.body)}</div>
      ${revision.source ? `<p class="hub-meta">Source · ${esc(revision.source)}</p>` : ''}
      ${workflow.holdReason ? `<p>Director decision · ${esc(workflow.holdReason)}</p>` : ''}
      ${directiveActions(entry, workflow, revision)}
      ${workflow.permissions?.map(p => `<p>Director authorization · revision ${p.revision} · ${esc(p.agent)} · ${esc(stamp(p.recorded))} · ${esc(p.qualification)}</p>`).join('') || ''}
      ${workflow.decisions?.length ? `<ul>${workflow.decisions.map(d => `<li>Revision ${d.revision} · ${esc(d.state)} · ${esc(d.reason)}</li>`).join('')}</ul>` : ''}
      <h4>Approval, dispatch, engineering handoff, and QA history</h4>
      ${directiveHistory(entry, workflow, revision)}
      ${directiveEditForm(entry, revision)}
    </div>
  </details>`;
}

function directiveHomeCard(entry) {
  const workflow = directiveWorkflow(entry.id);
  const revision = currentDirectiveRevision(workflow);
  if (!workflow || !revision) return '';
  return `<article class="hub-directive-card">
    <div class="row"><strong>${esc(revision.title)}</strong><span class="chip ${workflow.status === 'approved-awaiting-dispatch' ? 'amber' : 'pending'}">${esc(label(workflow.status))}</span></div>
    <p><b>Recipient:</b> ${esc(agentName(workflow.recipient || revision.agent))}</p>
    <p><b>Scope:</b> ${esc(revision.scope)}</p>
    <p><b>Candidate SHA:</b> ${revision.candidate_sha ? `<code>${esc(revision.candidate_sha)}</code>` : 'Not linked'}</p>
    <div><b>Evidence:</b> ${evidenceList(revision.evidence)}</div>
    <p class="tiny dim">Revision ${revision.revision} · Manual dispatch path · approval does not accept the candidate.</p>
    ${directiveActions(entry, workflow, revision)}
    <a class="small" href="#hub-directives">Open directive detail →</a>
  </article>`;
}

export function getWorkspace() {
  return workspace || null;
}

export const getProjects = () => projects;

export function getProject() {
  return projects.find((project) => project.id === projectId) || null;
}

const projectHref = (id, view = 'hub-tasks', anchor = '') =>
  `?project=${encodeURIComponent(id)}${anchor ? `&work=${encodeURIComponent(anchor)}` : ''}#${view}`;

function crossProjectPanel() {
  return `<section class="specimen-plate plate-corner hub-plate" aria-labelledby="cxp-assignments-title">
    <div class="eyebrow res">Create XP · all managed projects</div>
    <h2 id="cxp-assignments-title">Assignments across projects</h2>
    <p class="dim">Every assignment opened by a dispatched directive, with its owner, revision and latest checkpoint.</p>
    ${assignments.length ? `<ul class="hub-rows">${assignments.map((item) => {
      const latest = item.latestCheckpoint;
      return `<li><a href="${esc(projectHref(item.project, 'hub-tasks', item.id))}"><span>
        <strong>${esc(item.projectName)} · ${esc(item.title)}</strong>
        <small>Owner: ${esc(agentName(item.owner))} · ${esc(label(item.status))} · directive #${item.sourceDirectiveId}, revision ${item.sourceRevision}</small>
        <small>${esc(item.branch || 'Branch not recorded')} · ${esc(item.revision || 'Revision not recorded')}</small>
        <small>${latest ? `Latest checkpoint ${esc(stamp(latest.recorded_at))} · Next: ${esc(latest.next_action)}`
          : 'No checkpoint yet'}</small>
        ${item.handoffReady ? `<small class="hub-handoff-flag">Owner at limit · ready to hand off to ${esc(backupName(item.backup))}</small>` : ''}</span>
        <span class="hub-office-meta">Open assignment →</span></a></li>`;
    }).join('')}</ul>` : '<p class="dim">No assignments yet. File, approve and dispatch a directive in a project to open one.</p>'}
  </section>`;
}

export function managedProjectPanel() {
  const project = getProject();
  const status = project?.workspaceStatus;
  if (!status) return '';
  const checkout = (item) => item.pathFound
    ? `<code>${esc(item.branch || 'unknown branch')}</code> @ <code>${esc((item.head || 'unknown').slice(0, 12))}</code>`
    : '<span class="dim">Folder not found on this computer</span>';
  const service = status.serviceStatus;
  return `<section class="specimen-plate hub-plate" aria-labelledby="cxp-project-title">
    <div class="eyebrow res">Managed project · linked workspace</div>
    <h2 id="cxp-project-title">${esc(project.name)}</h2>
    ${project.description ? `<p>${esc(project.description)}</p>` : ''}
    <dl class="hub-references">
      <dt>Repository</dt><dd><a href="${esc(project.repository)}" target="_blank" rel="noopener noreferrer">${esc(project.repository)}</a></dd>
      <dt>Workspace</dt><dd><code>${esc(status.path)}</code> · ${checkout(status)}</dd>
      ${status.activeWorkspaces.map((item) => `<dt>${esc(item.label)}</dt><dd><code>${esc(item.path)}</code> · ${checkout(item)}</dd>`).join('')}
      ${status.service ? `<dt>${esc(status.serviceLabel || 'Service')}</dt><dd>${service?.online
        ? `Online · ${esc(service.service || '')} · build <code>${esc((service.build || 'unknown').slice(0, 12))}</code> · <a href="${esc(status.service)}" target="_blank" rel="noopener noreferrer">Open ↗</a>`
        : 'Not responding'}</dd>` : ''}
    </dl>
    <p class="tiny dim">Read-only: Create XP Hub reads these checkouts and services; it never changes them.</p>
  </section>`;
}

const backupName = (backup) => (backup?.agent === 'claude' ? 'Claudius' : agentName(backup?.agent));

function backupPanel(item) {
  if (!item.backup) return '';
  if (item.status === 'completed') return '';
  if (item.status === 'accepted') return '<p class="dim">Accepted assignment. Register a new candidate to resume work.</p>';
  const name = backupName(item.backup);
  const handedOff = item.owner === item.backup.agent && item.transfers.some((t) => t.successor === item.backup.agent);
  let body;
  if (item.handoffReady) {
    body = `<div class="hub-handoff-ready" role="status"><strong>${esc(agentName(item.owner))} has reached its limit.</strong>
      The latest checkpoint is ready to hand off to ${esc(name)}.</div>
      <form data-hub-form="backup-handoff" class="hub-form">
        <input type="hidden" name="taskId" value="${esc(item.id)}">
        <label>Director’s reason<textarea name="reason" required maxlength="1000" rows="2">${esc(agentName(item.owner))} reached its usage limit; ${esc(name)} resumes from the latest checkpoint.</textarea></label>
        <button class="btn pri" type="submit">Hand off to ${esc(name)}</button>
        <p class="tiny dim">This transfers the assignment and opens a new Claude session for ${esc(name)} in its own window, separate from the Hollow Wood PowerShell session.</p>
      </form>`;
  } else if (handedOff) {
    const launches = item.sessionLaunches || [];
    const latest = launches.at(-1);
    body = `<p>${esc(name)} owns this assignment now.</p>
      ${latest ? `<div class="${latest.status === 'launched' ? 'hub-session-launched' : 'hub-handoff-ready'}" role="status">
        <strong>${latest.status === 'launched' ? `${esc(name)}’s session is open` : `${esc(name)}’s session did not open`}</strong>
        · ${esc(stamp(latest.launched_at))} · ${esc(latest.detail)}
        <small>Window “${esc(latest.session_name)}” · session ID <code>${esc(latest.session_id || 'none')}</code>
          · packet <code>${esc(latest.packet_path)}</code></small></div>` : ''}
      <div class="row">
        <button class="btn sm" type="button" data-act="hub-launch-session" data-id="${esc(item.id)}">${latest ? `Open ${esc(name)}’s session again` : `Open ${esc(name)}’s session`}</button>
        <button class="btn res sm" type="button" data-act="hub-copy-resume" data-id="${esc(item.id)}">Copy resume packet</button>
      </div>
      <details><summary>Resume packet</summary><pre class="hub-resume-packet">${esc(item.resumePacket || '')}</pre></details>`;
  } else if (item.owner === item.backup.agent) {
    body = `<p class="dim">${esc(name)} owns this assignment, so no backup handoff applies.</p>`;
  } else {
    body = `<p class="dim">If ${esc(agentName(item.owner))} reaches its limit, record a checkpoint and tick the usage-limit box.
      The Hub then marks it unavailable and readies the handoff to ${esc(name)}. Handing off opens ${esc(name)}’s session automatically.</p>`;
  }
  return `<section class="hub-backup-panel"><h3>Backup handoff</h3>
    <p class="hub-meta">Standing backup: ${esc(item.backup.label || name)}</p>${body}</section>`;
}

function dispatchSummary(event) {
  // Preserve the historical dispatch record without presenting an old state as current.
  return event.detail.replace(/ Acknowledgement is pending[.]$/, '');
}

function workflowTrail(item) {
  const workflow = directiveWorkflow(item.source_directive_id);
  if (!workflow) return '';
  const steps = [];
  if (item.acknowledgement) {
    const ack = item.acknowledgement;
    const mode = ack.recordedBy === 'director' ? 'Manual' : ack.recordedBy === ack.actor ? 'Agent' : 'Unspecified';
    steps.push([mode, `Acknowledged by ${agentName(ack.actor)} · ${ack.detail}`, ack.recorded]);
  }
  if (item.completion) steps.push(['Manual', 'Director completed operational work', item.completion.recorded]);
  const first = workflow.revisions[0];
  steps.push(['Manual', `Directive #${workflow.id} filed by the director`, first?.recorded]);
  for (const event of workflow.events.filter((entry) => entry.revision === item.source_revision)) {
    if (event.kind === 'approved') steps.push(['Manual', `Revision ${event.revision} approved by the director`, event.recorded]);
    if (event.kind === 'manual-dispatch') {
      steps.push(['Manual', `Packet sent outside the Hub and recorded: ${dispatchSummary(event)}`, event.recorded]);
      steps.push(['Automatic', `Assignment opened with an owner authorization citing ${event.dispatch_id}`, event.recorded]);
      const backupAuth = item.authorizations.find((entry) => entry.role === 'successor' && entry.source.startsWith('Standing backup'));
      if (backupAuth) steps.push(['Automatic', `${backupName(item.backup)} authorized as standing backup`, backupAuth.recorded_at]);
    }
  }
  for (const checkpoint of item.checkpoints) {
    steps.push([checkpoint.actor === 'director' ? 'Manual' : 'Agent',
      `Checkpoint recorded by ${actorName(checkpoint.actor)} for ${agentName(checkpoint.owner)} at ${checkpoint.revision}`,
      checkpoint.recorded_at]);
  }
  for (const status of item.statusHistory || []) {
    if (status.source.startsWith('Usage limit reached')) {
      steps.push(['Automatic', `${agentName(status.agent)} marked unavailable: ${status.source}`, status.recorded_at]);
    }
  }
  for (const transfer of item.transfers) {
    const toBackup = item.backup && transfer.successor === item.backup.agent;
    steps.push(['Manual', `Director confirmed ${toBackup ? 'handoff' : 'transfer'} ${agentName(transfer.previous_owner)} → ${toBackup ? backupName(item.backup) : agentName(transfer.successor)}`, transfer.recorded_at]);
    if (toBackup) steps.push(['Automatic', `${backupName(item.backup)} recorded available and eligible for this task; resume packet prepared from the checkpoint`, transfer.recorded_at]);
  }
  for (const launch of item.sessionLaunches || []) {
    steps.push([launch.trigger === 'handoff' ? 'Automatic' : 'Manual',
      `${launch.status === 'launched' ? 'Opened' : 'Could not open'} ${backupName(item.backup)}’s Claude session${launch.trigger === 'relaunch' ? ' again' : ''}: ${launch.detail}`,
      launch.launched_at]);
  }
  steps.sort((a, b) => (a[2] || '').localeCompare(b[2] || ''));
  return `<h3>Workflow trail</h3><ol class="hub-directive-history">${steps.map(([mode, text, at]) =>
    `<li><span class="chip ${mode === 'Automatic' ? 'claude' : 'pending'}">${mode}</span> <strong>${esc(text)}</strong> · ${esc(stamp(at))}</li>`).join('')}</ol>`;
}

function githubSyncRecordMarkup(item) {
  const task = workspace.tasks.find((candidate) =>
    candidate.id === item.task_id || candidate.candidate === item.sha);
  const state = task
    ? `Candidate record · ${label(task.state)} · QA ${latestQa(task) ? label(latestQa(task).outcome) : 'not recorded'}`
    : 'Committed on GitHub · QA and disposition not recorded';
  return `<li class="hub-sync-record">
    <div class="row"><a href="${esc(item.commit_url)}" target="_blank" rel="noopener noreferrer">
      <strong>${esc(item.title)}</strong></a><span class="chip claude">Committed on GitHub</span></div>
    <p><code>${esc(item.sha)}</code> · ${esc(item.repository)} · <code>${esc(item.branch)}</code></p>
    <p>${esc(state)} · applied ${esc(stamp(item.applied_at))}</p>
    ${task ? `<div class="row"><a href="${esc(candidateRecordHref(task, 'hub-tasks'))}">Open in Tasks</a>
      <a href="${esc(candidateRecordHref(task, 'hub-desk'))}">Open in Director’s Desk</a></div>`
      : '<p class="tiny dim">This commit record does not create QA evidence or acceptance.</p>'}
  </li>`;
}

export function githubSyncRecordsSection() {
  const items = workspace?.githubSync?.applied || [];
  return `<section class="specimen-plate hub-plate hub-sync-records" aria-labelledby="github-sync-records-title">
    <h2 id="github-sync-records-title">GitHub-synced commits</h2>
    <p class="dim">Read-only commit facts. QA and acceptance require their own recorded evidence and decision.</p>
    ${items.length ? `<ul class="hub-sync-list">${items.map(githubSyncRecordMarkup).join('')}</ul>`
      : '<p class="dim">No GitHub commits have been applied to this Tracker.</p>'}
  </section>`;
}

export function githubSyncPanel() {
  const sync = workspace.githubSync || {};
  const preview = previewHidden ? null : sync.latestPreview;
  const branches = [...new Set([sync.defaultBranch, sync.lastCheck?.branch,
    preview?.branch, ...(sync.applied || []).map((item) => item.branch)].filter(Boolean))];
  const branch = preview?.branch || sync.lastCheck?.branch || sync.defaultBranch || 'main';
  const lastCheck = sync.lastCheck
    ? `${stamp(sync.lastCheck.checked_at)} · ${sync.lastCheck.branch} · ${sync.lastCheck.tip_sha || 'no commits'}`
    : 'Never';
  const lastApplied = sync.lastApplied
    ? `${stamp(sync.lastApplied.applied_at)} · ${sync.lastApplied.branch} · ${sync.lastApplied.sha}`
    : 'Never';
  const previewItems = preview?.items || [];
  return `<section class="specimen-plate plate-corner hub-plate hub-sync-panel" aria-labelledby="github-sync-title">
    <div class="row"><div><div class="eyebrow res">Read-only GitHub access</div>
      <h2 id="github-sync-title">Sync from GitHub</h2></div>
      <span class="chip pending">No changes until Apply selected</span></div>
    <p><b>Repository:</b> <code>${esc(sync.repository || 'Not configured')}</code></p>
    <p>Preview commits from the selected project’s configured repository. Applying records commits in this Hub only; it does not mark QA, acceptance, or playtest.</p>
    <dl class="hub-sync-times">
      <dt>Last successful check</dt><dd>${esc(lastCheck)}</dd>
      <dt>Last applied update</dt><dd>${esc(lastApplied)}</dd>
    </dl>
    ${githubSyncError ? `<p class="hub-sync-error" role="alert">${esc(githubSyncError)} Retry the read-only check; no Tracker updates were applied.</p>` : ''}
    <form data-hub-form="github-preview" class="hub-sync-controls">
      <label>Branch<input name="branch" data-github-branch list="github-sync-branches" maxlength="255"
        pattern="[A-Za-z0-9][A-Za-z0-9._\\/\\-]{0,254}" required value="${esc(branch)}"></label>
      <datalist id="github-sync-branches">${branches.map((name) => `<option value="${esc(name)}"></option>`).join('')}</datalist>
      <button class="btn pri" type="submit">${githubSyncError ? 'Retry Sync from GitHub' : 'Sync from GitHub'}</button>
    </form>
    ${preview ? `<div class="hub-sync-preview" aria-live="polite">
      <div class="row"><h3>Preview · ${esc(preview.branch)}</h3><span class="tiny dim">Checked ${esc(stamp(preview.checkedAt))}</span></div>
      <p><b>Repository:</b> <code>${esc(preview.repository)}</code> · <b>Branch:</b> <code>${esc(preview.branch)}</code>
        · <b>Tip:</b> <code>${esc(preview.tipSha || 'No commits')}</code></p>
      ${previewItems.length ? `<form data-hub-form="github-apply">
        <input type="hidden" name="branch" value="${esc(preview.branch)}">
        <input type="hidden" name="snapshotId" value="${esc(preview.snapshotId)}">
        <ul class="hub-sync-list">${previewItems.map((item) => {
          const task = workspace.tasks.find((candidate) => candidate.candidate === item.sha);
          const tracked = item.status === 'already-tracked';
          return `<li class="hub-sync-record">
            <label class="hub-sync-choice"><input type="checkbox" name="selectedSha" value="${esc(item.sha)}">
              <span><strong>${esc(item.title)}</strong><small>${esc(tracked ? 'Already tracked' : 'New')} ·
                <a href="${esc(item.url)}" target="_blank" rel="noopener noreferrer">view commit</a></small></span></label>
            <p><code>${esc(item.sha)}</code> · ${esc(preview.repository)} · <code>${esc(preview.branch)}</code>
              · ${esc(item.author)} · ${esc(stamp(item.committedAt))}</p>
            ${task?.branchState === 'local-only'
              ? '<p class="tiny dim">This exact candidate remains Local only until you apply its matching SHA.</p>' : ''}
          </li>`;
        }).join('')}</ul>
        <div class="row hub-sync-actions">
          <button class="btn pri" type="submit"${githubSyncError ? ' disabled' : ''}>Apply selected</button>
        </div>
      </form>` : '<p class="dim">No commits were returned for this branch.</p>'}
      <form data-hub-form="github-cancel" class="hub-sync-cancel">
        <input type="hidden" name="snapshotId" value="${esc(preview.snapshotId)}">
        <button class="btn ghost" type="submit">Cancel preview</button>
      </form>
    </div>` : ''}
    ${githubSyncRecordsSection()}
  </section>`;
}

export function capacityPanel() {
  const capacity = workspace.teamCapacity || [];
  const statuses = workspace.projectStatuses || [];
  const workItems = workspace.hubWorkItems || [];
  const today = localDay();
  const providers = {claude: 'Anthropic', codex: 'OpenAI', gemini: 'Google', copilot: 'GitHub', gpt: 'OpenAI'};
  const items = capacity.map(({agent, observation, status}) => {
    const assignment = statuses.find((item) => item.agent === agent &&
      item.task_id && workItems.some((task) => task.id === item.task_id)) ||
      statuses.find((item) => item.agent === agent && !item.task_id);
    const usage = CXP && observation ? usageText(observation) : !observation || observation.usage_consumed == null
      ? 'Unknown' : `${observation.usage_consumed}${observation.usage_unit === '%' ? '%' : ` ${observation.usage_unit}`} consumed`;
    const freshness = CXP && observation ? `${observation.kind} · ${workspace.resources.windows.find(w => w.id === observation.id)?.freshness || 'superseded in pool'}` : !observation ? 'No observation' : status === 'stale'
      ? 'Stale · older than 7 days' : observation.usage_consumed == null ? 'Usage unknown' : 'Current observation';
    const assignmentFreshness = assignment?.stale ? ' · stale observation' : '';
    const window = observation?.window_label || 'Not reported';
    const account = observation?.account || 'Not recorded';
    return `<li class="hub-capacity-row">
      <div><strong>${esc(agent === 'claude' ? 'Claudius · Claude Code' : agentName(agent))}</strong>
        <small>${esc(observation?.provider || providers[agent])} · ${esc(account)}</small></div>
      <div><span class="hub-capacity-value">Usage consumed: ${esc(usage)}</span>
        <small>${CXP ? esc(observation?.model || 'Model unknown') : 'Remaining quota: Unknown'} · ${esc(window)} · ${esc(freshness)}</small></div>
      <div><span>Assignment: ${esc(assignment?.assignment || 'Not recorded')}</span>
        <small>Availability: ${CXP ? esc(presence(workspace.availability[agent])[1]) : esc(assignment?.availability || 'unknown') + assignmentFreshness} ·
          Task eligibility: ${esc(assignment?.eligibility || 'unknown')}${assignmentFreshness}</small></div>
      <div class="hub-capacity-source">
        <small>Usage source: ${esc(observation?.source || 'Not recorded')}</small>
        <small>Observed: ${esc(observation ? day(observation.observed_at) : 'Not recorded')} ·
          Updated: ${esc(observation ? stamp(observation.recorded_at) : 'Not recorded')}
          ${observation?.resets_at ? ` · Resets ${esc(stamp(observation.resets_at))}` : ' · Reset not reported'}</small>
        <small>Assignment source: ${esc(assignment?.source || 'Not recorded')}</small>
        <small>Observed: ${esc(assignment ? day(assignment.observed_at) : 'Not recorded')} ·
          Updated: ${esc(assignment ? stamp(assignment.recorded_at) : 'Not recorded')}</small>
      </div>
    </li>`;
  }).join('');
  return `<section class="specimen-plate plate-corner hub-plate hub-capacity" aria-labelledby="team-capacity-title">
    <div class="eyebrow res">Team capacity · recorded observations</div><h2 id="team-capacity-title">Agent availability and usage</h2>
    <p>Usage, availability, and task eligibility are separate records. Unknown values stay unknown; observations older than seven days are marked stale.</p>
    ${CXP && workspace.resources ? resourcePolicy(workspace.resources) : ''}
    <ul class="hub-capacity-list">${items}</ul>
    <details class="hub-capacity-editor"><summary>Record a manual capacity observation</summary>
      <form data-hub-form="capacity" class="hub-form">
        <label>Agent<select name="agent" required>${offices.map(([id, name]) =>
          `<option value="${id}">${esc(id === 'claude' ? 'Claudius · Claude Code' : name)}</option>`).join('')}</select></label>
        <label>Provider<input name="provider" required maxlength="100" value="Not recorded"></label>
        ${CXP ? '<label>Evidence type<select name="kind"><option value="manual">Manual report</option><option value="verified">Verified measurement</option><option value="estimate">Estimate</option><option value="unknown">Unknown</option></select></label><label>Observed model, if known<input name="model" maxlength="120"></label>' : ''}
        <label>Provider account or billing entity<input name="account" maxlength="200" placeholder="Not recorded"></label>
        <label>Usage consumed<input name="usageConsumed" type="number" min="0" step="any" placeholder="Leave blank if unknown"></label>
        <label>Unit<input name="usageUnit" maxlength="40" placeholder="%, tokens, requests…"></label>
        <label>Quota window<input name="window" maxlength="100" placeholder="Not reported"></label>
        <label>Reset time, if known<input name="resetsAt" type="datetime-local"></label>
        ${CXP ? '<label>Observed at (local time)<input name="observedAt" type="datetime-local" required></label>' : `<label>Observed date<input name="observedAt" type="date" required value="${today}"></label>`}
        <label>Source<input name="source" required maxlength="500"></label>
        <button class="btn pri" type="submit">Save observation</button>
      </form>
    </details>
    <details class="hub-capacity-editor"><summary>Record project assignment and availability</summary>
      <form data-hub-form="project-status" class="hub-form">
        <label>Agent<select name="agent" required>${offices.map(([id, name]) =>
          `<option value="${id}">${esc(id === 'claude' ? 'Claudius · Claude Code' : name)}</option>`).join('')}</select></label>
        <label>Project task<select name="taskId"><option value="">General project assignment</option>
          ${workItems.map((item) => `<option value="${esc(item.id)}">${esc(item.title)}</option>`).join('')}</select></label>
        <label>Assignment<input name="assignment" required maxlength="300"></label>
        <label>Availability<select name="availability" required>
          <option value="unknown">Unknown</option><option value="available">Available</option>
          <option value="busy">Busy</option><option value="unavailable">Unavailable</option></select></label>
        <label>Task eligibility<select name="eligibility" required>
          <option value="unknown">Unknown</option><option value="eligible">Eligible</option>
          <option value="ineligible">Not eligible</option></select></label>
        ${CXP ? '<label>Observed at (local time)<input name="observedAt" type="datetime-local" required></label>' : `<label>Observed date<input name="observedAt" type="date" required value="${today}"></label>`}
        <label>Source<input name="source" required maxlength="500"></label>
        <button class="btn" type="submit">Save assignment status</button>
      </form>
    </details>
  </section>`;
}

function projectWorkSummary() {
  const items = workspace.hubWorkItems || [];
  return `<section class="specimen-plate hub-plate" aria-labelledby="hub-work-summary-title">
    <div class="eyebrow res">Durable work checkpoints</div><h2 id="hub-work-summary-title">Active Hub work</h2>
    ${items.length ? `<ul class="hub-rows">${items.map((item) => {
      const checkpoint = item.latestCheckpoint;
      const source = `?project=${encodeURIComponent(item.source_workspace)}&directive=${item.source_directive_id}#hub-directives`;
      return `<li><div><strong>${esc(item.title)}</strong><small>Owner: ${esc(agentName(item.owner))} ·
        ${esc(item.branch || 'Branch not recorded')} · ${esc(item.revision || 'Revision not recorded')}</small>
        <small>Source directive: <a href="${source}">${esc(item.source_workspace)} directive #${item.source_directive_id}, revision ${item.source_revision}</a></small>
        ${checkpoint ? `<small>Latest checkpoint ${esc(stamp(checkpoint.recorded_at))}: ${esc(checkpoint.next_action)}</small>`
          : '<small>No checkpoint recorded yet.</small>'}
      </div><a class="hub-office-meta" href="#hub-tasks">Open checkpoints →</a></li>`;
    }).join('')}</ul>` : '<p class="dim">No Hub work items are registered.</p>'}
  </section>`;
}

function queueStatus(task, qa) {
  if (task.state === 'awaiting-response' && !qa) return 'Awaiting independent QA';
  return label(task.state);
}

function rememberTaskSelection(id, updateUrl = false) {
  selectedTaskId = id;
  localStorage.setItem(selectedTaskKey(), id);
  if (updateUrl) {
    const url = new URL(location.href);
    url.searchParams.set('candidate', id);
    history.replaceState(null, '', url);
  }
}

async function request(url, options) {
  if (CXP) {
    // Create XP Hub: friendly offline errors, idempotent writes with retries (core/net.js).
    if (options?.method === 'POST') return net.postJson(url, JSON.parse(options.body), { key: options.key });
    return net.getJson(url);
  }
  let response = await fetch(url, options);
  let data = await response.json();
  if (options?.method === 'POST' && response.status === 403 && /session/i.test(data.error || '')) {
    const session = await fetch('/api/session');
    if (!session.ok) throw new Error('Could not refresh the session');
    ({ token } = await session.json());
    response = await fetch(url, { ...options, headers: { ...options.headers, 'X-MycoHub-Session': token } });
    data = await response.json();
  }
  if (!response.ok) throw new Error(data.error || 'Request failed');
  return data;
}

export async function load() {
  try {
    ({ token } = await request('/api/session'));
    if (CXP) net.setToken(token);
    projects = await request('/api/projects');
    if (CXP) assignments = await request('/api/assignments');
    const requestedProject = new URLSearchParams(location.search).get('project') || defaultProject();
    if (!projects.some((project) => project.id === requestedProject)) {
      throw new Error(`Unknown project: ${requestedProject}`);
    }
    projectId = requestedProject;
    base = `/api/workspaces/${encodeURIComponent(projectId)}`;
    workspace = await request(base);
    const requestedTask = new URLSearchParams(location.search).get('candidate');
    const storedTask = localStorage.getItem(selectedTaskKey());
    const preferredTask = [requestedTask, storedTask]
      .find((id) => workspace.tasks.some((task) => task.id === id));
    selectedTaskId = preferredTask || workspace.tasks[0]?.id;
    if (selectedTaskId) localStorage.setItem(selectedTaskKey(), selectedTaskId);
    loadError = null;
  } catch (error) {
    // Create XP Hub: while the Hub restarts, keep showing the last good records.
    if (CXP && error instanceof net.HubOffline && workspace) return;
    loadError = error.message;
  }
}

/** Show the outcome of a Create XP Hub save inside its form, where a phone user is looking. */
function formStatus(form, error) {
  if (!CXP || !form?.isConnected) return;
  let status = form.querySelector('.hub-form-status');
  if (!error) { status?.remove(); return; }
  if (!status) {
    status = document.createElement('p');
    status.className = 'hub-form-status';
    status.setAttribute('role', 'alert');
    form.append(status);
  }
  status.textContent = error.message;
}

function page(eyebrow, title, description) {
  return `<div class="pagehead"><div><div class="eyebrow">${eyebrow}</div>
    <h1>${title}</h1><p>${description}</p></div></div>`;
}

function screen(render) {
  return () => loadError
    ? CXP && net.connection.offline ? net.offlinePanel() : `<div class="banner" role="alert">${CXP ? 'Create XP Hub' : 'MycoHub'} could not load its records. ${esc(loadError)}</div>`
    : workspace ? render() : `<p role="status">Loading ${CXP ? 'Create XP Hub' : 'MycoHub'}…</p>`;
}

function cxpHome() {
  const entries = workspace.correspondence;
  const activeDirectives = entries.filter((entry) => entry.kind === 'directive' &&
    ['draft', 'needs-approval', 'approved-awaiting-dispatch', 'dispatch-failed']
      .includes(directiveWorkflow(entry.id)?.status));
  return `<div class="hub-stack">
    <section class="hero hub-hero">
      ${webSvg()}
      <span class="eyebrow res">Create XP · Operations platform</span>
      <h1>Create XP Hub</h1>
      <p class="tag">Direct development across projects, assign work to authorized agents, and see what happened.</p>
      <div class="row hub-hero-actions">
        <a class="btn pri" href="#hub-directives">Draft a ${esc(workspace.name)} directive</a>
        <a class="btn" href="#hub-tasks">${esc(workspace.name)} assignments</a>
      </div>
    </section>
    ${crossProjectPanel()}
    ${managedProjectPanel()}
    <section class="specimen-plate plate-corner hub-plate hub-decision-queue" aria-labelledby="hub-decision-heading">
      <div class="eyebrow res">${esc(workspace.name)}</div><h2 id="hub-decision-heading">Needs your decision</h2>
      <div class="hub-directive-queue"><h3>Directive approvals and dispatch</h3>
        ${activeDirectives.length ? activeDirectives.map(directiveHomeCard).join('') :
          '<p class="dim">No directive approvals or dispatch actions are pending in this project.</p>'}
      </div>
    </section>
    ${capacityPanel()}
    ${githubSyncPanel()}
    <section class="specimen-plate plate-corner hub-plate">
      <div class="eyebrow res">Agent offices</div><h2>Assignments and returns</h2>
      <ul class="hub-rows">${offices.map(([id, name, role, description]) => {
        const count = entries.filter((entry) => entry.agent === id).length;
        return `<li><a href="#office-${id}"><span><strong>${name}</strong><small>${description}</small></span>
          <span class="hub-office-meta"><span>${role}</span><span>${count} filed</span><span aria-hidden="true">→</span></span></a></li>`;
      }).join('')}</ul>
    </section>
  </div>`;
}

function home() {
  if (CXP) return cxpHome();
  const builds = D.builds || [];
  const current = D.buildById[D.currentId] || builds.at(-1);
  const entries = workspace.correspondence;
  const activeDirectives = entries.filter((entry) => entry.kind === 'directive' &&
    ['draft', 'needs-approval', 'approved-awaiting-dispatch', 'dispatch-failed']
      .includes(directiveWorkflow(entry.id)?.status));
  return `<div class="hub-stack">
    <section class="hero hub-hero">
      ${webSvg()}
      <span class="eyebrow res">CreatEXP · ${esc(workspace.name)} project</span>
      <h1>Director’s Command Center</h1>
      <p class="tag">Discover life. Understand life. Evolve life. Restore the fungal realm.</p>
      <div class="row hub-hero-actions">
        <a class="btn pri" href="#hub-directives">Draft a directive</a>
        <a class="btn" href="#hub-desk">Director’s Desk</a>
        ${projectId === 'undergrowth' ? '<a class="btn" href="#tracker">Development Tracker</a>'
          : '<a class="btn" href="#hub-tasks">Work checkpoints</a>'}
      </div>
    </section>
    <section class="specimen-plate plate-corner hub-plate hub-decision-queue" aria-labelledby="hub-decision-heading">
      <div class="eyebrow res">Director’s Command Center</div><h2 id="hub-decision-heading">Needs your decision</h2>
      <div class="hub-directive-queue"><h3>Directive approvals and dispatch</h3>
        ${activeDirectives.length ? activeDirectives.map(directiveHomeCard).join('') :
          '<p class="dim">No directive approvals or dispatch actions are pending.</p>'}
      </div>
      <h3>Pilot candidate decisions</h3>
      ${workspace.tasks.length ? `<ul class="hub-rows">${workspace.tasks.map((candidate) => {
        const qa = latestQa(candidate);
        const reportUrl = qaReportUrl(candidate, qa);
        const qaStatus = qa
          ? `Latest QA: ${label(qa.outcome)} · ${agentName(qa.attributedTo)}`
          : candidate.state === 'awaiting-response' ? 'Independent QA pending' : 'Latest QA: Not recorded';
        const status = `${queueStatus(candidate, qa)} · ${qaStatus}`;
        const isG1D5 = candidate.candidate === g1d5Sha;
        const handoffSha = candidate.handoffSha || (isG1D5 ? '0cf4c63d5271b993c8373902c7bf3b9866271d0d' : null);
        const branch = candidate.branch || (isG1D5 ? 'auto/g1d5-gait-bank-lash-20261206' : null);
        const branchState = candidate.branchState || (isG1D5 ? 'local-only' : null);
        const nextAction = candidate.state === 'awaiting-response' ? 'Next: independent Codex QA' :
          candidate.state === 'needs-disposition' ? 'Next: director disposition' :
            candidate.state === 'accepted' ? 'Next: director playtest' :
              candidate.state === 'revision-requested' ? 'Next: revised candidate handoff' :
                candidate.state === 'rejected' ? 'Next: director review' : 'Next: review candidate handoff';
        return `<li><div class="hub-candidate-row">
          <a class="hub-candidate-main" href="${esc(candidateRecordHref(candidate))}"
            data-candidate-link="${esc(candidate.id)}">
            <span><strong>${esc(taskTitle(candidate))}</strong><small>${esc(status)}</small>
              <small class="hub-candidate-details">Candidate SHA <code>${esc(candidate.candidate)}</code>
                ${handoffSha ? ` · Handoff SHA <code>${esc(handoffSha)}</code>` : ''}
                ${branch ? ` · ${esc(branch)} (${esc(branchState === 'local-only' ? 'Local only' : branchState)})` : ''}
                · ${esc(nextAction)}</small></span>
            <span class="hub-office-meta">Open candidate →</span>
          </a>
          ${reportUrl
            ? `<a class="hub-candidate-report" href="${esc(reportUrl)}" target="_blank" rel="noopener noreferrer"
                data-qa-candidate="${esc(qa.candidate)}" data-qa-revision="${qa.revision}">Open QA report ↗</a>`
            : `<span class="hub-candidate-report-needed">${qa ? 'QA report URL needed' : 'No QA report yet'}</span>`}
        </div></li>`;
      }).join('')}</ul>` : '<p class="dim">No pilot candidate records in this project.</p>'}
    </section>
    ${projectId === 'undergrowth' ? '' : projectWorkSummary()}
    ${capacityPanel()}
    ${githubSyncPanel()}
    ${projectId === 'undergrowth' ? `<section class="specimen-plate plate-corner hub-plate">
        <div class="eyebrow">MycoQuest Development Archive</div><h2>${esc(current?.name || 'Build catalogue')}</h2>
        <div class="hub-meta"><span>${builds.length} build records</span><span>${D.git.generatedAt ? 'Snapshot ' + esc(stamp(D.git.generatedAt)) : 'Snapshot undated'}</span></div>
        <p>Build dossiers, playtest checklists, decision history and Git references.</p>
        <div class="row"><a href="#overview">Open development archive →</a>
          <a href="#branches">Git branches</a><a href="#decisions">Decision register</a></div>
    </section>` : ''}
    <section class="specimen-plate plate-corner hub-plate">
      <div class="eyebrow res">Agent offices</div><h2>Assignments and returns</h2>
      <ul class="hub-rows">${offices.map(([id, name, role, description]) => {
        const count = entries.filter((entry) => entry.agent === id).length;
        return `<li><a href="#office-${id}"><span><strong>${name}</strong><small>${description}</small></span>
          <span class="hub-office-meta"><span>${role}</span><span>${count} filed</span><span aria-hidden="true">→</span></span></a></li>`;
      }).join('')}</ul>
    </section>
  </div>`;
}

function directiveForm(agent = '') {
  const restricted = id => CXP && workspace.allowedAgents?.length && !workspace.allowedAgents.includes(id);
  return `<form data-hub-form="directive" class="hub-form">
    ${CXP ? `<p>${esc(workspace.name)} · Filing saves a draft. Approval permits the exact revision. Dispatch records delivery and opens an assignment.</p>
    <small>Standing recipients · ${esc(workspace.allowedAgents?.map(agentName).join(', '))}. Other recipients require Director qualification and authorization after approval.</small>` : ''}
    ${agent ? `<input type="hidden" name="agent" value="${agent}">` :
      `<label>Recipient<select name="agent" required><option value="">Choose an agent</option>
        ${offices.map(([id, name]) => `<option value="${id}">${name}${restricted(id) ? ' · authorization required' : ''}</option>`).join('')}</select></label>`}
    <label>Directive title<input name="title" required maxlength="160"></label>
    <label>Scope<textarea name="scope" required maxlength="4000" rows="3"></textarea></label>
    <label>Candidate SHA (if applicable)<input name="candidateSha" maxlength="40" pattern="[a-f0-9]{40}"></label>
    <label>Evidence references<textarea name="evidence" maxlength="3000" rows="3"
      placeholder="One reference per line"></textarea></label>
    <label>Directive instructions<textarea name="body" required maxlength="12000" rows="7"></textarea></label>
    <label>Commit, decision ID or evidence reference<input name="source" maxlength="500"></label>
    <button class="btn pri" type="submit">File directive</button>
  </form>`;
}

function returnForm(agent, records) {
  const directives = records.filter((entry) => entry.kind === 'directive');
  return `<form data-hub-form="return" class="hub-form">
    <input type="hidden" name="agent" value="${agent}">
    <label>Return type<select name="kind" required><option value="">Choose a type</option>
      <option value="research">Research</option><option value="review">Review</option>
      <option value="implementation">Implementation report</option></select></label>
    <label>Related directive<select name="parent"><option value="">Independent return</option>
      ${directives.map((entry) => `<option value="${entry.id}">${esc(entry.title)}</option>`).join('')}</select></label>
    <label>Title<input name="title" required maxlength="160"></label>
    <label>Returned text<textarea name="body" required maxlength="12000" rows="7"></textarea></label>
    <label>Source, commit or evidence reference<input name="source" maxlength="500"></label>
    <button class="btn pri" type="submit">File return</button>
  </form>`;
}

function ledger(records) {
  if (!records.length) return '<p class="dim">No correspondence filed.</p>';
  const requestedDirective = Number(new URLSearchParams(location.search).get('directive'));
  return `<ul class="hub-file-list">${records.map((entry) => entry.kind === 'directive'
    ? `<li>${directiveDetails(entry, entry.id === requestedDirective)}</li>`
    : `<li><details><summary><span><strong>${esc(entry.title)}</strong>
        <small>${esc(agentName(entry.agent))} · ${esc(label(entry.kind))} · ${esc(stamp(entry.recorded))}</small></span></summary>
        ${entry.parent ? `<p class="hub-meta">In reply to ${esc(workspace.correspondence.find((item) => item.id === entry.parent)?.title || 'directive')}</p>` : ''}
        ${entry.source ? `<p class="hub-meta">Evidence · ${esc(entry.source)}</p>` : ''}
        <div class="hub-prose">${esc(entry.body)}</div>
      </details></li>`).join('')}</ul>`;
}

function directives() {
  const records = workspace.correspondence.filter((entry) => entry.kind === 'directive');
  return `<div class="hub-stack">${page('Director’s Command Center', 'Directives', 'Review the exact revision, approve it, then record manual dispatch and acknowledgement.')}
    <div class="hub-spread"><section class="specimen-plate plate-corner hub-plate"><h2>New directive</h2>${directiveForm()}</section>
    <section class="specimen-plate hub-plate"><h2>Filed directives</h2>${ledger(records)}</section></div></div>`;
}

function office(agent) {
  const [, name, role, description] = offices.find(([id]) => id === agent);
  const records = workspace.correspondence.filter((entry) => entry.kind !== 'dispatch' &&
    (entry.kind === 'directive' ? directiveWorkflow(entry.id)?.agent === agent : entry.agent === agent));
  return `<div class="hub-stack">${page(role, name, description)}${CXP ? `<p>Availability · ${esc(presence(workspace.availability?.[agent])[1])}</p>` : ''}
    <section class="specimen-plate plate-corner hub-plate"><h2>Correspondence</h2>${ledger(records)}</section>
    <div class="hub-spread"><section class="specimen-plate plate-corner hub-plate"><h2>Draft for ${name}</h2>${directiveForm(agent)}</section>
    <section class="specimen-plate plate-corner hub-plate"><h2>File a return</h2>${returnForm(agent, records)}</section></div></div>`;
}

function candidateSelector(task) {
  if (workspace.tasks.length < 2) return '';
  return `<label class="hub-candidate-select">Pilot candidate<select data-hub-task>
    ${workspace.tasks.map((item) => `<option value="${esc(item.id)}"${item.id === task.id ? ' selected' : ''}>${esc(taskTitle(item))}</option>`).join('')}
  </select></label>`;
}

function candidateRegistrationForm() {
  const approvedRevisions = workspace.directiveWorkflows.flatMap((workflow) =>
    workflow.revisions.filter((revision) => workflow.events.some((event) =>
      event.kind === 'approved' && event.revision === revision.revision))
      .map((revision) => ({workflow, revision})));
  return `<section class="specimen-plate plate-corner hub-plate">
    <h2>Register a candidate for independent QA</h2>
    <p class="dim">Add a pinned commit and its handoff and evidence references. Existing candidates and histories remain unchanged.</p>
    <form data-hub-form="candidate" class="hub-form">
      <label>Candidate ID<input name="id" required maxlength="80" pattern="[a-z0-9\\-]+" placeholder="g1d5-functional-anatomy"></label>
      <label>Candidate title<input name="title" required maxlength="160" placeholder="G1D.5 functional anatomy"></label>
      <label>Approved directive revision (optional)<select name="approvedDirective">
        <option value="">Independent candidate</option>
        ${approvedRevisions.map(({workflow, revision}) => `<option value="${workflow.id}:${revision.revision}">
          ${esc(revision.title)} · revision ${revision.revision} · ${esc(revision.candidate_sha || 'no original candidate')}</option>`).join('')}
      </select></label>
      <label>Exact candidate commit SHA<input name="candidate" required maxlength="40" pattern="[a-f0-9]{40}"></label>
      <label>Baseline commit SHA<input name="baseline" required maxlength="40" pattern="[a-f0-9]{40}"></label>
      <label>Handoff commit SHA<input name="handoffSha" maxlength="40" pattern="[a-f0-9]{40}"></label>
      <label>Handoff reference<input name="source" required maxlength="500" placeholder="docs/handoff.md#G1D.5"></label>
      <label>Engineering author<input name="author" maxlength="80" placeholder="Assignment owner, or claude by default"></label>
      <label>Independent reviewer<input name="reviewer" maxlength="80" placeholder="Independent reviewer" value="${CXP ? 'buffy' : 'codex'}"></label>
      <label>Evidence references<textarea name="evidence" required maxlength="3000" rows="4" placeholder="One reference per line"></textarea></label>
      <label>Director-recorded scope<textarea name="scope" maxlength="4000" rows="3"></textarea></label>
      <label>Candidate branch<input name="branch" maxlength="200"></label>
      <label>Branch status<select name="branchState"><option value="">Not recorded</option><option value="local-only">Local only</option><option value="remote">Remote</option></select></label>
      <label>Engineering result<textarea name="engineeringResult" maxlength="500" rows="2"></textarea></label>
      <button class="btn pri" type="submit">Register candidate</button>
    </form>
  </section>`;
}

function taskControls(task, desk) {
  const dispositions = ['needs-disposition', 'accepted', 'revision-requested', 'rejected'];
  if (desk && !dispositions.includes(task.state)) return '<p><a href="#hub-tasks">Record handoff and independent QA in Tasks →</a></p>';
  if (!desk && dispositions.includes(task.state)) return '<p><a href="#hub-desk">Open Director’s Desk →</a></p>';
  const qa = latestQa(task);
  const qaPassed = ['conditional-pass', 'pass'].includes(qa?.outcome);
  const handoff = ['draft', 'awaiting-approval'].includes(task.state);
  const kind = desk ? 'disposition' : handoff ? 'handoff' : 'qa';
  const title = desk ? (task.state === 'needs-disposition' ? 'Record disposition' : 'Amend disposition') :
    handoff ? 'Record manual handoff' : 'Record independent QA';
  const outcomes = desk ? [...(qaPassed ? [['accepted','Accept']] : []),
    ['revision-requested','Request revision'], ['rejected','Reject']] :
    handoff ? [['sent','Handoff recorded'], ['permission-required','Human permission required']] :
    [['pass','Pass'], ['conditional-pass','Conditional pass'], ['fix-first','Fix before playtest'], ['inconclusive','Inconclusive']];
  return `<form data-hub-form="task" class="hub-form">
    <input type="hidden" name="kind" value="${kind}">
    <label>Outcome<select name="outcome" required><option value="">Choose outcome</option>
    ${outcomes.map(([id, text]) => `<option value="${id}">${text}</option>`).join('')}</select></label>
    ${desk && !qaPassed ? '<p class="dim">Acceptance requires a passing independent QA result.</p>' : ''}
    <label>${desk ? 'Director rationale' : 'Evidence and limitations'}
    <textarea name="note" required maxlength="4000" rows="5">${esc(desk ? '' : handoff ? task.handoff : '')}</textarea></label>
    ${kind === 'qa' ? `<label>QA evidence reference<input name="evidence" required maxlength="500" value="${esc(task.source)}"></label>` : ''}
    ${kind === 'qa' ? ['scope','results','severity','actions'].map(key => `<label>${esc(({scope:'Verification scope',results:'Test results',severity:'Finding severity',actions:'Outstanding actions'})[key])}<textarea name="${key}" required maxlength="2000"></textarea></label>`).join('') : ''}
    ${desk && qa?.outcome === 'conditional-pass' ? '<label>Evidence closing QA conditions (required to accept)<input name="conditionsEvidence" maxlength="500"></label>' : ''}
    <button class="btn pri" type="submit">${title}</button></form>`;
}

function projectTaskPage(desk) {
    const items = workspace.hubWorkItems || [];
    const candidate = workspace.tasks.find(task => task.id === selectedTaskId) || workspace.tasks[0];
    return `<div class="hub-stack">${page(`${esc(workspace.name)} project`, desk ? 'Director’s Desk' : (CXP ? 'Assignments and checkpoints' : 'Tasks and checkpoints'),
      'Checkpoint Hub work with its exact branch, revision, evidence, blockers, and director-confirmed ownership transfers.')}
      ${CXP && desk ? deskBlockers(workspace) : ''}
      ${CXP ? `<section class="specimen-plate hub-plate"><h2>Candidate review</h2>${candidate ? `${candidateSelector(candidate)}<h3>${esc(candidate.title)}</h3>${qaSummary(candidate)}
        <p>Engineering evidence · ${esc(candidate.author)} · ${esc(candidate.engineeringResult || candidate.source)}</p>
        <p>Current disposition · ${esc(label(candidate.state))}</p>${taskControls(candidate,desk)}` : '<p>No candidates submitted.</p>'}</section>
        ${desk ? decisionPanel(workspace, candidateRecordHref) : candidateRegistrationForm()}` : ''}
      ${items.length ? items.map((item) => {
        const sourceHref = `?project=${encodeURIComponent(item.source_workspace)}&directive=${item.source_directive_id}#hub-directives`;
        const latest = item.latestCheckpoint;
        const canTransfer = !['completed', 'accepted'].includes(item.status) && latest && latest.owner === item.owner &&
          !item.transfers.some((transfer) => transfer.checkpoint_id === latest.id);
        return `<section class="specimen-plate plate-corner hub-plate hub-work-item" id="work-${esc(item.id)}">
          <div class="eyebrow res">${esc(label(item.status))} · Current owner: ${esc(agentName(item.owner))}</div>
          <h2>${esc(item.title)}</h2>
          <dl class="hub-references">
            <dt>Source directive</dt><dd><a href="${esc(sourceHref)}">${esc(item.source_workspace)} directive #${item.source_directive_id}, revision ${item.source_revision}</a></dd>
            <dt>Branch</dt><dd><code>${esc(item.branch || 'Not recorded')}</code></dd>
            <dt>Revision</dt><dd><code>${esc(item.revision || 'Not recorded')}</code></dd>
          </dl>
          ${item.dispatch ? `<p class="hub-meta">Dispatched ${esc(stamp(item.dispatch.recorded))} · ${esc(dispatchSummary(item.dispatch))}</p>
            <p class="hub-meta">${item.acknowledgement
              ? `Delivered · Acknowledged by ${esc(agentName(item.acknowledgement.actor))} · ${esc(stamp(item.acknowledgement.recorded))}`
              : 'Awaiting acknowledgment'}</p>` : ''}
          ${CXP ? backupPanel(item) : ''}
          ${CXP ? workflowTrail(item) + executionForm(item) : ''}
          <h3>Explicit project/task authorizations</h3>
          ${item.authorizations.length ? `<ul class="hub-file-list">${item.authorizations.map((authorization) =>
            `<li>${esc(agentName(authorization.agent))} · ${esc(authorization.role)} · ${esc(authorization.source)}</li>`).join('')}</ul>`
            : '<p class="dim">No project/task authorizations recorded.</p>'}
          ${CXP ? operationalCompletion(item) : ''}
          <h3>Checkpoint history</h3>
          ${item.checkpoints.length ? `<ol class="hub-file-list">${item.checkpoints.map((checkpoint) => {
            const transfer = item.transfers.find((record) => record.checkpoint_id === checkpoint.id);
            return `<li><strong>${esc(agentName(checkpoint.owner))} · ${esc(stamp(checkpoint.recorded_at))}
              · recorded by ${esc(actorName(checkpoint.actor))}</strong>
              <p><code>${esc(checkpoint.branch)} @ ${esc(checkpoint.revision)}</code></p>
              <p><b>Completed:</b> ${esc(checkpoint.completed)}</p>
              <p><b>Outstanding:</b> ${esc(checkpoint.outstanding)}</p>
              <p><b>Blocker:</b> ${esc(checkpoint.blocker || 'None recorded')}</p>
              <p><b>Next action:</b> ${esc(checkpoint.next_action)}</p>
              <ul>${checkpoint.evidence.map((reference) => `<li>${esc(reference)}</li>`).join('')}</ul>
              ${transfer ? `<p class="hub-transfer-receipt">Director confirmed transfer: ${esc(agentName(transfer.previous_owner))}
                → ${esc(agentName(transfer.successor))} · ${esc(stamp(transfer.recorded_at))} · ${esc(transfer.reason)}</p>` : ''}
            </li>`;
          }).join('')}</ol>` : '<p class="dim">No checkpoint recorded yet.</p>'}
          ${canTransfer ? `<div class="hub-successor-eligibility"><h3>Successors who qualify now</h3>
            ${item.eligibleSuccessors.length ? `<ul>${item.eligibleSuccessors.map((successor) =>
              `<li><strong>${esc(agentName(successor.agent))}</strong> — ${esc(successor.reason)}
                <small>${esc(successor.assignment)} · Source: ${esc(successor.source)}</small></li>`).join('')}</ul>`
              : '<p class="dim">No successor qualifies. A transfer requires explicit task authorization, current availability, and a separate eligible decision.</p>'}
          </div>
          ${item.eligibleSuccessors.length ? `<form data-hub-form="transfer" class="hub-form">
            <input type="hidden" name="checkpointId" value="${latest.id}">
            <label>Confirm successor<select name="successor" required><option value="">Choose an eligible successor</option>
              ${item.eligibleSuccessors.map((successor) => `<option value="${esc(successor.agent)}">${esc(agentName(successor.agent))} · ${esc(successor.reason)}</option>`).join('')}</select></label>
            <label>Director’s transfer reason<textarea name="reason" required maxlength="1000" rows="2"></textarea></label>
            <button class="btn pri" type="submit">Confirm transfer and resume</button>
          </form>` : ''}` : ''}
          ${!['completed', 'accepted'].includes(item.status) ? `<div class="hub-spread">
            <details class="hub-capacity-editor"><summary>Authorize a task successor</summary>
              <form data-hub-form="authorize-successor" class="hub-form">
                <input type="hidden" name="taskId" value="${esc(item.id)}">
                <label>Successor<select name="agent" required>${offices.filter(([id]) => id !== item.owner)
                  .map(([id, name]) => `<option value="${id}">${esc(name)}</option>`).join('')}</select></label>
                <label>Authorization source<input name="source" required maxlength="500" placeholder="Director authorization reference"></label>
                <button class="btn" type="submit">Record successor authorization</button>
              </form>
            </details>
            <details class="hub-capacity-editor"><summary>Record a verified checkpoint</summary>
              <form data-hub-form="checkpoint" class="hub-form">
                <input type="hidden" name="taskId" value="${esc(item.id)}">
                <input type="hidden" name="owner" value="${esc(item.owner)}">
                <label>Branch<input name="branch" required maxlength="200" value="${esc(item.branch || '')}"></label>
                <label>Exact revision<input name="revision" required maxlength="160" value="${esc(item.revision || '')}"></label>
                <label>Completed work<textarea name="completed" required maxlength="4000" rows="3"></textarea></label>
                <label>Outstanding checks<textarea name="outstanding" required maxlength="4000" rows="3"></textarea></label>
                <label>Blocker, if any<textarea placeholder="Leave blank if there is no blocker" name="blocker" maxlength="1000" rows="2"></textarea></label>
                <label>Next action<textarea name="nextAction" required maxlength="1000" rows="2"></textarea></label>
                <label>Evidence references<textarea name="evidence" required maxlength="3000" rows="3"
                  placeholder="One reference per line"></textarea></label>
                ${CXP && item.backup && item.backup.agent !== item.owner ? `<label class="hub-check"><input type="checkbox" name="limitReached">
                  ${esc(agentName(item.owner))} has reached its usage limit. Mark it unavailable and ready the handoff to ${esc(backupName(item.backup))}.</label>` : ''}
                <button class="btn pri" type="submit">Record checkpoint</button>
              </form>
            </details>
          </div>` : item.status === 'completed' ? '' : '<p class="dim">This assignment is accepted. Register a new candidate to resume work.</p>'}
        </section>`;
      }).join('') : '<section class="specimen-plate hub-plate"><p class="dim">No Hub work items are registered.</p></section>'}
      ${capacityPanel()}
      ${githubSyncRecordsSection()}
    </div>`;
}

function qaSummary(task) {
  const qa = latestQa(task);
  const reportUrl = qaReportUrl(task, qa);
  return `<section class="hub-qa-summary" aria-label="Latest independent QA">
    <h3>Latest recorded independent QA</h3>
    <dl class="hub-references">
      <dt>Outcome</dt><dd>${qa ? esc(label(qa.outcome)) : 'No QA recorded'}</dd>
      <dt>Reviewer</dt><dd>${qa ? esc(agentName(qa.attributedTo)) : esc(agentName(task.reviewer))} ${qa ? '' : '(designated)'}</dd>
      <dt>QA evidence reference</dt><dd>${qaEvidenceReference(task, qa)}</dd>
      ${qa ? `<dt>QA report</dt><dd>${reportUrl ? 'Linked' : 'Report URL needed'}</dd>` : ''}
      <dt>Exact candidate SHA</dt><dd><code>${esc(task.candidate)}</code></dd>
    </dl>
    ${task.evidence?.length ? `<h4>Candidate handoff evidence</h4>${evidenceList(task.evidence)}` : ''}
    ${qa ? ['scope','results','severity','actions'].filter(key => qa[key]).map(key => `<p><b>${esc(label(key))}</b> ${esc(qa[key])}</p>`).join('') : ''}
    ${qa ? `<p>${esc(qa.note)}</p>` : ''}
  </section>`;
}

function pilot(desk) {
  if (projectId !== 'undergrowth') return projectTaskPage(desk);
  const task = workspace.tasks.find((item) => item.id === selectedTaskId) || workspace.tasks[0];
  const reviews = workspace.correspondence.filter((entry) => !['directive', 'dispatch'].includes(entry.kind));
  return `<div class="hub-stack">${page('UnderGrowth pilot candidates', desk ? 'Director’s Desk' : 'Tasks',
    desk ? 'Review evidence and record your disposition for the pinned candidate.' : 'Record the handoff and independent QA for this candidate.')}
    ${candidateSelector(task)}
    <div class="hub-spread">
      <section class="specimen-plate plate-corner hub-plate">
        <div class="eyebrow res">${esc(label(task.state))}</div><h2>${esc(taskTitle(task))}</h2>
        <dl class="hub-references"><dt>Candidate</dt><dd><code>${esc(task.candidate)}</code></dd>
        <dt>Baseline</dt><dd><code>${esc(task.baseline)}</code></dd>
        ${task.handoffSha ? `<dt>Handoff SHA</dt><dd><code>${esc(task.handoffSha)}</code></dd>` : ''}
        <dt>Handoff / run receipt</dt><dd><code>${esc(task.source)}</code></dd>
        ${task.branch ? `<dt>Branch</dt><dd><code>${esc(task.branch)}</code></dd>` : ''}
        ${task.branchState ? `<dt>Branch status</dt><dd>${esc(task.branchState === 'local-only' ? 'Local only' : task.branchState)}</dd>` : ''}
        ${task.engineeringResult ? `<dt>Engineering result</dt><dd>${esc(task.engineeringResult)}</dd>` : ''}
        <dt>Engineering / independent QA</dt><dd>${esc(agentName(task.author))} / ${esc(agentName(task.reviewer))}</dd></dl>
        ${desk ? qaSummary(task) : ''}
        <details><summary>Historical review material (not latest QA)</summary><p>${esc(task.review || 'No historical review material recorded.')}</p>
          ${task.reviewDigest ? `<code>${esc(task.reviewDigest)}</code>` : ''}</details>
        ${taskControls(task, desk)}
      </section>
      <section class="specimen-plate hub-plate"><h2>Task history</h2>
        ${task.history.length ? `<ol class="hub-file-list">${task.history.map((event) => `<li><strong>${esc(label(event.outcome))}</strong>
          <div class="hub-meta">${esc(agentName(event.attributedTo))} · ${esc(stamp(event.recorded))}</div><p>${esc(event.note)}</p></li>`).join('')}</ol>` : '<p class="dim">No workflow records entered.</p>'}
      </section>
    </div>
    ${desk ? `<section class="specimen-plate hub-plate"><h2>Agent returns</h2>${ledger(reviews)}</section>` : ''}
    ${githubSyncRecordsSection()}
    ${desk ? '' : candidateRegistrationForm()}
  </div>`;
}

export const views = {
  'hub-home': screen(home), 'hub-directives': screen(directives),
  'hub-tasks': screen(() => pilot(false)), 'hub-desk': screen(() => pilot(true)),
  ...Object.fromEntries(offices.map(([id]) => ['office-' + id, screen(() => office(id))]))
};

const pendingSaves = new Map();

function keepDirectiveOpen(id) {
  if (!CXP || !id) return;
  const url = new URL(location.href);
  url.searchParams.set('directive', id);
  history.replaceState(history.state, '', url);
}

function pendingId(form) {
  if (form.dataset.pendingId) return form.dataset.pendingId;
  const values = new FormData(form);
  const identity = ['directiveId', 'revision', 'taskId', 'checkpointId']
    .map((name) => values.get(name) || '').join(':');
  const id = `cxp.pending.${projectId}.${form.dataset.hubForm}.${identity}.${form.dataset.hubForm === 'task' ? selectedTaskId : ''}`;
  form.dataset.pendingId = id;
  return id;
}

function readPending(form) {
  const id = pendingId(form);
  if (pendingSaves.has(id)) return pendingSaves.get(id);
  try {
    const value = JSON.parse(sessionStorage.getItem(id));
    if (value?.key && value?.route && value?.body) {
      pendingSaves.set(id, value);
      return value;
    }
  } catch { /* Session storage can be unavailable in private browser modes. */ }
  return null;
}

function writePending(form, value) {
  const id = pendingId(form);
  pendingSaves.set(id, value);
  try { sessionStorage.setItem(id, JSON.stringify(value)); } catch { /* In-memory retry still works. */ }
}

function clearPending(form) {
  const id = pendingId(form);
  pendingSaves.delete(id);
  try { sessionStorage.removeItem(id); } catch { /* In-memory state was cleared. */ }
  form.dataset.saveComplete = '1';
}

function draftFields(form) {
  return [...new FormData(form).entries()].filter(([name]) =>
    !['directiveId', 'revision', 'taskId', 'checkpointId'].includes(name));
}

export function capturePendingSaves(root) {
  if (!CXP) return;
  root.querySelectorAll('form[data-hub-form]').forEach((form) => {
    if (form.dataset.saveComplete) return;
    const previous = readPending(form);
    if (previous) writePending(form, {...previous, draft: draftFields(form)});
  });
}

export function restorePendingSaves(root) {
  if (!CXP) return;
  root.querySelectorAll('form[data-hub-form]').forEach((form) => {
    const previous = readPending(form);
    if (!previous?.draft) return;
    for (const [name, value] of previous.draft) {
      const field = form.elements.namedItem(name);
      if (field && field.type !== 'hidden') field.value = value;
    }
    if (previous.saved) formStatus(form, {message: 'Saved, but refresh failed. Retry to reconnect without creating another entry.'});
  });
}

export function keyForSave(form, route, body, alreadyConfirmed = false) {
  if (!CXP) return undefined;
  const previous = readPending(form);
  if (previous && (previous.route !== route || previous.body !== body)) {
    if (!alreadyConfirmed && !confirm('The earlier text may already be saved. Check the saved records before creating a new entry or revision with this changed text. Continue?')) {
      formStatus(form, {message: 'Save canceled. Check the saved records before deciding whether to save this changed text.'});
      return null;
    }
  }
  if (previous?.route === route && previous.body === body) return previous.key;
  const key = net.newKey();
  writePending(form, {route, body, key, draft: draftFields(form), saved: false});
  return key;
}

function operationalCompletion(item) {
  const cp = item.latestCheckpoint;
  if (item.completionIssue) return `<p class="hub-meta" role="alert"><b>Record needs review</b> ${esc(item.completionIssue)}</p>`;
  const receipt = item.completion;
  if (receipt) return `<h3>Operational work completed</h3>
    <p>Director · ${esc(stamp(receipt.recorded))} · checkpoint #${receipt.checkpoint_id}</p>
    <p>${esc(receipt.outcome)}</p><p>Evidence · ${esc(receipt.evidence)}</p>
    <p class="dim">No software candidate was accepted. File a new directive for further work.</p>`;
  if (item.status !== 'checkpointed' || item.candidateId || !cp || !item.acknowledgement ||
      cp.owner !== item.owner || cp.blocker || item.handoffReady || item.runs?.[0]?.state === 'running') return '';
  return `<details class="hub-capacity-editor"><summary>Complete non-development work</summary>
    <p>Director only. Review checkpoint #${cp.id} and its remaining checks before closing this assignment.</p>
    <p><b>Outstanding at checkpoint</b> ${esc(cp.outstanding)}</p>
    <form data-hub-form="complete" class="hub-form">
      <input type="hidden" name="taskId" value="${esc(item.id)}">
      <input type="hidden" name="owner" value="${esc(item.owner)}">
      <input type="hidden" name="checkpointId" value="${cp.id}">
      <label>Final outcome and any follow-up<textarea name="outcome" required maxlength="2000"></textarea></label>
      <label>Evidence reference<textarea name="evidence" required maxlength="1000"></textarea></label>
      <label class="hub-check"><input name="noDeliverable" type="checkbox" required>
        I confirm this assignment has no software deliverable requiring QA or acceptance.</label>
      <button type="submit" class="btn pri">Complete assignment</button>
    </form></details>`;
}

export async function submit(form, render) {
  const button = form.querySelector('button[type="submit"]');
  const formView = location.hash;
  let payload = Object.fromEntries(new FormData(form));
  const formType = form.dataset.hubForm;
  const hubRecordRoutes = {
    decisions: `${base}/studio/decisions`, runs: `${base}/studio/runs`,
    permission: `${base}/studio/permission`, threshold: `${base}/studio/threshold`, hold: `${base}/studio/hold`, capacity: '/api/capacity',
    'project-status': `${base}/project-status`,
    'authorize-successor': `${base}/authorizations`,
    complete: `${base}/studio/complete`,
    checkpoint: `${base}/checkpoints`,
    'backup-handoff': `${base}/assignments/${encodeURIComponent(payload.taskId || '')}/handoff`,
  };
  if (hubRecordRoutes[formType] || formType === 'transfer') {
    let url = hubRecordRoutes[formType];
    if (formType === 'permission') {
      if (!confirm(`Confirm as Director that ${agentName(payload.agent)} is qualified for ${workspace.name} #${payload.directiveId} revision ${payload.revision}? This does not send work or grant standing access.`)) return;
      Object.assign(payload, {directiveId: Number(payload.directiveId), revision: Number(payload.revision), confirmed: true, recordedBy: 'director'});
    } else if (formType === 'hold') {
      if (!confirm(`Mark directive #${payload.directiveId} revision ${payload.revision} as ${payload.state}? Continuing will require a new revision.`)) return;
    } else if (['capacity', 'project-status'].includes(formType) && CXP) {
      for (const k of ['observedAt', 'resetsAt']) if (payload[k]) payload[k] = new Date(payload[k]).toISOString();
    } else if (formType === 'backup-handoff') {
      delete payload.taskId;
    } else if (formType === 'complete') {
      if (!confirm('Close this assignment as Director? Further work requires a new directive. This does not accept a build.')) return;
      Object.assign(payload, {confirmed: true, recordedBy: 'director', checkpointId: Number(payload.checkpointId),
        noDeliverable: payload.noDeliverable === 'on'});
    } else if (formType === 'checkpoint') {
      payload.limitReached = payload.limitReached === 'on';
      payload.evidence = payload.evidence.split(/\r?\n/).map((item) => item.trim()).filter(Boolean);
    } else if (formType === 'transfer') {
      url = `${base}/checkpoints/${encodeURIComponent(payload.checkpointId)}/transfer`;
      delete payload.checkpointId;
    }
    const body = JSON.stringify(payload);
    const key = keyForSave(form, url, body);
    if (key === null) return;
    button.disabled = true;
    let posted = false;
    try {
      const reply = await request(url, {method: 'POST', key, headers: {'Content-Type': 'application/json',
        'X-MycoHub-Session': token}, body});
      posted = true;
      if (CXP) writePending(form, {...readPending(form), saved: true});
      formStatus(form, null);
      workspace = await request(base);
      if (CXP) assignments = await request('/api/assignments');
      if (CXP) clearPending(form);
      if (formView === location.hash && form.isConnected) keepDirectiveOpen(payload.directiveId);
      toast(reply?.replayed ? 'Already saved on an earlier attempt' : formType === 'transfer' ? 'Director-confirmed transfer recorded'
        : formType === 'backup-handoff' ? 'Handed off · opening the backup’s Claude session' : 'Hub record saved', 6500);
      render();
    } catch (error) {
      const message = posted ? 'Saved, but refresh failed. Retry to reconnect without creating another entry.' : error.message;
      formStatus(form, {message});
      toast(message, 6500);
    } finally {
      button.disabled = false;
    }
    return;
  }
  if (form.dataset.hubForm === 'github-preview') {
    githubSyncError = null;
    button.disabled = true;
    try {
      const branch = String(payload.branch || '').trim();
      const previewUrl = `${base}/github-sync/preview?branch=${encodeURIComponent(branch)}`;
      await request(previewUrl);
      workspace = await request(base);
      previewHidden = false;
      toast(`GitHub preview loaded for ${branch}`);
    } catch (error) {
      githubSyncError = error.message;
      toast(`GitHub sync failed: ${error.message}`, 6500);
    } finally {
      button.disabled = false;
      render();
    }
    return;
  }
  if (form.dataset.hubForm === 'github-apply') {
    const selected = new FormData(form).getAll('selectedSha').map(String);
    if (!selected.length) {
      toast('Select at least one GitHub commit to apply', 5000);
      return;
    }
    githubSyncError = null;
    button.disabled = true;
    try {
      await request(`${base}/github-sync/apply`, {method: 'POST',
        headers: {'Content-Type': 'application/json', 'X-MycoHub-Session': token},
        body: JSON.stringify({branch: payload.branch, snapshotId: payload.snapshotId, selected})});
      workspace = await request(base);
      previewHidden = false;
      toast(`${selected.length} GitHub commit${selected.length === 1 ? '' : 's'} recorded`);
    } catch (error) {
      githubSyncError = error.message;
      try {
        workspace = await request(base);
      } catch (reloadError) {
        githubSyncError += ` Current state could not be reloaded: ${reloadError.message}`;
      }
      toast(`GitHub apply failed: ${githubSyncError}`, 7000);
    } finally {
      button.disabled = false;
      render();
    }
    return;
  }
  if (form.dataset.hubForm === 'github-cancel') {
    button.disabled = true;
    try {
      await request(`${base}/github-sync/cancel`, {method: 'POST',
        headers: {'Content-Type': 'application/json', 'X-MycoHub-Session': token},
        body: JSON.stringify({snapshotId: payload.snapshotId})});
      workspace = await request(base);
      previewHidden = true;
      githubSyncError = null;
      toast('Preview canceled; no Tracker updates were applied');
    } catch (error) {
      githubSyncError = error.message;
      toast(`Could not cancel preview: ${error.message}`, 6500);
    } finally {
      button.disabled = false;
      render();
    }
    return;
  }
  let url = base + '/correspondence';
  let actionConfirmed = false;
  if (form.dataset.hubForm === 'candidate') {
    url = base + '/candidates';
    payload.evidence = payload.evidence.split(/\r?\n/).map((item) => item.trim()).filter(Boolean);
    if (payload.approvedDirective) {
      const match = /^([1-9]\d*):([1-9]\d*)$/.exec(payload.approvedDirective);
      if (!match) {
        toast('Choose a valid approved directive revision', 6500);
        return;
      }
      payload.directiveId = Number(match[1]);
      payload.directiveRevision = Number(match[2]);
    }
    delete payload.approvedDirective;
    for (const optional of ['scope','branch','branchState','handoffSha','engineeringResult','author','reviewer']) {
      if (!payload[optional]?.trim()) delete payload[optional];
    }
  } else if (form.dataset.hubForm === 'task') {
    const task = workspace.tasks.find((item) => item.id === selectedTaskId) || workspace.tasks[0];
    url = base + '/tasks/' + encodeURIComponent(task.id) + '/records';
    Object.assign(payload, {candidate: task.candidate, revision: task.revision});
  } else if (form.dataset.hubForm === 'directive') {
    payload.kind = 'directive';
    payload.evidence = payload.evidence.split(/\r?\n/).map((item) => item.trim()).filter(Boolean);
    payload.candidateSha = payload.candidateSha || null;
  } else if (form.dataset.hubForm === 'edit-directive') {
    const directive = workspace.correspondence.find((entry) => entry.id === Number(payload.directiveId));
    if (!directive) {
      toast('Directive not found. Reload and try again.', 6500);
      return;
    }
    url = `${base}/directives/${directive.id}/revisions`;
    payload.revision = Number(payload.revision);
    payload.evidence = payload.evidence.split(/\r?\n/).map((item) => item.trim()).filter(Boolean);
    payload.candidateSha = payload.candidateSha || null;
  } else if (form.dataset.hubForm === 'approve-directive') {
    const directive = workspace.correspondence.find((entry) => entry.id === Number(payload.directiveId));
    const workflow = directiveWorkflow(Number(payload.directiveId));
    const revision = currentDirectiveRevision(workflow);
    if (!directive || !revision || revision.revision !== Number(payload.revision)) {
      toast('Directive revision changed. Reload before approving.', 6500);
      return;
    }
    if (!confirm(`Approve directive revision ${revision.revision} for ${agentName(revision.agent)}?\nCandidate: ${revision.candidate_sha || 'not linked'}\nScope: ${revision.scope}\nEvidence: ${(revision.evidence || []).join(', ') || 'none'}\n\nThis approves the directive only; it does not dispatch or accept a candidate.${readPending(form) ? '\nA previous save may already be recorded. Check current records before continuing.' : ''}`)) return;
    actionConfirmed = true;
    url = `${base}/directives/${directive.id}/approve`;
    payload.revision = Number(payload.revision);
  } else if (form.dataset.hubForm === 'acknowledge-directive') {
    const workflow = directiveWorkflow(Number(payload.directiveId));
    const revision = currentDirectiveRevision(workflow);
    if (!revision || revision.revision !== Number(payload.revision)) {
      toast('Directive revision changed. Reload before recording the acknowledgement.', 6500);
      return;
    }
    if (!confirm(`Record that ${agentName(workflow.recipient || revision.agent)} acknowledged directive revision ${revision.revision}?\n\nOnly record this once the agent has confirmed it received the packet.${readPending(form) ? '\nA previous save may already be recorded. Check current records before continuing.' : ''}`)) return;
    actionConfirmed = true;
    url = `${base}/directives/${workflow.id}/acknowledge`;
    payload.revision = Number(payload.revision);
  } else if (form.dataset.hubForm === 'dispatch-directive') {
    const directive = workspace.correspondence.find((entry) => entry.id === Number(payload.directiveId));
    const workflow = directiveWorkflow(Number(payload.directiveId));
    const revision = currentDirectiveRevision(workflow);
    if (!directive || !revision || revision.revision !== Number(payload.revision)) {
      toast('Directive revision changed. Reload before recording dispatch.', 6500);
      return;
    }
    if (!confirm(`Have you manually sent directive revision ${revision.revision} to ${agentName(workflow.recipient || revision.agent)}?\n\nThis records a manual dispatch ID; it does not record ${CXP ? 'the recipient’s' : 'Claudius'} acknowledgement.${CXP ? '\nCreate XP Hub will open the assignment automatically.' : ''}${readPending(form) ? '\nA previous save may already be recorded. Check current records before continuing.' : ''}`)) return;
    actionConfirmed = true;
    url = `${base}/directives/${directive.id}/dispatch`;
    payload.revision = Number(payload.revision);
  } else if (form.dataset.hubForm === 'launch-gemini') {
    const workflow = directiveWorkflow(Number(payload.directiveId));
    const revision = currentDirectiveRevision(workflow);
    if (!revision || revision.revision !== Number(payload.revision) ||
        workflow.status !== 'approved-awaiting-dispatch' || (workflow.recipient || revision.agent) !== 'gemini') {
      toast('Gemini directive changed. Reload before running it.', 6500);
      return;
    }
    if (!confirm(`Run approved directive #${workflow.id}, revision ${revision.revision}, with local Gemini?\n\nStudio will record dispatch after Gemini returns a response without denied actions. This may take several minutes.`)) return;
    actionConfirmed = true;
    url = `${base}/directives/${workflow.id}/launch-gemini`;
    payload = {revision: revision.revision};
  } else {
    payload.parent = payload.parent ? Number(payload.parent) : null;
  }
  const body = JSON.stringify(payload);
  const key = keyForSave(form, url, body, actionConfirmed);
  if (key === null) return;
  button.disabled = true;
  let posted = false;
  try {
    const reply = await request(url, {method: 'POST', key, headers: {'Content-Type': 'application/json', 'X-MycoHub-Session': token},
      body});
    posted = true;
    if (CXP) writePending(form, {...readPending(form), saved: true});
    formStatus(form, null);
    workspace = await request(base);
    if (form.dataset.hubForm === 'candidate') rememberTaskSelection(payload.id, true);
    if (CXP) assignments = await request('/api/assignments');
    if (CXP) clearPending(form);
    if (formView === location.hash && form.isConnected) {
      keepDirectiveOpen(formType === 'directive' ? reply.result : payload.directiveId);
      render();
      document.querySelector('#main').focus({preventScroll: true});
    }
    toast(CXP ? (reply?.replayed ? 'Already saved on an earlier attempt'
      : form.dataset.hubForm === 'launch-gemini' ? 'Gemini returned a response · dispatch recorded'
      : form.dataset.hubForm === 'dispatch-directive' ? 'Dispatch recorded · awaiting the agent’s acknowledgement'
      : form.dataset.hubForm === 'acknowledge-directive' ? 'Acknowledgement recorded · directive delivered'
      : 'Filed in Create XP Hub') : 'Filed in MycoHub');
  } catch (error) {
    const message = posted ? 'Saved, but refresh failed. Retry to reconnect without creating another entry.' : error.message;
    if (form.dataset.hubForm === 'launch-gemini' &&
        /Gemini did not complete the directive|Antigravity sign-in required/.test(error.message)) {
      clearPending(form);
      try {
        workspace = await request(base);
        if (formView === location.hash) {
          keepDirectiveOpen(Number(form.elements.namedItem('directiveId')?.value));
          render();
        }
      } catch { /* The failed run receipt remains available after refresh. */ }
    }
    formStatus(form, {message});
    toast(message, 6500);
  } finally {
    button.disabled = false;
  }
}

export function selectTask(id, render) {
  if (workspace?.tasks.some((task) => task.id === id)) {
    rememberTaskSelection(id, true);
    render();
  }
}

export const actions = {
  async 'hub-copy-resume'(button) {
    const item = (workspace.hubWorkItems || []).find((entry) => entry.id === button.dataset.id);
    if (!item?.resumePacket) return;
    toast(await copyText(item.resumePacket) ? 'Resume packet copied' : 'Clipboard unavailable');
  },
  async 'hub-launch-session'(button) {
    if (!confirm('Open a new Claude session for this assignment? It starts in its own window and asks before changing files.')) return;
    button.disabled = true;
    try {
      const {result} = await request(`${base}/assignments/${encodeURIComponent(button.dataset.id)}/launch-session`, {
        method: 'POST', headers: {'Content-Type': 'application/json', 'X-MycoHub-Session': token}, body: '{}'});
      workspace = await request(base);
      toast(result.status === 'launched' ? 'Claude session opened' : `Session not opened: ${result.detail}`, 6500);
      document.dispatchEvent(new CustomEvent('hub-rerender'));
    } catch (error) {
      toast(error.message, 6500);
    } finally {
      button.disabled = false;
    }
  },
  async 'hub-copy-packet'(button) {
    const entry = workspace.correspondence.find((record) => record.id === Number(button.dataset.id));
    const workflow = entry && directiveWorkflow(entry.id);
    const revision = currentDirectiveRevision(workflow);
    if (!entry || !revision) return;
    const packet = `# ${revision.title}\n${CXP ? 'Create XP Hub' : 'MycoHub'} · ${workspace.name} · Directive #${entry.id} · Revision ${revision.revision}\nFor ${agentName(workflow.recipient || revision.agent)}\nCandidate SHA: ${revision.candidate_sha || 'Not linked'}\nScope: ${revision.scope}\nEvidence:\n${(revision.evidence || []).map((reference) => '- ' + reference).join('\n') || '- None recorded'}\nSource: ${revision.source || 'Not recorded'}\n\n${revision.body}\n`;
    toast(await copyText(packet) ? 'Directive packet copied' : 'Clipboard unavailable');
  }
};
