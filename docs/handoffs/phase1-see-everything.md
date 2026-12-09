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

## Remote director review over Tailscale (directive of 2026-12-09)

**URL (tailnet only):** https://<your-tailnet-host>.ts.net:8444/. Tailscale Serve proxies it to the demo on `127.0.0.1:8812`, which uses the demo **copy** of the data (`~\CreateXP-Hub-Demo\phase1\`).

How the demo runs:
```
cd ~\CreateXP-Hub-Phase1
$env:LOCALAPPDATA='~\CreateXP-Hub-Demo\phase1'
python -B local\server.py --profile createxp-hub --port 8812 --allow-remote-host <your-tailnet-host>.ts.net:8444 --no-session-launch
& 'C:\Program Files\Tailscale\tailscale.exe' serve --bg --https=8444 http://127.0.0.1:8812
```
To remove remote access: `tailscale serve --https=8444 off`. Then stop the demo process.

Changes:
- `server.py`: new `--allow-remote-host NAME.ts.net:PORT` option, off by default. The server then also answers that **exact** address. Only `*.ts.net:port` values are accepted, so a bare IP, a public name or a wildcard is refused.
  - Reads (GET) addressed to the allowed name are served.
  - Writes (POST) still need the per-start session token **and** an `Origin` that exactly matches `https://<that host>`.
  - The local address keeps its `http://127.0.0.1:<port>` origin rule, and every other Host gets 403 as before.
- `server.py`: new `--no-session-launch` option, so a review copy can never open Claude Code windows on the desktop.
- `server.py`: the listen backlog went from 5 to 64. Tailscale Serve sends a page's ~20 module requests at once, and the small backlog produced 502s.
- `app.js`: a page served by the Hub itself is never treated as the read-only "hosted copy", which happened before for any non-localhost name.
- `createxp.css`: the Menu button now appears on phones. The shared `monograph.css` hid it through rule order; this is a pre-existing bug, fixed here for the Hub only.
- Tests: 3 new remote-access tests (exact host; HTTPS origin plus token; every bypass refused; option validation), for 64 in total.

Verified through the Tailscale URL:
- Phone emulation (iPhone 13 size): Studio Command, Menu → Board, Activity, Directives and Project Overview all rendered, with no page errors, no failed requests and no horizontal overflow.
- A real **Approve** click saved to the demo copy, and the queue updated.
- Remote filter: `agent=copilot` returns 16 of 24 events.
- A POST without the token, or with a foreign origin, gets 403.
- Funnel is off. The existing Serve entries on :443 and :8443 were left alone.
- The live Hub on 8810 is unchanged (same process, build `5b88c64`).

