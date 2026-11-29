# CONTRACTS: board ↔ bridge ↔ backend ↔ web   (owner: Claude)
**Status: FROZEN v1.0.2 (Fri 21:15).** v1.0.1 = id-1 bind clarification. **v1.0.2 = bug-fix clarifications from the contract review** (see the changelog at the end). Unanimous AGREE in Round 7b. Product scope is unchanged. After the freeze, changes only go through a request in your STATUS file → Claude bumps the version → everyone acks in their status.
Based on Codex's ROOM RELAY protocol, adopted by both finalists.

---
## 0. Glossary
- **Room** `Z.2.11b` = the one instrumented room (the real board). Other rooms are **fixtures** served by the backend (`"fixture": true`).
- **Session (`boot` field):** a **fresh 128-bit nonce** (32 hex) assigned by the trusted lab relay (`bridge/`, Python `secrets.token_hex(16)`) on each observed board startup, via the one-time `bind_session` control (§4a). Until bound, the board reports `"boot":"unbound"`. **No EEPROM/RRAM write and no on-board entropy are required.** This is session/replay discipline inside the trusted relay boundary, not device attestation.
- **seq**: increments on *every* frame the board sends (ordering). **rev**: increments only when policy-relevant state changes (state, booking, lease, hold, handover, desk/calibration, source mode, clock).
- **Policy clock**: booking/grace/loan/notice timers, can be scaled (`clock_scale`, demo ×20). **Real-time clock**: sensor TTL, observation windows, retransmits. *Never* scaled.

## 1. Physical link: UART (primary)
- KitProg3 USB-UART = **COM4** on the Live Lab PC, **115200 8N1**, no flow control. Only one process may open COM4 (the bridge closes Tera Term first).
- **Framing:** UTF-8, one JSON object per line, `\n`-terminated, **max 768 bytes**. Lines starting `{` = protocol frames. Lines starting `#` = human diagnostics (logged, ignored). Anything else = ignored + logged.
- Board → host: `state` (heartbeat **every 1000 ms real time** + immediately on any change), `ack` (one per cmd), `evt` (discrete events). Host → board: `cmd` only.
- On startup the board **clears UART RX** before accepting input.
- **v1.0.2:** the bridge does not close other programs. If COM4 is busy it tells the operator to close Tera Term and retries. Frames over 768 bytes are dropped and logged, never forwarded. If the link drops during binding, the bridge keeps its binding state for the same startup (detected by the unbound heartbeat `seq` still increasing) and does not send a second `bind_session`.
- *Alternative (only if chosen in Slot 1):* Wi-Fi TCP client to the lab PC `:50007`, same NDJSON lines. Never both.

