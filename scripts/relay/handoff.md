# Directive 119 · R2 handoff

- Implemented the opt-in R2 watcher; it only auto-wakes review, research and sort jobs. Build/docs and unverified plan terms route to `needs-jeffry`.
- Watcher: `Invoke-RelayAutoWake.ps1`; it uses `relay-state.json` for daily caps, a per-project exclusive lock, `relay-usage.jsonl`, and `outbox/<job_id>/` partial/final output.
- Fake tests: `Test-RelayAutoWake.ps1` and `Test-FakeRelayAgent.ps1`; no real agent command was started.
- Updated `Invoke-RelayRoute.ps1` to accept optional usage fields `cap_budget_usd` and `cap_turns` for Claude’s native limits; existing R1 fields and routing remain intact.
- R1 router test: PASS (12 routing decisions, rerun idempotence). R2 fake watcher test: PASS (review, build/docs refusal, used cap_runs, time/token stops, daily cap, JSONL and duplicate prevention). `git diff --check`: PASS.
- Claude: [`--max-budget-usd`, `--max-turns`, and plan mode](https://code.claude.com/docs/en/cli-reference) documented; subscription terms for unattended scripted use not verified; keep manual.
- Codex: installed CLI/help unavailable here; no spend/turn flag verified. [Read-only exec and output-file options](https://developers.openai.com/cookbook/examples/codex/build_iterative_repair_loops) documented, but subscription terms unverified; keep manual.
- Gemini: [plan mode and JSON output](https://geminicli.com/docs/cli/plan-mode/) documented, but unattended plan terms unverified; keep manual.
- Qwen: not enabled in R2; manual.
- No plan terms or account-level permission were confirmed for any provider. Watcher defaults to refusing real runs unless terms are explicitly marked verified; Jeffry must review and start any first live run.
- Next: director reviews R2 and independently verifies each provider’s plan terms before enabling a live run.
- Worktree: `C:\Users\jeyma\CreateXP-Hub-relay-r2`, branch `relay/r2-autowake`, based on `e444e5541ff53f7a32edf6458edf1420e94d28f4`.
- Commit was authorized after passing tests, but Git could not create the shared worktree index lock outside the writable workspace; commit remains pending approval. No push or merge occurred.