Phone screenshots are `mobile-*.png` in `~\CreateXP-Hub-Demo\screenshots\phase1\`.

Security considerations:
- Anyone on the tailnet who can reach the URL can read the demo and obtain the session token from `/api/session`. That is the same trust model as anyone on this PC reaching `127.0.0.1`. The demo copy holds TEST data only.
- Before any similar exposure of the live Hub, the director should decide on per-user authentication, for example Tailscale identity headers.
- Links to `127.0.0.1` services ("Open MycoHub service", "Open in MycoHub") don't work from the phone, because they point at the desktop's loopback address.
- The remote access lasts only as long as the background demo process and the Serve entry.

## Next steps

1. Director: review the screenshots, or run the branch on a spare port as follows:
   `cd ~\CreateXP-Hub-Phase1; $env:LOCALAPPDATA='~\CreateXP-Hub-Demo\phase1'; python -B local\server.py --profile createxp-hub --port 8812`
2. Codex/Dot: QA the branch at its exact commit, focusing on the MycoHub-unchanged guarantees and the accuracy of the needs-you aggregation.
3. Once approved, merge `createxp-platform-phase1` into `create-xp-hub-standalone`. Then restart the live Hub on 8810 (its launcher refuses a port serving a different build), and check `/api/health` shows the new build.
4. Phase 2 (per the proposal): live agent and session state, enforcing `allowedAgents`, and an Inbox with inline actions.
5. Phase 3: Builds and the Work Graph tab.

## Stabilization (2026-12-09, before the director's mobile acceptance test)

- **Engineer:** Claudius (implementation). Codex: independent QA. Dot: product review and acceptance. Phase 2 stays paused.
- **Code commit:** `28b9a94` on `createxp-platform-phase1` (on top of `4094dfb`). Not pushed, not merged.
- **Demo:** https://<your-tailnet-host>.ts.net:8444/ (tailnet only), served by port 8812 from this worktree against the demo **copy** of the data.

### Mobile errors: what I found and fixed

I reproduced the errors on phone profiles (iPhone 13 and Pixel 7, portrait and landscape) through the Tailscale URL, with console and network captured.

| # | What the phone showed | Cause | Fix |
|---|---|---|---|
| 1 | A red banner: "Create XP Hub could not load its records. Failed to execute 'json' on 'Response': Unexpected end of JSON input". On iPhone Safari the same failure reads "The string did not match the expected pattern." It never recovered by itself. | While the demo restarts, Tailscale Serve answers every request with an empty **502**. The page parsed that as JSON. | `js/core/net.js`: a reply that is not the Hub's own JSON (no answer, 502/503/504, an HTML page) raises `HubOffline`. The page keeps the last good records, shows a **"Reconnecting to Create XP Hub…"** strip with a **Try now** button, retries with backoff (2 s, growing to 15 s), and says "Reconnected" when the Hub is back. If nothing has loaded yet, it shows a friendly "Connecting…" panel instead of an error. |
| 2 | Reloading during a restart showed the browser's own 502 error page. | The page itself could not load. | `js/sw.js`, served at `/sw.js` (Hub profile only): a service worker that handles **page loads only** and **caches nothing**, so it can never serve stale code. If a page load gets no answer or a 502/503/504, it shows a "CreateXP Hub is restarting" page that checks `/api/health` and reloads by itself. `js/boot-guard.js` covers a module that fails to download (a blank page before). |
| 3 | After a restart, every save failed with "Local session required" until a manual reload. | The session token changes on each start; the page kept the old one. | Writes that get that 403 fetch the new token once and try again. |
| 4 | Flaky mobile saves could fail silently or be recorded twice if retried. | No retry, and no protection against a repeated POST. | Every Hub write carries an `Idempotency-Key`. It is retried while the Hub is unreachable, and the same key returns the first result (`"replayed": true`) instead of recording twice. A failure is shown **inside the form** ("Not saved yet… your entry is still here… it will not be recorded twice"), and pressing the button again reuses the same key. |
| 5 | A 256 px empty gap below the directive buttons on phones. | Existing `workspace.css` turns that row into a column under 420 px but keeps the note's `flex: 1 1 16rem`, which becomes a height. | `createxp.css`, Hub only. |
| 6 | With "Reduce motion" turned on, every XP Core node was drawn in the top-left corner. | Existing reduced-motion rule set `transform: none` on the node groups, which overrides their SVG position. | Positions are left alone; only transitions are switched off. |
| 7 | Small touch targets in the rail, tabs, filters and buttons. | Desktop sizing. | At least 44 px on touch screens (`pointer: coarse`). |

After the fixes, all rail pages, the logo, the agent offices, the inbox, the board, settings, directives and assignments render on the four phone profiles with no page errors, no failed requests and no sideways scrolling. The only console error left is the intended 404 when someone opens an office for an agent that does not exist.

Restart drill, from the phone profile: loaded the page, stopped the demo server, navigated, reloaded, restarted the server.
- Navigation while down: the "Reconnecting" strip, with the last records still shown.
- Reload while down: the "CreateXP Hub is restarting" page.
- About 15 s after the server returned, the page reloaded itself onto the page that was open.
- Dispatched a TEST directive from the phone, restarted the server, then recorded the acknowledgement. The first POST got 403 (stale token), the retry got 201, and no error was shown.

### Build revision reporting

- `GET /api/health` in the Hub profile adds `buildInfo`: `commit`, `short`, `branch`, `startedAt`, `dirtyAtStart`, `state`, `message`, and `current` (HEAD and dirty state now). The `build` field and the MycoHub profile's health response are unchanged.
- `state` can be:
  - `clean`: serving exactly this commit.
  - `dirty`: started with uncommitted changes to tracked files.
  - `stale`: HEAD moved, or tracked files changed, after start.
- Why "stale" matters: the Python code is loaded once, but pages and scripts are read from disk on every request, so a changed checkout serves a mix.
- Untracked files are ignored. Git is checked at most every 5 s.
- Shown in the footer on every page ("Build 28b9a94 · branch · Clean") and in Project Space → Settings → **Hub build**.

### Reliable directive delivery: the acknowledgement step

- New `POST /api/workspaces/<project>/directives/<id>/acknowledge` with `{revision, agent, note?, recordedBy?}`. It is Hub only, and the MycoHub profile returns 404.
- Rules:
  - The current revision must already be dispatched.
  - Only the recipient can acknowledge it.
  - `recordedBy` is `director` (the default) or the agent itself, for when an agent calls the API.
  - The note is optional, up to 500 characters.
- It is stored once per revision: a unique index, append-only like every other directive event. Recording it again returns the first record.
- The detail reads, for example, "Codex confirmed it received revision 1. Entered by the director. Note: …". Its time is the record's time.
- UI:
  - A dispatched directive shows **"Sent, not yet delivered"** with an **"Acknowledged by <agent>"** form.
  - After the acknowledgement, its history says **"Delivered · acknowledged by …"**.
  - Assignments show an **Awaiting acknowledgement** badge on the board, the crew cards, the agent office and the XP Core node (dashed ring, no flow) until then.
- Nothing shows "delivered" without an acknowledgement.
- The acknowledgement does **not** enter Needs you, so that queue keeps its meaning.
- Filing, approving, dispatching and acknowledging are all idempotent on retry: approve and dispatch already returned the existing record, and filing now does too via the `Idempotency-Key`.

### Logo and agent offices

- The original Create XP mark from `0c18876` (rounded square, volt edge, `>_` prompt) is back in the top bar and favicon, with a clear **CreateXP** wordmark ("Create" in white, "XP" in volt).
- The same mark, drawn from its own 40-unit coordinates, sits at the centre of the XP Core with the CreateXP wordmark beneath it.
- Kept: nodes lit by live state, the Needs-you badge and pulse, the surge, the pointer and touch tilt, and the core tap opening the Inbox. All of it respects reduced motion.
- **Agent offices** at `#agents/<agent>` (claude, copilot, codex, gemini, hydrogen; gpt also works):
  - Reached from every XP Core node, from each crew card (the whole card is the link) and from a crew switcher at the top of each office.
  - Each office shows availability (with stale flag), assignments across projects (including ones it handed off, as "previous owner"), directives addressed to the agent with their sent and acknowledged times, checkpoints, the availability history, and the agent's activity history.
  - Backed by the read-only `GET /api/agents/<agent>` (Hub only; 404 for unknown agents and in the MycoHub profile). An unknown agent shows a plain message.
  - Hydrogen's office says it has no records yet.
- The existing per-project correspondence offices (`#office-<id>`) are unchanged and linked from the office.

### Files changed (code commit `28b9a94`)

- New:
  - `js/core/net.js`: network layer.
  - `js/core/routes.js`: office address parser, free of the DOM so it can be tested in Node.
  - `js/sw.js`, `js/boot-guard.js`
  - `local/tests/test_stabilization.py`: 26 tests.
- Changed:
  - `js/app.js`: brand, routing for `#agents/<id>`, the reconnect strip and retry loop, the footer build line, boot when offline.
  - `js/views/platform.js`: core logo, office view, build panel, acknowledgement badges.
  - `js/views/workspace.js`: Hub-only network layer, the acknowledgement form, error messages inside forms.
  - `local/server.py`: `buildInfo`, `/sw.js`, the boot guard injected into the Hub page, `/api/agents/<id>`, idempotent writes, the acknowledge route.
  - `local/store.py`: `acknowledge_directive`, receipts, `agent_office`, acknowledgement on work items. The schema additions (a unique index and the `request_receipts` table) are created **only** for the Hub profile.
  - `styles/createxp.css`

### Tests

- `$env:PYTHONPATH='local;local/tests'; python -B -m unittest discover -s local/tests -v` gives **90 run, 90 passed, 0 skipped**. That is the 64 previous tests, unchanged, plus 26 new ones:
  - Build reporting: clean, files changed after start, new commit after start, dirty at start, untracked files ignored, `buildInfo` in the Hub's health response only.
  - Acknowledgement: needs a dispatch and the recipient, input validation, who and when recorded once, the agent entering its own, nothing shown as delivered before it, stays out of Needs you, no MycoHub route or schema.
  - Safe retries: one key records once, and approve, dispatch and acknowledge too; errors are not stored, so a corrected retry works; a key cannot be reused on another route and is validated; unchanged behaviour without a key; a stale token is refused; MycoHub ignores keys.
  - Agent offices: contents, Hydrogen, previous owner, HTTP 200/404 and Hub only, `#agents/<id>` parsing run in Node, nodes and crew cards link to offices.
  - Graceful restart: the Hub page loads the boot guard and `/sw.js`, which caches nothing; MycoHub has neither.
