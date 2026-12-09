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
