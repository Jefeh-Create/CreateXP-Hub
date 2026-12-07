# MycoQuest.UnderGrowth: Playtest Command Center

Live view of the game's builds and branches: https://jefeh-create.github.io/mycoquest-command-center/

Published automatically from the director's PC. Pass/fail marks you make on the site are saved only in your own browser.

Launch the local MycoHub Director’s Command Center with `Launch-MycoHub.cmd`. It verifies the current worktree/build and reuses the service only when it is already serving the expected database. The local service is at `http://127.0.0.1:8792/#hub-home`; the GitHub Pages URL remains the static development archive.

In the Command Center, **Sync from GitHub** reads branch and commit metadata from the configured UnderGrowth repository using read-only GitHub CLI requests. Previewing and canceling do not update the Tracker. Select commits and choose **Apply selected** to persist only those commits in the local MycoHub database. A commit record never implies QA, acceptance, authorization, or playtest.

In Tasks, register additional pilot candidates with a unique ID, exact commit SHA, baseline, handoff reference, and evidence references. Task histories are kept per candidate; a passing QA result authorizes acceptance only for the candidate it reviewed. The Director’s Desk shows the latest QA separately from historical review material.

Run tests with:

```powershell
$env:PYTHONPATH = 'local'
python -B -m unittest discover -s local/tests -v
```
