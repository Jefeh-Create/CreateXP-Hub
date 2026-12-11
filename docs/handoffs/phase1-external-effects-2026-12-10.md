# Create XP Hub | Phase 1 external-effect repair | 2026-12-10

Status: Isolated review candidate. No push, merge, promotion or live database change. Phase 2 work may be isolated, but Phase 1 acceptance still needs exact-candidate review and phone verification.

## Objective

Resolve Sonnet's finding A in [Codex Directive: Fix Hub save-retry external-effect regression](https://docs.google.com/document/d/1RCKJ-_M0ghBCaX-Xu6_qdtJKpl0bDFIkapQH8l39Idk/edit). Base: `a1ae972d6f5bb5eb5fd82643753d66a4000e80ab`.

## Implementation

- Keyed site builds and backup handoff/relaunch now reserve an idempotency receipt in a short database transaction, commit, and only then start the external effect. The receipt is finalized in a second short transaction. Ordinary keyed database writes retain atomic record-plus-receipt handling.
- A retry of a completed external action replays its result. A retry of an action with an unconfirmed outcome reports that uncertainty and does not start the effect again. An explicit new relaunch action remains available to the Director.
- Site build subprocesses and backup console launches no longer hold the SQLite write lock. A failed launch is stored and replayed without launching a second time.
- The affected keyed routes are `/api/projects/<id>/site/build` and `/api/workspaces/<id>/assignments/<task>/handoff|launch-session`. Repository search found no other keyed POST route that starts a subprocess or writes files outside the database. Build identity uses Git subprocesses for read-only health reporting.
- The mobile failure message now describes retrying in plain language without exposing the idempotency-key implementation.

## Verification

- Full checkout test suite: **179 tests passed** in 66.426 seconds. `TMP`/`TEMP` were redirected to the isolated checkout because the sandbox default temporary path contains `#` and breaks an older SQLite URI test.
- A real ten-second disposable site-builder subprocess ran while an unrelated keyed write returned HTTP 201 in under five seconds. Repeating the build key replayed the result.
- A forced failure to finalize the receipt after a backup launch returned an uncertain outcome; retry did not relaunch, and the database retained one transfer and one launch record.
- A launcher failure was recorded once; same-key retry replayed the failed launch result without starting another console.
- JavaScript syntax and `git diff --check` are recorded in the final packet. The Node harness covers the browser retry logic. Its fake DOM does not execute the full app render/popstate hooks; the Director's manual phone check is the available browser evidence.

## Exact-build and rollback status

- The private Hub `/api/health` response on 2026-12-11 reported `b2298405419761f7efd3b0d21e2947b475079978`, clean, from `C:\Users\jeyma\CreateXP-Hub`. The Director confirmed saves and refresh on the phone. That check is evidence for **b229840**, not this isolated candidate.
- Keep the [a1ae972 backup and rollback procedure](https://docs.google.com/document/d/1HmlFf6p1rw1HpLBY9UgeDzRU5O-B0uZn/edit). Before any promotion, stop the Hub, take a fresh SQLite backup with the backup API, record hash/version/integrity, preserve the version 6 database on rollback, and restore the pre-promotion version 5 backup before starting the older build. Never merely lower `user_version` or drop a column in place.
- This repair adds no schema migration beyond a1ae972's Hub version 6. Existing receipts remain readable.

## Remaining work

1. Sonnet independently reviews the exact new source SHA and tests the external-effect cases. Codex will not dispatch Sonnet; the Director routes the Drive packet manually.
2. After review and authorized promotion with a fresh backup, the Director verifies `/api/health` shows the exact candidate and repeats the phone save/reconnect/suspend-resume flow. Record the result against that SHA.
3. Director decides Phase 1 acceptance. Phase 2 implementation can proceed in an isolated branch without changing the live Hub.

## Limits

- An effect can finish while its final receipt write fails or the server crashes. Its receipt remains pending; retry refuses to run it again. The Director must inspect the build output or launch history and explicitly choose recovery. This favors avoiding duplicate execution over automatic recovery.
- Draft text is stored in tab-scoped browser `sessionStorage` until save and refresh finish; clearing site data loses that local draft/retry record.