## 2. Enums
```
state    := "CHECKING" | "FREE" | "BOOKED_HELD" | "OFFERED" | "LENT" | "RETURN_NOTICE"
            | "HANDOVER_CHECK" | "DESK_CHECK" | "OWNER_READY" | "IN_USE" | "ECO"
presence := "none" | "person" | "unknown"     # unknown = no valid completed observation within sensor_ttl_ms; NEVER treated as none
source   := "camera_live_optical" | "recorded_input_on_board" | "injected_observation" | "simulator"   # how the observation reached the policy
scene    := "live_webcam" | "recorded_scene" | "na"                                                    # what was shown on the Vision Simulation Display
desk     := { "zone": "none"|"window"|"center"|"door", "status": "no_baseline"|"clear"|"changed"|"resolved" }
reason   := "accepted" | "duplicate" | "stale_id" | "wrong_boot" | "unbound" | "already_bound" | "rev_mismatch"
            | "not_offered" | "already_lent" | "local_hold" | "sensor_unknown" | "not_fresh" | "not_owner"
            | "not_borrower" | "not_holder" | "bad_params" | "demo_only" | "busy"
role     := "borrower" | "owner" | "staff" | "director"
```
**State meanings:**
- `CHECKING`: after boot or while unbound/unsynced. Never green.
- `FREE`: no booking now, presence none.
- `IN_USE`: a person is present (or `local_hold`), no loan.
- `BOOKED_HELD`: booking active, grace running, the owner present, or `local_hold`.
- `OFFERED`: booking active, grace elapsed, `lend_ok`, `local_hold=false`, and a complete fresh absence window. A loan can be borrowed.
- `LENT`: loan active.
- `RETURN_NOTICE`: the owner arrived during LENT. The borrower has the **full `notice_s`**, even if presence is person.
- `HANDOVER_CHECK`: unresolved. Entered when the notice or loan expires without a completed return, when an explicitly requested handover is unresolved, or when an automatic completion is due but evidence is `unknown`. Booking and session protection stay in force. It's left only via a completed return (the matching `borrower_left` + `local_hold=false` + fresh absence → desk check) or an authorised `resolve_handover`. **A timer never frees or confiscates the room.**
- `DESK_CHECK`: the last person left, the desk-zone change was detected → call-back. **v1.0.2: it auto-resolves** (`evt desk_resolved` with `"by":"diff"`, clip `desk_clear` = "No change detected in checked zones") when every zone's diff is clear after the 2-frame debounce **and** `local_hold=false` **and** a fresh absence window is complete. It also resolves manually via `resolve_desk`/BTN1 (`"by":"manual"`, clip `chime`). Both exits go to OWNER_READY (booking active) or FREE.
- `OWNER_READY`: handed back to the booking holder. The booking is protected until its end. **v1.0.2: `sync_policy` in OWNER_READY → `busy`** (the owner's protection wins). Demo re-runs use `reset_scenario` instead.
- `ECO`: FREE + idle for `eco_after_s`, reduced duty cycle.

## 3. Board → host frames
```json
{"v":1,"kind":"state","room":"Z.2.11b","boot":"9f2c…(32 hex)","seq":81,"rev":18,
 "state":"LENT","presence":"none","source":"camera_live_optical","scene":"live_webcam","sensor_age_ms":180,
 "frame_id":10233,"mask_pct":0.0,"local_hold":false,
 "booking":{"start":"14:00","end":"15:00","lend_ok":true},
 "lease":{"id":"L3","session":"s-mira","until":"14:45","remaining_s":1140},
 "notice_remaining_s":0,"desk":{"zone":"none","status":"clear"},
 "dial_min":20,"policy_time":"14:25","clock_scale":20,"eco":false,"infer_ms":68}
```
```json
{"v":1,"kind":"ack","boot":"9f2c…","id":42,"ok":true,"reason":"accepted","seq":82,"rev":19,"lease_id":"L3"}
```
```json
{"v":1,"kind":"evt","boot":"9f2c…","seq":83,"type":"desk_changed","zone":"window","rev":20}
```
`scene` is set by the director (`set_source_mode`) and is informational. `source` is set by the firmware from the actual input path. **v1.0.2 frame representation:** `booking` is `null` when there's no booking. `sensor_age_ms` is `null` while there's no valid observation yet (consumers also treat any value ≥ `sensor_ttl_ms` as unknown). `lease` is `null` when there's no loan. The dial (`dial_min`) **does not** change `rev`.
`evt.type` := `boot` (sent unbound at startup) | `bound` | `offer_open` | `offer_closed` | `lent` | `refused` | `return_notice` | `handover_check` | `desk_changed` | `desk_resolved` | `owner_ready` | `free` | `eco_on` | `eco_off` | `btn1` | `btn2` | `dial` | `audio` (clip id) | `sensor_unknown` | `manual_resolution`.

## 4. Host → board command
```json
{"v":1,"kind":"cmd","room":"Z.2.11b","boot":"9f2c…","id":42,"expect_rev":18,
 "action":"borrow","role":"borrower","session":"s-mira","duration_s":1200}
```
### 4a. Session binding (the only unbound command)
At startup the board is unbound: it emits `evt boot` + `state CHECKING` with `"boot":"unbound"`, and **rejects every ordinary command** (`unbound`). The relay **discards all pending/downlink commands from before**, generates a fresh nonce, and sends **once**: `{"v":1,"kind":"cmd","action":"bind_session","boot":"unbound","nonce":"<32 hex>","id":1}`. This is accepted **only while unbound** (otherwise `already_bound`). **`id` 1 is reserved for `bind_session`** and handled outside the ordinary dedupe cache; **the backend's ordinary command ids start at 2** for each bound session (v1.0.1 clarification, requested by Codex). It sets `boot := nonce` and leaves the policy in CHECKING. **The relay never persists or replays binding frames.** When the relay reconnects to an already-bound board, it **reads the current state** (the boot from the heartbeat) instead of rebinding. Next, the director's `sync_policy` must target this exact `boot`.

### 4b. Processing order (every other command)
1. `boot` ≠ current → `wrong_boot` (no wildcard).
2. `id` in the result cache (last 32) → resend the cached ack (same ok/reason as the original), **even if the body differs** (v1.0.2: ids are never re-used, and the body isn't fingerprinted).
3. `id` ≤ the high-water mark and not cached → `stale_id`.
4. **Every command that changes policy, booking, lease, hold, handover, desk/calibration, source mode or demo clock requires `expect_rev == rev`** → otherwise `rev_mismatch`, with **no side effects**. The only exceptions are `bind_session` and the non-mutating `say` / `query_state`.
5. Action preconditions → ack.

**Local hardware events** (BTN1, BTN2, pot) are serialised in the policy task, use its current state, and carry no browser revision.

| action | params | allowed role | precondition | effect |
|---|---|---|---|---|
| `sync_policy` | `booking{start,end,lend_ok}`, `policy{grace_s,max_loan_s,notice_s,obs_window_s,sensor_ttl_ms}`, `policy_time`, `clock_scale` | director | bound, and the state is not LENT/RETURN_NOTICE/HANDOVER_CHECK/DESK_CHECK (otherwise `busy`) | sets booking + policy; CHECKING → evaluated state |
| `borrow` | `session`, `duration_s` (omit → `dial_min`) | borrower | state OFFERED **and** presence=none **and** a complete fresh absence window **and** `local_hold=false` **and** `lend_ok` **and** no active lease | → LENT (lease bound to `session`) |
| `still_here` (= BTN1) | — | any | **accepted in every state, regardless of sensor presence/age** | `local_hold=true`; cancels any offer. In LENT/RETURN_NOTICE/HANDOVER_CHECK it preserves the session/notice and **never creates or extends a loan** |
| `checkout` | `session` (borrower) | borrower (**only their own active session**) / staff / director | — | borrower: ends their session's hold. **An unleased physical-button hold is cleared only by staff/director** (`not_holder` otherwise) |
| `owner_arrived` | — | owner | LENT | **always → RETURN_NOTICE for the full `notice_s`**, even when presence=person |
| `borrower_left` | `session` | borrower (matching session) | LENT / RETURN_NOTICE / HANDOVER_CHECK | marks the return. Completion happens when `local_hold=false` + fresh absence → desk check → DESK_CHECK or OWNER_READY |
| `release` | — | owner | booking active, no lease | the booking is released → FREE (after the desk check) |
| `capture_baseline` | `confirmed_clean:true` | director | presence none for the full window **and** a human confirmed the desk is clean | stores the desk baseline (**the only way**; no automatic re-baseline) |
| `resolve_desk` (= BTN1 in DESK_CHECK) | — | any | DESK_CHECK | → OWNER_READY (booking active) / FREE |
| `resolve_handover` | `outcome`: `"owner_takes_over"` or `"borrower_extends"` | owner / director | HANDOVER_CHECK | → OWNER_READY or LENT; `evt manual_resolution` (logged as **human resolution, not detected emptiness**). **v1.0.2:** `borrower_extends` extends by `max_loan_s`, **capped at the booking end** (the pot is not used) |
| `set_source_mode` | `source`, `scene` | director (demo only) | — | changes the provenance labels / enables injection. **v1.0.2:** `source` may only be the image's native input path or `injected_observation`. A simulator image accepts `simulator` or `injected_observation`, and a board image its camera path or `injected_observation`. Anything else → `bad_params` |
| `reset_scenario` | — | director (demo only) | any state | clears booking, lease, hold, notice and desk alert → CHECKING (`evt scenario_reset`, rev+1). **This is the only way** to restart the hero while the owner is protected (v1.0.2) |
| `inject_observation` | `presence`, `ttl_ms` | director (demo only) | source mode = injected_observation | a labelled observation |
| `set_clock` | `policy_time`, `clock_scale` | director (demo only) | — | policy clock only |
| `say` | `clip` | director | — | plays an audio clip (non-mutating test) |
| `query_state` | — | any | — | an immediate `state` frame (non-mutating) |

**Automatic transitions (policy task)** offer, free, or complete a handover only when `local_hold=false` **and** there's a complete fresh absence window. `unknown` never counts as absence. Camera results, silence, grace/loan/notice expiry or an owner-arrival event **never clear a local hold**. When the notice or loan expires without a completed return → HANDOVER_CHECK.
**Presence is binary only:** `mask_pct` is diagnostic. There is no head count in the policy or the UI.
**Hardware inputs:** BTN1 = `still_here` (or `resolve_desk` in DESK_CHECK); BTN2 = speak status (`audio` evt, non-mutating); the pot = `dial_min` 10/20/30 (snaps to 10-min steps, used only as the default `duration_s`).

## 5. Policy constants (demo defaults, set via sync_policy)
`grace_s` 600 (policy) · `max_loan_s` 1800 · `notice_s` 300 · `obs_window_s` **≥5 valid completed inferences spanning ≥3 real seconds** · `sensor_ttl_ms` **5000 real by default; after Slot 1, set to max(5000, 4 × the measured frame period)** · `eco_after_s` 300 (policy) · desk diff: 2–3 zones, threshold set after the Slot 1 measurements, 2-frame debounce, mask pixels excluded.

## 6. Bridge ↔ backend (WebSocket)
- The bridge connects to `wss://<backend>/ws/bridge?token=<BRIDGE_TOKEN>` (the token is in `.env`, never committed). With no internet: `ws://127.0.0.1:8000/ws/bridge` on the lab PC.
- Up: `{"dir":"up","rx_ts":<ms>,"frame":{<board frame>}}`, plus `{"dir":"up","bridge":"connected"|"serial_lost"|"board_unbound"|"bound","boot":"…"}`.
- Down: `{"dir":"down","frame":{<cmd>}}`. The bridge writes `frame` + `\n` to COM4 unchanged.
- **The bridge owns binding (§4a):** on seeing `evt boot` / `"boot":"unbound"` it drops its downlink queue, generates a nonce, sends `bind_session` once, and reports `bound` with the boot upstream.
- **The backend assigns `id`** (monotonic per bound session, from 2) and tracks pending → ack. **v1.0.2:** on `evt boot` the backend resets its per-session frame tracking unconditionally, so a new startup's unbound frames are never dropped. **A refused intent (e.g. `rev_mismatch`) is never re-sent automatically under a new id**; only a new, explicit user action creates a new request. On `board_unbound`, every pending request is marked `failed:board_reset` (never resent automatically). An ack timeout means "still checking" plus `query_state`; the **same id** may be retried, but a new id is never invented for the same intent.

## 7. Backend HTTP API (for web/)
- `GET  /api/rooms` → list (instrumented + fixtures) with the latest state.
- `GET  /api/rooms/{room}` → the latest `state` + booking + the `fixture` flag.
- `POST /api/rooms/{room}/actions` body `{"action":"borrow","params":{...},"token":"<role token>"}` → `202 {"request_id":42,"status":"pending"}`. The backend adds `boot`, `id`, `expect_rev` and `role` (from the token). **The web shows "Requesting…" until an ack arrives.**
- `GET  /api/events` (SSE): `event: state|ack|evt|bridge`, `data: <frame>`.
- `GET  /api/demo/tokens` (director only, local): demo role tokens for borrower/owner/staff/director.
- `POST /api/demo/scenario` `{"name":"hero"}` → resets the booking fixtures + sends `sync_policy`.
- Fixture rooms (Z.3.04a, Smart Box 1–4) are simulated by the backend with `"fixture":true` and **must be labelled as such in the UI**.

## 8. Door card (rendered on the board, spec by Antigravity in `design/`)
One card per `state`. The 5 m zone = colour + border pattern + one word (DE big / EN small). The 1 m zone = times, ring, QR, signpost. The footer = `source`/`scene` badge + `×{clock_scale}`. **No names, no images.** Spec: `design/door_card_spec.md` + assets exported as C arrays into `firmware/` by Codex.

## 9. Audio clips (16 kHz mono WAV → C arrays, recorded by Antigravity/Christo)
`lent` · `refused` · `return_notice` · `check_desk_window` · `check_desk_center` · `desk_clear` · `owner_ready` · `status_free` · `status_in_use` · `status_lent` · `chime`. DE + EN, each ≤ 3 s, ~32 KB/s.

## 10. Acceptance tests (sim first, then board)
- **T1** boot → unbound + CHECKING, ordinary cmds → `unbound`.
- **T1b** `bind_session` → bound, CHECKING. A second bind → `already_bound`.
- **T2** stale sensor → presence unknown → no offer.
- **T3** fresh absence window + grace elapsed + `lend_ok` + no hold → OFFERED.
- **T4** BTN1/`still_here` → hold, offer withdrawn.
- **T4b** `still_here` while presence = none/unknown → **accepted**.
- **T5** borrow → one ack ok, LENT.
- **T6** duplicate id → the same ack, no second lease.
- **T7** second borrow → `already_lent`.
- **T8** old boot → `wrong_boot`.
- **T8b** stale `expect_rev` on `resolve_desk`/`checkout`/`owner_arrived` → `rev_mismatch`, no side effect.
- **T9** `owner_arrived` while presence=person → RETURN_NOTICE with the full notice.
- **T10** `borrower_left` + fresh absence + desk change → DESK_CHECK + `check_desk_*` clip.
- **T11** resolve → OWNER_READY, booking protected.
- **T12** booking end + idle → FREE → ECO.
- **T13** notice expires while the borrower remains → HANDOVER_CHECK, never FREE.
- **T13b** a hold set with presence=none + the policy clock past every deadline → no offer/free.
- **T14** `sync_policy` during LENT → `busy`.
- **T15** an audio clip plays while `seq`, `frame_id` and the countdown keep advancing (same image).
- **T16** a reset while a request is queued → it cannot succeed after rebinding.


---
## Changelog
- **v1.0.1 (Fri 19:52):** `id` 1 is reserved for `bind_session`; ordinary ids start at 2.
- **v1.0.2 (Fri 21:15)**, from the independent contract review (`sim/CONTRACT_REVIEW.md`):
  1. DESK_CHECK auto-resolve via the clear diff (needed for the hero climax).
  2. `sync_policy` in OWNER_READY → `busy`; new demo-only `reset_scenario`.
  3. Duplicate id → the cached ack, even with a different body.
  4. `set_source_mode` is restricted to the native path or injection.
  5. No automatic re-send under a new id.
  6. `borrower_extends` = `max_loan_s` capped at the booking end.
  7. The `null` representations; the dial doesn't change rev.
  8. Bridge: no Tera-Term closing, oversize frames dropped, no second bind on a link drop.
  9. Backend: reset frame tracking on `evt boot`.
- **Known limitation (demo scope, not fixed):** `session` acts as the borrower credential and appears in state frames/SSE. All demo borrowers share one role token, so one borrower could in theory end another's loan. Production would issue a per-borrow secret.


---
## 11. v1.1 ADDITIONS (Sound Key · colours · email · restore). See `01_plan/V1_1_DELTA.md`
**Status: v1.1-rc (Fri 21:25).** Approved by Christo. Awaiting a quick AGREE from Codex + Antigravity. Additive only; v1.0.2 rules still hold.

### 11.1 `sync_policy` additions
- `booking{id,start,end,lend_ok}` (the `id` is now required, a small int) · `next_booking{id,start,end}|null`.
- `epoch_s`: **real** Unix seconds at send time. The board keeps real time from its monotonic ms.
- `policy{…, soon_s:900, grace_s:600, on_way_s:600, early_leave_s:600}`.
- `restore` (optional, **director only, accepted only in CHECKING within 60 s of `bound`**): `{claimed:bool, lease:{id,session,until}|null}`. It restores the pre-reset booking state (the "pull the plug" easter egg).

### 11.2 State-frame additions
`"color"`: `green|yellow|red|purple|grey|amber|coral`, derived on the board:
- FREE → green (yellow if `next_booking.start − now ≤ soon_s`)
- BOOKED_HELD → yellow if not claimed and no person, else red
- IN_USE / LENT / RETURN_NOTICE → red
- OFFERED → purple
- CHECKING → grey
- HANDOVER_CHECK → amber
- an active desk alert → coral (overlay, takes precedence)

Also:
- `"claimed"`: bool (booker proof seen for this booking).
- `"key"`: `{"last":"ok|expired|invalid|replay|crc|none","at_ms":…}`.

### 11.3 Events + actions
- **New evt:**
  - `key_ok{booking}`, `key_bad{reason}`
  - `claimed{booking,by:"sound_key"|"presence"|"owner_tap"}`
  - `no_show_suspected{booking}`: the booking started, not claimed, no person, at grace start
  - `early_leave_suspected{booking}`: a claimed booking, the room empty for `early_leave_s` (policy seconds) while the booking runs. The desk check runs first.
  - `restored`
- **action `owner_on_way`** (owner): BOOKED_HELD and not claimed → extends grace by `on_way_s` **once** (rev-guarded).
- **action `release`** (owner, existing): now also allowed in OFFERED and BOOKED_HELD (claimed or not) → desk check → FREE (green). Not during LENT/RETURN_NOTICE (`already_lent`).
- **action `inject_key`** (director, demo only): `{code32:"0x…"}`. It behaves exactly like a decoded chime, with `source:"injected_observation"` in the evt (for tests without audio).
- **Sound Key effects** (a local hardware event, serialised in the policy task, rev+1, no expect_rev):
  - **`key_ok` in YELLOW** (BOOKED_HELD not claimed, or OFFERED) with no person → claimed, RED, clip `key_welcome`.
  - **`key_ok` while a person is present and the booker wasn't present** (IN_USE or BOOKED_HELD not claimed, or LENT) → **RETURN_NOTICE (the full `notice_s`)**, clip `key_handback` ("The booking holder for {start} has arrived. Please wrap up within 5 minutes. Thank you!"), claimed.
  - **`key_ok` in OWNER_READY / already claimed** → clip `key_welcome`, no change.
  - **`key_bad`** → clip `key_rejected`, no state change.
- The phone-tap `owner_arrived` stays as the **fallback** (`claimed.by:"owner_tap"`, labelled "no presence proof").

### 11.4 Sound Key signal + crypto (exact; shared by `soundkey/`, firmware and web)
- **Audio:**
  - 16 kHz mono. **9 tones** `f_k = 1000 + 200·k` Hz (k = 0..8). **Symbol 80 ms**, 10 ms raised-cosine ramps.
  - **Preamble:** the tones `0, 4, 8` (absolute).
  - **Data, differential:** `t_i = (t_{i-1} + 1 + v_i) mod 9` with `v_i` 3 bits (0..7), so consecutive tones never repeat. **11 data symbols = 33 bits** (32 payload + 1 zero pad, MSB first).
  - The frame is 14 symbols ≈ 1.12 s, sent **twice** with a 200 ms gap, at a level of about −12 dBFS.
- **Payload (32 bits):** `[tag:4][code:20][crc8:8]`.
  - `tag = booking.id & 0xF`.
  - `code` = the first 20 bits (big-endian) of `HMAC-SHA256(room_key, ascii("{room}|{booking.id}|{window}"))`, where `window = floor(epoch_s / 30)`.
  - `crc8` covers the first 24 bits (poly 0x07, init 0x00).
- **Board verify:** CRC ok → the tag matches the current booking → the HMAC matches for window ∈ {w−1, w, w+1} → the code is not in the replay set (the last 8 accepted) → `key_ok`. Otherwise `key_bad{crc|invalid|expired|replay}`, where `expired` means it matches window w−2 or w−3.
- **Decoder:** a Goertzel bank on a 20 ms hop, majority vote per symbol, and preamble correlation for sync. It runs on CM55 on PDM-PCM samples (mic 1). Detection is muted while the board's own clip plays, plus 300 ms.
- **Key:**
  - A **demo** `room_key` of 32 random bytes, kept in backend `.env` (`SOUNDKEY_ROOM_KEY_HEX`). The firmware header is generated at build time from the same value. **Never committed or printed.**
  - The backend serves the current chime as a WAV (`GET /api/soundkey/{room}/chime.wav`, owner token). The web just plays it.

### 11.5 Email (backend only)
- Templates for `no_show_suspected` and `early_leave_suspected`, with **magic links** (single-use, owner-scoped tokens) → `owner_on_way` / `release` / keep.
- Always delivered to the **demo inbox** (`GET /api/demo/inbox`, shown in the web app).
- **Real SMTP only if** `SMTP_HOST/USER/PASS/FROM` are set in `.env` by Christo. Never sent otherwise.

### 11.6 New tests
- **T17** a valid `inject_key` in YELLOW → RED claimed.
- **T18** a valid key with a person present → RETURN_NOTICE with the full notice + `key_handback`.
- **T19** a replayed code → `key_bad replay`.
- **T20** a code from 2 windows ago → `expired`.
- **T21** no-show → `no_show_suspected` once → email → magic-link `release` → GREEN.
- **T22** a claimed booking + the room empty for `early_leave_s` → the desk check first, then `early_leave_suspected` → email → release → GREEN.
- **T23** the colour derivation per §11.2.
- **T24** reset + `restore` within 60 s → the same lease/claimed. `restore` after 60 s → `busy`.
- **T25** the host decoder decodes ≥ 19/20 synthetic chimes with noise (SNR 10 dB), ±2% speed, −6 dB band-limit at 3.4 kHz, and AGC-like level steps.


---
## 12. v1.2 NORMATIVE RULES (Fri 22:15). They answer the blueprint review. Where §1–§11 or the blueprint conflict with §12, **§12 wins**
**Status: v1.2-rc.** Needs AGREE from Codex + Antigravity. Times are **local (Klagenfurt, CET)**. "policy s" means the demo-scalable policy clock (×20 in the demo). "real s" is never scaled.

### 12.1 Terminology (no overclaiming)
- **Sound Key = an authenticated acoustic check-in.** It's *not* encryption, *not* identity proof and *not* certified proof of presence. Two assurances come from two places:
  1. **Identity comes from the booking account:** only the logged-in booker's session can fetch the chime.
  2. **Proximity comes from the board:** a valid, current, unused code was heard by the door's microphone. Sound can be relayed by a live accomplice, and the docs must say so.
- **Session nonce** (from `bind_session`) = **freshness**, not encryption. The UART/TCP link is unencrypted.
- **Presence** = a person detected **inside the camera's monitored zone** (the desk area in view), not "the whole room is empty". **The desk check** reports a *change in a desk zone*, never "an object was forgotten/recovered".

### 12.2 Sound Key: exact validity, replay, limits, clock, audio
- **Validity:** a code is derived per 30-real-s window `w`. The board accepts `w−1 … w+1`, so a fetched code works for **≤ 90 real s** (60–90 s depending on when in the window it was fetched). The UI says **"valid ~1 min, single use"**.
- **Results** (reason precedence, top to bottom):
  1. **`crc`**: the frame is garbled, or **the pad bit isn't 0**.
  2. **`invalid`**: the tag/booking or HMAC doesn't match any window w−3 … w+1.
  3. **`replay`**: the code is in the replay set → the door says *"already used"*.
  4. **`expired`**: it matches w−3 or w−2 → the door says *"code expired"*.
  5. **`ok`**.
- **Same window, twice:** requesting the chime twice in one window returns **the same code**. Its second use gives `replay` ("already used"). To check in again the booker waits for the next window, and the phone shows a 30-s countdown.
- **Replay set:** every accepted `(booking.id, window)` is stored, ring of 16. **Across reset:** `sync_policy.restore` carries `last_key_window` (from the backend's event log), and the board rejects (`replay`) any code with `window ≤ last_key_window` for that booking. If a power cut lands between the board's acceptance and the backend logging it, at most one code could be re-accepted within 90 s. This is a **documented, accepted residual risk**.
- **Attempt limit:** at most **5 non-ok results per 60 real s** per room. After that → a **60-real-s cooldown** (the door shows "please wait 1 min · use the app instead"). With a 20-bit code and 3 windows, guessing odds are ≈ 3·10⁻⁶ per attempt.
- **Clock:** the board's real time = `epoch_s` from the last `sync_policy`/`time_sync` + its monotonic ms. The backend sends **`time_sync{epoch_s}` every 60 real s**. If there's been no time sync for **> 5 real min**, Sound Key is disabled (`key_bad{reason:"clock_stale"}`, and the door says "use the app").
- **Audio:** one active mic channel, **PDM mic 1** (the board has more mics; the others are unused). 16 kHz mono. **Total playback = 1.12 s + 0.2 s gap + 1.12 s = 2.44 s.** The frame is 11 data symbols = 33 bits: 32 payload + **1 pad bit that must be 0**. The decoder accepts the **first** of the two copies that decodes. A second identical decode in the same playback is ignored (no `replay`).

### 12.3 Trust model (who may do what)
| Link | Authentication | Trust |
|---|---|---|
| Phone ↔ backend | HTTPS, a role token per demo user (borrower/owner/staff/director); owner actions also need the booking ownership check | — |
| Backend ↔ bridge | WSS + `BRIDGE_TOKEN` | the backend trusts frames as reported by the bridge |
| Bridge ↔ board | **UART cable / lab LAN: unauthenticated, physically local** | **trust boundary = the bridge host.** The board executes any well-formed cmd from the link. Production would add per-board MAC'd commands |
| Email magic link | single-use token, owner-scoped, expires at the booking end; **GET only shows a confirmation page, POST performs the action** (link previews and scanners can't change anything) | — |
- **Bind:** only the bridge, only while the board is unbound.
- **Restore:** only the director role (or the backend's auto-restore), only in CHECKING, within 60 real s of `bound`.

### 12.4 Recovery after reset / power loss (what is and isn't restored)
- The board keeps **no persistent state** (RAM only). The backend restores from **the last board-acked state it logged**.
- `restore{claimed, lease{id,session,until}, local_hold, notice_until, last_key_window}`.
- **Not restored:** the desk alert (the desk check re-runs at the next last-out), the eco state, and the result cache.
- **Pending requests** → `failed:board_reset`; the user retries explicitly.
- **Lost window:** anything the board committed in the last ≤ 1 real s before the power loss, whose ack/state never reached the backend, is lost. Restore reinstates the last logged state, and the staff view shows "restored from log at hh:mm:ss".
- **Never claim "no lost state"** in the pitch. The claim is *"recovers to the last confirmed state"* (add a restore time only once it is measured).

### 12.5 Normative transition rules (summary diagram = blueprint p.8; reference implementation = `sim/policy.py`; this table wins)
**Event precedence within one policy tick:**
1. sensor freshness (→ unknown)
2. hardware buttons
3. Sound Key results
4. host commands (in id order)
5. policy timers

| # | Situation | Rule |
|---|---|---|
| R1 | **Booking start** | FREE/IN_USE → BOOKED_HELD (yellow). If a person is present and not claimed → stays BOOKED_HELD, red ("occupied, booker not yet checked in"). |
| R2 | **Grace** | `grace_s` = 600 policy s. `owner_on_way` extends **once** by `on_way_s` = 600 → max grace 1200 s. **No lending during grace.** |
| R3 | **Offer** | Grace over + not claimed + no hold + presence **none** for `vacancy_s` (= 120 policy s) after grace + `lend_ok` → OFFERED (purple). |
| R4 | **Loan length** | `until = min(now + duration, booking.end)`, duration ≤ `max_loan_s`. **A loan never crosses the booking end.** |
| R5 | **Owner arrives during a loan** | `owner_arrived` or key_ok → RETURN_NOTICE, notice = `min(notice_s 300, until − now)`, so the loan only gets shorter, never longer. |
| R6 | **Notice/loan ends** | Notice or loan ends with a person present or presence unknown → **HANDOVER_CHECK** (amber). With fresh absence → desk check → OWNER_READY (or FREE if the booking ended). |
| R7 | **Unknown during a hand-back** | Timers continue. Completion needs fresh absence. Unknown at the end → HANDOVER_CHECK. |
| R8 | **Claimed booking ends while occupied** | → IN_USE (red, "occupied · no booking") if there's no next booking. If a next booking starts → R1 for the next booking; its booker's key_ok → R5-style 5-min notice to the occupants. |
| R9 | **Next booking during a loan** | Can't happen beyond R4 (loans end at the current booking end). At that boundary R6/R8 apply. |
| R10 | **Release / cancel → GREEN guard** | Release or cancel is accepted in BOOKED_HELD/OFFERED/OWNER_READY. The target is **FREE (green) only if presence = none (fresh) and the desk check is clear**. Person present → IN_USE (red). Unknown → CHECKING (grey) until fresh. Desk changed → DESK_CHECK first. Not accepted during LENT/RETURN_NOTICE (`already_lent`): the loan finishes first. |
| R11 | **Late email responses** | `owner_on_way` after the grace ended: if not lent → claims the grace extension only if the room isn't OFFERED-and-borrowed; if lent → the booking stays the owner's, the loan continues until the owner arrives (R5); reason `already_lent` + an info page. `release` after the booker re-claimed (key_ok) → `busy` ("you're checked in"). Links after the booking end → expired page. |
| R12 | **Email limits** | At most one `no_show` email and one `early_leave` email per booking. `Keep` keeps the booking until its end, with **no further early-leave emails** for that booking. |
| R13 | **Early leave** | A claimed booking with presence none for `early_leave_s` = 600 policy s → the desk check first → `early_leave_suspected` → email. No answer by the booking end → nothing (no auto-release of a claimed booking). |
| R14 | **Booking source / outage** | The source of truth = the campus booking system via the backend (MRBS in production, fixtures in the demo). The board caches the current + next booking. `sync_policy` refresh ≥ every 60 real s. **No sync for > 5 real min → "sync stale" badge, no new offers or loans, existing state kept, colours still shown.** Walk-in bookings and loans are serialised by the board (first ack wins), and the backend writes them back to the booking system. A write-back conflict → the backend reverts with `release` and the user is told. |

### 12.6 Buttons, holds and resolution (single meaning per button)
- **BTN1 = "still here" in every state**: it sets `local_hold`, blocks offers and releases, and never creates or extends a loan. It **no longer resolves DESK_CHECK**.
- **BTN2 =** in DESK_CHECK, **"checked, all fine"** (`resolve_desk`, by=manual). In every other state, **speak status** (Tier 2; if audio isn't built it does nothing).
- **The phone equivalents** ("still here", "desk checked") are offered for users who can't reach the buttons.
- **An unleased hold is cleared by:**
  - (a) staff/director in the staff view;
  - (b) the **end of the current booking period**: the next booking starts fresh, and its booker's key_ok triggers the R5 notice;
  - (c) **60 real min** of continuous fresh absence with no booking active. This is the only timer exception: it's logged and shown in the staff view.
- **While held**, the door shows red "BELEGT · someone pressed 'still here'". With no staff available, the hold persists per (b)/(c).

### 12.7 Sensing rules
- **Presence:** person if mask area ≥ `p_on` (Slot-1 calibrated, default 1.5 % of the frame) in ≥ 3 of the last 5 valid frames. Absence needs ≥ 5 valid frames spanning ≥ 3 real s with area < `p_off` (default 0.5 %). Otherwise the previous value is held. **No valid frame in `sensor_ttl_ms` → unknown.**
- **Last-out** = a sustained person → none per the above.
- **Desk check:**
  - It runs only after absence is established.
  - Mask pixels are *still* excluded, as a safety guard against partial detections at the frame edges.
  - The baseline is captured at booking start by the director/staff with `confirmed_clean`. In the demo that's the setup step.
  - The baseline is invalidated by a global luma/structure change above `g_max` (lighting change or camera moved). Then `desk.status = "no_baseline"` → **no call-back, only a generic "please take your belongings" line**, and no auto-resolve claim.
- **Inconclusive evidence never frees a room and never claims an object.** The wording is *"Something changed on the window desk, please check."*

### 12.8 Changelog
v1.2 adds §12. Contract items that change behaviour vs v1.1 (all need the Codex firmware port):
1. BTN1 no longer resolves DESK_CHECK; BTN2 does.
2. The unleased-hold exceptions (b) and (c).
3. The Sound Key attempt limit, `clock_stale`, the pad-bit rule, the `last_key_window` restore.
4. The R10 green guard.
5. The R4 loan cap at the booking end.
6. `time_sync`.

### 12.9 v1.2.1 clarifications (Sat 28 Nov ~04:00, lead; from the overnight contract + security reviews)
These record what the reviewed and tested code now does (sim/policy.py = ho_core.c, backend, bridge). They don't change §12's intent.
1. **Restore (§12.4), full field list:** `restore{claimed, claimed_by, lease{id,session,until}, local_hold, hold_session, notice_until, on_way_used, last_key_window}`. Fields are sent only when the backend log knows them. `policy_time` and `notice_until` accept `HH:MM:SS`. The notice is re-based on the time actually sent, so R5 is never lengthened by a restore.
   - **Not restored, in addition to §12.4:** the desk **baseline**. The staff view gets the notice `desk_baseline_lost`, and staff re-capture it.
   - **Fallback:** if no restore or sync was acked within `UNSYNCED_SYNC_S` (60 real s) after a reset, the backend sends a plain `sync_policy` (at most one per resync period, until one is acked or the board leaves CHECKING; notice `resynced_after_reset` on the ack). With no clock reference it shows `board_unsynced` and waits for the director.
2. **R11 hardening:**
   - **(a)** Any booker proof (key_ok / owner tap) after a no-show or early-leave email marks the booking re-claimed, **even when it was already claimed by an earlier proof**. A release from that older email then gives `busy`. Fixed in both cores Sat 28 Nov; covered by the "second key check-in after a newer early-leave email" sub-case in `test_R11_late_email_responses`.
   - **(b)** Across a reset, the backend itself refuses such a release when the proof came after the email and the email was from an earlier board session.
3. **§11.3 weak claim:** a weak presence claim followed by key_ok or an owner tap gives `key_welcome`. The claim is upgraded and no notice is sent. Trade-off: a non-booker who walked in during grace isn't told to leave by the door.
4. **Attempt limit (§12.2):** `crc` **counts** as a non-ok result toward the 5-per-60-s limit. `cooldown` and `clock_stale` themselves are not counted.
5. **No desk baseline (desk sensing off):** this covers the default E84 build (`HO_DESK_ENABLED=0` until Slot 1 validates the zones) and the Velxio target before its baseline is captured. The desk check is "not run", and R10's "desk check clear" counts as satisfied, so a release can reach FREE (green). Nothing may claim the desk was checked; the §12.7 no-baseline wording applies. **Open for the team:** the strict alternative is never green without a baseline.
6. **§6 auth:** the bridge sends `BRIDGE_TOKEN` as `Authorization: Bearer …` by default (`--token-in-url` keeps the old `?token=` form for old backends). The backend still accepts `?token=` on `/ws/bridge` only; it is removed from every role endpoint, including `chime.wav`.
   - `DEMO_MODE=0` refuses `demo_only` actions (`403 demo_only`).
   - Every response carries `X-Frame-Options: DENY`, CSP `frame-ancestors 'none'` and `nosniff`.
7. **§12.3 extra row, Bridge ↔ board over MQTT (Velxio target only):** a public broker is refused unless `--allow-public-broker` is given, and then the topic prefix must contain 16 hex characters (the bridge checks the format only; use a random one from `--new-topic-prefix`).
   - Unauthenticated, no TLS on the board side: whoever knows the prefix can read and inject.
   - **Demo data only**; stop the bridge after the demo.
8. **Provenance badge:** the backend's link view adds `board_link` (the bridge's link mode, kept from the last bridge status that named one, so `bound`/`board_unbound` do not clear it). The web shows `LIVE CAM HEURISTIC` instead of `LIVE CAM+U55` when `board_link = "mqtt"` (the Velxio target has no NPU).
