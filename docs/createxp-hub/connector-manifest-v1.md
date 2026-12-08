# Create XP Hub connector manifest, version 1

Each project that Create XP Hub manages is described by one JSON file in
`local/hub-projects/<id>.json`. The Hub reads these files when it starts
(`server.py --profile createxp-hub`) and validates each one (`local/manifest.py`).
If a file is invalid, the Hub does not start. It prints the file name and the field
that is wrong, for example:

```
Create XP Hub did not start: local/hub-projects/mycohub.json: 'colour' must be a hex colour such as #5b8def
```

To change a manifest, edit the file and restart the Hub. The Project Space **Settings** tab
shows the manifest read-only. These manifests apply only to the Create XP Hub profile. MycoHub's own
workspace seeds (`local/workspaces/`) are not manifests and are not validated this way.

## Fields

| Field | Required | Meaning |
|---|---|---|
| `manifestVersion` | yes | Always `1` for this format. |
| `id` | yes | Stable project id: lowercase letters, numbers and hyphens. Used in URLs (`?project=<id>`) and records. Never rename it once records exist. |
| `name` | yes | Display name (1–120 characters). |
| `description` | no | One-line description (≤ 500). |
| `owner` | yes | The person accountable for the project. |
| `repository` | yes | http(s) URL of the code repository. |
| `defaultBranch` | yes | Branch name the GitHub sync defaults to. |
| `projectOrder` | no | Whole number for ordering projects (default 100). |
| `colour` | yes | `#RRGGBB`. Identifies the project across Studio, Activity and Project Space. |
| `allowedAgents` | yes | Agents that may work on the project. Use one or more of `claude`, `codex`, `gemini`, `copilot`, `gpt`, each once. Phase 1 declares and displays this list. It does not enforce it yet. |
| `backup` | no | Standing backup: `{ "agent", "label", "source" }`. `agent` must also be in `allowedAgents`. The Hub authorizes this agent as successor at dispatch and uses it for the one-click handoff. |
| `workspaceLink.path` | no | Local checkout the Hub reads (branch and HEAD). Read-only. |
| `workspaceLink.service` | no | **Health URL**: a local service base such as `http://127.0.0.1:8792/`. The Hub calls `<service>api/health` to show online or offline. Only `127.0.0.1` addresses are allowed. |
| `workspaceLink.serviceLabel` | no | Label for that service. |
| `workspaceLink.activeWorkspaces` | no | Other checkouts to show, as `[{ "label", "path" }]`. |
| `tracker` | no | **Tracker URL**: `{ "url", "label" }`. This adds the "Open in <label>" button. MycoQuest's development tracker is MycoHub. |
| `workRules` | no | Plain-language rules for anyone working on the project (each ≤ 500 characters). They appear on Overview and Settings. |
| `capacityObservations` | no | Seeded capacity records. This field predates v1 and is unchanged. |

Two files cannot use the same `id`.

## Example

```json
{
  "manifestVersion": 1,
  "id": "mycohub",
  "name": "MycoHub",
  "repository": "https://github.com/Jefeh-Create/mycoquest-command-center",
  "defaultBranch": "main",
  "owner": "Jeffry Batista, Executive Director",
  "colour": "#3fd6a4",
  "allowedAgents": ["copilot", "claude", "codex", "gemini"],
  "tracker": {"url": "http://127.0.0.1:8792/", "label": "MycoHub"},
  "workRules": ["Never modify the live MycoHub service on port 8792, its checkout or its database."],
  "workspaceLink": {"path": "~/mycoquest-command-center", "service": "http://127.0.0.1:8792/"},
  "backup": {"agent": "claude", "label": "Claudius in a separate Claude app session", "source": "Director instruction 2026-12-08"}
}
```

## Adding a project

1. Copy an existing file to `local/hub-projects/<new-id>.json` and edit it.
2. Restart the Hub. If the manifest is invalid, the start-up message names the problem.
3. The project appears in the Portfolio, Projects, the project picker and Activity. Its records start empty.
