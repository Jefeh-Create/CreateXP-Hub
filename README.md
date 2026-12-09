# Create XP Hub

**Make technology an experience.**

Create XP Hub is Create XP's studio operations platform. Its Operations Dashboard shows what needs the director, the work in progress across projects, and the crew: Claudius, Copilot, Codex/Dot, Gemini and Hydrogen. Every agent has an office in each project.

What it does:

- **Directives:** the director writes, approves and dispatches them. Each one keeps its revision history. Agents acknowledge the exact branch and revision they start from.
- **Assignments and checkpoints:** an append-only record of work, with handoffs to a backup agent when the owner hits a limit.
- **Availability and backup routing:** the director or an agent sets availability (available, busy, at usage limit, offline). If a role's lead is unavailable, an approved directive goes to that role's backup.
- **Activity and Records:** one stream of everything recorded across projects.

## Run it

```powershell
.\Launch-CreateXPHub.cmd
```

This opens `http://127.0.0.1:8810/#hub-home`. Data is stored in `%LOCALAPPDATA%\CreatEXP\CreateXPHub\createxp-hub.sqlite3`. The Hub answers only on this computer.

To reach it privately from a phone over Tailscale, put a `launch.json` file next to the database containing `{"allowRemoteHost": "<your-tailnet-host>.ts.net:<port>"}`, then point `tailscale serve` at port 8810. Saves still need the Hub's session token.

## Managed projects

Each project is described by a connector manifest in `local/hub-projects/` (format: [connector manifest v1](docs/createxp-hub/connector-manifest-v1.md)). Workspace paths may start with `~`, meaning your home folder.

The current projects are:

- **MycoHub:** the MycoQuest director workspace and development archive. It runs as its own service on port 8792 (`Launch-MycoHub.cmd`), and its static archive is at https://jefeh-create.github.io/mycoquest-command-center/.
- **MycoQuest: UnderGrowth:** the game.

## Tests

```powershell
$env:PYTHONPATH = 'local'
python -B -m unittest discover -s local/tests -v
```

Handoffs and QA notes are in `docs/handoffs/`. Start with [Phase 1: see everything](docs/handoffs/phase1-see-everything.md) and [the promotion note](docs/handoffs/phase1-promotion-2026-12-09.md).
