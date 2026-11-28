# Antigravity Night Shift QA Log (`02_debate/night_qa_antigravity.md`)

> Read-only QA pass while Claude owns the overnight build (`verdict = CLAUDE_WORKING`). Newest entries at top. Every finding includes exact `file:line`, spec/accessibility basis, and concrete fix.

---

## 2026-11-28 01:25 CET — Pass 6: Read-Only Cross-Check of `pitch/` vs. v1.2 `demo/CHOREOGRAPHY.md`

**Heartbeat:** `CLAUDE_WORKING` (01:21, `minutes_since_workflow_activity: 0.5`, `result_events: 7`; `B:firmware` finished 91/91 C-parity + 17/17 E2E + 58/58 Sound Key, and `integrate` is now running).

### Concrete Finding

1. **[HIGH · Stage Risk / Version Drift] `pitch/PITCH.md`, `pitch/QA.md`, `pitch/SLIDES.md`, `pitch/REHEARSAL.md` are still at v1.0.1 (20:21 Fri) and conflict with v1.2**
   - **Observed:** The entire `pitch/` folder (not included in the 12 overnight tasks) still reflects v1.0.1:
     - `pitch/PITCH.md:33,49,71,99`: Old v1.0 colour scheme (`amber OFFERED`, `blue LENT`, `green OWNER_READY`) instead of v1.2 (`green / yellow / red / purple` + `grey / amber / coral`).
     - `pitch/PITCH.md:77`: Tells Christo to press **`USER BTN1 (= resolve_desk)`**, which is now **WRONG** under `CONTRACTS.md` §12.6 (`BTN1` = "still here" everywhere; **`BTN2`** resolves `DESK_CHECK`!).
     - Missing v1.2 headline features: **Sound Key** (Beat 1), **Demo Inbox / magic links** (Beat 3 left-early), **§12.6 hold clearing (b)/(c)**, **ABGB keys/documents rule**, and **Velxio ESP32-S3** fallback.
   - **Fix:** Treat [`demo/CHOREOGRAPHY.md`](../demo/CHOREOGRAPHY.md) as the authoritative v1.2 stage script, note `pitch/` as stale (v1.0.1) in `MORNING_REPORT.md` so Christo doesn't rehearse from it by mistake, and refresh `pitch/{PITCH,QA,SLIDES,REHEARSAL}.md` after Slot 1.

---

## 2026-11-28 01:15 CET — Pass 5: Read-Only QA of `firmware/.../ho_card.c` & `hardware_checks/slot1.md`, `slot2.md` (Build-B)

**Heartbeat:** `CLAUDE_WORKING` (01:11, `minutes_since_workflow_activity: 0.4`, `result_events: 6`; `B:firmware` actively wrapping up).  
**Verified clean:** `ho_card.c` faithfully implements all 7 v1.2 door colours + border patterns (`BORDER_CORNERS`, diagonal `BORDER_STRIPED`, `BORDER_DOTTED`, `BORDER_DOUBLE`, `BORDER_PULSING`), `BTN1 Noch hier - BTN2 Geprueft` in `DESK_CHECK` (§12.6), Sound Key 5 s banners, and `SYNC VERALTET` footer badge. `hardware_checks/slot1.md` and `slot2.md` are super actionable copy-paste runbooks with honest "NOT VERIFIED ON HARDWARE" disclaimers and safe rollback rules.

### Concrete Findings (Prioritized)

1. **[MEDIUM · Contrast / Cam-2 Legibility Bug] `firmware/app/proj_cm55/source/handover/ho_card.c:228-231` — White text on light-lavender `#D8B4FE` selected dial pill (`PURPLE / OFFERED`)**
   - **Observed:** When `v->state == HO_OFFERED`, the selected `dial_min` pill sets `bg = c->border_565` (light lavender `#D8B4FE` for `CARD_COLOR_PURPLE`) and draws text in `white` (`#FFFFFF`) — contrast ratio **~1.7:1** (nearly unreadable on Cam 2; compare with `design/previews/all_colours.png` `purple_offered`, which uses dark `#0F172A` text on `#D8B4FE`).
   - **Fix (`ho_card.c:231`):** Draw selected pill text in `dark` (`CARD_COL_BG_DARK`) and unselected pills in `white`: `uint16_t fg = v->dial_min == (int32_t)(i + 1) * 10 ? dark : white; text(p, ..., fg, bg);`.

