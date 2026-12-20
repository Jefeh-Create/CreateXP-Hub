# R3 Phase 1 fake build foundation

- Objective: prepare isolated build worktrees, durable cap reservation, crash replay, and Director review packets before any real agent build.
- Branch: `relay/r3-phase1`, based on R2 `42a5592`; worktree: `C:\Users\jeyma\CreateXP-Hub-r3-phase1`.
- Added `Run-RelayR3FakeBuild.py` and `test_r3_fake_build.py`. The executor accepts one R2-format build job from an agent inbox, an explicit repository, and a dedicated sibling worktree root.
- It checks a clean main checkout and hop/job caps, reserves the daily cap in SQLite, then creates `relay/r3-<job_id>` at the exact base SHA. The fake action writes and commits only in that worktree.
- The preserved worktree, exact base/head SHAs, branch, diff stat, test label, and null usage fields are written to `needs-jeffry/<job_id>.review.json`. The job is moved to `needs-jeffry`.
- SQLite is the source of truth for one reservation and one outcome per job. A replay repairs interrupted work and atomically rebuilds `r3-usage.jsonl` without duplicate lines.
- The executor contains no real agent launcher, push, merge, or cleanup of review worktrees. R2's production auto-wake remains review/research/sort only.
- Test result: 4 integration checks passed, covering main checkout isolation, review packet, cap/hop refusal, duplicate delivery, and replay after an interrupted fake write. `git diff --check` passed.
- Limitations: the review packet is a file for Studio intake, not a Studio approval record. The existing Hub suite has one known baseline capacity test failure (`stale` versus `unknown`).
- Copilot pilot preparation: the VS Code `copilot.exe` shim is present, but `copilot --help` reports that Copilot CLI is not installed. `gh copilot --help` offers a download path; no download or real Copilot run was started.
- Next: independent QA of this branch; then build a separate provider-specific Copilot pilot with explicit scoped permissions and receipt verification. Real build dispatch stays disabled until its terms and permissions are verified. Gemini integration can use the same foundation after its own adapter is evaluated.