- `node --check` passes for every file under `js/`.
- `MycoHubProfileUnchanged` still passes: the MycoHub `/` is byte-identical, and its project fields and health keys are unchanged.

### Screenshots

These are in `~\CreateXP-Hub-Demo\screenshots\phase1\`; the stabilization ones start with `stab-`.
- Desktop at 1440×1000, 2×: `stab-01-studio-desktop`, `stab-02-agent-office-desktop`, `stab-03-settings-build-desktop`.
- Phone: `stab-04-iphone-studio`, `stab-05-iphone-agent-office`, `stab-06-android-landscape-studio`, `stab-07-iphone-reduced-motion-core`, `stab-08-android-awaiting-ack`, `stab-09-android-delivered`, `stab-10-iphone-reconnecting`, `stab-11-iphone-restarting-page`.

### Not verified / known limits

- **Real iPhone Safari (WebKit) was not tested.** Only Chrome's phone emulation was available here, and no WebKit build is installed. The Safari error text above is the known Safari wording for the same JSON failure. The director's own phone is the real check.
- The service worker only takes over after the page has been loaded once over HTTPS. The very first visit during a restart still shows the browser's error page.
- If the Hub stops between saving a write and saving its receipt (a very narrow window), a retry could record it twice.
- The acknowledgement is entered by the director (or the agent through the API). Agents do not acknowledge automatically: no agent processes run in Phase 1.
- Opening an office for an unknown agent logs one 404 in the console, which is intended.

### Next steps

1. Director: mobile acceptance test on the URL above. Suggested path:
   - Studio → tap a core node (office) → crew switcher.
   - Inbox → a directive → dispatch → "Acknowledged by …".
   - Settings → Hub build.
   - Optional: ask me to restart the demo while the page is open to see the reconnect.
2. Codex: QA with the packet in `docs/handoffs/phase1-stabilization-qa-packet.md`.
3. Dot: product review of the logo interpretation (the original mark plus the "CreateXP" wordmark at the core and in the top bar) and of the acknowledgement wording.

---

## Logo v2: neon glass CXP mark, tactile texture and the navy accent system (2026-12-09)

**Objective (director, 2026-12-09 06:00 UTC):** layer the "style and animation" of the reference video (neon glass CXP monogram, CREATeXP wordmark, blueprint HUD, glow pulse, light sweep, particle bursts) with the tactile texture of the reference image (inflated vinyl letters, fabric/check textures, a chrome wire weaving through), keep every interaction of the XP Core, and adopt the video palette as the Hub's accent and agent colours if it makes a better, more unique experience. Phase 2 stays paused. No push, no merge.

**Commits:** `f9a5a0a` (logo system, palette, field, tests), `f307519` (caption placement, no underline on SVG text, softer sweep), `405b2ae` (docs), `14053d4` (holographic only, see below), then the docs commit after it. Branch `createxp-platform-phase1`, worktree `~\CreateXP-Hub-Phase1`.

**Reference files.** The director's attachments (`20261209-0540-00.9233155.mp4` and the tactile letter-set PNG) arrived with the original message after the work was done; both are now copied to `~\CreateXP-Hub-Demo\logo-import\` (the PNG as `reference-texture-image.png`), with two earlier screen recordings of the same animation and two extracted frames. The PNG confirms the agent colour mapping used (coral C = Claudius, green R = Copilot, sky blue E = Codex, yellow A = Gemini, teal E = Hydrogen). Its tactile style is not used on the logo, per the director's 06:20 change.

### Director change, 06:20 UTC: holographic only

> "that is awesome but maybe lets removed the 3d textile i think the more holographic futuristic visual fits createXP more only for the logo keep everything else"

Done in `14053d4`, **logo only**. Removed from the mark: the woven check texture, the top-lit vinyl gloss, the edge glint and the chrome wire. Each ribbon is now: neon bloom (glow pulse), gradient body, a translucent core that leaves bright rims, an iridescent holo film (`mix-blend-mode: screen`) and a specular line; moving scanlines and the light sweep run inside the glass through an SVG mask of the ribbons. The connection through the agent nodes is a **holographic light trail** (soft glow + bright line in the cyan → violet → orange gradient) with pulses of light running along it. Everything else in this section is unchanged (nodes, office links, core, tilt, variants, palette, background, reduced motion). The table below describes the original build; where it says "woven check", "vinyl gloss" or "chrome wire", read the holographic layers above.

### What was built

| Part | Where | What it does |
|---|---|---|
| Logo system | `js/core/logo.js` (new, no DOM access) | Builds every variant as hand-written SVG: `heroCore()`, `topbarMark()`, `appIcon()` / `appIconDataUri()` (favicon), `pillBadge()`, `breakdownCaption()`. One drawing (360 × 300 units) is reused at every size. |
| The mark | same | C ring, X (back "\" and front "/") and P drawn as glass ribbons. Each ribbon is six layers: a bloom (wide, faint), the gradient body, a dark glass interior, a woven check micro-texture (an SVG `<pattern>`, the nod to the fabric and checkerboard letters), a top-lit vinyl gloss and a thin glint. Dark "gap" strokes make the ribbons interlock. A chrome lemniscate wire runs through the X crossing; half of each loop passes behind the letters and half in front, so it weaves. |
| Roles | same | Groups carry `data-role`: `claudius`, `copilot`, `codex`, `gemini`, `hydrogen` (the agent nodes), `core` (the link around the monogram and the count) and `wordmark`. The letters carry `data-letter` and a `<title>` (C · Creation, X · Interactive connection, P · Experience and performance). |
| Interactivity | `js/views/platform.js` | Nodes sit on the C ring and the wire (Claudius at the far side of the C, Copilot where the wire crosses the top of the C, Codex / Gemini / Hydrogen on the right loop). State from `/api/studio` (`nodeState`) becomes a class: working (pulsing halo, spinning orbit), ready, idle, pending (dashed), blocked (red orbit and crosshair, the agent's colour stays), offline (dashed, dim). Each node links to `#agents/<id>`. The core at the X crossing shows the Needs-you count (99+ cap), sends shock rings while anything waits, flashes and bursts when the count grows, and links to `#cxp-inbox`. Tilt: three parallax layers follow the pointer or finger. |
| Ambient motion | `styles/createxp.css` | Glow pulse on the bloom (5.5 s), a light band sweeping across the glass only (an SVG mask of the ribbons, every 7 s), a 16-spark particle burst from the core, a slowly turning reticle and sweep arc. Only `opacity` and `transform` are animated. |
| Icon breakdown | same + platform.js | A small caption ("C Creation · X Interactive connection · P Experience / performance") on hover, on keyboard focus of the core, or on a 0.55 s long-press on touch (shown for 3.5 s). |
| Studio background | `js/core/field.js` (new) + CSS | Blueprint grid (CSS, two scales, fading from the core) and a canvas particle field of dots drifting in waves, coloured cyan → violet → orange across the hero. About 30 fps, device pixel ratio capped at 1.5, paused when the tab is hidden, when the hero is scrolled off screen (IntersectionObserver), and stopped when another view replaces it. Reduced motion draws one still frame. Studio Command only. |
| Variants | `js/app.js` | Top bar: compact monogram + "CREATeXP Hub" with the gradient XP. Favicon: the rounded-square app icon. `theme-color` #070b18. Pill badge "CXP CREATeXP" at the top of the Studio hero. All inside the existing `if (CXP)` block. |