2. **[MEDIUM · Stage Consistency Mismatch] `firmware/app/proj_cm55/source/handover/ho_card.c:252` — Footer signpost says `Smart Box 3` while `backend/fixtures.py` & `web/` signpost `Smart Box 1`**
   - **Observed:** `ho_card.c:252` hardcodes `"Frei (Fix): Smart Box 3"`, whereas `backend/fixtures.py:22-30` and `design/door_card_spec.md:71` designate **`Smart Box 1`** as the step-free FREE fixture room (`Smart Box 3` is not step-free). On the split-screen projector, Cam 2 and the PWA will point to different rooms.
   - **Fix (`ho_card.c:252`):** Change `"Frei (Fix): Smart Box 3"` to `"Frei (Fix): Smart Box 1"`.

3. **[LOW-MEDIUM · Provenance Badge Colour Precedence] `firmware/app/proj_cm55/source/handover/ho_card.c:257`**
   - **Observed:** `v->source == HO_SRC_CAMERA ? CARD_COL_LIVE_BADGE : v->scene == HO_SCENE_RECORDED ? CARD_COL_REC_BADGE : CARD_COL_SIM_BADGE` evaluates `HO_SRC_CAMERA` first, so a recorded scene fed into the live camera (`HO_SRC_CAMERA` + `HO_SCENE_RECORDED`) renders in green `LIVE` badge colour instead of blue `REC` (`door_card_spec.md:175`).
   - **Fix (`ho_card.c:257`):** Check `v->scene == HO_SCENE_RECORDED` before `HO_SRC_CAMERA` (or `(v->source == HO_SRC_CAMERA && v->scene == HO_SCENE_RECORDED) ? CARD_COL_REC_BADGE : ...`).

4. **[LOW · Doc Clarity] `hardware_checks/slot2.md:18` — S2.3 expected `evt key_ok` field**
   - **Observed:** Pass criterion says `1st: evt key_ok{source:"camera_live_optical"}`, whereas `CONTRACTS.md` §11.3 defines `key_ok{booking}` (audio path, not camera; `source:"injected_observation"` is added only on `inject_key`).
   - **Fix (`slot2.md:18`):** Clarify to `evt key_ok{booking:...}` (no `injected_observation` source) so Christo doesn't falsely flag S2.3 as failing when `source` is absent.

---

## 2026-11-28 01:04 CET — Pass 4: Read-Only QA of `esp32_velxio/` (Velxio ESP32-S3 Second Target)

**Heartbeat:** `CLAUDE_WORKING` (01:01, `minutes_since_workflow_activity: 0.0`; `B:esp32-velxio` finished 16/16 pytest + 19/19 MQTT smoke; `B:firmware` actively running).  
**Verified clean:** Strong honesty framing in `esp32_velxio/README.md` (`"algorithm":"heuristic","npu":false`, `"CAM HEUR"` on 320×240 ILI9341 card, no hardcoded secrets, public test key derived at runtime, clean `SYNC_MANIFEST.txt` SHA-256 tracking, subscribe `<P>/down` strictly before `evt boot`, clear unverified C++ disclosure).

### Concrete Findings (Prioritized)

1. **[MEDIUM · Honesty / Provenance Mismatch] `web/app.js:266` vs `esp32_velxio/README.md:226`**
   - **Observed:** `web/app.js:266` unconditionally maps `source === "camera_live_optical"` to `"LIVE CAM+U55"` (or `"REC SCENE+U55"`). When driven by the Velxio ESP32-S3 target (which has no Ethos-U55 NPU and uses a heuristic), the web footer falsely claims `+U55`.
   - **Fix:** Check optional `b.algorithm` / `b.npu` (or fallback to neutral `"LIVE CAM"` unless `b.npu === true`), rendering `"CAM HEURISTIC"` when `b.algorithm === "heuristic"` so both E84 and ESP32-S3 stay strictly honest (`PLAN.md` §9 / `CONTRACTS.md` §12.1).

