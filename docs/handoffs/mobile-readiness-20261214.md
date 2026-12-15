# Studio mobile readiness · 14 December 2026

Branch codex/mobile-readiness from c49d126. Review the commit containing this note with git show --stat HEAD. This candidate addresses the four findings from the S23 Ultra session. The previous phone pass belongs to the base build only.

## Workflow

In Create XP Hub → Records → Assignments & checkpoints, open an acknowledged assignment with a clear checkpoint and choose Complete non-development work. Review outstanding checks, enter outcome and evidence, confirm the absence of a software deliverable and confirm closure as Director. Completion is final. Start a fresh directive for follow-up. The board and history retain the assignment. Active totals and the current crew queue exclude it.

The Studio-only completion endpoint uses existing session, origin and receipt checks. Director attribution remains attested under the shared Director login. The server verifies current owner, checkpoint, acknowledgment, no blocker, no pending handoff, no running execution and no linked candidate. It stores a separate append-only receipt and updates status in one transaction. No QA result or candidate acceptance is generated. The additive table uses the Studio v6 initialization path. Use separate database copies for old and new builds. Do not point an old binary at a database containing operational completions.

The MycoQuest registry drops the legacy tracker and port 8792 health check while retaining the independent friends-copy builder. No legacy data was imported, deleted or certified migrated. Checkpoints normalize isolated no-blocker phrases on read and write, preserving original stored history. Project attention cards wrap actions and stack according to available width.

## Verification

223 unittest cases passed on Windows. Set PYTHONPATH to local;local/tests and run python -B -m unittest discover -s local/tests. Run python -B local/tests/mobile_browser.py with Playwright available to Node and installed Chrome. Chrome passed widths 360, 412, 915, 980 and 1280, the legacy warning check, synthetic checkpoint correction, completion, reload and recent activity. The loopback server logged aborted requests during browser shutdown. No page errors or failed browser assertions. A SQLite backup of the isolated mobile fixture retained both checkpoints, events, assignments, revisions, tasks and runs after startup. Integrity and foreign-key checks passed.

## Remaining verification

Retest on the S23, including a long action, rotate, reload, verify MycoQuest, and complete the operational test only when satisfied. Check history and active count after reload. Preserve pre-switch data and reconcile any later records before reverting the preview. No promotion, production changes or director acceptance are implied. Independent QA, excluded-peer access and recovery review remain separate release checks.
