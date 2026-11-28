# backend/ - HANDOVER backend (FastAPI, owner: Claude)

Implements `01_plan/CONTRACTS.md` **v1.2** for the backend: §6 (bridge WebSocket), §7 (HTTP API + SSE for `web/`), **§11** (booking ids, Sound Key chime, email) and **§12** (time_sync, R10-R14, restore, trust model). It serves the web app (`web/`) at **`/`**.

```
board (COM4) <-> bridge/serial_bridge.py <-> ws /ws/bridge (Authorization: Bearer)  [backend :8000]  <- HTTP + SSE ->  web/ (served at /)
                                                                      |-> booking store (MRBS stand-in), demo inbox, SMTP (optional)
```

The backend never decides policy. It forwards commands to the board and reports the board's answers. **A request only succeeds when the board's `ack` frame for that exact `(boot, id)` arrives.** Timeouts, state frames, retries, emails and magic links never produce a success. **A refused intent is never re-sent automatically under a new id** (v1.0.2); only a new explicit user action creates a new request.

| File | What |
|---|---|
| `app.py` | FastAPI app: routes, CORS, SSE stream, `/ws/bridge`, the web app at `/` |
| `hub.py` | transport: bridge link, bound session, latest state, id counter, pending → ack, timeouts, retry, board reset |
| `campus.py` | **v1.2 campus side**: sync building, periodic `time_sync` + booking re-sync, write-back + conflicts, email triggers, magic links, Sound Key bookkeeping, restore, ownership check, diagnostics |
| `bookings.py` | the MRBS-like booking store (bookings 7 + 8 for Z.2.11b, fixture-room bookings, loans, versions) |
| `mail.py` / `magic_pages.py` | demo inbox, magic-link tokens, optional SMTP (STARTTLS) / the HTML confirmation + result pages |
| `soundkey_glue.py` | Sound Key: uses `soundkey.py.codec` (shared library); a spec-exact fallback only if that package is missing |
| `protocol.py` | CONTRACTS constants, the role-per-action table (§4b + §11.3 + §12), param shape checks, command builder |
| `bus.py` | SSE fan-out with a 256-event replay buffer (`Last-Event-ID`) |
| `fixtures.py` | the 5 fixture rooms (`"fixture": true`) |
| `metrics.py` | staff metrics computed **only from board frames** |
| `eventlog.py` | optional SQLite log `backend\data\events.db` (git-ignored): per-boot id counter, restore snapshot |
| `config.py` | env / `.env` settings |
| `tests\` | pytest suite (see "Tests") |

---
## Run (Windows PowerShell, from `C:\Users\chris\Desktop\hackathon`)

```powershell
# one-time
.\.venv\Scripts\python -m pip install -r backend\requirements.txt

# tests
.\.venv\Scripts\python -m pytest backend -q

# backend on :8000, web app at http://127.0.0.1:8000/ (the bridge token must match the bridge side, >= 16 chars)
$env:BRIDGE_TOKEN = 'local-dev-bridge-token-0123456789'
$env:SOUNDKEY_DEV = '1'          # local dev only: the PUBLIC test key (same as sim/ without a key)
.\.venv\Scripts\python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000 --no-access-log --timeout-graceful-shutdown 2
```

Full local stack (3 terminals):
```powershell
# 1  board simulator (TCP 7001 = UART stand-in, 7002 = hardware control)
.\.venv\Scripts\python -m sim.server
# 2  backend, serving web/ at http://127.0.0.1:8000/
$env:BRIDGE_TOKEN = 'local-dev-bridge-token-0123456789'; $env:SOUNDKEY_DEV = '1'
.\.venv\Scripts\python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000 --no-access-log --timeout-graceful-shutdown 2
# 3  bridge (sim -> backend). On the Live Lab PC: --serial COM4 instead of --tcp ...
$env:BRIDGE_TOKEN = 'local-dev-bridge-token-0123456789'
.\.venv\Scripts\python bridge\serial_bridge.py --tcp 127.0.0.1:7001 --local
```
- Reachable from phones on the LAN: `--host 0.0.0.0`, set `PUBLIC_BASE_URL` (magic links in emails), and add the web origin to `CORS_ORIGINS` only if the PWA is served from another host/port.
  **Plain HTTP on a shared Wi-Fi sends role tokens and magic links in clear** (CONTRACTS §12.3 says HTTPS): use a private hotspot, or serve TLS with a local certificate (`--ssl-keyfile key.pem --ssl-certfile cert.pem`, then `PUBLIC_BASE_URL=https://<lab-pc-ip>:8000`). Keep the director token on the lab PC only (it reads `/api/demo/tokens` from 127.0.0.1) and **rotate all tokens after the event**.
- **For the demo, put fixed role tokens in `backend\.env`** (copy `.env.example`). Otherwise the four role tokens are random per backend run, and every open web page must reload `GET /api/demo/tokens` after a backend restart.
- **For the real board, put the room key in `backend\.env`** (`SOUNDKEY_ROOM_KEY_HEX`, 64 hex chars) and build the firmware header from the same value (`soundkey/gen_key_header.py`). Never commit or print it. Without a key and without `SOUNDKEY_DEV=1`, `chime.wav` answers `503 soundkey_not_configured`.
- If `BRIDGE_TOKEN` is not set, the backend generates one for this run; it prints it only to an interactive console (a redirected log gets a sha256 fingerprint). Set it in `.env` for both sides.
- Tokens never travel in URLs: the bridge (1.2.1) sends `Authorization: Bearer`, the web uses the header, and role tokens are no longer accepted as `?token=`. Still run uvicorn with `--no-access-log`: magic-link tokens are in the URL path.
- `GET /api/demo/tokens` answers only a loopback peer with a loopback `Host` and (when a browser says so) a same-origin page: a DNS-rebinding page or another local dev server gets `403 local_only`.
- Every response carries `X-Frame-Options: DENY` + `Content-Security-Policy: frame-ancestors 'none'` (the lab PC page auto-loads the director token).
- Stop with Ctrl+C.

