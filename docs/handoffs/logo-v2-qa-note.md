# QA note for Codex: logo v2

- **Branch:** `createxp-platform-phase1` (local only). **Range:** `5ef3e6e..f307519` (code) plus the docs commit.
- **Running copy:** 8812 on the demo data copy, also https://<your-tailnet-host>.ts.net:8444/ (tailnet only). Not 8810, not MycoHub 8792.
- **Write-up:** "Logo v2" section of `docs/handoffs/phase1-see-everything.md`.

## Run

```
cd ~\CreateXP-Hub-Phase1
$env:PYTHONPATH='local;local/tests'; python -B -m unittest discover -s local/tests -v   # expect 106 passed
Get-ChildItem js -Recurse -Filter *.js | % { node --check $_.FullName }
```

## What to check

1. **Roles and routing** (`js/core/logo.js`, `heroCore`): one `data-role` group each for claudius, copilot, codex, gemini, hydrogen, core, wordmark; node `href` = `#agents/<id>`; core `href` = `#cxp-inbox`; count, 99+ cap, quiet diamond at 0; unknown agents get no node.
2. **Escaping:** every record string in the SVG goes through the module's own `esc`.
3. **Accessibility:** node and core `aria-label`s; keyboard Tab order (core, then nodes); visible focus ring on nodes and core; caption is `role="note"`; decorative layers are `aria-hidden`.
4. **Reduced motion:** every animated class is in the `prefers-reduced-motion` block; the field draws one still frame.
5. **Performance:** `js/core/field.js` (30 fps cap, DPR ≤ 1.5, stops when hidden, off-screen or detached). Only opacity/transform are animated in CSS.
6. **MycoHub unchanged:** `MycoHubProfileUnchanged` passes; logo code runs only inside `if (CXP)` in `app.js` and in the Hub-only views; `createxp.css` is injected for the Hub profile only. Note that `platform.js` (already imported by `app.js` in both profiles) now imports `logo.js` and `field.js`; both only register listeners at import and draw nothing unless a Studio hero exists.
7. **Palette:** contrast values in the CSS header and the test; agent colours distinct and none equal to the cyan accent.
8. **Changed old test:** `test_stabilization.py::test_core_nodes_and_crew_cards_link_to_offices` now asserts the node data (`href: officeHref(member.agent)`) and the `logo.heroCore(...)` call.
9. **Phone pass** on the 8444 URL: portrait and landscape, no sideways scroll, long-press caption, node and core taps.

## Not verified by me

- Real WebKit / iPhone Safari (Chrome emulation only).
- Real-device frame rate.
- The reference PNG itself (not on this PC; built from the description).
