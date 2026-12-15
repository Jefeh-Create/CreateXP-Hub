// Operations Dashboard figures, kept free of DOM access so they can be tested in Node.
// Every value comes from what the Hub reports (/api/studio, /api/health, /api/activity and the
// project list); nothing is estimated.

/** Activity filter chips: id, label. */
export const FEED_FILTERS = [['all', 'All'], ['directive', 'Directives'], ['dispatch', 'Dispatch'], ['checkpoint', 'Checkpoints'],
  ['handoff', 'Handoffs'], ['qa', 'QA'], ['session', 'Sessions']];
/** Which activity categories each chip shows. */
export const FEED_MATCH = { directive: ['directive', 'approval'], dispatch: ['dispatch', 'return'], checkpoint: ['checkpoint'],
  handoff: ['handoff', 'availability'], qa: ['qa'], session: ['session'] };

/** Activity entries for a chip ('all' or an unknown id shows everything). */
export function filterFeed(entries, filter) {
  const match = FEED_MATCH[filter];
  return match ? entries.filter((entry) => match.includes(entry.category)) : entries;
}

/** The KPI values for the dashboard head. */
export function kpis(data, health, projectList) {
  const crew = data.crew || [];
  const sum = (key) => (data.portfolio || []).reduce((total, item) => total + (item[key] || 0), 0);
  return {
    needsYou: data.attention ?? (data.needsYou || []).length,
    activeAssignments: sum('activeAssignments'),
    openDirectives: sum('openDirectives'),
    crewConnected: crew.filter((member) => member.connected).length,
    crewWorking: crew.filter((member) => member.currentAssignment).length,
    crewTotal: crew.length,
    services: projectList.filter(project => project.workspaceLink?.service || project.workspaceStatus?.serviceStatus).length,
    online: projectList.filter((project) => project.workspaceStatus?.serviceStatus?.online).length,
    build: health?.buildInfo ? { short: health.buildInfo.short, state: health.buildInfo.state } : null
  };
}

/** Assignment counts by status across every project's board. */
export function boardTotals(data) {
  const totals = {};
  for (const item of data.portfolio || []) {
    for (const [status, cards] of Object.entries(item.board || {})) totals[status] = (totals[status] || 0) + cards.length;
  }
  return totals;
}

/** The inline action a Needs-you item supports on the dashboard, or null (open the record instead). */
export function inlineAction(item) {
  if (item.directive == null || item.revision == null) return null;
  if (item.kind === 'approve-directive') return { kind: 'approve', url: `/api/workspaces/${encodeURIComponent(item.project)}/directives/${encodeURIComponent(item.directive)}/approve`, payload: { revision: Number(item.revision) } };
  if (item.kind === 'dispatch-directive') return { kind: 'dispatch', url: `/api/workspaces/${encodeURIComponent(item.project)}/directives/${encodeURIComponent(item.directive)}/dispatch`, payload: { revision: Number(item.revision) }, needs: 'method' };
  return null;
}
