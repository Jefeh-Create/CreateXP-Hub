# CXP-STUDIO-OPS-001 — interim engineering handoff

Status: INCOMPLETE; not ready for independent release QA or director acceptance. No promotion, remote push, live database change, or Phase 2 modification was performed. Buffy and Dot have not approved this work.

## Objective and provenance

Stabilize Studio according to the director's CXP-STUDIO-OPS-001 directive and Buffy's consolidated CXP-QA-001 report. Live and Phase 1 checkouts were clean at `b2298405419761f7efd3b0d21e2947b475079978`; Phase 2 was clean at `4d1a46b204fde04a6952a4f87880fd433da3e9fd` and remains paused. The original candidate `55ae71724c8deee52eaa200782060760f49c942a` exists as branch `phase1-external-effects` in the separate `hub-phase1-save-fix` repository; it descends from b229840 through `a1ae972d6f5bb5eb5fd82643753d66a4000e80ab`. It was not reconstructed. A separate clone at `.tmp/cxp-studio-ops-001` starts at that exact commit. The parent workspace has unrelated uncommitted Phase 2 changes and must not be reset or overwritten.

The live and demo processes were running on ports 8810 and 8812 with Tailscale hosts configured. Their currently served code is not this fix. The public `Jefeh-Create/CreateXP-Hub` remote advertised main `1b0b2dd35ed448700f0f5f9669bbbb412b7a43a8` and a separate `claudius/p2-002-checkpoint-a-audit` branch; no synchronization was attempted. Audit repository content and history for secrets, private operational data, and unintended files before any authorized push. Confirm current refs again before acting.

## Work in progress

`local/server.py` adds an HTTP Basic credential gate for every remote GET/POST, including `/api/session`, and refuses remote configuration without `CXP_REMOTE_SECRET` of at least 32 characters. Requests must still pass host, write origin, and session-token checks. Local access is unchanged. Configure a cryptographically random secret privately, use the `director` username, and expose only the existing HTTPS Tailscale Serve proxy; the loopback upstream is not TLS. Basic credentials can remain cached in a browser, have no expiry or account separation, and there is no rate limiter. This is not yet the requested fully verified session solution. Never log or commit the secret. `local/tests/test_platform_phase1.py` extends remote access tests.

D-01: original commit located and isolated, but not recovered to the shared CreateXP repository or remote. D-03: partial isolated fix; live remains exposed, short-lived sessions and device/TLS verification outstanding. D-04: outstanding; the archive has no Git identity and its full test suite is not reproducible as reported. D-02: outstanding remote durability and security review. D-05: no fresh production backup or tested production restore; isolated tests cannot substitute. D-11: outstanding exact-final-candidate mobile save/reconnect and suspend/resume check. Do not promote.

## Operational capability matrix

| Capability | Status and evidence |
|---|---|
| Create and save directive | Partial: existing tests exercise API; end-to-end director workflow not independently run in this session. |
| Approve exact revision | Partial: existing approval/revision API tests; full director workflow unverified. |
| Agent receives and acknowledges | Simulated/manual: dispatch records a packet being sent; an agent integration is not established. |
| Assignment lifecycle | Partial: records and tests exist; end-to-end sequence unverified here. |
| Engineering evidence and commit IDs | Partial: directive revisions, checkpoints and sync entries hold evidence/revisions; association across full workflow not verified. |
| Independent QA recorded | Partial: task event records can contain QA; no new independent QA performed. |
| Director acceptance separate | Partial: store lifecycle requires a passing QA before acceptance; no director acceptance recorded here. |
| Restart, reconnect, retry | Partial: existing tests exercise portions; physical phone and full lifecycle unverified. |
| Duplicate dispatch | Partial: existing isolated tests exercise idempotency and duplicate safeguards; no real agent dispatch tested. |

## Studio Intelligence preparation

The existing schema has `workspaces.id` for project, `directive_revisions.candidate_sha` and `hub_checkpoints.revision` for candidate evidence, `github_sync_applied.sha` and `task_id` for imported commits, `hub_checkpoints.evidence`, and `events.record` for task QA/disposition. `directive_events` records approval and dispatch timestamps, but directive approval is not director acceptance of completed engineering. Milestone identifiers and structured milestone-to-project/commit links, decision registry references, explicit independent-QA evidence links, acceptance actor/status and separate completion/acceptance dates need a verified mapping or dedicated fields. Do not infer acceptance from engineering completion or approval, and do not build reporting until those relationships and ownership are settled.

## Backup and rollback

Existing tests include `test_phase1.StoreTests.test_lifecycle_restart_backup_and_amendment` (confirm actual class with test discovery) and `test_stabilization`'s version-five rollback gate. These are isolated checks only. Before a separately authorized promotion, stop writes, create a fresh SQLite backup with the backup API, record its SHA-256, schema version and `PRAGMA integrity_check`, restore a copy into an isolated location, and exercise reads on the intended rollback version. Keep the version-6 database intact; restore the pre-promotion version-5 backup when rolling back to older code. No production backup or restoration was carried out here.

## Next actions and review

1. Finish D-03 threat modeling and authentication: expiry/revocation, brute-force protection, proxy trust, local privilege boundary and real mobile browser tests. Evaluate the credential-gate change as an unapproved candidate.
2. Complete archive build identification and archive-only tests; validate all regression protections on an immutable final commit.
3. Inspect tracked content and history before selecting an appropriate durable private/public remote; obtain any necessary authorization and verify its exact resulting SHA. Avoid the active Phase 2 branch.
4. Run a complete isolated director-to-acceptance scenario, including restart and retry; explicitly distinguish simulated agent delivery and missing integrations.
5. Verify production backup and rollback before any authorized promotion. Buffy independently repeats security, external-effect replay, duplicate dispatch, transaction, archive and isolation tests; Dot reviews evidence.
6. Director checks exact final SHA in `/api/health`, signs in from mobile, creates and edits a disposable directive, saves, refreshes, disconnects/reconnects, suspends/resumes and retries; verify one saved revision and no duplicate dispatch. Record observations and exact build separately from director acceptance.

Test reproduction from the isolated clone: set `PYTHONPATH=local`, set `TEMP` and `TMP` to a writable directory without `#`, then run `python -m unittest discover -s local/tests`. Run `python -m unittest discover -s local/tests -p test_platform_phase1.py` for the remote-access module. Check `git status` and `git rev-parse HEAD` before testing; do not mistake a dirty tree for the original commit.

Results on 2026-12-11: full checkout suite 180 tests passed in 66.210 seconds. After adding the wrong-secret assertion, the remote-access module passed 20 tests in 6.100 seconds. The first test invocation omitted `PYTHONPATH` and failed import; the command above corrects it. These results are engineering tests, not Buffy's independent QA or mobile acceptance.

Continuation: five incorrect nonempty credential submissions trigger a shared 60-second remote cooldown; local access remains available. Because the loopback proxy does not provide a trusted per-client address, one remote client can temporarily lock out the others. This is a limited mitigation, not complete rate limiting or an expiring/revocable login session. The remote-access module passed 21 tests in 7.155 seconds. The archive health test now accepts the truthful `unknown` revision state when Git metadata is absent; archive identity remains unresolved until independently verifiable metadata is implemented. Source changes are unpromoted.
