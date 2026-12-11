# Phase 1 mobile save retry correction

- Objective: prevent an edited form from appearing saved when a previous save succeeded but its reply was lost.
- Base candidate: `60035774c24c25a5f315b42a23e195b71a122258` (`createxp-platform-phase1`).
- Working copy: isolated local checkout `hub-phase1-save-fix`; no Phase 2 or production data changes.

## Change

- `js/views/workspace.js` keeps a pending key with the exact route and submitted body for each form. Retrying the same entry uses the same key. If the form changed after an uncertain save, it asks the director to confirm a new save or revision and generates a new key.
- `local/server.py` hashes the bounded request body before checking a receipt. An identical route and body replays the original result; changed content with the same key returns 409.
- `local/store.py` stores the body hash with receipts and adds the nullable column to existing Hub databases at startup. A receipt created before this change has no hash, so it cannot be replayed under the new rule; the user must make a new save. MycoHub profile behavior is unchanged.
- `local/tests/test_stabilization.py` covers changed content, identical retries, old receipts, and schema migration.

## Verification

- Focused `SafeRetries`: 9 passed.
- Full Python suite: 171 passed. The first run's import tests failed because this Windows sandbox put temporary files in a path containing `#`; rerunning with `TMP` and `TEMP` set to the checkout's `.tmp` passed all tests.
- `node --check` on every JavaScript file passed. `git diff --check` passed.
- No real-phone save or reconnection check has been performed on this correction.

## Remaining work

1. Review the exact correction commit and retest the lost-reply edit flow in an isolated database.
2. Promote the reviewed correction to the live Phase 1 checkout, with a database backup before startup migration.
3. Start the private Hub and verify `/api/health` reports the displayed commit as clean.
4. On a real phone, verify saving and reconnection against the private Hub. Keep Phase 1 sign-off and Phase 2 on hold until that check and independent review pass.
