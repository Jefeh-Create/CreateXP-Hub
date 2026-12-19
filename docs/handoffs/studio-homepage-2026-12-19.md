# Studio homepage assignment focus | 2026-12-19

## Objective and result

The Director asked for completed assignments to leave the homepage's current-work area and for open work to show its recorded progress and next action. The Studio dashboard now has a Work in focus section. It displays open assignments as linked cards with project, owner, record state, latest checkpoint, and next action. Assignments with a Director completion receipt or an accepted candidate appear in a collapsed Finalized work list with their outcome. Assignment alone is not presented as proof that an agent is running.

The source change is on `codex/studio-gemini-launch`, based on the previously committed Gemini launch work (`31f400a`). The homepage implementation commit is `853c47d48f1d4b55e7a3a28e46f7a33857c04a5a`. Files changed there: `local/store.py`, `js/views/platform.js`, `styles/createxp.css`, and `local/tests/test_platform_phase1.py`. This handoff is a subsequent documentation commit.

## Live records reconciled through Studio

- MycoQuest #110: finalized by its existing Director receipt for the diagnostic assignment. PR #36 remains open and its full CI failure is unresolved.
- MycoHub #122: finalized by Director receipt for the Gemini planning assignment. The plan is Studio correspondence #123 and Codex review is #124. R3 implementation and plan acceptance remain pending.
- MycoHub #118: new checkpoint #4 corrects the earlier “complete” wording. R1 code is committed at `e444e55`; publication, independent QA, and candidate acceptance remain.
- MycoHub #119: acknowledgement and checkpoint #5 record R2 code at `42a5592`, fake-path tests, and outstanding real-agent validation, publication, QA, and acceptance.
- MycoHub #121: acknowledgement and checkpoint #6 record the R1/R2 review and committed handoff `4d8cb51`; prerequisite publication and merge verification remain.
- MycoQuest #120: acknowledgement and checkpoints #7–#8 record a partial cross-project closeout. The live audit found #103 marked dispatched without an acknowledgement or candidate QA verdict in Studio; mycohub #2 is approved but never dispatched. #118 remains open.

The standalone Antigravity relay adapter and its updated handoff are committed as `9f50d7f` on `relay/free-gemini`. This is separate from the Studio candidate and is not part of this release.

## Verification and limits

Focused `test_platform_phase1` and `test_gemini_launch` suites passed: 32 tests. `node --check js/views/platform.js` and `git diff --check` passed. A fresh SQLite online copy of production data passed integrity and foreign-key checks, schema version 6. The isolated candidate served on port 18854 and reported build `853c47d`; `/api/studio` returned six assignments, four open and two finalized with Director actors. The served homepage and script returned HTTP 200 and included the new focus board. No browser surface was available in this session, so desktop and phone visual acceptance remains unverified.

Production is still `fb39897`. The online backup is a review snapshot, not the final quiesced rollback backup. The Studio cutover procedure requires the exact candidate, independent QA and device checks, a final verified backup, and explicit Director cutover approval. No production source or database was replaced.

## Next actions

1. Obtain independent QA and desktop/physical-phone review of this exact candidate. Resolve findings and update the candidate if needed.
2. Present the exact final SHA, selected production database, backup receipts, and operator plan for Director cutover approval.
3. During the approved window, stop writers, take and verify the final retained backup, start the selected build, then compare authenticated health and directive/assignment/correspondence counts before resuming writers. Roll back on mismatch.
4. Reconcile #103 against exact-candidate QA evidence and resolve whether mycohub #2 is still needed. Publish the relay prerequisite stack in order, then record QA and Director disposition through Studio before finalizing #118/#119/#121/#120.
