# Handoff: Create XP platform, Phase 1 "See everything"

- **Engineer:** Claudius
- **Date:** 2026-12-08
- **Branch:** `createxp-platform-phase1`, local only (not pushed; publication is a separate director decision)
- **Base:** `1e3dcb0`, the HEAD of `create-xp-hub-standalone`. The brief said `4d026a4`, but HEAD had moved two commits further (`5b88c64` added the checkpoint-author rule and its test). The coordinator chose `1e3dcb0` so that work is kept.
- **Worktree:** `~\CreateXP-Hub-Phase1`

## Objective

Make Create XP Hub feel like an operations platform that manages many projects, rather than like MycoHub.
Phase 1 is a shell and read-only views over data the Hub already has. It starts no agent processes,
adds no ACP code and does not change any store rule. Proposal: https://claude.ai/artifact/JqAQWofrF2akTvpc14k6XC

## What was built

| Area | Where | What it does |
|---|---|---|
| Platform shell | `js/app.js`, `js/views/platform.js` | The left rail has Studio, Projects, Agents, Builds (Phase 3 placeholder), Inbox and Activity, then the current project's Overview, Board, Records and Settings. A global **Needs you** badge sits in the top bar and on Inbox. There is a new Create XP mark and favicon. All of this is gated on the `createxp-hub` profile. |
| Visual identity | `styles/createxp.css` (served only by the Hub profile) | The "operations deck" look: graphite surfaces and one signature accent, Create XP volt `#c4f04d`. Each agent has its own colour: Claudius `#f08a5d`, Copilot `#5aa9ff`, Codex/Dot `#b39dff`, Gemini `#3fd0c9`, Hydrogen `#ffd166`. The base tokens are re-pointed, so the existing record pages pick up the identity without markup changes. Contrast: text is 14.5:1, muted text 7.6:1 and faint text 5.6:1, and the focus ring is visible in the accent colour. |
| Studio Command (`#hub-home`) | `platform.js` | (a) **Needs you**: oldest first across all projects. It lists directives in draft or needing approval, approved directives awaiting dispatch, failed dispatches, assignments ready to hand off (owner at limit), candidates needing a disposition, and human-permission handoffs. (b) **Crew**: one card per agent, showing availability, current assignment with its project, and the last checkpoint time. (c) **Portfolio**: one tile per project with branch and HEAD, service health, active assignments, open directives, the needs-you count and "Open in MycoHub". |
| Project Space | `platform.js` (`project-*` views) | A header shows repo, branch@HEAD, service health and the tracker button. The tabs are Overview (stats, needs-you here, recent activity, work rules, linked workspaces, GitHub sync), Board (assignments by status), Records (the existing Directives, Assignments & checkpoints and Director's Desk pages, plus agent offices, all shown under the project header), Work Graph (Phase 3 placeholder) and Settings (read-only manifest). |
| Activity | `platform.js`, `store.activity()` | One stream across projects, newest first, grouped by local day. It shows directives filed or revised, approvals, dispatches, acknowledgements, engineering handoffs, returns, candidate QA and dispositions, checkpoints, transfers, session launches and availability changes. It can be filtered by project and agent, and each item links to its record. |
| API | `local/server.py` | `GET /api/studio` returns `{needsYou, attention, crew, portfolio}`. `GET /api/activity?project=&agent=&limit=` (limit 1–1000, default 200) returns 400 for a bad agent or limit and 404 for an unknown project. Both are Hub-only (404 in the MycoHub profile) and read-only. |
| Connector manifest v1 | `local/manifest.py`, `local/hub-projects/*.json`, `docs/createxp-hub/connector-manifest-v1.md` | `manifestVersion: 1` and documented fields: owner, colour, allowedAgents, tracker, workRules, with the health URL in `workspaceLink.service`. The files are validated at start-up, and errors name the file and the field. Both existing files were migrated in place by adding fields only (+9 lines each). |
| Race fix | `js/app.js` (Hub profile only) | Each hash navigation also fires `popstate`, which reloads data. A slower earlier reload could overwrite a newer page. Now only the newest navigation applies, using the address at the time its data arrives. |

### Small supporting changes
- `js/views/workspace.js`: `managedProjectPanel`, `githubSyncPanel` and `capacityPanel` are now exported, and `getProjects()` was added. There is no behaviour change.
- `local/store.py`: `projects()` adds a `manifest` key **only** for v1 manifests, so MycoHub's project list is unchanged. New read-only `needs_you()`, `studio()` and `activity()` are built from `workspace()`, so directive status logic is not duplicated.

## How the parts talk

```
browser (app.js) ─ boot / popstate / Refresh ─┬─ GET /api/session, /api/projects, /api/assignments, /api/workspaces/<id>   (workspace.js, unchanged)
                                               └─ GET /api/studio, /api/activity?…                                          (platform.js, new)
server.py ─ store.studio() / store.activity() ─ store.workspace(id) for each project ─ SQLite (read only)
actions (approve, dispatch, checkpoint, hand off) ─ unchanged POST routes on the existing record pages ─ platform.load() then re-render
```

## Files changed

Commit `0c18876`:
- `js/app.js`, `js/views/platform.js` (new), `js/views/workspace.js`
- `local/server.py`, `local/store.py`, `local/manifest.py` (new)
- `local/hub-projects/mycohub.json`, `local/hub-projects/mycoquest-undergrowth.json`
- `styles/createxp.css` (new)
- `local/tests/test_platform_phase1.py` (new, 15 tests)

The docs commit adds `docs/createxp-hub/connector-manifest-v1.md` and this handoff.

## Tests

- `$env:PYTHONPATH='local'; python -B -m unittest discover -s local/tests -v` gives **61 run, 61 passed, 0 failed**. That is 46 existing tests, none weakened or removed, plus 15 new ones:
  - needs-you: what goes in, oldest-first order, handled items leave, studio counts, platform views write nothing
  - timeline: newest first, workflow coverage, filters, limits, HTTP 200/400/404, Hub-only
  - manifest: shipped files are valid, nine invalid cases name the file and field, missing owner, duplicate ids, invalid JSON stops start-up, fields are exposed
  - MycoHub unchanged: `/` is byte-identical to the previous injection, `/api/projects` has exactly the old keys, seeds are not treated as manifests
- `node --check` on `js/app.js`, `js/views/platform.js` and `js/views/workspace.js`: all exit 0.
- **Real UI:** I ran the branch from its own worktree on **port 8812** against a *copy* of the demo database (`~\CreateXP-Hub-Demo\phase1\`). I filed two directives labelled TEST into that copy so the queue has content. I checked every page with no console errors and no failure banners, the agent filter (23 → 16 events, focus kept), the Records tab around the existing pages, keyboard Tab into the rail with a visible focus ring, and ten rapid navigations landing on the right page after the race fix.
- **Screenshots** (1440×1000 at 2×) are in `~\CreateXP-Hub-Demo\screenshots\phase1\`: `01-studio-command`, `02-project-space-overview`, `03-project-space-board`, `04-activity`, `05-inbox`, `06-project-settings-manifest`, `07-records-tab-directives`.

## Incident during the work (resolved)

At first I edited inside `~\CreateXP-Hub`. The live Hub on port 8810 serves its static files from that folder. For about 15 minutes, a browser reload of the live Hub would have loaded the new JavaScript against the old server: the Studio page would have shown a load error, while the record pages kept working. The server process, its Python code and its database were never affected. I moved the work to its own worktree and switched the live checkout back to `create-xp-hub-standalone` @ `1e3dcb0`, with a clean tree. I checked that 8810 again serves the original `app.js`. **Lesson:** never develop inside a checkout that a running service serves from.

## Known limitations

- Crew availability comes from the latest manual or automatic availability record. There is no live process or session state until Phase 2. Hydrogen has no Hub records, because the record tables only accept claude, codex, gemini, copilot and gpt, so its card says "not connected".
- `allowedAgents` is declared and displayed but **not enforced** on dispatch, because enforcing it would be a new rule. I propose enforcing it in Phase 2, with a director decision.
- Candidate (pilot) records only render for the MycoHub profile's `undergrowth` workspace. The Hub's projects have none, so disposition and permission items are covered by store logic and code paths but were not shown in the demo.
- Activity is capped at the latest 300 events in the UI (the API allows up to 1000). There is no paging yet.
- Every rail click reloads all Hub data (the existing popstate behaviour). That is fine locally, but worth caching later.
- `cxpHome()` and `crossProjectPanel()` in `workspace.js` are no longer reachable in the Hub profile, because Studio Command replaces them. I left them in place to keep the diff minimal, and they can be removed in a cleanup.
- The same popstate race still exists in the **MycoHub** profile. I left it alone because that profile must stay unchanged. Fixing it there needs its own approval.
- The demo server on 8812 is a background process started from this session. Stop it when you're done; it only uses the demo copy.

## Next steps

1. Director: review the screenshots, or run the branch on a spare port as follows:
   `cd ~\CreateXP-Hub-Phase1; $env:LOCALAPPDATA='~\CreateXP-Hub-Demo\phase1'; python -B local\server.py --profile createxp-hub --port 8812`
2. Codex/Dot: QA the branch at its exact commit, focusing on the MycoHub-unchanged guarantees and the accuracy of the needs-you aggregation.
3. Once approved, merge `createxp-platform-phase1` into `create-xp-hub-standalone`. Then restart the live Hub on 8810 (its launcher refuses a port serving a different build), and check `/api/health` shows the new build.
4. Phase 2 (per the proposal): live agent and session state, enforcing `allowedAgents`, and an Inbox with inline actions.
5. Phase 3: Builds and the Work Graph tab.
