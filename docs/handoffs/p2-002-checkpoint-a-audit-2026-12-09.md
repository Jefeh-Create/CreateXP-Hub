# P2-002 Checkpoint A: repository and deployment audit

Date: 2026-12-09 | Author: Claudius | Directive: CXP-HUB P2-002 (Drive, Dec 9)
Baseline: `main` at `1b0b2dd` ("Installable app: web app manifest and icons...", 2026-12-09 15:01 -0600)

## Verified
- Remote has one branch (`main`) and no tags. Local-only branches or worktrees on the director's PC are not visible from this cloud session.
- Repo has no `.github/workflows` (Actions API reports 0 workflows). No `CNAME`. `.nojekyll` present. So there is no build, test or deploy pipeline and no version stamp step.
- Test suite: 151 tests, OK (`PYTHONPATH=local python -B -m unittest discover -s local/tests`), run in this session. The historical "126 tests at c397d4e" is not verifiable here: the clone is shallow and c397d4e is not in it.
- The README's public static URL (`jefeh-create.github.io/mycoquest-command-center/`) is a different repository. It serves the old "MycoQuest Playtest Command Center": no build/commit stamp, no last-updated date, no Create XP Hub branding.

## Root cause (most probable, partly unverified)
1. The advertised public site is published from the old `mycoquest-command-center` repo, not from `createxp-hub`. Nothing in `createxp-hub` publishes to it, so it cannot reflect the current Hub.
2. `createxp-hub` has no Pages workflow, so even if Pages is enabled on it, there is no deterministic build or stamp.
3. The app assumes it is served from the domain root and by its Python backend: `manifest.webmanifest` (`start_url "/#hub-home"`, `scope "/"`), `js/boot-guard.js` (`/sw.js`, `/api/health`), `js/app.js` (`/__sync`). Under a project-site path (`/createxp-hub/`) these break, and operational features need `local/server.py` regardless.

## Not verified (blocked)
- Pages settings of `createxp-hub` (GitHub Pages API refused by this session's proxy).
- Whether `jefeh-create.github.io/createxp-hub/` exists (host not allowed from this session).
- Whether newer UI exists only in an unpushed local branch on the director's PC.

## Director actions needed to close the gaps
- On the PC: `git -C <createxp-hub> branch -vv` and `git status -sb`, or link this session to the computer.
- In GitHub: Settings > Pages for `createxp-hub`: what source, branch and URL it shows.
- Allow `jefeh-create.github.io` for this session if you want me to compare the live site directly.

## Next (Checkpoint B)
Isolated branch: GitHub Actions workflow that runs tests, builds a static demo with commit/version stamp and relative paths, labels all data as mock, publishes only to a preview artifact; rollback = redeploy previous artifact. No overwrite of the public site until director acceptance.
