# Create XP Hub and MycoQuest.UnderGrowth

The local MycoHub combines a director workspace with the MycoQuest development archive. Launch `Launch-MycoHub.cmd` to open Create XP Hub at `http://127.0.0.1:8792/?project=create-xp-hub#hub-home`. Use the project selector to switch between Create XP Hub and MycoQuest.UnderGrowth. Existing links without a `project` query continue to open the original UnderGrowth workspace.

The GitHub Pages site remains the static MycoQuest development archive: https://jefeh-create.github.io/mycoquest-command-center/

Both projects use the existing local SQLite database, with workspace-scoped records and GitHub sync. Schema migrations are additive; the original MycoQuest workspace, directive IDs, candidate history, and evidence remain in place.

**Sync from GitHub** reads branch and commit metadata from the selected project’s configured repository using read-only GitHub CLI requests. Previewing and canceling do not update the Tracker. Select commits and choose **Apply selected** to persist only those commits in the local MycoHub database. A commit record never implies QA, acceptance, authorization, or playtest.

In MycoQuest Tasks, register pilot candidates with a unique ID, exact commit SHA, baseline, handoff reference, and evidence references. Task histories are kept per candidate; a passing QA result authorizes acceptance only for the candidate it reviewed. The Director’s Desk shows latest QA separately from historical review material.

Create XP Hub includes manually sourced team capacity observations and append-only work checkpoints. Availability and task eligibility are separate, and a successor transfer requires explicit project/task authorization plus current available and eligible status. Provider monitoring is not integrated; see [the provider monitoring roadmap](docs/provider-monitoring-roadmap.md).

## Create XP Hub (independent service)

Create XP Hub is the Create XP operations platform. It runs as its own service, separate from MycoHub:

```powershell
.\Launch-CreateXPHub.cmd
```

It opens `http://127.0.0.1:8810/#hub-home` and stores data in `%LOCALAPPDATA%\CreatEXP\CreateXPHub\createxp-hub.sqlite3`. Managed projects (MycoHub, MycoQuest: UnderGrowth) are registered in `local/hub-projects/`, each linked to its checkout and, for MycoHub, the port 8792 service. Recording a directive's dispatch opens its assignment automatically. See [the standalone handoff](docs/createxp-hub/handoff-2026-12-08-standalone.md).

Run tests with:

```powershell
$env:PYTHONPATH = 'local'
python -B -m unittest discover -s local/tests -v
```
