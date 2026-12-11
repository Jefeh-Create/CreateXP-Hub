# CXP-STUDIO-OPS-001 — workflow and proxy-boundary review

Status: isolated development work, not accepted or deployed. Starting revision `9b6b623b493ed27f86d482e19148c690a98e3b51`; see `git rev-parse HEAD` for ending revision. Live services, production data, Phase 2 and remote refs were not changed.

## Security finding and candidate repair

The prior candidate trusted a local `Host` header to bypass authentication. If the HTTPS proxy forwards an attacker-controlled Host, a remote request can claim the local address. The new candidate requires the director credential on every request whenever remote hosts are enabled, including requests bearing the local Host. A local-only server still works without a remote credential. Tests show an unauthenticated local-Host session request gets 401 while remote access is enabled. This is a simulated upstream request; actual Tailscale Serve header behavior, browser credential caching, and the HTTPS path still require isolated end-to-end testing and independent review.

The earlier interim note that local access remains available during remote cooldown is superseded: the cooldown is shared across all hosts when remote access is enabled, because trusting a local Host would reopen the bypass. A malicious or mistaken client can lock out access temporarily. Local-only mode remains available if the service is restarted without remote hosts. This is a mitigation with an availability cost, not a complete per-user session and revocation system.

## Simulated operational workflow

`test_simulated_directive_to_director_acceptance_survives_restart` uses an isolated database and local HTTP server. It creates a directive, replays the save, approves revision 1, records two dispatch attempts, manually records acknowledgement, registers an engineering candidate with a full commit ID and evidence reference, records simulated QA, verifies it remains awaiting director disposition, records simulated director acceptance, and reopens the database. It finds a single manual dispatch and the candidate, QA and acceptance records intact. No agent received a real message; the agent acknowledgement and QA/acceptance are fixture data, not human approvals.

Confirmed limitation: after acceptance the linked `hub_work_items` assignment remains `active`; the candidate task is accepted separately. Engineering handoff and candidate registration currently hard-code Claudius as author and Codex as reviewer. Do not claim a complete multi-agent assignment lifecycle or automated dispatch. A durable fix needs explicit state and actor semantics, handling multiple candidate revisions, rejected/revised dispositions and existing records, and corresponding UI/aggregate behavior tests.

| Capability | Classification |
| --- | --- |
| Directive save and exact-revision approval | Functional in isolated API test; director UI/device unverified |
| Agent delivery and acknowledgement | Simulated manual delivery; acknowledgement recorded, no live delivery |
| Assignment progression | Partial: assignment opens, but remains active after candidate acceptance |
| Candidate evidence and commit association | Functional in isolated fixture, with hard-coded engineering/QA roles |
| QA and separate director acceptance | Functional as simulated records; no actual independent QA or director acceptance |
| Restart, retry and duplicate dispatch | Functional for tested database reopen and repeated keyed requests; mobile reconnect unverified |

Reproduce with `PYTHONPATH=local;local/tests`, writable `TEMP`/`TMP` without `#`, and `python -m unittest test_stabilization.SafeRetries.test_simulated_directive_to_director_acceptance_survives_restart`. Run the full suite with `PYTHONPATH=local; python -m unittest discover -s local/tests` before promoting any revision.

On 2026-12-11 the complete suite passed 187 tests in 72.738 seconds against the source tree committed with this note. The remote-access module passed 22 tests in 8.056 seconds. Neither result is independent QA.

Next: design and implement assignment lifecycle linkage without conflating engineering completion, QA, and director acceptance; support accurate agent attribution; exercise the actual proxy and mobile browser; finish revocation, archive identification, repository durability and production backup/rollback. Buffy and Dot must independently review the exact resulting candidate. The live service still has the reported exposure.
