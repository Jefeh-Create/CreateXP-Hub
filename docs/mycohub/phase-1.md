# MycoHub Phase 1

From the integration worktree run `python local/server.py`, then open
[MycoHub](http://127.0.0.1:8792/). The Playtest Command Center link opens
the audited snapshot from the same checkout. Existing marks belong to the browser
origin used to create them. Use the Command Center’s export and import controls
when you choose to transfer those marks.

The pilot concerns UnderGrowth's December 5 creator and habitat work at
`1c1e3dcd32e1f1066de7b0c74d22c2154619b10a`. The morning briefing and
Codex read-only findings from `night-2026-12-05_051244-1f555fec` are
summarized in the workspace configuration. The review said fix first.
This workflow starts in Draft. Record the historical handoff and QA in Tasks.
Then record your disposition and rationale in Director’s Desk. A correction
adds another history entry. An approval wait remains visible until a handoff
is recorded. Provider execution and scheduling run through existing tools.

The service binds to loopback and creates the database in
`%LOCALAPPDATA%\CreatEXP\MycoHub\phase1.sqlite3`. Local access assumes
the workstation operator is the director. QA attribution comes from the
workspace configuration. The task history is a local operational record.
GitHub Pages continues to serve the static application on its existing pipeline.

Create a new backup with `python local/server.py --backup <new-file>`.
To restore, stop the service, retain a copy of the current database, and replace
the database with the backed-up file. Restart and check the task and its history.

Run verification from the worktree with:

```powershell
$env:PYTHONPATH = 'local'
python -B -m unittest discover -s local/tests -v
```
