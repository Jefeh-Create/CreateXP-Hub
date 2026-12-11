# Create XP Hub | Phase 1 save retries | Review handoff | 2026-12-10

Status: Implementation candidate. Phase 1 is **not signed off**; Phase 2 remains paused. No push, merge, promotion or live database change was made for this revision.

## Objective and source

Implement [Codex Directive: Fix Hub Phase 1 Save Retries](https://docs.google.com/document/d/1KrDXr_NFSFNFnxG-cwCeYQnSlJh6XvNEQU96Xx2ffL4/edit) after Charter V2 was staged. Base is `b2298405419761f7efd3b0d21e2947b475079978`; earlier source is `60035774c24c25a5f315b42a23e195b71a122258`. Sonnet's read-only QA found the four required defects.

## Implemented

1. Hub database migration advances `PRAGMA user_version` to 6. The version 5 base refuses a version 6 file. MycoHub remains version 5 and cannot open a version 6 Hub database.
2. A keyed POST now reads the receipt, performs the write and stores the receipt inside one `BEGIN IMMEDIATE` transaction. The Store reuses that connection for nested operations on the same request thread. A failed write or receipt rolls back the whole transaction. Same-key requests still serialize through the key lock. Unkeyed and MycoHub writes keep their original route.
3. The browser retains the key until the POST **and** follow-up refresh complete. If refresh fails, it says “Saved, but refresh failed” and the next Save uses the same key.
4. The draft, route, body and key are retained in session storage, with an in-memory fallback, across form rerenders, reconnects, navigation and page reloads. A changed submission still requires an explicit new key. Canceling that choice shows a status line.
5. Pre-upgrade receipts without a body hash return a conservative 409 telling the user to check saved records. The client no longer claims an uncertain timeout was definitely unsaved. Directive action prompts include the prior-save warning and do not show a second change prompt.

## Files

- `local/store.py`, `local/server.py`: version gate and atomic keyed write.
- `js/views/workspace.js`, `js/app.js`, `js/core/net.js`: durable draft/key, save/refresh status and wording.
- `local/tests/test_stabilization.py`, `local/tests/save_retry_ui.mjs`, `local/tests/test_save_retry_ui.py`: regression coverage.

Branch: `phase1-save-retries-v2`, isolated from the staged CXP Ops Charter V2 branch. Candidate commit is recorded in the uploaded archive name and Drive review packet.

## Verification actually performed

- Full Python suite: **176 tests passed** in 60.386 seconds, including the Node browser-state harness. JavaScript syntax checks and `git diff --check` passed.
- Receipt insertion forced to fail: HTTP 503, zero records after rollback; retry with the same key created exactly one.
- Two overlapping same-key requests: one fresh 201, one replayed 201, one record.
- 160000-byte keyed JSON request accepted; 160001 bytes and wrong content type rejected before write.
- Browser harness: identical key reuse, changed-text cancellation, no double confirm, rerender and page-reload draft/key restoration, successful POST followed by failed refresh, and replay on Save.
- Actual old `6003577` Store source was run against a populated version 6 disposable file. It refused startup with “Unsupported database version”; record count remained one.
- A disposable SQLite backup made from the populated pre-save-fix backup upgraded to version 6. `correspondence`, `directive_events` and `request_receipts` counts were unchanged, `body_hash` existed, and `PRAGMA integrity_check` returned `ok`. The disposable copy was removed.
- No real agent was dispatched by these tests. No real phone verification was performed.

## Backup and rollback procedure before any promotion

1. Record the exact running build from `/api/health`; stop the Hub. Make a fresh SQLite backup of its live database using SQLite's backup API, not a bare file copy of a running WAL database. Record its path, SHA-256, `PRAGMA user_version`, receipt columns and `PRAGMA integrity_check` result. Keep the existing `pre-save-fix-20261210.sqlite3` backup untouched; it was checked read-only here and is version 5 with four receipt columns and `integrity_check=ok`.
2. Promote this candidate only after independent re-review. Start it against the backed-up live database and verify the health build ID and version 6. Then perform the Director's phone save, lost-response/reconnect, suspend/resume and duplicate check on the **exact** candidate.
3. If rollback is needed, stop the Hub. Preserve the version 6 database as a separate recovery copy, including any post-promotion records. Restore the fresh pre-promotion database backup and run `b229840` against that restored version 5 file. Verify health, integrity and record counts before reopening writes. Reconcile any version 6-only records manually from the preserved copy before accepting new work.
4. To roll back all the way to `6003577`, use a verified pre-`b229840` backup with the original **four-column** `request_receipts` table; the checked `pre-save-fix-20261210.sqlite3` file has that shape. Never point `6003577` at the version 6 file, never only lower `user_version`, and never drop `body_hash` in place. The old build can otherwise duplicate keyed writes.

## Remaining acceptance gates

- Director phone test on the exact reviewed build, including suspend/resume and reconnect. This cannot be claimed from desktop or automated checks.
- Fresh independent review by Sonnet using this Drive packet. The Director will route the packet manually; no model handoff was sent from Codex.
- Director decides Phase 1 sign-off. Phase 2 remains paused.

## Technical limits

- Session storage is scoped to the browser tab. If the browser clears site data, an uncertain prior save must be checked in Hub records before submitting again.
- A keyed operation that launches an external helper may create that external effect before the database transaction commits. Review that route separately before relying on exactly-once external launch behavior; the database record and receipt are atomic.
