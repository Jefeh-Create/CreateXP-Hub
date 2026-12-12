# Studio stabilization II — engineering handoff and proposed decisions

Baseline `42fe804f0a55d5df005ef9f7bc7c1b528803563e`; see `git rev-parse HEAD` and status for this work. [Buffy QA-003](https://drive.google.com/file/d/1rn4lYIzE39U46tCo1buesCfwFT4x5zI7/view) remains independent evidence. No production service, database, dispatch or remote was modified. This is not production acceptance.

## Decision registry — proposed, not accepted

| Finding | Engineering disposition | Remaining decision or evidence |
| --- | --- | --- |
| R1/N2/N4 | Atomic, verified new snapshots; guarded staged restore retains a safety copy and never replaces the current database. Versions 5 and 6 are explicit. A disposable staged restore started the actual `b229840` HTTP server and preserved its synthetic record; the safety copy retained a later write. | An authorized cutover procedure remains open. Later writes require reconciliation; no automated merge is claimed. |
| R4/R5/N1/N5 | Cooperative process lease and SQLite exclusive transaction protect offline reconciliation; evidence is written outside the database with a hash reference. Closed keys never cause automatic re-execution. | Legacy servers and noncooperating idle writers do not honor the lease; their absence must be independently established. Review evidence durability and real interruption/restart behavior. |
| R3/R8 | Correct credentials remain usable through shared cooldown. Shared proxy does not provide trustworthy client identity; 429 does not limit password guesses. | Director and security review must decide whether private-network controls and shared credential meet the internal gate. Individual revocation is unavailable; rotation revokes everyone and requires a coordinated restart. |
| R7/N3 | Local and remote write tokens expire after 30 minutes; new sessions use new tokens. | Buffy should verify expiry, renewal, browser drafts and restart on the final revision. |
| R2/R6 | Buffy closed these on baseline. | Regression on new candidate. |

## Recovery commands and boundaries

Back up a version-5 database using `python local/db_recovery.py <source> <new-backup> --expected-version 5`; use `--expected-version 6` after migration. Outputs are published only after checks; existing paths cannot be replaced. Copy the verified backup off the host and record its SHA-256 and exact source/build/time.

With every server and writer stopped, prepare a disposable restore using `python local/prepare_restore.py <current-db> <backup> <new-restored-db> <new-safety-db> <new-evidence-json>`. A downgrade requires both `--authorize-downgrade` and `--acknowledge-later-writes`. This prepares separate files; it does not replace the current database. Check the safety and restored hashes, schema, records, and start the exact old server against the restored copy on a dedicated port. Preserve later records and reconcile them before any separately approved cutover. A backup, safety file or evidence file can remain if a later stage fails; inspect them and choose new output names.

To reconcile an uncertain key after independently confirming the outcome, stop all servers and effects, and run `python local/reconcile_receipt.py <db> <key> <effect-confirmed|no-effect-confirmed> --evidence "specific findings" --evidence-directory <existing-independent-directory>`. Evidence files describe intent; a database reconciliation row referencing their SHA-256 establishes completion. The tool never launches an action. Do not label unknown outcomes as confirmed. SQLite locking blocks active transactions and the lease blocks compatible Studio processes; neither proves that a legacy server or an idle noncooperating process is stopped.

## Minimum internal authentication proposal

Use local loopback and private-network-only access; restrict tailnet access to explicitly approved devices. Generate a unique, high-entropy secret with `python -c "import secrets; print(secrets.token_urlsafe(48))"` in a secure private terminal, store through the existing protected Windows credential workflow, and never paste it into evidence. Schedule rotation with all clients: stop service, replace the protected credential through the supported procedure, restart, confirm old credential fails and distribute the new credential securely. A single shared credential cannot revoke one person or device; network access removal and global rotation are the available controls. No claim of per-client rate limiting is made. Director risk acceptance is pending.

## Field checklist and Buffy regression

- Verify exact candidate SHA, clean checkout, dedicated test data, unique credential and unused port; do not touch live Serve routes or installed startup tasks.
- Prepare an intact version-5 synthetic database with assignments/checkpoints; take the pre-upgrade snapshot, upgrade a copy to version 6, add a later write, stage a downgrade, verify safety copy retains the later write, and start `b229840` on the restored file. Check health, records and integrity. Confirm refusal without both downgrade acknowledgments and for corrupt, wrong-version or existing output paths.
- Inject interruption before and after external action and receipt completion. While the candidate server is running, verify maintenance is rejected; after shutdown, reconcile with an external evidence file, restart and confirm the old key remains blocked. Test active SQLite writer contention and explicitly test the legacy-server limitation.
- With a synthetic credential and mocked monotonic clock, test both session expiry boundaries, renewal, wrong origin and duplicate-write retry. Check correct credentials during failed-login cooldown and document lack of guessing protection.
- On a physical phone, use an isolated private route: save, reload, reconnect and verify accessible controls without duplicate records. Record device, browser, route and exact SHA.
- With the director, separately prepare and execute a Windows sign-in/restart check and private-network HTTPS accessibility check on dedicated test services. Do not sign out, reboot or change Serve configuration without the director's coordination. Record Not Run where unavailable.
- Buffy independently tests the exact committed SHA. Dot reviews the risk dispositions. Jeffry alone accepts production and authorizes any promotion.

## Engineering verification

Implementation commit `fe0c6e0e38289c5c62ec2d69deaab6128e16f09c`: full isolated suite passed 203 tests in 110.682 seconds, outside the sandbox for Windows launcher coverage. Earlier, the first full run failed eight tests due to new lease lifetimes in test fixtures; after correcting those fixture lifetimes, 11 targeted checks passed. The additional `test_old_server_restore` test passed separately (1 test); it was added after the full-suite run and does not change implementation. Test and documentation follow-up commits are not claimed as an exact-candidate full-suite run. The old server and data in this test were disposable; physical-device and sign-in checks remain Not Run.
