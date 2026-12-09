# QA note for Codex: logo v2 → v4 (blueprint emblem sheet)

- **Branch:** `createxp-platform-phase1` (local only). **Range:** `5ef3e6e..bbebc9d` (code: `f9a5a0a`, `f307519`, `14053d4`, `00c789b`, `bbebc9d`) plus the docs commits. The current hero is v4 (`bbebc9d`, "Logo v4" in the handoff); the compact marks and the Hub's metal + light language are v3.
- **Running copy:** 8812 on the demo data copy, also https://<your-tailnet-host>.ts.net:8444/ (tailnet only). Not 8810, not MycoHub 8792.
- **Write-up:** "Logo v2" section of `docs/handoffs/phase1-see-everything.md`.

## Run

```
cd ~\CreateXP-Hub-Phase1
$env:PYTHONPATH='local;local/tests'; python -B -m unittest discover -s local/tests -v   # expect 110 passed
Get-ChildItem js -Recurse -Filter *.js | % { node --check $_.FullName }
```

## What to check

1. **Roles and routing** (`js/core/logo.js`, `heroCore`): one `data-role` group each for claudius, copilot, codex, gemini, hydrogen, core, wordmark; node `href` = `#agents/<id>`; core `href` = `#cxp-inbox`; count, 99+ cap, quiet diamond at 0; unknown agents get no node.
2. **Blueprint emblem (director 06:39):** the sheet parts, CREATEXP letters, ribbon front/back, our title block with no third-party names, nodes on the ribbon, core on the T; phone crop via `fitSheet()` keeps every node and 44 px targets. `test_hero_is_the_blueprint_emblem_sheet` and `test_phone_crop_keeps_44px_targets_and_every_node`.
3. **Metal + light (director 06:20 and 06:30):** no textile or holographic layers remain; ribbons are outline / chamfer / brushed face / groove / light inlay; nodes are sockets with LED rings; agent alloys and metal accents across the Hub; colour used as light, not fills. `test_the_mark_is_machined_metal_with_light_inlays` and `test_nodes_are_sockets_with_led_rings` guard this; check the agent plate contrast test too.
4. **Escaping:** every record string in the SVG goes through the module's own `esc`.
5. **Accessibility:** node and core `aria-label`s; keyboard Tab order (core, then nodes); visible focus ring on nodes and core; caption is `role="note"`; decorative layers are `aria-hidden`.
6. **Reduced motion:** every animated class is in the `prefers-reduced-motion` block; the field draws one still frame.
7. **Performance:** `js/core/field.js` (30 fps cap, DPR ≤ 1.5, stops when hidden, off-screen or detached). Only opacity/transform are animated in CSS.
8. **MycoHub unchanged:** `MycoHubProfileUnchanged` passes; logo code runs only inside `if (CXP)` in `app.js` and in the Hub-only views; `createxp.css` is injected for the Hub profile only. Note that `platform.js` (already imported by `app.js` in both profiles) now imports `logo.js` and `field.js`; both only register listeners at import and draw nothing unless a Studio hero exists.
9. **Palette:** contrast values in the CSS header and the test; agent colours distinct and none equal to the cyan accent.
10. **Changed old test:** `test_stabilization.py::test_core_nodes_and_crew_cards_link_to_offices` now asserts the node data (`href: officeHref(member.agent)`) and the `logo.heroCore(...)` call.
11. **Phone pass** on the 8444 URL: portrait and landscape, no sideways scroll, long-press caption, node and core taps.

## Not verified by me

- Real WebKit / iPhone Safari (Chrome emulation only).
- Real-device frame rate.
- Reference files are in `~\CreateXP-Hub-Demo\logo-import\` (video, PNG, frames).