2. **[MEDIUM · Webcam Aspect-Ratio Risk] `esp32_velxio/handover_xiao/handover_xiao.ino:238-248`**
   - **Observed:** In the JPEG fallback path (`camConvert`), `if (ow != CAM_W || oh != CAM_H) return false;` rejects every frame whose decoded dimensions are not exact 4:3 `160×120` (e.g., a 16:9 laptop webcam returning `640×360` or `1280×720` in Velxio), causing repeated 5-frame `camSwitch()` loops even though `PIXFORMAT_GRAYSCALE` (lines 232–234) already handles arbitrary aspect ratios via nearest-neighbor downscaling.
   - **Fix:** Allow `ow >= CAM_W && oh >= CAM_H` (up to e.g. `320×240`) and downsample `jpgRgb` to `160×120` via nearest-neighbor stride indexing instead of rejecting non-4:3 frames.

3. **[LOW · Demo Privacy Hygiene] `esp32_velxio/handover_xiao/handover_xiao.ino:162,177-179`**
   - **Observed:** Startup Serial log prints the full `topicUp`/`topicDown` (containing the full 16-hex `HX_TOPIC_PREFIX`), whereas `esp32_velxio/README.md:50` cautions not to expose `$P` in screenshots or slides.
   - **Fix:** Mask the middle of `HX_TOPIC_PREFIX` in Serial logs (e.g., `0e21..7d7e/up`), matching `bridge/serial_bridge.py`'s `short_boot` style.

---

## 2026-11-28 00:53 CET — Pass 3: Live Headless Chrome Visual & Mobile QA of `web/` v1.2 (Alternate Ports `8101`/`7101`/`7102`, stopped after run)

**Heartbeat:** `CLAUDE_WORKING` (00:51, `minutes_since_workflow_activity: 0.3`; Build-B running).  
**Verified clean (live stack `sim:7101` + `bridge` + `backend:8101` + real headless Chrome CDP):**
- **0 console errors, 0 JS exceptions, 0 network failures** across Booker (`YELLOW`), Borrower (`PURPLE`), `LENT` (`RED`), Sound Key `RETURN_NOTICE`, `DESK_CHECK` (`CORAL` + window SVG), Demo Inbox, and `?devmock=1` red banner.
- All visible buttons/controls pass **≥ 48×48 px** touch-target sizing; `borrow_before_terms` checkbox gate works; `Booker`, `Borrower`, `Corridor`, `Staff` have **zero horizontal overflow at 360 px** (`scrollW: 360 === innerW: 360`).
- **Live-confirmed Pass-1 Finding #1:** `#btn-on-way` is indeed `disabled === true` when the door is `PURPLE / OFFERED`, blocking the valid R11 late-owner grace reclaim.

### New Concrete Findings

1. **[HIGH · Mobile Overflow Defect] `web/styles.css:352` (`.inbox-body`) — Demo Inbox overflows 360 px mobile viewport to 527 px!**
   - **Observed (live Chrome at `360×800`):** Selecting a real no-show email in the Demo Inbox expands `document.documentElement.scrollWidth` to **`527px`** (`+167px` overflow), because `<pre class="inbox-body">` contains long unbroken magic-link URLs (`http://127.0.0.1:8000/api/magic/...`) and `.inbox-body { white-space: pre-wrap; margin: 0; font-family: inherit; }` lacks `overflow-wrap: anywhere;`.
   - **Fix (`web/styles.css:352`):** Add `overflow-wrap: anywhere;` (and `min-inline-size: 0;` on `.inbox-detail`) so long magic-link URLs wrap cleanly inside 360 px viewports.

2. **[LOW · Visual Polish] `web/styles.css:158-172,191` — Corner-radius seam & purple corner bracket overhang**
   - **Observed (visual check of live screenshots):**
     - On mobile (`360px`) `CHECK DESK` (10 px border, `border-radius: 12px`), `.door-head`'s `border-start-start-radius: 4px` leaves two tiny 1 px dark corner notches inside the frame (`12px - 10px = 2px`).
     - `[data-pattern="corners"]::before` uses `inset: calc(-1 * var(--pw))` (`-10px`), extending 10 px outside `.door`'s bounding box (can clip at the edge of tight narrow containers).
   - **Fix:** Set `.door-head` inner top corner radius to `calc(var(--radius-md) - var(--pw))` (`2px`), and inset `[data-pattern="corners"]::before` to `-6px` (or reserve matching outer margin on `.door[data-pattern="corners"]`).

