# Directive 118 · Relay R1 handoff

- Implemented the UTF-8 job contract and a PowerShell file router in `Invoke-RelayRoute.ps1`. Test cases are in `Test-RelayRoute.ps1`.
- Stage complete `<job_id>.json` files directly in `C:\Users\jeyma\MycoQuest-Overnight\schedules\Relay` or use `-RelayRoot` for an isolated queue. Publish by renaming a temporary file after writing it.
- The router creates the four agent inboxes, `outbox`, `done` and `needs-jeffry`. It routes by `for` and records each action in `relay.log`.
- Rejected jobs move to `needs-jeffry` with a filename-based `.reason.txt` sidecar. Name collisions get numbered suffixes. Secret-pattern screening is heuristic and logs omit rejected field names and values.
- An omitted `hop_limit` defaults to 4. Counters start at zero. Usage caps, `gate` and `next_for` are metadata in R1.
- Agents can create `outbox/<job_id>/handoff.md` with what changed, files, tests and results, and the next step in 20 lines or fewer.
- Windows PowerShell 5.1 passed 12 routing cases and the repeat-run check. Grep and PowerShell command inspection found no agent CLI or model invocation.
- Hub regression suite passed 170 of 171. The failure reproduced with the baseline Hub code and fixtures, where a dated Copilot observation returns `stale` and the test expects `unknown`.
- Queue validation used a temporary root inside `C:\Users\jeyma\CreateXP-Hub-relay-r1`.
- Branch `relay/r1-job-format` remains at `b229840`. Git staging was blocked by the sandbox and the approval request failed.
- Next step is Jeffry's review of the R1 format and local commit before R2.