### Palette (replaces graphite and volt)

Background `#070b18`, panels `#0d1428` / `#121b34`, lines `#1d2945` / `#2d3c62`. Accent system: cyan `#2ee6f0` (focus, active, primary, links-to-action), violet `#8a5cff` (text `#a98bff`), orange `#ff6a3d` (text `#ff7a4d`, the Needs-you core), white highlight `#f4f7ff`, gradient `cyan → violet → orange` for the rail marker, panel-head bars, tabs, the hero's bottom edge and the pill. Agent colours from the letter set, tuned for navy: Claudius coral `#ff7f5c`, Copilot green `#9bd25a`, Codex sky blue `#5cb6ff`, Gemini yellow `#ffd24a`, Hydrogen teal `#2fd3b0`.

Measured contrast on `#0d1428`: text 15.7, muted 8.8, faint 6.0, cyan 11.9, violet text 6.8, orange text 7.1, agents 7.4–12.7, dark ink on cyan 12.2 (all ≥ 4.5; the test checks both panel colours).

Why: the video palette gives the Hub an identity no generic dashboard has, and the gradient ties the logo, rail, tabs and stats together. Agent colours keep five clearly different hues (coral, green, blue, yellow, teal) so a dot alone still says who it is, and none of them is the cyan accent.

### Tests and checks

- `python -B -m unittest discover -s local/tests`: **107 passed** (90 before + 17 in `test_logo_v2.py`, including one that fails if any tactile layer returns and checks the holographic layers are present).
- `test_logo_v2.py` renders the module in Node: every role group exists once; each node links to its office; the core links to the queue and shows the count / 99+ / the quiet diamond; surge class; state classes; record text is escaped (no HTML injection); unknown agents get no node; node hit areas r ≥ 26 and never overlap; no raster images in any variant; no duplicate ids when the hero, top-bar mark and pill share a page; palette contrast; volt/graphite gone; every ambient animation listed in the reduced-motion block; the field's pause rules; the logo code is Hub-only.
- One older source assertion in `test_stabilization.py` (`test_core_nodes_and_crew_cards_link_to_offices`) now looks for the office link in the new node data instead of the old inline SVG.
- `MycoHubProfileUnchanged` passes: MycoHub's `/` is byte-identical. `node --check` passes for every file under `js/`.
- In the browser on 8812 (Chromium): no console or page errors on Studio, office, Activity and Board; tilt sets `--px/--py`; keyboard Tab reaches a node and Enter opens `#agents/codex`; clicking the core opens `#cxp-inbox`; clicking the Gemini node opens `#agents/gemini`; long-press shows the caption; the field runs on Studio, stops when the tab is hidden and when leaving Studio; with reduced motion no animation runs and the field is still. Node and core hit areas: 46.8 px on a 390 px iPhone viewport, 52 px on Android landscape. No sideways scrolling (scrollWidth = viewport) in portrait and landscape.
- 8812 restarted on `14053d4` (after the holographic change): `/api/health` reports `clean`, "Serving exactly this commit", demo database copy. The tailnet URL answered 200.

### Screenshots

`~\CreateXP-Hub-Demo\screenshots\phase1\logo-v2-*` (retaken on `14053d4`): 01 Studio desktop, 02 core with breakdown caption, 03 node keyboard focus, 04 agent office, 05 Activity, 06 Board, 07 variant sheet (app icon 128/32/16, top-bar mark, pill), 08 desktop reduced motion, 09 iPhone portrait, 10 iPhone long-press caption, 11 iPhone reduced motion, 12 Android landscape.

### Not verified / known limits

- The reference PNG arrived after the build; it confirmed the agent colour mapping. Its tactile style is intentionally not used (director, 06:20).
- **Real iPhone Safari (WebKit) not tested**, only Chrome emulation. SVG masks, `mix-blend-mode`, `:has()` and CSS transforms on SVG `<a>` are supported by current Safari, but the scanlines, light sweep, trail pulses and tilt should be checked on the phone.
- Frame rate on a real phone was not measured; the design keeps to opacity/transform animation and a capped 30 fps canvas.
- At 16 px the favicon is legible as "CXP" but the gradient detail is lost (expected).
- The wordmark uses the page font (Plus Jakarta Sans 800) rather than a custom-drawn geometric face.

### Next steps

