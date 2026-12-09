# QA packet for Codex: Phase 1 stabilization

- **Branch:** `createxp-platform-phase1` (local only; not pushed)
- **Range to review:** `4094dfb..28b9a94` (code). The docs commit after it adds the handoff section and this packet.
- **Worktree:** `~\CreateXP-Hub-Phase1`
- **Running copy:** port 8812, the demo data copy (`~\CreateXP-Hub-Demo\phase1\`), also at https://<your-tailnet-host>.ts.net:8444/ (tailnet only). Do not use the live Hub on 8810 or MycoHub on 8792.
- **Full write-up:** the "Stabilization" section of `docs/handoffs/phase1-see-everything.md`.

## Run

```
cd ~\CreateXP-Hub-Phase1
$env:PYTHONPATH='local;local/tests'; python -B -m unittest discover -s local/tests -v   # expect 90 passed
Get-ChildItem js -Recurse -Filter *.js | % { node --check $_.FullName }
```

## What to check

1. **MycoHub unchanged.**
   - `MycoHubProfileUnchanged` passes.
   - In the MycoHub profile:
     - `/api/health` has only its five old keys.
     - `/sw.js` and `/api/agents/*` return 404.
     - The acknowledge route returns 404.
     - `Idempotency-Key` is ignored.
     - Its database gains no `request_receipts` table and no acknowledgement index.
   - `js/views/workspace.js` changes are all gated on `CXP`. Check this line by line.
2. **Idempotency** (`server.py` `do_POST` / `write`, `store.receipt` / `save_receipt`):
   - The same key and route replays the stored 201.
   - Another route with the same key gets 409.
   - Errors are never stored.
   - Concurrent requests with one key are serialised.
   - Known gap: a crash between the write and the receipt.
3. **Acknowledgement** (`store.acknowledge_directive`):
   - Only the current, dispatched revision can be acknowledged, and only by its recipient.
   - It is stored once and append-only.
   - It never appears in Needs you.
   - The UI never says "delivered" before it.
4. **Build reporting** (`build_identity` / `build_report`):
   - clean, dirty and stale states.
   - Untracked files are ignored.
   - The 5 s cache.
   - The `build` field is unchanged for the launcher's build check.
5. **Network layer** (`js/core/net.js`):
   - What counts as "offline" (no answer, 502/503/504 without the Hub's JSON error, non-JSON).
   - The token is refreshed only once.
   - Retries stop after 4 attempts.
   - A real error message from the Hub (for example a 409 Conflict) is shown and not retried.
6. **Service worker** (`js/sw.js`):
   - It handles navigations only and never calls the Cache API.
   - It is served only by the Hub profile, with root scope.
   - Check how it would be removed if a later build drops it: browsers unregister it when `/sw.js` returns 404.
7. **Agent offices:**
   - Routing for `#agents/<id>`: `resolve`, `hashFor` and `go` in `app.js`.
   - An unknown agent.
   - Leaving an office stops fetching it.
   - Keyboard: crew-card links, core nodes, crew switcher (`aria-current`).
   - Reduced motion.
8. **Phone pass** (iPhone/Android, portrait and landscape) on the 8444 URL:
   - No page errors.
   - No sideways scrolling.
   - Reconnect strip and restarting page during a demo restart.
   - Dispatch, then acknowledge, from the phone.

## Not verified by me

- Real WebKit/iPhone Safari (only Chrome's emulation was available).
- Screen-reader announcement of the reconnect strip (`role="status"`).