---

## 2026-11-28 00:41 CET — Pass 2: Read-Only Security & Integration QA of `backend/` v1.2 (`magic_pages.py`, `mail.py`, `soundkey_glue.py`, `campus.py`, `app.py`)

**Heartbeat:** `CLAUDE_WORKING` (00:36, `minutes_since_workflow_activity: 0.8`; Build-B `B:firmware` and `B:esp32-velxio` actively writing `esp32_velxio/handover_xiao/*`).  
**Verified clean:** `backend/magic_pages.py` HTML-escapes every dynamic field (`escape()`), sends `<meta name="robots" content="noindex,nofollow">`, and sets `Cache-Control: no-store`, `Referrer-Policy: no-referrer`, `X-Robots-Tag: noindex` (`app.py:492`). `backend/mail.py:76-79` cleanly strips magic-link tokens from unauthenticated SSE `email` summaries. `backend/soundkey_glue.py` defaults to `soundkey.py.codec` and gates the public test key behind `SOUNDKEY_DEV=1`.

### Concrete Findings (Prioritized)

1. **[MEDIUM · Security / CSRF] `backend/app.py:499-502` & `backend/magic_pages.py:52` — `POST /api/magic/{token}` has no CSRF check**
   - **Observed:** `magic_post()` executes the action solely from the path `{token}` without checking `Origin`/`Sec-Fetch-Site` or a per-form CSRF nonce (flagged explicitly in `overnight_workflow_tasks.js:128` security criteria).
   - **Fix:** Check `Sec-Fetch-Site` / `Origin` matches the request host (when present) OR embed a per-GET hidden CSRF token validated against an `HttpOnly; SameSite=Lax` cookie on `POST /api/magic/{token}`.

2. **[MEDIUM · Security / Token Hygiene] `backend/app.py:93-95,156,543` — Query-string tokens & log exposure**
   - **Observed:**
     - `backend/app.py:93-95`: `_token()` falls back to `request.query_params.get("token", "")` for *every* endpoint (including `POST /api/rooms/.../actions`, `/api/demo/inbox`, `/api/me/bookings`), even though `web/api.js:144` already sends `Authorization: Bearer` headers on `GET /api/soundkey/{room}/chime.wav`.
     - `backend/app.py:156` + uvicorn default access log: `bridge/serial_bridge.py` passes `?token=<BRIDGE_TOKEN>` in the WS query string, which uvicorn prints in plaintext in access logs (and `app.py:543` prints auto-generated `BRIDGE_TOKEN` to stdout).
   - **Fix:** Restrict `?token=` fallback in `_token()` to `chime.wav` only (or drop it), switch `bridge/serial_bridge.py` to `Authorization: Bearer` header (which `app.py:155` already supports!), and recommend `--no-access-log` in run commands.

3. **[LOW-MEDIUM · Caching / Live-Demo Freshness] `backend/app.py:518-520` — Static `/` web assets lack `Cache-Control: no-cache`**
   - **Observed:** `app.mount("/", StaticFiles(directory=str(settings.web_dir), html=True), name="web")` sends no `Cache-Control` header, so browsers can cache stale `app.js`/`styles.css` across reloads unless `?v=` query strings are manually bumped everywhere.
   - **Fix:** Subclass `StaticFiles` (or add a small middleware for non-`/api` paths) setting `Cache-Control: no-cache`.

4. **[LOW · Polish] `backend/app.py:120` & `backend/magic_pages.py:29`**
   - `backend/app.py:120`: `FastAPI(title="HANDOVER backend", version="1.0", ...)` still reads `"1.0"` instead of `"1.2"`.
   - `backend/magic_pages.py:29`: Footer on `result_page()` still says `"This page never changes anything by itself."` (accurate for `confirm_page()` GET; omit or change on POST `result_page()`).

---

## 2026-11-28 00:30 CET — Pass 1: Read-Only QA of `web/`, `design/`, `demo/` (Build-A v1.2)

