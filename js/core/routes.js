// Create XP Hub addresses that carry a parameter. Kept free of DOM access so it can be tested in Node.

// Agent offices live at #agents/<agent>. The id is checked again by the server.
const AGENT_ROUTE = /^agents\/([a-z0-9-]{1,40})$/;

/** The agent id in an office address ("#agents/claude" or "agents/claude" → "claude"), or null. */
export function agentRoute(hash) {
  const match = AGENT_ROUTE.exec(String(hash || '').replace(/^#/, ''));
  return match ? match[1] : null;
}

/** The address of an agent's office. */
export const officeHref = (id) => `#agents/${encodeURIComponent(id)}`;
