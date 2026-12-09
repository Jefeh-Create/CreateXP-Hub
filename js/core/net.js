// Create XP Hub network layer: friendly errors, reconnect state, and safe retries for writes.
// Used by the createxp-hub profile only; the MycoHub profile keeps its original requests.
//
// - A read that gets no answer, a proxy error (502/503/504) or a non-JSON reply raises
//   HubOffline instead of a raw parser error ("Unexpected end of JSON input" on Chrome,
//   "The string did not match the expected pattern" on Safari). The shell then shows
//   "Reconnecting…" and retries by itself.
// - Every write carries an Idempotency-Key. A retry with the same key returns the first
//   result instead of recording the action twice, so it is safe to retry flaky mobile saves.
// - When the Hub restarts its session token changes; a write refused with "Local session
//   required" fetches the new token once and tries again.

export class HubOffline extends Error {
  constructor(status) {
    super('Create XP Hub is not answering right now. It may be restarting.');
    this.name = 'HubOffline';
    this.status = status || 0;
  }
}

const listeners = new Set();
export const connection = { offline: false, since: null };
export const onConnection = (fn) => listeners.add(fn);
function setOffline(value) {
  if (connection.offline === value) return;
  connection.offline = value;
  connection.since = value ? new Date() : null;
  listeners.forEach((fn) => fn(connection));
}

export const markOffline = () => setOffline(true);

let token = null;
export const setToken = (value) => { token = value; };
export const getToken = () => token;

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function parse(response) {
  const text = await response.text();
  try {
    return { data: text ? JSON.parse(text) : null };
  } catch {
    return { data: undefined };
  }
}

async function exchange(url, options) {
  let response;
  try {
    response = await fetch(url, { cache: 'no-store', ...options });
  } catch {
    throw new HubOffline(0);
  }
  const { data } = await parse(response);
  // An answer that is not the Hub's own JSON (an empty proxy 502, an HTML error page) means
  // the Hub itself did not answer.
  if (data === undefined || ([502, 503, 504].includes(response.status) && !data?.error)) {
    throw new HubOffline(response.status);
  }
  if (!response.ok) {
    const error = new Error(data?.error || `Request failed (status ${response.status})`);
    error.status = response.status;
    throw error;
  }
  return data;
}

/** GET JSON from the Hub. Marks the connection online or offline as a side effect. */
export async function getJson(url) {
  try {
    const data = await exchange(url);
    setOffline(false);
    return data;
  } catch (error) {
    if (error instanceof HubOffline) setOffline(true);
    throw error;
  }
}

export async function refreshToken() {
  ({ token } = await getJson('/api/session'));
  return token;
}

export function newKey() {
  if (globalThis.crypto?.randomUUID) return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return [...bytes].map((byte) => byte.toString(16).padStart(2, '0')).join('');
}

/**
 * POST a write with an idempotency key, retrying while the Hub is unreachable.
 * Resolves to the server's reply ({saved, result, replayed?}).
 */
export async function postJson(url, payload, { key = newKey(), attempts = 4 } = {}) {
  let refreshed = false;
  for (let attempt = 1; ; attempt += 1) {
    try {
      const data = await exchange(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-MycoHub-Session': token, 'Idempotency-Key': key },
        body: JSON.stringify(payload)
      });
      setOffline(false);
      return data;
    } catch (error) {
      if (error.status === 403 && /session/i.test(error.message) && !refreshed) {
        // The Hub restarted and issued a new session token.
        refreshed = true;
        try { await refreshToken(); } catch (inner) { throw inner instanceof HubOffline ? new SaveFailed(inner) : inner; }
        attempt -= 1;
        continue;
      }
      if (!(error instanceof HubOffline)) throw error;
      setOffline(true);
      if (attempt >= attempts) throw new SaveFailed(error);
      await sleep(700 * attempt);
    }
  }
}

/** What a page shows while the Hub has never answered yet (instead of a red error). */
export const offlinePanel = () => `<div class="cxp-offline-panel" role="status"><b>Connecting to CreateXP Hub…</b>
  <p>The Hub is not answering yet. It may be restarting. This page retries by itself.</p>
  <button class="btn pri" type="button" data-act="cxp-retry">Try again now</button></div>`;

/** A write that could not reach the Hub after retries. Nothing was recorded twice; retrying is safe. */
export class SaveFailed extends Error {
  constructor(cause) {
    super('Not saved yet: Create XP Hub did not answer (it may be restarting). Your entry is still here. Press the button again to retry; it will not be recorded twice.');
    this.name = 'SaveFailed';
    this.cause = cause;
  }
}
