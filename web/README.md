# `web/`: HANDOVER phone web app (zero-build PWA), v1.2

Plain HTML + ES modules, no build step, no install. The backend serves it at **`/`** (same origin, relative API paths). For a separate dev server add `?api=http://127.0.0.1:8000`. Contract: `01_plan/CONTRACTS.md` §7, §11, **§12 (wins)**.

**The board is the only authority.** Every action shows **"Requesting…"** until the board's own ack (or the backend's request record) arrives; a refused intent is never re-sent under a new id; "Resend the same request" re-sends the same id only. **There is no mock that fabricates acks.** The only mock is the explicit dev flag `?devmock=1` (+ `&mockstate=OFFERED|LENT|DESK_CHECK|…`): sample data for layout review, a red **"MOCK, not the board"** banner, the badge says MOCK, nothing is sent.

## Views (`?view=booker|borrower|corridor|staff|inbox`, `?lang=de|en`, `?session=s-mira`)
- **The door (always on top):** the board's `color` (CONTRACTS §11.2; derived in the browser only if a frame lacks it, flagged in the judge drawer), each colour with its own **border pattern, icon and word**: green solid FREI/FREE · yellow dashed BALD BELEGT/STARTING SOON · red double BELEGT/OCCUPIED · purple corner brackets NICHT ABGEHOLT/UNCLAIMED · grey dotted PRÜFE/CHECKING · amber hazard stripes KLÄREN/PLEASE RESOLVE · coral pulsing TISCH PRÜFEN/CHECK DESK. Booking, countdown, "person in the camera's desk zone", Sound Key last result, provenance (`LIVE CAM+U55`, `INJECTED OBS`, `HOST SIM`), `policy_time ×scale`, `rev`, a **sync stale** badge and a **STALE** badge + banner if no state frame for 5 s.
- **Booker ("My booking"):** **I'm here** → `GET /api/soundkey/{room}/chime.wav` (owner token in the `Authorization` header) → played through the page's `<audio>` element, "Playing your Sound Key (2.4 s)…" → the board's answer from SSE (`evt key_ok/key_bad` or `state.key`): *verified* / *verified, the people inside were asked to wrap up* / *already used, wait for the next code in N s* (live countdown) / *code expired* / *please wait 1 min, or use the app* / *use the app instead* (clock stale, invalid) / *no answer from the door*. Fallback **I'm here without sound** (`owner_arrived`) labelled **no presence proof**. Also *I'm on my way (+10 min)* (`owner_on_way`), *Release the room* (blocked during a loan), and the HANDOVER_CHECK decision. The trust note says what Sound Key is not.
- **Borrower:** the terms first (a checkbox must be ticked before Borrow), 10/20/30 min with "until ~hh:mm" capped at the booking end, Borrow → "Requesting…" → **LENT until hh:mm** + countdown; **I've left**, **Still here** (BTN1 equivalent), the coral desk callout with **Desk checked** (BTN2 equivalent); a second student gets the board's `already_lent` refusal + a signpost.
- **Corridor:** every room as colour + pattern + word + icon, **REAL BOARD / VELXIO SIM / HOST SIM vs Demo fixture** labels (from the backend's `board_link`; MOCK in `?devmock=1`), step-free filter, legend; the **signpost is hidden** when availability is not current (SSE down, rooms list older than 60 s, or board data stale).
- **Staff:** "Restored from log at hh:mm:ss" banner (from the backend's `notice`), backend notices + **Restore from log** (director), KPIs from `/api/metrics`, holds + **Clear hold**, unresolved hand-backs (director resolves), **desk flags → "Confirm found item"** (a dialog that requires "I found the item myself"; a flag alone never creates a record; records stay in this browser, demo only), the board event log (seq / rev).
- **Demo inbox:** `GET /api/demo/inbox` (owner/director token), list + detail, magic links open the backend's confirmation page (**GET shows, POST acts**), used links marked.
- **Judge drawer (⚙):** infer_ms, mask_pct, sensor_age_ms, frame_id, boot, seq/rev, source/scene, key.last/at_ms, state/colour, claimed/presence, hold/desk, clock/dial, bridge/link age.
- **Director panel (in the drawer; locked without the director token):** load scenario (`hero`, optional `reset_scenario` first), `reset_scenario`, policy clock time + ×1/×20, source mode + inject person/none/unknown, **Scene: recorded** (`set_source_mode camera_live_optical / recorded_scene`: the badge says REC SCENE for scenes played into a camera path), **Sound Key demo**: *Door heard the last chime* (decodes the played WAV **in the browser** with `soundkey.js` and sends `POST /api/demo/inject_key {code32}`: the browser never has the room key), *Play the last chime again* (replay), *Fetch a chime for later* + *Play an expired chime* (a stashed chime 60–90 s old, else the backend's `expired.wav`), capture baseline (with a confirm dialog), `query_state`, `say <clip>`, demo tokens, paste tokens (kept in `sessionStorage` only), backend URL.

DE/EN everywhere. Accessibility (WCAG 2.1 AA intent): semantic landmarks and headings, one polite + one assertive `aria-live` region (desk alerts and amber are assertive), ARIA tabs with arrow/Home/End keys, visible focus rings, every control ≥ 48 px, text contrast ≥ 4.5:1, never colour alone, `prefers-reduced-motion` stops the pulse/spinner, forced-colors fallbacks for the patterns.

## Files
`index.html` · `styles.css` · `app.js` (UI + state) · `api.js` (HTTP + SSE; tokens only in the body or the `Authorization` header) · `model.js` (DOM-free: colour derivation, sub-lines, countdowns) · `i18n.js` (DE/EN strings, colours, reasons, key results) · `soundkey.js` (`<audio>` playback + a Goertzel decoder that matches `soundkey/py`) · `manifest.webmanifest` · `icon.svg` · `tests/`.
Module URLs carry `?v=1.2.6`: bump it in `index.html`, `app.js` and `model.js` together after a change (the backend sends no `Cache-Control`, so browsers may otherwise run a stale module).

## Run (Windows PowerShell, workspace root)
```powershell
# Full stack against the simulator (see sim/E2E.md); SOUNDKEY_DEV=1 = the public dev key
$env:BRIDGE_TOKEN = 'local-dev-bridge-token-0123456789'; $env:SOUNDKEY_DEV = '1'
.\.venv\Scripts\python -m sim.server                                   # terminal 1
.\.venv\Scripts\python -m uvicorn backend.app:app --port 8000          # terminal 2 (serves web/ at /)
.\.venv\Scripts\python bridge\serial_bridge.py --tcp 127.0.0.1:7001 --local   # terminal 3
# open http://127.0.0.1:8000/?view=booker&lang=en
```

## Tests
```powershell
node web\tests\check_web.mjs                 # static + unit: ids, i18n DE/EN, colours, decoder, honesty, versions
.\.venv\Scripts\python web\tests\smoke_stack.py --base http://127.0.0.1:8000 --ctl 127.0.0.1:7002
```
`smoke_stack.py` drives the whole v1.2 demo through the same HTTP calls the app makes (scenario → no-show email → purple → borrow → refusal → ×1 → Sound Key ok/replay/expired → desk check → auto-resolve → ×20 → early-leave email → magic link GET/POST → green) and checks that the browser decoder and the browser colour derivation agree with the backend/board.

Last results (Sat 28 Nov ~00:05, sim + bridge + backend on :7301/:7302/:8811): `check_web.mjs` **40/40**, `smoke_stack.py` **49/49** (one sim transient frame, OWNER_READY with `booking:null`, is reported and ignored by the colour check), plus a manual pass in a real browser (Claude's browser pane): I'm here → `<audio>` played 2.44 s → injected decode → "Verified. Welcome"; replay → "Already used … 25 s" counting down; borrow with the terms gate; second tab refused `already_lent`; coral desk callout; found-item dialog refuses to save without the human tick; DE switch; `?devmock=1` banner; no console errors; no page overflow at 360/420 px; no visible control under 48 px. **Not tested:** a real phone, a screen reader, the Live Lab board.