### Settings (env vars, then `backend\.env`, then `<repo>\.env`; never committed)
| Var | Default | Meaning |
|---|---|---|
| `BRIDGE_TOKEN` | random per run | shared secret for `/ws/bridge` (>= 16 chars) |
| `BORROWER_TOKEN` `OWNER_TOKEN` `STAFF_TOKEN` `DIRECTOR_TOKEN` | random per run | role tokens (>= 16 chars, all distinct) |
| `INSTRUMENTED_ROOM` | `Z.2.11b` | the real board's room |
| `ACK_TIMEOUT_S` | `3` | ack timeout → `checking` + `query_state` |
| `STALE_AFTER_MS` | `3000` | `link.stale` when the last state frame is older (board heartbeat is 1 Hz) |
| `EVENT_LOG_PATH` | `backend\data\events.db` | `off` disables it (then a restart cannot continue the per-boot id counter or the restore snapshot) |
| `CORS_ORIGINS` | - | extra comma-separated origins (always allowed: `http://localhost` and `http://127.0.0.1` on ports 5173, 3000, 8080) |
| `WEB_DIR` | `<repo>\web` | the static web app served at `/`; `off` disables it |
| `SOUNDKEY_ROOM_KEY_HEX` | - | the demo room key (16-64 bytes hex, 32 recommended). Never printed |
| `SOUNDKEY_DEV` | off | `1` = use the **public** test key `sha256("HANDOVER-SOUNDKEY-PUBLIC-TEST-KEY-NOT-SECRET")` (= `codec.TEST_KEY_HEX`, what `sim/` uses without a key). Responses carry `X-Soundkey-Dev-Key: 1`. Ignored when a real key is set |
| `SMTP_HOST` `SMTP_PORT` `SMTP_USER` `SMTP_PASS` `SMTP_FROM` | - | real email **only if all five are set** (STARTTLS); otherwise the demo inbox only |
| `DEMO_OWNER_EMAIL` | `booker-a@demo.invalid` | address of the hero booker (booking 7), used if SMTP is configured |
| `OWNER_ACCOUNT` | `booker-a` | the account the `OWNER_TOKEN` belongs to (owns booking 7) |
| `PUBLIC_BASE_URL` | `http://127.0.0.1:8000` | base of absolute magic-link URLs in emails |
| `TIME_SYNC_S` | `60` | `time_sync{epoch_s}` period, real s (`0` = off) |
| `RESYNC_S` | `60` | booking re-sync check period, real s (`0` = off) |
| `AUTO_RESTORE` | on | `0` = no automatic restore after a board reset (v1.0 behaviour) |
| `MAGIC_WAIT_S` | `3.5` | how long a magic-link POST waits for the board's ack before showing "waiting" |
| `UNSYNCED_SYNC_S` | `60` | a freshly bound board that nothing synced (no snapshot, auto-restore off, restore refused or the 60-s window passed) gets one plain `sync_policy` (origin `auto:resync_after_reset`) after this many real s, then a staff notice; never after a deliberate `reset_scenario`; `0` = off |
| `DEMO_MODE` | on | `0` = refuse the demo-only actions (`set_source_mode`, `inject_observation`, `inject_key`, `set_clock`, `reset_scenario`) and `/api/demo/*` except the director's `/api/demo/restore` (`403 demo_only`) |

---
## How commands work

**Ids (CONTRACTS §4a/§6, v1.0.1).** The backend assigns every command id, monotonic **per bound session** (`boot`).
- id 1 is the bridge's `bind_session`. A session this backend saw start (`board_unbound` → `bound`) gets ordinary ids **2, 3, 4, ...**
- When the bridge reports `{"bridge":"bound","boot":..}` (a fresh bind, or `"adopted":true` re-attach to an already-bound board, or its snapshot after a backend reconnect), the backend sends **`query_state` with its own next id** (internal request, `origin:"bridge:bound"`, role `staff`). The bridge never sends id-carrying commands itself. At most one such probe is pending per session.
- A session the backend did **not** see start (backend restarted while the board stayed bound) continues from the per-boot counter in the event log (`link.id_origin:"stored"`). With the log off it starts at a clock-based floor (deciseconds since 2026-11-01, fits uint32; `id_origin:"unknown_session"`). Re-using a low id is unsafe: the firmware would answer with the cached ack of a **different** command.
- A `stale_id` answer to a first attempt means our counter is behind: the counter jumps (`id_origin:"jumped"`), and that request stays `refused:stale_id`. It is never resent under a new id.

