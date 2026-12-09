# Phase 1 promoted to the live Create XP Hub (2026-12-09)

Director, 09:55 UTC: "make sure the most updated version is merged committed and ready to use", and
(decision card) "Yes, tailnet only" for a private phone link to the live Hub.

## What was promoted

- `create-xp-hub-standalone` was fast-forwarded to `createxp-platform-phase1`: **`1e3dcb0` → `5916dd7`**
  (no merge commit). Everything in `docs/handoffs/phase1-see-everything.md` is now live: the
  Operations Dashboard, agent offices, the acknowledgement step, availability and role-based backup
  routing, the brand artwork, graceful restarts.
- `5916dd7` adds one launcher change: `Launch-CreateXPHub.ps1` reads an optional `launch.json`
  beside the database to name the one private Tailscale address the Hub also answers.
- Not yet reviewed by Codex (QA packet: `docs/handoffs/logo-v2-qa-note.md`,
  `docs/handoffs/phase1-stabilization-qa-packet.md`). Nothing was pushed to GitHub.

## Backup and migration

- Live database backed up before anything changed (SQLite backup API, row counts compared, identical):
  `~\AppData\Local\CreatEXP\CreateXPHub\backups\pre-phase1-20261209T095626Z.sqlite3`.
- On start, the Hub-only tables were added (`request_receipts`, `agent_availability_events`,
  `role_routes` with the five default roles, `directive_routes`, `acknowledgement_starts`, the
  acknowledgement index). Existing rows are unchanged: 3 correspondence, 3 directive revisions,
  3 directive events (MycoHub directives #1–#3, still approved and awaiting dispatch),
  2 capacity observations, 2 workspaces.

## Verification (live, read-only)

- `/api/health`: build `5916dd7`, state clean, live database.
- 143 tests pass in `~\CreateXP-Hub`.
- Operations Dashboard, an agent office, Agents, Settings (with Crew roles), Activity, Inbox,
  Records and Directives load with no console errors; no writes were made.
- MycoHub on 8792 untouched and healthy.

## Phone access (tailnet only)

- Live: **https://<your-tailnet-host>.ts.net:8445/** → `127.0.0.1:8810`
  (`tailscale serve --bg --https=8445 http://127.0.0.1:8810`; no Funnel). The Hub answers that
  exact address because `~\AppData\Local\CreatEXP\CreateXPHub\launch.json` contains
  `{"allowRemoteHost": "<your-tailnet-host>.ts.net:8445"}`; the session token and origin
  checks stay on (a save without the session returned 403 over the tailnet).
- Demo (test data): https://<your-tailnet-host>.ts.net:8444/ → `127.0.0.1:8812`, unchanged.
- To turn the live phone link off: `tailscale serve --https=8445 off`, delete `launch.json`,
  restart the Hub with `Launch-CreateXPHub.cmd`.

## Rollback

1. Stop the Hub on 8810 (the `python ... local\server.py --profile createxp-hub --port 8810` process).
2. In `~\CreateXP-Hub`: `git reset --hard 1e3dcb0`.
3. Copy the backup above over `~\AppData\Local\CreatEXP\CreateXPHub\createxp-hub.sqlite3`.
4. Run `Launch-CreateXPHub.cmd`. Optionally turn off the 8445 link as above.

## Branches ready to push when the director decides

`create-xp-hub-standalone` (and `createxp-platform-phase1`, the same commits). The local branch
`backup/phase1-before-scrub-20261209` must not be pushed; it waits on the director's decision to delete it.

## Public-repository clean-up (2026-12-09, director's choice "Clean up, push public")

Before the first push to the public `Jefeh-Create/mycoquest-command-center`, every unpushed commit
(the 52 after `origin/approval-dispatch-pilot` `5d46e90`) was rewritten locally with
`git filter-branch --tree-filter` so no file in that history names this computer:

- The Tailscale address is now `<your-tailnet-host>.ts.net` in the docs (the real one lives only in
  the git-ignored `launch.json` beside the database and in `tailscale serve`).
- Folders under the user's home are written `~\...` or `~/...` in the docs.
- `local/hub-projects/*.json` use home-relative paths (`~/mycoquest-command-center`, ...). Since
  `a32b043` the Hub expands `~` when it reads them (`local/manifest.py`), so the live Hub finds the
  same checkouts with no extra file. Another computer only needs the same folders under its home,
  or its own edited copy of the JSON files.

Old → new commits (same content apart from the replacements): `1e3dcb0` → `d94ce89` (the pre-Phase 1
live build), `5916dd7` → `7576f6a`, `63ff044` → `ffb0d17`; then `a32b043` (the `~` expansion) and
this note's commit on top.

Local safety branches, never to be pushed: `backup/pre-public-scrub-standalone` and
`backup/pre-public-scrub-phase1` (both the old `63ff044`), and the earlier
`backup/phase1-before-scrub-20261209`.

Rollback after the clean-up: as above, but reset to the **old** pre-Phase 1 build, which is still
reachable through the safety branches: `git reset --hard 1e3dcb0` (it uses absolute paths, so it
needs no `~` expansion). To return to the pre-clean-up Phase 1 build instead:
`git reset --hard backup/pre-public-scrub-standalone`.

## Automatic start at sign-in (2026-12-09, director's choice "Yes, auto-start both")

The phone links stopped working once (20:50 UTC) because both servers had been started from an
agent's shell and closed with it. They now start on their own when the director signs in to Windows:

- Scheduled tasks **"CreateXP Hub live (8810)"** and **"CreateXP Hub demo (8812)"**: at sign-in of
  the director's account (30 s delay), not elevated, hidden, retried 3 times one minute apart.
- Both run `~\AppData\Local\CreatEXP\CreateXPHub\autostart\Start-HubServer.ps1 -Which live|demo`
  (per machine, not in Git). It does nothing if the port is already listening, otherwise it starts
  the server through WMI, so the server runs on its own, and waits for `/api/health`.
  - Live: the live checkout, the live database, answering `<your-tailnet-host>.ts.net:8445`.
  - Demo: the Phase 1 worktree, the demo data copy, answering `:8444`, with no Claude windows.
- Tailscale runs as a Windows service (automatic), and its `serve` mappings for :8445 and :8444
  persist across restarts.
- Checked: both tasks registered and Ready. Running each while the servers were up exited with
  result 0 and started no second copy. A real sign-in start has not been observed yet.

Turn off: `schtasks /change /tn "CreateXP Hub live (8810)" /disable` (same for the demo).
Remove: `schtasks /delete /tn "CreateXP Hub live (8810)" /f`, the same for the demo, then delete
the `autostart` folder.