1. Director: look at Studio on the phone (https://<your-tailnet-host>.ts.net:8444/), portrait and landscape; long-press the mark; tap a node and the core.
2. Codex: QA with `docs/handoffs/logo-v2-qa-note.md`.
3. If accepted: merge with the rest of Phase 1 under the existing plan (not done; no push, no merge).

### Logo v3 and the Hub in machined metal + light (director, 2026-12-09 06:30)

> "it looks a bit cartoony now how about a more metalic technological look" — and, relayed by the coordinator: "and make the agents match it as well as the accents".

**Commit:** `00c789b` (code), then this docs commit. 8812 restarted on `00c789b` (clean) for the screenshots.

- **Logo (`js/core/logo.js`):** each ribbon is machined metal: dark outline, bright chamfer (banded silver), brushed graphite face with a fine grain pattern, an engraved channel and a thin inlaid line of light in the letter's colour (cyan/violet on C and X, orange on P). Precision details: micro-ticks and vias on the C ring, a HUD measurement ring (every 6°, long every 30°), tiny monospaced spec labels, a silver wordmark with a thin light edge on XP. The trail is thinner, with sparse fast data pulses. Agent nodes are machined sockets with an LED ring (state classes unchanged). The core is an energy socket with a breathing ring; the Needs-you count is in mono and the ring turns orange while anything waits. Sparks only fire when the count grows. Tilt is subtler, with parallax between the metal (front) and the light/HUD layers. No SVG filters on the metal; only the thin inlay and LED rings use a small drop-shadow. Ribbon styling is in attributes, so the favicon renders the same metal without a stylesheet.
- **Agents:** alloy palette. Light colours (LED rings, dots, edge lights, text): Claudius copper `#f2a37c`, Copilot titanium green `#b5d68a`, Codex steel blue `#8ebcf0`, Gemini brass `#e8c872`, Hydrogen teal alloy `#74d6c2` (9.0–11.3:1 on the panel). Plate colours (`--agent-*-metal`) for anodized avatars, with white initials 7.2–9.1:1. Avatars are metal plates with an LED edge; dots are LEDs; crew cards, offices and Board cards get edge light in the agent colour.
- **Accents:** panels, cards, buttons, rail, tabs and badges are brushed gunmetal with a bevel; cyan and agent colours appear as edges, glows and text instead of fills (primary button = metal with a cyan edge and glow; active rail item = metal plate with a cyan light line; Needs-you badges = dark with cyan ring and text).
- **Tests:** 108 passed. The old holographic guard is now `test_the_mark_is_machined_metal_with_light_inlays` (retired textile/holo layers absent, metal and light layers present, favicon self-styled), plus `test_nodes_are_sockets_with_led_rings`, plate contrast, and the reduced-motion list.
- **Browser checks on 8812:** no errors; Enter on a focused node opens `#agents/codex`; core → `#cxp-inbox`; Gemini node → `#agents/gemini`; tilt; long-press caption; reduced motion runs no animations and a still field; no sideways scroll on iPhone portrait or Android landscape; node hit areas 46.8 px / 52 px.
- **Screenshots:** `~\CreateXP-Hub-Demo\screenshots\phase1\logo-v3-01` … `14` (Studio desktop, breakdown caption, node focus, office, Activity, Board, Agents, variant sheet, reduced motion desktop, iPhone portrait, iPhone long-press, iPhone office, iPhone reduced motion, Android landscape). The `logo-v2-*` set shows the holographic version for comparison.
- **Not verified:** real iPhone Safari and real-device frame rate; the 16 px favicon reads as a grey "CXP" (the light inlays are lost at that size).

### Logo v4: the emblem as a blueprint technical drawing (director example, 2026-12-09 06:39)

> "something like this but with our current colors and accent matching our CreateXP spirit" (example image: an emblem technical drawing; saved as `~\CreateXP-Hub-Demo\logo-import\reference-blueprint-emblem.png`).

**Commit:** `bbebc9d` (code), then this docs commit. 8812 restarted on `bbebc9d` (clean) for the screenshots.

- **Hero (`heroCore` in `js/core/logo.js`):** a 640 × 480 blueprint sheet in our colours: grid frame with A–F / 1–4 references, a ring with a dashed inner ring and rotation arrows, construction lines and letter-centre circles, overall width/height dimensions, leader-line callouts (3D BEVELED LETTERFORM, LOOPING RIBBON TRACK, CHECKERED TRACK ELEMENT), "MAIN FRONT ELEVATION – EMBLEM ASSEMBLY", a Detail A inset of the bevelled C, and our own title block ("CREATE XP · TECHNICAL SPECIFICATION: EMBLEM", R&D, live build id, date, sheet 01/01, scale 1:1). The example's third-party branding is not reproduced; a test checks that.
- **Emblem:** bevelled steel block letters C R E / A T E / X P (two-step extrusion, steel face with a lit rim, chisel hatching and facet lines clipped to the glyphs, a thin cyan → violet → orange light edge), a checkered P stem, and a looping light ribbon plus a wider band, each split to pass in front of and behind the letters. Letters are SVG text in the page font (Plus Jakarta Sans 800).
- **Interactivity:** the five nodes ride on the ribbon as sockets with LED rings, labelled NODE 01 · CLAUDIUS … NODE 05 · HYDROGEN, each opening its office; the core sits at the centre crosshair on the T (Needs-you count, orange ring while anything waits, opens the queue). Tilt stays subtle.
- **Drafting motion:** construction lines, ring, dimensions and leaders draw in on load; a slow scan line; light pulses travel along the ribbon; the rotation arrows ease back and forth. Reduced motion = a still sheet (checked: zero running animations, field stopped).
- **Phone:** `fitSheet()` in `platform.js` switches the viewBox to the emblem crop (`78 40 404 372`) under 720 px and back on rotation; outer dimensions, callouts, Detail A, title block and frame are hidden there, and nodes show short labels. Measured: 47 px node / 44 px core targets at 360 px wide, 51 / 48 px at 390 px; Android landscape shows the full sheet with 62 / 58 px targets. No sideways scroll.
- **Hub:** blueprint hairline grid on panels and cards, corner registration marks on crew cards, project tiles, record cards and the office header, and NODE 0n micro-labels on crew cards. The metal + light language from v3 stays. Compact variants (top bar, favicon, pill) keep the v3 metal CXP monogram.
- **Tests:** 110 passed (`test_hero_is_the_blueprint_emblem_sheet`, `test_phone_crop_keeps_44px_targets_and_every_node`, the compact-metal guard, the drafting animations in the reduced-motion check; core/surge class assertions updated for `xp-sheet`). One stabilization assertion now expects `logo.heroCore({ nodes, count, surge, queueHref: '#cxp-inbox', build, date })`.
- **Browser checks:** no errors; Enter on a focused node → `#agents/codex`; core → `#cxp-inbox`; Gemini node → `#agents/gemini`; tapping Claudius on an iPhone viewport → `#agents/claude`.
- **Screenshots:** `~\CreateXP-Hub-Demo\screenshots\phase1\logo-v4-01` … `12` (Studio desktop, emblem sheet close-up, node focus, office, Agents, Activity, Board, reduced motion desktop, iPhone portrait, iPhone office after tapping a node, iPhone reduced motion, Android landscape).
- **Known limits:** on desktop the "NODE 01 · CLAUDIUS" label crosses the vertical height dimension line; the letters rely on the Google font loading (system bold falls back if it does not); real iPhone Safari and real-device frame rate not tested.

### Logo v5 and Studio Command as mission control (director, 2026-12-09 06:52)

> "that looks awesome and more like what i envision but now it looks like we develope blueprints or something lets make it match more of the kind of work that we do and make the logo in the corner pop more and more holographic as well and make it have a backglow sort of like the "needs you" button but more pronounced and i like what you did with the Director dashboard now make it feel more like what CreateXP is meant to be"

**Commits:** `4fd4a40` (v5), `3ee6173` (fix: the reduced-motion block for the corner glow; `4fd4a40` alone fails one test), then this docs commit. 8812 restarted on `3ee6173` (clean) for the screenshots.

- **Hero emblem:** the bevelled steel CRE/ATE/XP letters stay. Removed: dimensions, the elevation caption, the sheet title block, the engineering callouts and Detail A. Added: a deep-space studio stage (volumetric glow, a perspective grid floor), a HUD reticle with corner brackets and a slow sweep, a **commit graph** through the letters (branch lines, commit dots, merge lines into the core, light pulses), crew nodes labelled by focus (CLAUDIUS · ENGINEERING, COPILOT · ENGINEERING SUPPORT, CODEX/DOT · QA, GEMINI · RESEARCH, HYDROGEN · AUTOMATION), drifting code glyphs (`</>`, `{ }`, `>_`), a holographic sweep across the letters, **live telemetry** and a **Now building** card that links to the active assignment.
- **Telemetry is real:** `telemetryLines()` in `platform.js` builds it from `/api/studio` and `/api/health` only: STUDIO LIVE, BUILD `<short>` · `<state>`, CREW connected/total · working, NEEDS YOU n, EXPERIENCES n · services online, and project names. Checked live: `BUILD 3ee6173 · CLEAN`, `CREW 4/5 CONNECTED · 3 WORKING`, `NEEDS YOU 1`, `EXPERIENCES 2 · 1 ONLINE`. "Now building" is the first crew member (in crew order) with an acknowledged current assignment, else any current assignment, else "Nothing in progress".
- **Corner logo:** 66 × 38 metal monogram with a holographic film (iridescent, `mix-blend-mode: screen`) and a light sweep masked to the ribbons, plus a layered, blurred, breathing back-glow (cyan / violet / orange) stronger than the Needs-you glow; brighter on hover, focus or tap; it opens Studio Command. Reduced motion: a static glow.
- **Studio Command:** "Mission control" eyebrow and a studio tagline; a **live activity ticker** under the hero (10 latest, pauses on hover/focus, the duplicate loop copy is hidden from screen readers and the keyboard, still and scrollable with reduced motion); **Needs you** as priority mission cards (MISSION 01 …, the oldest highlighted); **Crew roster** with LED status rings on the avatar plates (working pulses, blocked red, pending amber, offline dashed); **Experiences in production** tiles (health, branch @ HEAD, counts). Latest activity panel trimmed to 4 (the ticker carries the rest). No progress bar: the Hub has no progress data, so none is shown.
- **Hub:** the paper grid on panels is removed; the HUD corner marks and the metal + light language stay.
- **Tests:** 111 passed (studio emblem contents, no drafting motifs, telemetry passed through verbatim, crew labels, Now building link, holographic top-bar mark and back-glow, reduced-motion coverage for the new animations). The logo tests now decode Node output as UTF-8.
- **Browser checks:** no errors; node Enter → `#agents/codex`; core → `#cxp-inbox`; Gemini node → `#agents/gemini`; the corner logo → `#hub-home`; iPhone tap on Claudius → `#agents/claude`; reduced motion runs no animations. Targets: iPhone 51 px nodes / 48 px core, Android landscape 62 / 58 px. No sideways scroll.
- **Screenshots:** `~\CreateXP-Hub-Demo\screenshots\phase1\logo-v5-01` … `11` (Studio desktop, emblem close-up, corner logo close-up and hover, full desktop page, office, reduced motion desktop, iPhone portrait and full page, iPhone reduced motion, Android landscape).
- **Known limits:** real iPhone Safari and frame rate untested; the stacked letters use the Google font (a system bold is used if it fails to load).

### v6: the Operations Dashboard (director, 2026-12-09 07:10)

> "this might help this was the correct direction but with the style it has now instead of a blueprint background and instead of studio command we can put Operations DashBoard and thats what that should be and should be a funtional dashboard do you understand the vision now" (attached recording: the same CXP reference animation as the first video, saved as `logo-import\Recording-2026-12-09-005607.mp4`; byte-identical to `20261209-0540-00.9233155.mp4`).

**Commits:** `d499894` (dashboard, logo, rename, server field, tests), then a 44 px touch-target fix and this docs commit. 8812 restarted (clean) for the screenshots.

- **Logo:** the reference's CXP mark (interlocked C ring, X and P bowl) and the CREATeXP wordmark with "INTERACTIVE WEB EXPERIENCES", in the current finish (machined metal, light inlays, holographic film and sweep), on the deep-space head, no blueprint background. A light trail through the letters carries the crew nodes (Claudius on the far side of the C, Copilot at the top of the C, Codex / Gemini / Hydrogen on the right loop), each opening its office; the core at the X crossing shows Needs you and opens the queue. The stacked CRE/ATE/XP emblem, its commit graph and telemetry are retired. The corner mark keeps the v5 holographic film and back-glow; the favicon and pill keep the compact metal monogram.
- **Rename:** Studio Command is now the **Operations Dashboard** (rail "Operations", page title, heading). `#hub-home` stays its address; `#operations` is an alias.
- **Functional dashboard** (`operationsDashboard` in `platform.js`, figures in the new DOM-free `js/core/ops.js`), all from real Hub data:
  - head: the brand core plus six KPI tiles, each a link: Needs you, active assignments, crew working / connected, open directives, experiences online / total, Hub build and state;
  - the live ticker;
  - **Needs you mission queue** with inline actions where the Hub supports them: *Approve revision N* (confirmation, then `POST …/directives/<id>/approve`) and *Record dispatch* with a required "How was it sent?" field (confirmation, then `POST …/dispatch`). Other kinds (handoff, disposition, permission, failed dispatch) open their record page. Errors from the Hub (e.g. 409) are shown as they come. Acknowledgement stays out of the queue by design;
  - **Quick actions:** new directive, file a checkpoint, open each project's Project Space;
  - **Assignments by status:** a stacked bar and legend from every project's board columns;
  - crew roster, experiences in production, **checkpoints & handoffs**, and the **activity feed with filter chips** (All, Directives, Dispatch, Checkpoints, Handoffs, QA, Sessions).
  - Phones: the head stacks, KPIs go two-up, the queue comes before the ticker; nodes 45 px, core 45 px at 390 px wide.
- **Server:** Needs-you directive items now include `directive` and `revision` (Hub-only `/api/studio`), so inline actions name the exact revision.
- **Tests:** 120 passed. New `test_operations_dashboard.py`: the rename and alias, KPI sums, board totals, feed chips, inline-action routing (only directives with a revision), both writes confirm first and dispatch needs a method, the new needs fields, and the store accepting both actions. Logo tests now describe the brand core and the phone target sizes.
- **Browser checks (8812, demo copy):** no errors; `#operations` opens the dashboard; KPIs read `Needs you 1`, `Active assignments 5`, `Crew working 3 / 4 connected`, `Open directives 1`, `Experiences online 1 / 2`, `Hub build d499894 clean`; Record dispatch with an empty field warns; with a method it asks for confirmation, and dismissing it sent **no** request (nothing was written to the demo data); the Dispatch chip filters the feed; nodes, core and the corner logo route correctly; reduced motion runs no animations.
- **Screenshots:** `~\CreateXP-Hub-Demo\screenshots\phase1\dash-v6-01` … `09` (desktop, full page, corner logo close-up, inline dispatch, reduced motion, iPhone portrait and full, iPhone reduced motion, Android landscape).
- **Not verified:** an inline approve or dispatch end to end in the browser (deliberately not written to the demo data; the store tests cover the writes); real iPhone Safari.

### Logo v7: crystal neon glass, like the reference video (director, 2026-12-09 07:21)

> "okay thats better but make the styling of the letter and animation just like the video without the textured filled in metallic style it has now it makes it look cheap this should look futuristic and unique and awesome not like cheap AI slop"

**Commits:** `85c8e3e` (glass letters and motion), then a small favicon highlight fix and this docs commit. The dashboard is unchanged.

- **Letters:** the C, X and P are hollow crystal tubes: a bright outer contour, a thinner inner contour, a translucent interior tinted in the letter's colour with a soft inner glow, faint etched micro-traces and a white-hot centre line, over one static blurred bloom. Colours from the video: C cyan → blue, X violet with the front arm shifting to cyan and the back arm to magenta, P orange → coral/magenta. The X arms are clipped flat at the cap height, so their ends are cut like prisms. **No metal, grain, bevel plates or holographic film remain in the logo** (a test checks this).
- **Motion, as in the video:** light streaks travelling along each letter (offset per letter), a light sweep across the glass, a breathing glow behind the mark (an HTML layer, cheap to animate), a lens-flare star at the X crossing behind the Needs-you core, drifting sparkle crosses and node dots on the C ring, a periodic dust burst, plus the existing particle field behind the head. Reduced motion: a still glowing render.
- **Wordmark:** white with a soft glow, XP in the cyan → violet → orange gradient, light tracked tagline.
- **Corner mark, favicon, pill:** the same glass (simplified for small sizes); the corner mark keeps its back-glow and light sweep; the favicon is a glass tile.
- **Unchanged:** agent nodes and their office links, the core and the queue link, tilt, the dashboard.
- **Checks:** 120 tests pass; no page errors; desktop node → `#agents/gemini`, core → `#cxp-inbox`; iPhone tap on Claudius → `#agents/claude`; 45 px targets at 390 px wide; no sideways scroll; zero running animations with reduced motion.
- **Screenshots:** `~\CreateXP-Hub-Demo\screenshots\phase1\logo-v7-01` … `07`, including **`logo-v7-04-side-by-side-with-video.png`** (a frame of the reference video next to the Hub render), the corner close-up, the icon and badge sheet, reduced motion and iPhone portrait.
- **Known differences from the video:** the video's letters are a rendered 3D image with real facets and depth; the Hub's are drawn live in SVG (so they stay interactive and light on phones). Faceted interiors are suggested with contours and traces rather than modelled. Real iPhone Safari not tested.

### Logo v8: the reference silhouette, a self-explaining centre and Create XP's own line (director, 2026-12-09 08:18)

**Commit:** `578c27f` (code; was `4fcd154` before the history clean-up below), then this docs commit.

- **Silhouette (traced, not more glow):** from a frame of the reference animation (6 s), scaled so its X matches ours, then checked with an overlay (`logo-v8-overlay.png`: the frame at 50 % opacity over the live SVG). The C is a compact ring (centre 113,118, r 35) whose tips are cut on radial angles and point into the X. The P is an open hook (`M221 59 H250 A41 41 0 0 1 250 141 H206`): its upper stroke starts at the top of the X's "/" arm, wraps round the bowl and tucks back into the X; the X's lower-right arm (now orange at its end) is its stem. No closed bowl, no tall stem. The X keeps its prism cuts.
- **The centre explains itself:** a line under the mark reads "1 needs you" (plural for more; "All clear: nothing needs you" at 0), links the oldest item, shows its title, and has a "Queue →" link. Tapping the core opens the **oldest** pending item directly (its record page); at 0 it opens the queue.
- **Agents:** idle, ready and offline nodes recede (opacity .42); working nodes show; a node awaiting acknowledgement pulses brightest; hover or keyboard focus brings any node to full. Every office stays tappable.
- **Tagline:** "Make technology an experience." replaces "Interactive Web Experiences"; the "Experience Design Lab · Future Tech" line is removed (earlier sections of this document describe the older taglines as history).
- **Checks:** 124 tests pass; the core opens `?project=mycoquest-undergrowth&directive=4#hub-directives` (the oldest item); the zero state (studio reply edited in the test browser only) reads "All clear" and the core opens the queue; reduced motion runs no animations; iPhone: 45 px nodes and core, a 44 px label link, Claudius opens his office, no sideways scroll.
- **Screenshots:** `logo-v8-overlay.png`, `logo-v8-01` … `06` (desktop, mark and label, corner logo, zero-pending, reduced motion, iPhone).

#### Git: the director remote-access note removed from local history (08:18)

`docs/director-remote-access-2026-12-08.md` had been committed by mistake in the v7 tidy commit and untracked again in the next one. The local, never-pushed branch `createxp-platform-phase1` was rewritten so no commit contains it:

- backup first: `backup/phase1-before-scrub-20261209` → `4fcd154` (the old head, still containing the note);
- `git filter-branch --index-filter 'git rm --cached --ignore-unmatch docs/director-remote-access-2026-12-08.md' --prune-empty -- 85c8e3e..createxp-platform-phase1`;
- old → new: `3af1c34` → `090f93a`; `fb10834` → dropped (it became empty); `4fcd154` → `578c27f`. Commits up to `85c8e3e` are unchanged. The new head's tree is identical to the old head's;
- the note stays on disk, untracked, and is listed in the repository's `info/exclude` so it is not committed again;
- `git log --all -- docs/director-remote-access-2026-12-08.md` now lists only the two old commits, reachable only from the backup branch; filter-branch's own `refs/original` backup was deleted (it duplicated the backup branch);
- `createxp-platform-phase2` (head `4d1a46b`, based on `4094dfb`) never contained the note and is unaffected;
- 124 tests pass on the rewritten branch. **The backup branch is kept until the director confirms it can be deleted**; until then, do not push with `--all` or `--mirror`.

### Logo v9: the director's artwork is the logo (director, 2026-12-09 08:28)

> "make the logo this texture the styling and filled in style of the current logo look cheap" (attached: the master still, saved as `logo-import\createxp-logo-master-still.png`, 1344 × 756).

**Commit:** `1e4c972` (+ a label-position nudge and this docs commit).

- **No more hand-drawn letters.** `assets/brand/` holds the artwork cut from the master: `cxp-mark` (430 × 275), `cxp-mark-sm` (215 × 138), `createxp-wordmark` (495 × 86) and `cxp-tile` (154 × 154), each as WebP and PNG, plus `cxp-tile-32.png` (favicon) and `cxp-tile-180.png` (touch icon). The navy background was keyed out to alpha in the browser (soft luminance key against the sampled background `#122231`, colours un-premultiplied) so the glow blends into the Hub. No upscaling; the hero draws the 430 px art at about 300 px.
- **Interaction and light on top** (`heroCore`): an SVG overlay in the artwork's own pixels (viewBox 0 0 430 275) with transparent 35 px-radius hit areas and soft LED rings for the crew on the art's orbit arcs, the core at the X crossing (212, 131; opens the oldest item), a flare and dust. A blurred copy of the art breathes behind it; a light sweep is masked to the art's alpha (`mask-image`). The wordmark is the art; "Make technology an experience." is real text beneath it. Tilt moves art and overlay together; reduced motion shows the still art.
- **Top bar, pill, favicon:** the half-size mark (with the existing back-glow), the mark + wordmark art, the 32 px tile.
- **Server:** `/assets/brand/<name>.png|webp` is served by the Hub profile only (`BRAND_ASSET` in `server.py`, explicit image types); MycoHub returns 404 and its index stays byte-identical.
- **Checks:** 126 tests pass; no page errors; core → the oldest item; Gemini node → `#agents/gemini`; corner logo → dashboard; favicon is the tile; iPhone targets 47 px; reduced motion runs no animations.
- **Screenshots:** `logo-v9-01` … `06`, including `logo-v9-04-side-by-side-with-master.png`.
- **Limits:** the art is 430 px wide, so on very large or high-density screens it is slightly soft (sharper art needs a higher-resolution export of the same design). The old v3–v8 logo CSS rules are left in `createxp.css` unused; a later tidy can remove them.

### v10: availability the director sets, and role-based backup routing (director, 2026-12-09 08:55)

> "…i should also have a way of updating it manually so i can confirm usage and keep everyone on the same page and also be able to keep the automated workflow by integrating a kind of system that automatically send the directive to the back up agent for their specific role when the lead isnt available…"

**Commits:** `4504f36` (store and API), `95ea6c3` (screens), then this docs commit.

**The director's question first (read-only check of the live Hub on 8810, 09:00 UTC):** the live Hub has no MycoQuest repair on record: MycoQuest: UnderGrowth has 0 directives, assignments, checkpoints and correspondence, and its GitHub sync has never run. MycoHub directives #1–#3 are approved but were never dispatched, so nothing was acknowledged and no branch or revision is recorded. The live build (`5b88c64`) predates the acknowledgement step. Gaps found: work done outside the Hub is invisible; an acknowledgement did not record the agent's starting revision; nothing on the dashboard said "acknowledged at <revision>". This version closes the last two (below). Nothing was written to 8810.

- **Availability** (`local/operations.py`, mixed into `Store`; Hub profile only):
  - `agent_availability_events`: Available / Busy / At usage limit / Offline, optional "until", a required note, source `director` / `agent` / `automatic`, who and when. Append-only.
  - The current state is the newest of these and the Hub's existing project statuses (an agent answering a test still sets it automatically, labelled "automatic"). Stale after 12 h; expired once "until" passes.
  - Shown in the office header (with a "Set availability" panel and the director's recent events), on every crew card (with an "Update availability" form), and on the logo's agent nodes (limit → red, offline → dim).
  - API: `POST /api/agents/<agent>/availability` `{state, note, until?, recordedBy?}`.
- **Roles and backup routing:**
  - `role_routes` (Settings → "Crew roles & backup routing"): Engineering (Claudius → Copilot), Engineering support (Copilot → Claudius), QA & architecture (Codex / Dot → Gemini), Research (Gemini → Codex / Dot), Automation (Hydrogen → Claudius); lead, two ordered backups, and "Route automatically" (on). `GET /api/roles`, `POST /api/roles/<role>`.
  - A directive's role is the role its addressed agent leads. **On approval**, if that lead is known to be out (at its usage limit or offline, and not past its "until"), the Hub routes the revision to the first available backup and records why ("Codex / Dot at usage limit since … ; routed to Gemini (QA & architecture backup)"), or records "no one available". Unknown or busy leads keep the directive: the Hub does not guess. It never routes to an agent who isn't available.
  - Needs you: routed missions show the reason with **Undo**, **Re-check** and **Assign** (assigning to an unavailable agent is refused); "No one available" missions are flagged and their dispatch is refused until someone is available or assigned. The dispatch, the assignment owner and the acknowledgement all follow the recipient. Routing applies to new dispatches only; in-progress work keeps the director-confirmed handoff.
  - The routing decisions appear in the directive's trail and in Activity. `POST /api/workspaces/<ws>/directives/<id>/routing` `{action: undo|assign|recheck, revision, agent?}`.
  - "Send" today means the packet is ready and the mission says who it goes to; with Phase 2's agent processes it can be delivered automatically.
- **Acknowledged at a revision:** the acknowledgement form takes the starting branch and revision (optional); they are stored (`acknowledgement_starts`), copied to the assignment's branch / revision, and shown as "Acknowledged at <branch> @ <revision>" on the crew card and in the office.
- **Tests:** `test_availability_routing.py` (17): availability events, validation, agent self-report, expired / stale, dashboard and office, MycoHub has none of it; default roles, lead available or unknown, lead out → backup, backup unavailable → no one (and no dispatch), auto off, undo / assign / re-check (never to unavailable), new dispatches only, role validation, trail; acknowledged-at-revision; Hub-only HTTP routes with the session check. Suite: 143 passed.
- **Demo run on 8812 (demo copy):** set Codex / Dot to "At usage limit" and Gemini to "Available" from their offices, filed TEST directive #7 to Codex / Dot and approved it on the dashboard; it was routed to Gemini automatically with the reason in the mission and the trail. Screenshots `avail-v10-*`.
- **Not done here:** no GitHub sync was run (live stays read-only; the demo was not synced). Routing on approval only, not re-evaluated automatically when availability changes later (use Re-check).