**expect_rev** = `rev` of the latest `state` frame of the current session, on every mutating command (if there's no state frame yet → `409 no_board_state`). The non-mutating `say` / `query_state` carry the latest rev too, or `0` before the first state frame (the board ignores it for them, §4b step 4).

**Request lifecycle** (`status`):
```
pending --ack ok--------------> acked     (ok:true,  reason "accepted"; ack frame attached)
pending --ack not ok----------> refused   (ok:false, reason = the board's reason, e.g. already_lent)
pending --3 s, no ack---------> checking  (reason "ack_timeout"; backend sends query_state with a NEW id;
                                           an ack that arrives later still moves it to acked/refused)
checking --POST /retry--------> pending   (the SAME frame: same boot, id, expect_rev; attempts+1)
pending|checking --board_unbound / evt boot / unbound state / new boot--> failed:board_reset  (final, never resent)
send to the bridge failed-----> failed:bridge_send_failed (retryable)
```
- A retry asks the board about the same id. If the board ran it, the board's cache returns the original ack. If the board never got it, the answer is `refused:stale_id`, because the timeout's `query_state` already raised the board's high-water mark. That means **it did not run**: offer "send again" as a **new** request. `outcome_unknown:true` marks the rare case where 32+ commands went out since, so that `stale_id` no longer proves anything.
- Backend-originated messages are `internal:true` requests with an `origin`: `bridge:bound` (probe), `ack_timeout:<id>`, `periodic:time_sync`, `periodic:sync`, `auto:restore`, `writeback_revert:<booking>`. Each is a new periodic/explicit intent, never a re-send of a refused one.
- The bridge WebSocket dropping does **not** fail or succeed anything. Requests time out to `checking`, and the `note` says `query_state not sent: bridge_not_connected`.

---
## HTTP API (for `web/`)

Base `http://127.0.0.1:8000` (same origin as the web app). JSON in/out. A token goes in the body `"token"` or as `Authorization: Bearer <token>` (never `?token=`: URLs end up in access logs). Errors are `{"error":"<code>","detail":"..."}`. An unknown `/api/...` path is a JSON `404 not_found` (never the web app).

| Method + path | Auth | What |
|---|---|---|
| `GET /api/rooms` | - | `[instrumented room, ...5 fixtures]` with the latest state |
| `GET /api/rooms/{room}` | - | one room (`Smart%20Box%201` etc.), `404 unknown_room`. v1.2 fields below |
| `POST /api/rooms/{room}/actions` | role token | `{"action","params","token"}` → **202** `{"request_id","status":"pending","cmd_id"}` |
| `GET /api/rooms/{room}/diagnostics` | - | **staff / judge view**: the board's own numbers + metrics (below) |
| `GET /api/rooms/{room}/bookings` | - | the booking system's entries for a room, **no owner identities**: `{"room","generation","bookings":[...],"loans":[...]}` |
| `GET /api/me/bookings` | owner | the owner account's bookings (`keep_until_end` included) |
| `POST /api/bookings/{id}/cancel` | owner (+ ownership) | the room's current booking → `release` to the board, the store is written back on the ack (`"via":"board_release"`, 202 with request). A later booking → cancelled in the store directly (`"via":"store"`). `403 not_owner`, `404 unknown_booking`, `409 not_active` |
| `GET /api/requests/{request_id}` | - | the request object |
| `GET /api/requests?limit=50` | - | newest first (incl. internal probes / periodic messages) |
| `POST /api/requests/{request_id}/retry` | original role or director | **202**, same `request_id` and `cmd_id` |
| `GET /api/events` | - | SSE stream (below) |
| `GET /api/metrics` | - | staff metrics (board frames only) |
| `GET /api/notices?limit=50` | - | user-visible messages (write-back conflicts, restore results), newest first. Also SSE `notice` |
| `GET /api/health` | - | link status, open request count |
| `POST /api/whoami` | token | `{"role":"owner"}` |
| `GET /api/soundkey/{room}/chime.wav` | **owner of the current booking** | the one-time check-in chime (below) |
| `GET /api/soundkey/{room}/current` | owner of the current booking | the code's status for the phone UI (below) |
| `GET /api/soundkey/{room}/expired.wav` | director | demo: a correctly signed chime from `epoch − 75 s` → the door says "code expired" |
| `GET /api/magic/{token}` | the link | HTML **confirmation page only** (a form); never changes anything |
| `POST /api/magic/{token}` | the link | performs `owner_on_way` / `release` / `keep` (below) |
| `GET /api/demo/tokens` | **localhost only** | `{"tokens":{"borrower":..,"owner":..,"staff":..,"director":..},"generated_at_startup":bool}`. `403 local_only` from any other address or behind a proxy (`X-Forwarded-For`/`Forwarded`/`X-Real-IP`) |
| `GET /api/demo/inbox` | owner or director | the demo mailbox `{"emails":[...],"smtp_configured":bool}` (holds the magic links) |
| `POST /api/demo/scenario` | director | `{"name":"hero"}` (+ optional `"policy_time"`, `"clock_scale"`, `"reset":true`): resets fixtures, bookings, inbox, Sound Key + restore bookkeeping, then sends the hero `sync_policy`. `reset:true` first sends `reset_scenario` and waits for its ack (needed in OWNER_READY). → 202 `{..,"fixtures_reset":true,"booking":{..},"next_booking":{..}}` |
| `POST /api/demo/clock` | director | `{"policy_time":"14:11","clock_scale":20}` → `set_clock` |
| `POST /api/demo/source_mode` | director | `{"source":..,"scene":..}` → `set_source_mode` (`source`: any §2 value; the board refuses a non-native path with `bad_params`) |
| `POST /api/demo/inject_key` | director | `{"variant":"current"\|"expired"\|"garbled"\|"wrong_booking"\|"replay"}` or `{"code32":"0x…"}` → `inject_key` (below) |
| `POST /api/demo/restore` | director | an explicit restore from the last logged board state (below) |
| `POST /api/demo/bookings/{id}/external_edit` | director | `{"op":"cancel"\|"move"\|"restore","start"?,"end"?}`: simulates an edit made directly in the booking system, so the next write-back meets a conflict |

**Hero `sync_policy`** (§11.1): `booking {"id":7,"start":"14:00","end":"15:00","lend_ok":true}`, `next_booking {"id":8,"start":"15:00","end":"16:00"}`, `epoch_s` (real Unix s, filled in at send time), `policy {"grace_s":600,"max_loan_s":1800,"notice_s":300,"obs_window_s":3,"sensor_ttl_ms":5000,"soon_s":900,"on_way_s":600,"early_leave_s":600}`, `policy_time "14:00"`, `clock_scale 20`. The room's `policy` field shows it only **after the board acked it**. The ack also resets the metrics. Booking 7 belongs to the `OWNER_TOKEN`'s account; booking 8 to another booker (no demo token), so owner actions in booking 8 → `403 not_owner`.

### Actions and the role table (CONTRACTS §4b + §11.3 + §12, enforced before sending: `403 role_not_allowed`, nothing sent)
| action | roles | params |
|---|---|---|
| `sync_policy` | director | `booking{id,start,end,lend_ok}\|null`, `policy{grace_s,max_loan_s,notice_s,obs_window_s,sensor_ttl_ms` + optional `soon_s,on_way_s,early_leave_s,vacancy_s}`, `policy_time`, `clock_scale`, optional `next_booking{id,start,end}\|null`, optional `restore{claimed,lease{id,session,until}\|null,local_hold,notice_until,last_key_window}`. `epoch_s` is added by the backend |
| `time_sync` | director (the backend sends it every 60 s) | `epoch_s` added by the backend. Non-mutating (no rev check, like `say`) |
| `borrow` | borrower | `session` (1-32 `[A-Za-z0-9_-]`), optional `duration_s` (omit → board uses `dial_min`) |
| `still_here` | any | - |
| `checkout` | borrower (**own active session only**), staff, director | `session` (required for a borrower) |
| `owner_arrived` | owner (+ ownership) | - |
| `owner_on_way` | owner (+ ownership) | - (grace +`on_way_s` once, board-side) |
| `borrower_left` | borrower (**own active session only**) | `session` |
| `release` | owner (+ ownership) | - (R10: accepted by the board in BOOKED_HELD / OFFERED / OWNER_READY; `already_lent` during a loan) |
| `capture_baseline` | director, staff (§12.7) | `confirmed_clean: true` (exactly true) |
| `resolve_desk` | any | - (= BTN2 "desk checked" / the phone's "desk checked") |
| `resolve_handover` | owner (+ ownership), director | `outcome`: `owner_takes_over` \| `borrower_extends` |
| `set_source_mode` | director (demo) | `source`, `scene` |
| `reset_scenario` | director (demo) | - |
| `inject_observation` | director (demo) | `presence` (`none`\|`person`\|`unknown`), `ttl_ms` 1-120000 |
| `inject_key` | director (demo) | `code32` `"0x"` + 8 hex |
| `set_clock` | director (demo) | `policy_time` `HH:MM`, `clock_scale` 1-100 |
| `say` | director | `clip` (the 11 §9 clips + `key_welcome`, `key_handback`, `key_rejected`) |
| `query_state` | any | - |

**Ownership (+ ownership):** when the board reports a booking id, an owner-role `owner_arrived` / `owner_on_way` / `release` / `resolve_handover` needs that booking to belong to the owner token's account in the booking store → else `403 not_owner`, nothing sent. **Own session:** when the board reports an active lease, a borrower's `checkout` / `borrower_left` must name that lease's session → else `403 not_holder` / `403 not_borrower`. (The board checks again; this only stops obvious cross-session taps. The shared borrower token remains the documented demo limitation.)

Shape errors → `400 bad_params` (unknown/missing params, reserved fields like `boot`/`id`/`expect_rev`/`role`, wrong types, policy outside firmware ∩ sim limits: `obs_window_s` 3-120, `sensor_ttl_ms` 5000-120000, `max_loan_s` 60-86400, a booking without `id`). Everything else (state preconditions, rev, holds) is the **board's** decision and comes back as an ack reason. `bind_session` → `403 bridge_only`. A fixture room → `409 fixture_room`.

Other errors: `401 bad_token`, `503 bridge_not_connected`, `503 serial_lost`, `409 board_not_bound`, `409 no_board_state`, `409 not_retryable`, `409 board_reset` (retry after a reset), `413 frame_too_large` (> 768 bytes on the UART), `400 bad_request` (malformed body; extra body fields such as a self-declared `role` are refused).

### Response shapes (captured from a real v1.0.1 run: sim + bridge + backend; v1.2 adds the fields listed in "v1.2 campus features", e.g. `booking.id`, `color`, `claimed`, `key`, `next_booking`)
`POST /api/rooms/Z.2.11b/actions` → `202`
```json
{"request_id":100004,"status":"pending","cmd_id":5}
```
`GET /api/requests/100004` (after the board's ack)
```json
{"request_id":100004,"cmd_id":5,"boot":"8b015757f94fcc72a87576082225fa31","room":"Z.2.11b","action":"borrow",
 "role":"borrower","params":{"session":"s-mira","duration_s":1200},"expect_rev":2,"status":"acked","ok":true,
 "reason":"accepted","outcome_unknown":false,"attempts":1,"internal":false,"origin":"api","check_request_id":null,
 "note":null,"ack":{"v":1,"kind":"ack","boot":"8b01...fa31","id":5,"ok":true,"reason":"accepted","seq":20,"rev":3,"lease_id":"L1"},
 "created_ms":1795807441769,"updated_ms":1795807441771}
```
`status`: `pending | checking | acked | refused | failed`. `ok`: `null` until an ack arrives. `check_request_id`: the internal `query_state` sent at the timeout. `internal:true`: backend-originated (`origin` `bridge:bound` or `ack_timeout:<request_id>`).

`GET /api/rooms/Z.2.11b`
```json
{"room":"Z.2.11b","fixture":false,"label":"Groupwork room Z.2.11b","step_free":null,"seats":null,
 "state":{"v":1,"kind":"state","room":"Z.2.11b","boot":"8b01...fa31","seq":24,"rev":3,"state":"LENT","presence":"none",
          "source":"simulator","scene":"na","sensor_age_ms":15,"frame_id":10046,"mask_pct":0.0,"local_hold":false,
          "booking":{"start":"14:00","end":"15:00","lend_ok":true},
          "lease":{"id":"L1","session":"s-mira","until":"14:31","remaining_s":1180},"notice_remaining_s":0,
          "desk":{"zone":"none","status":"no_baseline"},"dial_min":20,"policy_time":"14:11","clock_scale":20,"eco":false,"infer_ms":72},
 "booking":{"start":"14:00","end":"15:00","lend_ok":true},
 "policy":{"booking":{...},"policy":{"grace_s":600,"max_loan_s":1800,"notice_s":300,"obs_window_s":3,"sensor_ttl_ms":5000},"policy_time":"14:00","clock_scale":20},
 "link":{"bridge_ws":true,"bridge":"bound","bound":true,"boot":"8b01...fa31","rev":3,"seq":24,"state_age_ms":875,"stale":false,"next_cmd_id":6,"id_origin":"fresh"}}
```
`state` is the board's latest frame, unchanged (`null` before the first one; while unbound it is the board's `CHECKING` frame with `"boot":"unbound"`). **Show "live" only when `link.bound && !link.stale`.** `step_free`/`seats` of the real room are `null` (not asserted).

A fixture (`GET /api/rooms/Smart%20Box%201`). It is static and read-only, and the UI **must badge it as a demo fixture**:
```json
{"room":"Smart Box 1","fixture":true,"label":"Smart Box 1","distance":"15 m","step_free":true,"seats":4,
 "state":{"v":1,"kind":"state","fixture":true,"room":"Smart Box 1","state":"FREE","presence":"none","source":"simulator","scene":"na",
          "local_hold":false,"booking":null,"lease":null,"notice_remaining_s":0,"desk":{"zone":"none","status":"no_baseline"},"eco":false},
 "booking":null,"link":null}
```
Fixtures: `Z.3.04a` (IN_USE, 8 seats, 35 m), `Smart Box 1` (FREE, **step-free**, 4, 15 m), `Smart Box 2` (BOOKED_HELD, 4, 18 m), `Smart Box 3` (FREE, 2, 20 m), `Smart Box 4` (ECO, 2, 24 m).

`GET /api/metrics`
```json
{"room":"Z.2.11b","computed_from":"board_frames","since_ms":1795807440534,"reset_reason":"hero_scenario",
 "reclaimed_min":0,"used_min":0,"loans_completed":0,"loans_active":1,"loans_interrupted":0,"desk_checks_resolved":0,
 "desk_checks_open":0,"conflicts":0,"conflicts_open":0,"manual_resolutions":0,"refusals":0}
```
- `reclaimed_min`: the lease minutes the board granted (`lease.remaining_s` of the first frame showing the lease), summed over loans that **ended in a return** (left LENT/RETURN_NOTICE/HANDOVER_CHECK for a non-loan state other than CHECKING). A loan cut by a board reset is `loans_interrupted`.
- `desk_checks_resolved`: DESK_CHECK episodes ended by `evt desk_resolved` or a move to OWNER_READY/FREE/ECO.
- `conflicts`: HANDOVER_CHECK episodes.
- `manual_resolutions`, `refusals`: `evt manual_resolution` / `evt refused`.

Requests, acks and fixtures never move the metrics. The PLAN hero run gives 20 / 1 / 0.

### SSE `GET /api/events`
`text/event-stream`, one JSON object per `data:` line, `id:` increasing, `retry: 2000`, a `: ping` comment every 15 s. On connect you get a **snapshot without `id:`**: the last `bridge` message and the latest `state`. After that, live events. Reconnecting with `Last-Event-ID` replays up to 256 missed events (EventSource does this automatically).

| event | data |
|---|---|
| `state` | the board's state frame, unchanged (every heartbeat ~1 Hz + every change; out-of-order/duplicate seq are dropped) |
| `ack` | the board's ack frame, unchanged. **All of them:** also the bridge's `bind_session` ack (`id:1`) and acks of internal probes |
| `evt` | the board's evt frame, unchanged (`boot`, `bound`, `lent`, `desk_changed`, `btn1`, ...) |
| `bridge` | bridge status minus `dir`: `{"bridge":"connected"}`, `{"bridge":"board_unbound","boot":"unbound"}`, `{"bridge":"bound","boot":"<32 hex>"}` (+`"adopted":true`), `{"bridge":"serial_lost","boot":..}`. Backend-generated: `{"bridge":"ws_open"}` (bridge process reached the backend, board not reported yet), `{"bridge":"disconnected"}` (no bridge) |
| `request` | the full request object above, on every status change (`pending`, `checking`, `acked`, `refused`, `failed`) |

Real excerpt (fresh board startup):
```
event: bridge
data: {"bridge":"board_unbound","boot":"unbound"}

id: 6
event: bridge
data: {"bridge":"bound","boot":"8b015757f94fcc72a87576082225fa31"}

id: 7
event: request
data: {"request_id":100001,"cmd_id":2,"action":"query_state","role":"staff","expect_rev":0,"status":"pending","internal":true,"origin":"bridge:bound",...}

id: 8
event: ack
data: {"v":1,"kind":"ack","boot":"8b015757f94fcc72a87576082225fa31","id":1,"ok":true,"reason":"accepted","seq":9,"rev":0}

id: 9
event: evt
data: {"v":1,"kind":"evt","boot":"8b015757f94fcc72a87576082225fa31","seq":10,"type":"bound","rev":0}
```

### Notes for `web/` (Antigravity)
1. **Drive "Requesting…" from the `request` event** (match `request_id`, which is the POST's answer). It is the backend's verdict and already filters foreign acks. If you also use `ack` events, match **`boot` + `id` against `cmd_id`**. Never compare an ack's `id` to `request_id`: they are different numbers (request ids start at 100001, cmd ids restart at 2 in every session). `web/app.js handleBoardAck` currently has that `|| ack.id === request_id` fallback, and it shows a "Board confirmed" toast for **every** ack, including `id:1` (bind) and the backend's internal `query_state` acks.
2. Ignore `request` events with `internal:true` for user feedback (they are the backend's own probes).
3. `checking` = "still checking with the board" (not failed). Offer a retry (`POST /api/requests/{id}/retry`). After `refused:stale_id` on a retry, offer "send again" as a new action.
4. After `failed:board_reset` the request can never succeed. Show the reset, and let the user act again on the new session.
5. Role tokens can change on a backend restart unless fixed in `backend\.env`. Re-fetch `/api/demo/tokens` when a POST returns `401 bad_token`.
6. **Door colour:** use `room.color` (the board's `state.color`, or the backend's §11.2 derivation for older frames). Always pair it with the word + border pattern.
7. **Booker "I'm here":** play `GET /api/soundkey/Z.2.11b/chime.wav` (owner token); show `GET .../current` → `valid_for_s` / `next_window_in_s` ("valid ~1 min, single use", the 30-s countdown) and `already_used`. Keep the phone-tap `owner_arrived` as the fallback, labelled "no presence proof".
8. **Demo inbox:** listen to SSE `email`, then `GET /api/demo/inbox` with the owner (or director) token; open the links (`path`) in a new tab: GET shows a confirmation page, its button POSTs.
9. **Staff view:** show `room.restored_from_log_at` ("restored from log at hh:mm:ss") and SSE/`GET /api/notices` (`writeback_conflict` etc. to the audience named in `audience`). Judge drawer: `GET /api/rooms/Z.2.11b/diagnostics`.
10. **"desk checked"** on the phone = `resolve_desk` (any role). `capture_baseline` is director **or staff** (§12.7).

---
## v1.2 campus features

### Room view additions (`GET /api/rooms/{room}` for Z.2.11b)
| field | meaning |
|---|---|
| `color` / `color_source` | the board's `state.color` (`"board"`); if a frame has none (older firmware), derived per §11.2 (`"backend_derived"`). Fixtures: `"fixture"` |
| `claimed`, `key` | from the board's frame (`key = {"last":"ok\|expired\|invalid\|replay\|crc\|none","at_ms":..}` + whatever the board adds, e.g. `cooldown_s`, `clock_stale`) |
| `store_booking` / `next_booking` | the booking system's current booking (by the board's booking id) and the next one |
| `sync` | `{synced_in_session, last_sync_ok_ms, last_sync_age_s, sync_stale, last_time_sync_ok_ms, booking, next_booking, resync_s, time_sync_s}` (backend view; the board's own flag is `state.sync_stale`) |
| `restored_from_log_at` | **staff view:** `"hh:mm:ss"` (local time) of the logged state a restore reinstated in this session, else `null` |
| `restore` | `{status, origin, restore, from_log_at, logged_ms, request_id, restored_from_log_at, reason}` or `null` |
| `pending_revert` | a write-back conflict waiting to revert the board (`{"kind":"release"\|"resync","booking_id",..}`) or `null` |
| `policy_clock` | the backend's estimate of the board's policy clock `{"estimate":"14:23:40","clock_scale":20}` |

- **`sync.sync_stale` (R14)** counts the last acked `sync_policy` **or** `time_sync`, like the board (POLICY_SPEC I4; `sync_policy` is busy during loans/desk checks/OWNER_READY and only sent when the booking differs). `sync.last_any_sync_age_s` is that age; `sync.board_sync_stale` is the board's own field, which the web shows first.
- **Borrower session ids are demo labels, not authentication** (CONTRACTS v1.0.2 known limitation): `lease.session` is in every public state frame, so any holder of the shared borrower token could end another loan. The web now makes them random (96 bits, `crypto.getRandomValues`) and ignores guessable `?session=` names; a real deployment needs a per-borrow secret. Public request views (`/api/requests`, SSE) show `inject_key` codes as `"redacted"`.

### Bookings: sync, periodic messages, write-back (R14)
- The store holds booking **7** (14:00-15:00, the owner token's account, `lend_ok`) and **8** (15:00-16:00, another booker) for Z.2.11b, plus the fixture rooms' bookings (ids 3, 5, 6). `current` = the active booking with `start ≤ now < end`; `next` = the next active one.
- **`time_sync{epoch_s}` every `TIME_SYNC_S` (60) real s** once the board was synced in this session. It is the R14 freshness keep-alive and the Sound Key clock (§12.2).
- **Booking re-sync check every `RESYNC_S` (60) real s:** the backend compares the store's current + next booking with what the board *reports* (`state.booking` / `state.next_booking`). Only when they differ does it send `sync_policy` (origin `periodic:sync`), with `policy_time` = the board's current policy time (the estimate, to the second) and its current `clock_scale`, so the board keeps its clock. Never in LENT / RETURN_NOTICE / HANDOVER_CHECK / DESK_CHECK / OWNER_READY (the board would say `busy`); the next check tries again. A same-id booking keeps its per-booking flags on the board (`sim/` does that).
- **Write-back** of what the board decided: a new lease in a state frame → a loan entry under its booking; a `release` acked by the board → the booking `cancelled` (not claimed: a no-show cancel) or `released` with the end truncated to the policy time. A refused release writes nothing.
- **Conflict** (the booking changed in the store since the board was synced, or is gone, or a foreign entry overlaps the loan): the store's version stands, a `notice` (`kind:"writeback_conflict"`, `audience` = the borrower session or the owner, EN + DE text) is published, and the board is reverted:
  - booking no longer active in the store → **`release`** to the board (role owner, origin `writeback_revert:<id>`), **deferred until the loan is over** (R10: the loan finishes first; sent once the board is in BOOKED_HELD / OFFERED / OWNER_READY);
  - booking changed → a re-sync with the store's version.
  - The revert is sent once. If the board refuses it → `notice writeback_revert_failed` (staff), never re-sent automatically.

### Sound Key (§11.4 + §12.2)
- `GET /api/soundkey/{room}/chime.wav` (owner token of the **current** booking, `Authorization` header): `audio/wav`, 16 kHz mono 16-bit, **2.44 s** (2 copies + 0.2 s gap), about −12 dBFS, from `codec.make_payload(room_key, room, booking_id, epoch_s)` + `codec.render_wav`. Headers: `Cache-Control: no-store`, `X-Soundkey-Booking`, `X-Soundkey-Window`, `X-Soundkey-Valid-Until` (epoch s), `X-Soundkey-Codec` (`soundkey.py.codec`), `X-Soundkey-Dev-Key: 0|1`. Same window → the same code (its second use is `replay`, "already used"). Errors: `401`, `403 not_owner` (also for borrower/director tokens), `409 no_booking`, `503 soundkey_not_configured`.
- Web: `fetch()` with the Bearer header → `URL.createObjectURL(blob)` → `new Audio(url).play()` (keeps the token out of URLs).
- `GET /api/soundkey/{room}/current` (owner): `{"room","booking_id","window","payload_hex":"0x7bb710df","epoch_s","valid_until_epoch_s","valid_for_s","next_window_in_s","already_used","board_key","dev_key","codec","ui_hint":"valid ~1 min, single use"}`. `valid_for_s` is **31-60 s** after the fetch (the board accepts windows w−1…w+1, so a code of window w works until `(w+2)·30`); `next_window_in_s` drives the phone's 30-s countdown; `already_used` turns true when the board reports `evt key_ok` for that (booking, window).
- `GET /api/soundkey/{room}/expired.wav` (director): a code from `epoch − 75 s` (window w−2 or w−3) → `key_bad expired`.
- `POST /api/demo/inject_key` (director) → `inject_key{code32}`: `current` (valid now), `expired` (epoch − 75 s), `garbled` (bad CRC → `crc`), `wrong_booking` (same 4-bit tag, other booking id → `invalid`), `replay` (the last code the board accepted; `409 nothing_to_replay` before any `key_ok`), or an explicit `code32`. 202 `{"request_id","status","cmd_id","variant","code32","window"}`.
- `evt key_ok{booking,window}` → the backend marks (booking, window) used and keeps `last_key_window` for restore.

### Email + magic links (§11.5, §12.3, R11, R12)
- On `evt no_show_suspected{booking}` / `evt early_leave_suspected{booking}` the backend creates an email in the **demo inbox** (and SMTP only if all five `SMTP_*` are set). **At most one email per type per booking**; after **Keep** no further early-leave email for that booking.
  - no-show: *"Nobody has checked in to Z.2.11b (14:00-15:00)"* → links **I'm on my way (+10 min)** (`owner_on_way`) and **Cancel booking** (`release`, written back as `cancelled`).
  - early leave: *"Release the remaining N min of Z.2.11b?"* → links **Release** (`release`) and **Keep** (no board command; the booking stays until its end).
- Email object (`GET /api/demo/inbox`, newest first): `{"id","type","booking_id","room","to","subject","text","links":[{"action","label","path","url","used"}],"created_ms","delivery":{"inbox":true,"smtp":"not_configured|queued|sent|failed:<ExcType>"}}`.
- SSE `email` carries **only a summary** `{"id","type","booking_id","room","subject","created_ms","smtp"}` (no link tokens on the unauthenticated stream); on it, re-fetch the inbox with the owner token.
- Magic links: random token per link, **single-use, owner-scoped** (one booking, its owner account), **expire at the booking end** (policy clock) and after 6 real h. `GET` = a confirmation page with a POST form (`Cache-Control: no-store`, `Referrer-Policy: no-referrer`, `noindex`). `POST` acts as the owner for that booking and waits up to `MAGIC_WAIT_S` for the board's ack:
  - acked → "See you soon: 10 more minutes" / "Booking cancelled" / "Released";
  - R11: `owner_on_way` refused `already_lent` → "Your room is lent right now … still your booking" (info page); `release` refused `busy` → "You're checked in"; `release` refused `already_lent` → "possible after the current loan ends";
  - after the booking end → `410` "This link has expired"; a used link → `409` with the earlier outcome (a later GET shows it again); unknown → `404`; a new hero run invalidates all links;
  - the room unreachable (no bridge) → `503`, **the link stays valid** (nothing reached the room).
  - single-use **under concurrency**: the link is claimed before the command is sent (a double tap or a mail scanner racing the user sends one command; the other POST gets `409`), and released again if nothing reached the room.
  - **R11 across a reset**: if the booker checked in (key_ok / `claimed` by sound_key or owner_tap / acked `owner_arrived`) after the booking's last suspect email, and that email was created in an **earlier board session** (the restored board cannot know), `release` from it is refused by the backend itself ("You're checked in", nothing sent). In the same session the board answers `busy` as before.
  - Wording (§12.1): "no one detected in the monitored area", never "the room is empty".

### Restore after a reset (§12.4)
- While a session is synced, the backend logs the board's latest state (`claimed`, `lease{id,session,until}`, `local_hold`, `notice_remaining_s`, `lease.remaining_s`, `desk.status`, the policy-clock estimate, `last_key_window` from `key_ok`), in memory and in the event log (survives a backend restart). v1.2 review additions (POLICY_SPEC I29, accepted by sim/ and ho_core.c): `claimed_by` (from the last `claimed` evt: a weak presence claim stays weak), `hold_session` (= the lease session when a hold and a lease were both logged: such a hold was pressed during that loan) and `on_way_used` (acked `owner_on_way` / evt `grace_extended`), each sent only when known.
- **R5 across the restore**: `policy_time` is sent **to the second** (`HH:MM:SS`; an HH:MM floor rewound the new board by up to 59 policy s, and the notice/loan got that on top). `notice_until` = the sent policy_time + (logged `notice_remaining_s` − 1 s ceil − the policy time elapsed since logging), never more than `notice_s`; the loan keeps its logged `until` unless that would end later than the logged `remaining_s` allows. The periodic refresh also sends its estimate to the second; the estimate keeps sub-minute precision (anchored at the midpoint of a sync/set_clock send and its ack; frames only correct it when it leaves their minute).
- After `board_unbound` → `bound` (a fresh session) and the first CHECKING frame, **within 60 real s of bound**, the backend sends **once** `sync_policy` (origin `auto:restore`) with the store's booking, `policy_time` = its policy-clock estimate (the reset board's own clock is ignored), and `restore{...}` if the logged booking is still the current one (otherwise a plain sync). Unsynced CHECKING frames never move the backend's clock estimate.
- Ack ok → `restored_from_log_at = "hh:mm:ss"` (room view + diagnostics) and `notice restored`. Refused → `notice restore_failed`, **never re-sent automatically**; the director can `POST /api/demo/restore` (a new request; the board refuses it after 60 s with `busy`).
- Not restored (by design): the **desk baseline** (RAM only on the board: after an acked restore or post-reset sync whose logged desk had a baseline, staff get `notice desk_baseline_lost` and diagnostics `desk_baseline_lost_on_reset: true` until a new `capture_baseline`; until then the desk check is off, so a release or last-out can show FREE without it), the desk alert, eco, the board's result cache. Pending requests of the old session are `failed:board_reset`.
- **Nothing restored** (no snapshot, `AUTO_RESTORE=0`, refused, or the 60-s window passed): after `UNSYNCED_SYNC_S` the backend sends one plain `sync_policy` from the booking system (`auto:resync_after_reset`) and posts `notice resynced_after_reset` (the reason, "loans, holds and check-ins from before the restart are not on the board"). Without any policy-clock reference (a backend that never synced) it posts `notice board_unsynced` and waits for the director.

### Diagnostics (`GET /api/rooms/{room}/diagnostics`, staff / judge drawer)
`{"room","fixture":false,"computed_from":"board_frames","boot","seq","rev","state","presence","color","claimed","source","scene","infer_ms","mask_pct","sensor_age_ms","frame_id","local_hold","desk","policy_time","clock_scale","board_sync_stale","key","key_last_evt":{"type","reason","booking","window","at_ms","seq","source"},"soundkey":{"configured","dev_key","codec"},"link":{..},"sync":{..},"restore":{..},"restored_from_log_at","last_logged":{"logged_at","state","boot"},"metrics":{..}}`. Everything except `link`/`sync`/`restore` comes from board frames. A fixture room returns `{"fixture":true,"computed_from":"fixture","source":"simulator",..}`.

**Metrics additions (board `evt` frames only):** `keys_ok`, `keys_bad {reason: n}`, `claims {by: n}`, `no_show_suspected`, `early_leave_suspected`, `restored`.

### SSE additions
| event | data |
|---|---|
| `email` | email summary (no tokens) |
| `notice` | `{"id","kind","audience":{"role",..},"text_en","text_de","created_ms","data"}`; kinds `writeback_conflict`, `writeback_reverted`, `writeback_revert_failed`, `restored`, `restore_failed`, `email_skipped` |
| `bookings` | `{"room","generation","bookings":[public entries]}` after a store change |

---
## Bridge WebSocket `/ws/bridge` (CONTRACTS §6, matches `bridge\README.md`)
- `ws://127.0.0.1:8000/ws/bridge` with `Authorization: Bearer <BRIDGE_TOKEN>` (what bridge 1.2.1 sends; `?token=<BRIDGE_TOKEN>` is still accepted for older bridges, but then the access log prints it). A wrong or missing token → the handshake is refused (close 1008 before accept, so the client sees HTTP 403). A second bridge connection replaces the first.
- Up: `{"dir":"up","rx_ts":ms,"frame":{board frame}}` → state/ack/evt handling. `{"dir":"up","bridge":...}` → status. `{"dir":"up","diag":"# ..."}` → event log only. Anything else is ignored (non-JSON, unknown status, `v` ≠ 1, a state for another room, a malformed boot).
- Down: `{"dir":"down","frame":{"v":1,"kind":"cmd","room":"Z.2.11b","boot":..,"id":..,"expect_rev":..,"action":..,"role":..,<params flat>}}`, compact JSON, ≤ 768 bytes incl. `\n`.
- `board_unbound`, `evt boot`, an unbound state frame, or a state/evt with a different bound boot → every open request is `failed:board_reset`, and the session state is cleared. A repeated `bound` for the current boot (the bridge's snapshot) changes nothing except one probe.

---
## Tests
```powershell
.\.venv\Scripts\python -m pytest backend -q
```
- v1.0 suites (74 tests, kept): `test_pipeline.py` (ids, expect_rev, pending → ack, timeouts, retry, T16 reset, fixtures), `test_tokens_roles.py` (the role table end to end for every action × role, tokens, demo-token locality, param shapes), `test_sse.py` (framing, replay, real uvicorn + websockets + CORS), `test_metrics.py` (hero 20/1/0).
  - **4 assertions were updated to the v1.2 contract** (not weakened): the hero `sync_policy` now carries `booking.id`, `next_booking`, `epoch_s` and the §11.1 policy fields; the hand-copied role table gained `owner_on_way`, `inject_key`, `reset_scenario`, `time_sync` and staff for `capture_baseline` (§12.7); `VALID_PARAMS.sync_policy` has `booking.id`; the bad `set_source_mode` example is now an unknown source (v1.0.2 lets a board image use its native `camera_live_optical`).
- `test_v12_core.py` (18): v1.0.2 `evt boot` resets frame tracking (300 unbound frames, RESET, seq 2 shown); a `rev_mismatch` is never re-sent; the web app at `/` with `/api` + `/ws` intact and JSON 404s; the v1.2 `sync_policy` shape (+ the 768-byte worst case with `restore`); store current/next; the policy-clock estimate; the §11.2 colour fallback; `time_sync` every interval, a re-sync only when the store differs (keeping the board's clock), none in busy states; `reset_scenario` stops the periodic messages; hero with `reset:true`; the new actions; ownership (`not_owner` in booking 8); own-session scoping; diagnostics + metrics from board frames only.
- `test_v12_soundkey.py` (10): the payload against an independent write-out of §11.4; the WAV (2.44 s, −12 dBFS) decoded by an independent test-side Goertzel decoder (pad bit 0); host verify results; the shared `soundkey.py.codec` agrees; chime ownership / tokens / `?token=`; no booking / no key; the env key never echoed; `/current` + `already_used` after `key_ok`; `expired.wav`; every `inject_key` variant.
- `test_v12_email.py` (18): one email per type per booking (R12), SSE summary without tokens, inbox auth; GET = form only, POST acts once (single use); cancel → store `cancelled`; R11 pages (`already_lent`, `busy`); Keep (no board command, no more early-leave mail); expiry at the booking end; reset invalidates; unreachable room keeps the link valid; SMTP never used unless all five settings are set, STARTTLS before login when configured.
- `test_v12_bookings.py` (9): public listing without owner identity; loan write-back (idempotent); release write-back (end truncated) only after the board's ack; refused release writes nothing; loan conflict → notice + `release` deferred until the loan ends; a refused revert is not re-sent; a moved booking → re-sync with the store's version; the cancel endpoint.
- `test_v12_restore.py` (8): auto-restore after reset with `claimed`, `lease`, `local_hold`, `notice_until`, `last_key_window`; `restored_from_log_at` only after the ack; once per session; refused → not re-sent, the director's explicit restore works; nothing to restore without a synced session; no auto-restore after the 60-s window; booking over → plain sync; the snapshot survives a backend restart (event log); `reset_scenario` clears it.

**Results as run (Sat 28 Nov 2026 ~00:05, Windows 11, Python 3.12, `.venv`):** `137 passed` (pytest, ~27 s).

**Integration smoke, real `sim.server` (v1.2) + real `bridge\serial_bridge.py --tcp` + uvicorn** (scratch script, ports 7311/7312/8871): **18/18 PASS**: web app at `/`; bind; hero `sync_policy` acked → BOOKED_HELD yellow, booking 7, next 8; `no_show_suspected` → 1 email; magic GET form, POST `owner_on_way` acked, single use; `chime.wav` played into the sim's mic → `key_ok` → claimed, red; `/current` `already_used`; the same chime again → `replay`; `inject_key expired` → `expired`; diagnostics; periodic `time_sync` acked; sim RESET → auto-restore acked → claimed again + `restored_from_log_at`; metrics from board evts. 0 refused acks in the bridge TX/RX log.

**`sim\run_e2e.py`** (owned by sim/, written for v1.0) against this backend: **17/17 PASS with `AUTO_RESTORE=0`**. With the v1.2 default it is 14/17: in S14 the backend's auto-restore (§12.4) already restored the loan, so the script's v1.0-style director re-sync gets `busy` (LENT), and S15/S16 are skipped. That step needs the v1.2 expectation (restored lease) in `sim/`.

Not tested here: the real board (COM4/KitProg3), real SMTP delivery, and a deployment behind a TLS proxy.

---
## Contract questions (what is built is the most conservative reading; please confirm or bump CONTRACTS)
1. **Ids for a session the backend did not see start.** "Ordinary ids start at 2 for each bound session" can only be honoured for sessions the backend saw being bound. After a backend restart with the board still bound, the board's high-water mark is unknown. The backend continues from its per-boot SQLite counter, or else from a clock-based floor (~2.3·10⁷ today, uint32-safe). *Proposal (also bridge Q2):* add `"hw_id"` (the board's high-water mark) to the `state` frame, so an adopting backend continues exactly at `hw_id + 1`.
2. **Same id, different command:** settled by v1.0.2 (the cached ack is resent, even with a different body). The backend never re-uses an id within a session (item 1), so this only matters after a lost counter.
3. **Retry after a timeout is effectively a status query.** The timeout's `query_state` takes a new, higher id (§6). So a retry of a command the board never received always comes back `stale_id`, which means it was not executed. It is never executed late. That's safe, but it means "retry" cannot re-deliver a dropped command: the user must send a new request (new id, current `expect_rev`). Confirm this is intended, or exempt `query_state` from the id checks (bridge Q1), so the timeout probe does not raise the high-water mark.
4. **`expect_rev` on `say`/`query_state`:** the latest rev, or `0` before the first state frame of a session (e.g. the probe sent right after `bound`). The board ignores it for these two (§4b step 4). Confirm that any value is fine.
5. **Role of backend-internal probes:** `query_state` is "any role", and the backend uses `staff`. Confirm.
6. **SSE extras:** the `request` event (request status) is not in §7's `state|ack|evt|bridge` list, and the backend-generated `bridge` values `ws_open` / `disconnected` are not in §6's list. Both were added so the web can show "Requesting…" / "no bridge" honestly. Confirm.
7. **`GET /api/demo/tokens`:** §7 says "director only, local". Built as **localhost only, no token** (the web needs it to bootstrap its tokens, and a director token is one of its outputs). Proxy-forwarded requests are refused.
8. **`eco_after_s`:** §5 lists it as a policy constant, but `policy{}` (§4b + §11.1) has no such field. The backend sends the §4b five + the §11.1 `soon_s`, `on_way_s`, `early_leave_s` (and accepts `vacancy_s` from a director, R3). Add `eco_after_s` to the contract or drop it from §5?
9. **`obs_window_s`:** §5 says "≥ 5 valid inferences spanning ≥ 3 real seconds". The backend sends `obs_window_s: 3` (the seconds part). The "≥ 5 inferences" count stays in the firmware/sim. Confirm.
10. **request_id vs cmd_id:** §7's example reuses 42 for both. The backend keeps them apart (request ids from 100001, persisted across restarts with the event log; cmd ids per session from 2), so no client can confuse them. See "Notes for web/" item 1.
11. **Role tokens:** §7 does not say whether they are stable. They are random per run unless set in `backend\.env` (recommended for the demo).
12. **Bridge token in the query string** (bridge Q11): the backend also accepts `Authorization: Bearer`, so the bridge could switch without a contract change.
13. **Fixtures are static** (they don't tick). §7 says "simulated by the backend". Is static enough, given that they are always labelled as fixtures?

### v1.2 questions (built as described; please confirm or bump CONTRACTS)
14. **Sound Key validity after a fetch.** §12.2 says a fetched code works "60-90 s depending on when in the window it was fetched". With the current window's code served and windows w−1…w+1 accepted, it works until `(w+2)·30`, i.e. **31-60 s after the fetch** (90 s is the whole acceptance span). Serving the w+1 code would give 60-90 s but spend the +1 clock-skew margin. Built: the current window (`valid_for_s` reports 31-60), and the UI text "valid ~1 min" fits both.
15. **The 60-s refresh.** R14 says "sync_policy refresh ≥ every 60 real s"; `sim/` counts `time_sync` as freshness too and requires `policy_time` on every `sync_policy` (which re-anchors its clock). Built: `time_sync` every 60 s (freshness + Sound Key clock), and a full `sync_policy` (board's current policy time, floored to the minute) only when the store's current/next booking differs from what the board reports. Confirm that `time_sync` refreshes R14 freshness on the firmware too.
16. **`time_sync` and rev.** Built as non-mutating (no rev check, like `say`), matching `sim/` (I3). It should not bump `rev` either.
17. **`restore` fields.** The backend sends exactly the §12.4 five. `sim/` also accepts `claimed_by` and `hold_session`; the backend does not send them (the firmware may not know them).
18. **Release vs cancel in the store.** A board-acked `release` is written back as `cancelled` when the booking was not claimed (the no-show "Cancel booking") and `released` with a truncated end otherwise. The magic "Cancel booking" link always means cancelled.
19. **Ownership.** Demo: one owner token = one account (`OWNER_ACCOUNT`, owns booking 7). Owner actions on a booking the store does not know → `403 not_owner` (conservative). Frames without a booking id (v1.0 firmware) skip the check.
20. **Magic-link expiry** uses the policy clock (the booking end on the demo clock) plus a 6-real-h cap. A link opened while the backend has no policy clock (no synced board) is not considered expired.
