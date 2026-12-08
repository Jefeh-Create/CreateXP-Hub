# Handoff — Create XP Hub foundation (Directive #9, revision 1)

**Date:** 2026-12-08 (around 03:30 America/Chicago)
**Author:** Claudius (Claude Code), continuing GitHub Copilot's work after its session ended.
**Next owner:** Codex for independent review; then the director decides whether to promote the build.

## Original objective

Directive #9, revision 1: build Create XP Hub on the operational MycoHub. Keep MycoQuest.UnderGrowth as the first project, add project selection, a manually editable team-capacity view, durable checkpoints with explicitly authorized successor transfers, and a provider-monitoring roadmap. Verify everything against a disposable copy of the live database. Codex reviews independently.

## Where the code is

| Item | Value |
|---|---|
| Repository | `Jefeh-Create/mycoquest-command-center` |
| Worktree | `~\MycoHub-Create-XP-Hub` |
| Branch | `create-xp-hub-foundation` (local only, **not pushed**) |
| Base (review fixed point) | `5affaefcd8807868bc5541a8c624cb2f53c20f32` |
| Copilot's implementation | `78afdcc617399d4fb52682beec2b6ad0df84de0c` |
| Claudius's fixes | `53a789f` — observation dates and form-field contrast |
| Review range | `git diff 5affaef...create-xp-hub-foundation` |

The live Hub on port 8792 still runs `~\MycoHub-Approval-Dispatch` (`approval-dispatch-pilot` @ `5affaef`) against `%LOCALAPPDATA%\CreatEXP\MycoHub\phase1.sqlite3` (schema v4). It was not changed.

## Completed work

By Copilot (`78afdcc`), see its checkpoint `~\.copilot\session-state\68febed8-e0c4-47a2-bc61-0c7d658ccc26\checkpoints\008-building-create-xp-hub-foundat.md`:
schema v5, `/api/projects` and Hub routes, project selector, capacity and assignment records, checkpoints and transfers, `create-xp-hub.json` workspace, launcher defaulting to Create XP Hub, provider roadmap, 27 Python tests.

Copilot committed, then started a self-review that ran in the wrong checkout (`OneDrive\Documents\mycoquest-command-center`) and reported "bad object". No review happened.

By Claudius (`53a789f`):

1. **Defect fixed: observation dates shown a day early.** Date-only `observed_at` values (`2026-12-08`) were rendered through `stamp()`, which parses them as UTC midnight, so US users saw "7 Dec 18:00". They now use `day()`. The observed-date form default used the UTC day (`toISOString`), which after 6 PM Central pre-fills tomorrow; it now uses `localDay()`.
2. **Defect fixed: unreadable form fields.** Hub forms use `<input>` without a `type`, and `datetime-local`. The archive stylesheet only styles typed inputs, so these rendered cream text on white. `styles/workspace.css` now gives them the dark field style.

## Verification performed (on a fresh disposable copy, not Copilot's 8799 fixture)

Copied the live database with SQLite's online backup API in read-only mode, then ran the normal launcher with `LOCALAPPDATA` pointed at the copy, on port 8801.

| Check | Result |
|---|---|
| Python suite (`PYTHONPATH=local python -B -m unittest discover -s local/tests`) | 27 passed, before and after the fixes |
| `node --check` on changed JS; `git diff --check` | clean |
| Migration v4 → v5 on live-data copy | passed; 5 tasks, 9 correspondence, 8 directive events, 5 revisions preserved, all still `undergrowth` |
| Legacy link `/` with no `project` | opens MycoQuest.UnderGrowth |
| Launcher URL | `?project=create-xp-hub#hub-home` |
| Capacity view | Claudius 0% shown as consumed with remaining Unknown; Copilot usage Unknown (not zero); GPT and Codex separate |
| Successor flow in the UI | authorize Claude → set available + eligible → Copilot checkpoint @ `78afdcc` → qualifying reason shown → director transfer confirmed; both owners kept in history |
| Transfer retry | same successor returns original receipt id 1; different successor → 409 "already has a confirmed transfer" |
| Real read-only GitHub preview (`main`) | 15 commits listed; applied 2; second preview marks them "Already tracked" |
| Restart server | applied commits, 0% observation and transfer all survive |
| Project isolation | UnderGrowth shows "Last applied update: Never", its own repository, no test records |
| Narrow layout (375 px) | no horizontal overflow |
| Live database after all tests | still schema v4, same row counts, no sync rows |

Test records in the disposable DB are labelled `TEST ONLY`. Evidence: `~\MycoHub-53a789f-Review\` (screenshots and the disposable database). The 8801 preview was stopped. Copilot's 8799 preview (older fixture) was left running because it is Copilot's process.

## Open issues and observations (not fixed)

1. **Branch and base are unpushed.** `5affaef` and `9db4aa0` (the code the live Hub runs) exist only locally. `origin/main` is at `a1c4315` (PR #1 merged `approval-dispatch-pilot` at `5d46e90`). Local `main` is behind origin. The director should decide when to push and open a PR.
2. **Work-item revision is pinned to the base.** `create-xp-hub.json` records `revision: 5affaef…`, so the task header and checkpoint form pre-fill the base commit, not the current one. Judgement call: either update it on each checkpoint or label it "dispatched at".
3. **Owner capacity is not updated on transfer.** After the transfer, Copilot still shows "busy / Create XP Hub foundation". That is consistent with "manual observations", but the director may expect the transfer to prompt a status update.
4. **Staleness uses the UTC date server-side** (`Store._is_stale`). At most one day of skew near midnight; low impact.
5. **Transfer retry returns HTTP 201** rather than 200 for an idempotent replay. Cosmetic.
6. **No front-end test harness.** The two UI fixes were verified in the browser only.

## Exact next steps

1. **Codex:** independent review of `5affaef...53a789f` in `~\MycoHub-Create-XP-Hub` (not the OneDrive checkout). The full spec is Directive #9 rev 1, quoted in Copilot's checkpoint.
2. **Director:** decide on pushing `approval-dispatch-pilot` (`5affaef`) and `create-xp-hub-foundation`, and on opening a PR to `main`.
3. **After review passes and the director approves:** stop port 8792 and relaunch from this worktree with `Launch-MycoHub.cmd`. The launcher refuses to reuse a port served by a different worktree or build, so the old server must be stopped first. Schema v5 migration is additive; back up `%LOCALAPPDATA%\CreatEXP\MycoHub\phase1.sqlite3` first.
4. Decide open issues 2 and 3 above.

## How to reproduce the verification

```powershell
# 1. Copy the live DB read-only into a scratch folder (Python sqlite3 backup API, source opened with mode=ro)
# 2. Launch against the copy:
$env:LOCALAPPDATA = '<scratch folder>'   # contains CreatEXP\MycoHub\phase1.sqlite3
& '~\MycoHub-Create-XP-Hub\Launch-MycoHub.ps1' -Port 8801 -NoBrowser
# 3. Open http://127.0.0.1:8801/?project=create-xp-hub#hub-home
```