**Heartbeat:** `CLAUDE_WORKING` (00:26, Build-A 5/5 complete, Build-B `B:firmware` + `B:esp32-velxio` running).  
**Verified clean:** `node web/tests/check_web.mjs` = **40/40 passed**. Strong overall v1.2 rewrite: DOM built via `el()` + `.textContent` (no `innerHTML` XSS), zero `?mock=1` ack fabrication, `?devmock=1` clearly badged red and sends nothing, Sound Key wording honours `CONTRACTS.md` §12.1–12.2, `design/previews/all_colours.png` renders all 13 cards cleanly with WCAG AA contrast asserted, and `demo/CHOREOGRAPHY.md` is tightly aligned to `BLUEPRINT.md` §0 & §12.

### Concrete Findings (Prioritized)

1. **[MEDIUM · Contract R11 UX mismatch] `web/app.js:479` — `"I'm on my way (+10 min)"` disabled in `OFFERED`**
   - **Observed:** `$("btn-on-way").disabled = busy || b.state !== "BOOKED_HELD" || Boolean(b.claimed);`
   - **Rule (`CONTRACTS.md` §12.5 R11 & `sim/policy.py:1563`):** `owner_on_way` is allowed in both `BOOKED_HELD` and `OFFERED` (when not yet borrowed/claimed) so a late owner can reclaim grace before anyone borrows. Disabling the button in `OFFERED` blocks a valid R11 action in the Booker tab.
   - **Fix:** Change to `!["BOOKED_HELD", "OFFERED"].includes(b.state) || Boolean(b.claimed)`.

