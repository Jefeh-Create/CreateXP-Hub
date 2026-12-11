import assert from 'node:assert/strict';
const values = new Map();
globalThis.sessionStorage = {
  getItem: (key) => values.get(key) ?? null,
  setItem: (key, value) => values.set(key, value),
  removeItem: (key) => values.delete(key)
};
globalThis.location = {hash: '#hub-home', search: ''};
let confirmations = [];
globalThis.confirm = (message) => { confirmations.push(message); return false; };
globalThis.document = {
  querySelector: (selector) => selector === 'meta[name="createxp-hub"]' ? {} : {focus() {}},
  getElementById: () => null,
  createElement: () => ({setAttribute() {}, remove() {}})
};
globalThis.FormData = class {
  constructor(form) { this.fields = form.fields; }
  entries() { return this.fields.entries(); }
  get(name) { return this.fields.get(name) ?? null; }
  [Symbol.iterator]() { return this.entries(); }
};
function form(fields, type = 'capacity') {
  const button = {disabled: false};
  const entries = new Map(Object.entries(fields));
  return {
    fields: entries, dataset: {hubForm: type}, isConnected: true,
    elements: {namedItem(name) { return name in fields ? {
      get value() { return entries.get(name); }, set value(value) { entries.set(name, value); }
    } : null; }},
    querySelector(selector) { return selector === 'button[type="submit"]' ? button : this.status ?? null; },
    append(status) { this.status = status; }, button
  };
}
const hub = await import('../../js/views/workspace.js');
const route = '/api/capacity';
const first = form({agent: 'codex', note: 'original'});
const body = JSON.stringify(Object.fromEntries(first.fields));
const key = hub.keyForSave(first, route, body);
assert.equal(hub.keyForSave(first, route, body), key, 'identical submission keeps its key');
first.fields.set('note', 'edited');
assert.equal(hub.keyForSave(first, route, JSON.stringify(Object.fromEntries(first.fields))), null);
assert.equal(confirmations.length, 1, 'changed text asks once');
assert.match(first.status.textContent, /Save canceled/);
const confirmedAction = form({directiveId: '7', revision: '2', note: 'first'}, 'approve-directive');
const actionBody = JSON.stringify(Object.fromEntries(confirmedAction.fields));
const actionKey = hub.keyForSave(confirmedAction, '/approve', actionBody);
confirmedAction.fields.set('note', 'second');
const beforeAction = confirmations.length;
assert.notEqual(hub.keyForSave(confirmedAction, '/approve', JSON.stringify(Object.fromEntries(confirmedAction.fields)), true), actionKey);
assert.equal(confirmations.length, beforeAction, 'an action already confirmed does not show a second prompt');
for (const id of values.keys()) if (id.includes('.approve-directive.')) values.delete(id);
first.fields.set('note', 'original');
hub.capturePendingSaves({querySelectorAll: () => [first]});
const rerendered = form({agent: 'codex', note: ''});
hub.restorePendingSaves({querySelectorAll: () => [rerendered]});
assert.equal(rerendered.fields.get('note'), 'original', 'reconnect restores the draft');
assert.equal(hub.keyForSave(rerendered, route, body), key, 'reconnect restores the retry key');
const afterReload = await import('../../js/views/workspace.js?reload=1');
const reloaded = form({agent: 'codex', note: ''});
afterReload.restorePendingSaves({querySelectorAll: () => [reloaded]});
assert.equal(reloaded.fields.get('note'), 'original', 'page reload restores the draft');
assert.equal(afterReload.keyForSave(reloaded, route, body), key, 'page reload restores the retry key');

let posts = 0;
let reads = 0;
globalThis.fetch = async (url, options) => {
  if (options?.method === 'POST') {
    posts += 1;
    assert.equal(options.headers['Idempotency-Key'], key);
    return {ok: true, status: 201, text: async () => JSON.stringify({saved: true, replayed: posts > 1})};
  }
  reads += 1;
  if (reads === 1) throw new Error('refresh connection lost');
  return {ok: true, status: 200, text: async () => JSON.stringify(url === '/api/assignments' ? [] : {})};
};
await hub.submit(rerendered, () => {});
assert.match(rerendered.status.textContent, /Saved, but refresh failed/);
assert.equal(values.size, 1, 'key survives failed refresh');
await hub.submit(rerendered, () => {});
assert.equal(posts, 2);
assert.equal(values.size, 0, 'key clears after save and refresh complete');
console.log('save retry UI checks passed');
