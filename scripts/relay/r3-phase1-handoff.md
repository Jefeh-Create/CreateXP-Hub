# R3 Phase 1 fake build foundation

- Objective: prepare isolated build worktrees, durable cap reservation, crash replay, and Director review packets before any real agent build.
- Branch: `relay/r3-phase1`, based on R2 `42a5592`; worktree: `C:\Users\jeyma\CreateXP-Hub-r3-phase1`.
- Added `Run-RelayR3FakeBuild.py` and `test_r3_fake_build.py`. The executor accepts one R2-format build job from an agent inbox, an explicit repository, and a dedicated sibling worktree root.
- It checks a clean main checkout and hop/job caps, reserves the daily cap in SQLite, then creates `relay/r3-<job_id>` at the exact base SHA. The fake action writes and commits only in that worktree.
- The preserved worktree, exact base/head SHAs, branch, diff stat, test label, and null usage fields are written to `needs-jeffry/<job_id>.review.json`. The job is moved to `needs-jeffry`.
- SQLite is the source of truth for one reservation and one outcome per job. A replay repairs interrupted work and atomically rebuilds `r3-usage.jsonl` without duplicate lines.
- The executor contains no real agent launcher, push, merge, or cleanup of review worktrees. R2's production auto-wake remains review/research/sort only.
- Test result: 6 integration checks passed, covering main checkout isolation, review packet, cap/hop refusal, duplicate delivery, replay after an interrupted fake write, strict usage validation, and rejection of a foreign clone. `git diff --check` passed.
- Applied `r3-phase1-fixes.patch`: usage caps now reject non-finite values, fractional run/token caps, booleans, and invalid counters before reservation; existing worktrees must share the supplied repository's Git common directory.
- Review status: both independent QA findings are resolved in the applied changes. The executor and tests match the independently tested fix after newline normalization; all six tests and `git diff --check` pass. Director authorized committing and publishing these fixes to the existing draft PR; exact published-candidate review remains pending.
- Limitations: the review packet is a file for Studio intake, not a Studio approval record. The existing Hub suite has one known baseline capacity test failure (`stale` versus `unknown`).
- Copilot status: the Director now has an active Copilot CLI session, which applied the QA patch and reported six passing tests. The earlier CLI-unavailable observation is historical. The separate automated relay-to-Copilot pilot has not run; verify the current CLI version, authentication, scoped permissions, and receipt handling before that pilot.
- Next: independent QA of this branch; then build a separate provider-specific Copilot pilot with explicit scoped permissions and receipt verification. Real build dispatch stays disabled until its terms and permissions are verified. Gemini integration can use the same foundation after its own adapter is evaluated.