2. **[MEDIUM · Modal `<dialog>` UX regression] `web/app.js:978-980`, `web/index.html:375,473`, `web/styles.css:358-363`**
   - **Observed:** `lightDismiss()` uses `dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });`, `<dialog>` omits `closedby="any"`, `dlg.returnValue` isn't reset on close, and `styles.css` lacks `overscroll-behavior: contain` on `dialog:modal` and `overflow: hidden; overscroll-behavior: contain` on `dialog::backdrop`.
   - **Impact:** Selecting text inside the Judge/Director inputs and releasing the pointer outside (or clicking the dialog's border/padding) triggers `e.target === dlg` and unexpectedly closes the dialog; scrolling inside the modal chains scroll to the background page.
   - **Fix:** Add `closedby="any"` on `#judge-dialog` and `#found-dialog`, replace `lightDismiss` with a `pointerdown`+`pointerup` bounding-rect check guarded by `if (!("closedBy" in HTMLDialogElement.prototype))`, reset `dlg.returnValue = ""` on `close`, and add `overscroll-behavior: contain` to `dialog:modal` and `overflow: hidden; overscroll-behavior: contain` to `dialog::backdrop`.

3. **[MEDIUM · Accessibility / Forced Colors] `web/styles.css:253,104,294` & `web/index.html:126-135,189,270,290,351`**
   - **Observed:**
     - `web/styles.css:253`: Active tab underline uses `block-size: 4px; background: #38bdf8;` on `::after`. In Windows High Contrast (`forced-colors: active`), `background` is stripped, removing the active-tab indicator.
     - `web/styles.css:104,294`: `.btn-chip[aria-pressed="true"]` and `.dur-option:has(input:checked)` rely on background fills without `@media (forced-colors: active)` `Highlight`/`HighlightText` or border overrides.
     - `web/index.html:126-130,135,189,270,290,351`: Tabs include redundant `aria-controls`, and every `<section role="tabpanel">` has `tabindex="0"`, creating an unnecessary extra Tab stop before the first focusable control inside each panel.
   - **Fix:** Replace `block-size: 4px; background: #38bdf8;` with `border-block-end: 4px solid #38bdf8;` (borders survive Forced Colors); add `@media (forced-colors: active)` rules for `[aria-pressed="true"]` and `.dur-option:has(input:checked)`; remove `aria-controls` from tabs and `tabindex="0"` from tabpanels.

4. **[MEDIUM · Accessibility / Screen-Reader Double Announcements] `web/index.html:38,52,96,155,239,280,293,357,467`**
   - **Observed:** Beyond `#sr-polite` and `#sr-assertive`, nine additional elements carry `role="status"` or `aria-live="polite"` (`#conn-pill`, `#stale-banner`, `#pending-banner`, `#key-status-text`, `#borrow-hint`, `#corridor-signpost`, `#restored-banner`, `#inbox-detail`, `#director-msg`).
   - **Impact:** Causes duplicate screen-reader announcements (e.g., `finishKey()` sets `#key-status-text` `[role="status"]` *and* calls `announce()`), announces interstitial `"Requesting…"` loading state on `#pending-banner`, and chatters on `#borrow-hint` during state ticks.
   - **Fix:** Remove the redundant `role="status"` / `aria-live` attributes on those 9 elements and route meaningful state/result updates solely through `announce()` (`#sr-polite` / `#sr-assertive`).

5. **[MEDIUM · Security hardening] `web/app.js:635,688` — Magic-link `href` scheme guard**
   - **Observed:** `absUrl(u)` checks `/^https?:\/\//i.test(u)`, else builds `${api.baseUrl}${u.startsWith("/") ? "" : "/"}${u}`. When `api.baseUrl === ""` (default same-origin), a protocol-relative URL like `//evil.example/...` passes straight into `<a href="...">`, and the anchor only has `rel="noopener"` (not `noreferrer`).
   - **Fix:** Explicitly allow only `/^https?:\/\//i` or single-leading-slash relative paths `/^\/(?!\/)/`; reject anything else (e.g. `//`, `javascript:`, `data:`), and use `rel="noopener noreferrer"`.

6. **[LOW-MEDIUM · UX / Data fidelity] `web/app.js:512-515,568` — Corridor live-room metadata dropped & Staff Restore enabled outside `CHECKING`**
   - **Observed:**
     - `web/app.js:512-515`: `renderCorridor()` constructs `live` with hardcoded `label: ""`, `seats: null`, discarding any `label`/`seats` returned by `GET /api/rooms` for `Z.2.11b`.
     - `web/app.js:568`: `#btn-restore` is enabled whenever a director token exists, even when `S.board.state !== "CHECKING"` (where `CONTRACTS.md` §12.3 always refuses restore).
   - **Fix:** Merge `label`/`seats`/`step_free` from `S.rooms.find(r => r.room === ROOM)` into `live`, and add `|| b.state !== "CHECKING"` to `#btn-restore.disabled`.

7. **[LOW-MEDIUM · Design / Cam-2 Legibility] `design/generate_assets.py` & `design/door_card_spec.md:72,193`**
   - **Observed (visual check of `design/previews/all_colours.png`):**
     - `red_sync_stale`: The bottom-left `SYNC VERALTET / STALE` badge uses dark `#422006` fill on the `#1E293B` footer bar — low visual separation on a 4.3" screen filmed via Cam 2. Using solid amber `#F59E0B` fill with dark `#0F172A` text (consistent with the amber warning palette) will read instantly on Cam 2.
     - `coral_desk_check`: In Zone 2 right column, `Window desk / please check` (`#94A3B8`) is noticeably dim at small font size on Cam 2 compared to `#F8FAFC` above it; brightening it to `#E2E8F0` improves legibility. Also the bottom `FENSTER/WINDOW` / `TUER/DOOR` caption sits very tight against the pictogram outline.
     - `door_card_spec.md:193`: `qr_z211b.png` currently encodes `?room=Z.2.11b&view=corridor`. A student scanning the door card on `PURPLE / UNCLAIMED` expects `?room=Z.2.11b&view=borrower` (or the default landing view) rather than Corridor; flag for morning confirmation before regenerating the final hosted QR.

8. **[LOW-MEDIUM · Demo Audio Completeness] `demo/audio/build_clips.py` & `demo/audio/RECORDING_SCRIPT.md`**
   - **Observed:** 10 German clips (`refused`, `return_notice`, `desk_clear`, `owner_ready`, `key_welcome`, `key_handback`, `key_rejected`, `key_replay`, `key_expired`, `key_cooldown`) are omitted because offline Windows SAPI has no German voice installed (`HANDOVER_AUDIO_CLIP_COUNT = 23`, 1.17 MB `.rodata`).
   - **Actionable suggestion:** Global Python on this laptop already has `edge-tts 7.3.1` (`de-AT-IngridNeural`), which produced the existing 6 Austrian-German clips cleanly earlier tonight. Adding an optional `--edge-tts-de` flag to `build_clips.py` would immediately populate all 10 missing DE clips with consistent Austrian-German voices (human takes in `demo/audio/recordings/de/` still overriding whenever Christo/teammate record them).
