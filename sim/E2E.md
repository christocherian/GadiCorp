# E2E: the whole host stack against the board simulator   (owner: Claude)

What runs here is the **real** `bridge\serial_bridge.py` and the **real** `backend` (uvicorn), talking to `sim.server` exactly as they will talk to the E84 on COM4:

```
sim.server :7001 (NDJSON = COM4 stand-in)  <-TCP->  bridge --tcp  <-WS->  backend :8000  <-HTTP+SSE->  phones / director / this script
sim.server :7002 (room + hardware control: webcam scene, desk, BTN1/BTN2, pot, reset)
```

Every board frame is `"source":"simulator"`. This proves the host stack and the protocol (CONTRACTS **v1.2**: §4a/§4b/§6/§7, T1–T25 through the full stack, the §11 Sound Key / colours / email / restore and the §12 rules R1–R14). It proves nothing about the board itself (mask hook, desk-diff optics, PDM capture, renderer, speaker). Those are the Slot 1/2 gates.

## 1. Automated: `sim\run_e2e.py` (v1.2, 26 steps; Sat 28 Nov ~02:00, integrator)
```powershell
cd C:\Users\chris\Desktop\hackathon
.\.venv\Scripts\python -m pip install -r sim\requirements.txt -r backend\requirements.txt -r bridge\requirements-dev.txt   # once
.\.venv\Scripts\python -m sim.run_e2e                                   # default ports 7001 / 7002 / 8000
.\.venv\Scripts\python -m sim.run_e2e --sim-port 7601 --ctl-port 7602 --api-port 8601 --trace py.json
# the same 26 steps with the C policy core (firmware ho_core.c via a DLL) as the board:
.\.venv\Scripts\python firmware\tests\run_e2e_c.py --sim-port 7621 --ctl-port 7622 --api-port 8621 --trace c.json
.\.venv\Scripts\python -m sim.run_e2e --compare py.json c.json         # C <-> Python parity
```
- It refuses to start (S01 FAIL, nothing touched) if anything already listens on the three ports.
- It starts the sim, the backend and the bridge. Backend env for the run: a random `BRIDGE_TOKEN`, four fixed role tokens, a fresh event DB, **a random 32-byte `SOUNDKEY_ROOM_KEY_HEX` shared with the sim (never printed or written)**, `TIME_SYNC_S=30` (default 60, so the periodic `time_sync` is exercised inside the run), `AUTO_RESTORE=1`, all `SMTP_*` empty (demo inbox only, no email leaves the laptop), `--no-access-log` (the bridge token is in the WS URL).
- It drives everything **only through the backend API** (phones, director, demo inbox, magic links) plus the sim control port for what the room, the buttons and the mic do. It never writes to the board port.
- Each check compares against what the board actually sent (acks/evts/states on SSE, the backend's request records, the bridge log's `TX` lines). **Every intent is sent exactly once**; a refusal (also `rev_mismatch`) fails its check and is never re-sent.
- The chimes are the backend's own `chime.wav` / `expired.wav` (2.44 s, 16 kHz), saved to the log dir and played into the sim's mic 1 with `{"audio_wav":path}` (decoded by `soundkey/py/codec.decode_pcm`; muted while the board's own clip plays + 300 ms).
- **Test-only sim control `{"advance_real_ms":N}`** (new): the board's monotonic clock skips N ms (the camera delivers the frames of that span). S23 uses it for "no sync for > 5 real min" instead of waiting 5 minutes.
- `--trace F` writes every request verdict, each step's end state and its board-evt signatures as JSON; `--compare A B` diffs two traces (used for the C ↔ Python parity).
- Logs: `%TEMP%\handover_e2e\<timestamp>\` (or `--log-dir`): `sim.out.txt`, `backend-*.out.txt`, `bridge-N.out.txt`, `bridge-logs-N\bridge-*.log`, `sse.jsonl` (the whole SSE stream), `events.db`, the chime WAVs. Runtime ≈ 170 s (S17 waits 30 real s for the 600-policy-s early leave at ×20; S24 waits ≈ 60 s so that no earlier bad key is inside the 60-s attempt window).

| step | what is verified |
|---|---|
| S01 | the three ports are free |
| S02 | sim, backend, bridge up; the SSE client connects before the bridge |
| S03 | **binding exactly once**: one `bind_session` TX, one ack id 1, one `evt bound`, a 32-hex nonce, `board_unbound` → `bound`; the backend's probe `query_state` is **id 2** |
| S04 | `/api/rooms`: Z.2.11b `fixture:false`, bound, live CHECKING **grey**; 5 fixtures `fixture:true`; 1 Hz heartbeat |
| S05 | **(h) `GET /`** = the web app (text/html, `Cache-Control: no-cache`) and its `app.js` / `styles.css` with JS/CSS MIME; an unknown `/api/...` = JSON 404; **judge diagnostics** `/api/rooms/Z.2.11b/diagnostics` = the board's own frame_id / infer_ms / mask_pct / sensor_age_ms / boot / seq / rev / source / key, Sound Key configured with a non-dev key; a fixture's diagnostics say fixture |
| S06 | hero 14:00 ×20 → BOOKED_HELD **yellow**, booking id 7 + next booking 8; **(c) `evt no_show_suspected` → SSE `email` summary without link tokens → a demo-inbox email with [on my way] [Cancel], smtp `not_configured`**; the inbox is refused for a borrower token; baseline; 14:13 → OFFERED **purple** (R3 vacancy) |
| S07 | BTN1 → BOOKED_HELD hold **red**, `offer_closed`; the hold survives presence none |
| S08 | director checkout → OFFERED again |
| S09 | pot → dial 20 → borrow (no duration) → LENT **red**, lease L1, 20 min |
| S10 | second borrow `already_lent`; T14 `sync_policy` in LENT `busy`; R10 `release` in LENT `already_lent` |
| S11 | **(b)** clock ×1; person present; `chime.wav` refused for a borrower (403) / no token (401); **the owner's chime (2.44 s, booking 7, window w) → mic → `key_ok{window w}` → `claimed{sound_key}` → `return_notice{notice_for:loan, by:sound_key}` → clip `key_handback` → RETURN_NOTICE with the full 300 s while presence=person, red**; the identical 2nd copy is ignored; `/current` says already used; diagnostics key.last ok |
| S12 | **(b) the same chime again → `key_bad replay`** (rev +1, no state change); `expired.wav` refused for the owner (403); **the director's `expired.wav` (now − 75 s) → `key_bad expired`** |
| S13 | borrower_left (still RN while the person is there) → absence + umbrella → **DESK_CHECK coral** + `check_desk_window` |
| S14 | umbrella collected → **auto-resolve `desk_resolved{by:diff}` + `desk_clear`** → OWNER_READY **red** (claimed); metrics from board frames: 20 min, 1 desk check, 0 conflicts, keys_ok 1, keys_bad {replay 1, expired 1}, claims {sound_key 1}, no_show 1 |
| S15 | **R11**: the no-show email's [Cancel booking] after the key check-in: GET = confirmation page, no request, rev unchanged; POST → board `busy` → "You're checked in"; a 2nd POST → 409 "already used" |
| S16 | SSE delivered state/ack/evt/request/bridge/email; every request pending → final, each verdict backed by the board's own ack; seq strictly increasing |
| S17 | **(d) left early (×20)**: the booker sits down, leaves a bag, leaves → **DESK_CHECK coral** (last-out: the desk check first) → **BTN2 = `desk_resolved{by:manual}`** → OWNER_READY → 600 policy s → `evt early_leave_suspected` (after the desk check) → email "Release the remaining … min" [Release] [Keep] → **GET inert** → **POST → `release` acked → FREE green** (fresh absence + clear desk), `evt free`; store: booking 7 `released` 14:00–14:26; R12: exactly one no-show + one early-leave email |
| S18 | **(c) no-show cancel** (hero reset 14:00): yellow; a link from before the reset → 404; the new no-show email → **GET inert** → a jacket on the desk + the camera blinded → presence unknown, still **yellow** → **POST [Cancel] → acked → CHECKING grey** (R10: unknown is never green) → camera back, room empty → **DESK_CHECK coral** first → desk clear → `desk_resolved{by:diff}` → **FREE green**; no FREE frame before; store: booking 7 `cancelled` |
| S19 | **(f) reset mid-loan**: hero reset 14:13 → OFFERED → borrow L2 → ×1 → person → the owner's chime → `key_ok` → RETURN_NOTICE claimed → BTN1 hold (notice + lease kept) → the backend logged it → `uart stall` + a director `checkout` queued → **reset** → `board_unbound` → request `failed:board_reset` (retry → 409, never acked) → new nonce (bind TX total 2) → CHECKING grey → probe id 2 → **exactly one `auto:restore` sync_policy, acked within 60 s of bound, carrying `claimed:true`, lease L2 s-lea, `local_hold:true`, `notice_until`, `last_key_window` = the chime's window** → `evt restored{lease L2, claimed, hold}` → RETURN_NOTICE L2, hold, claimed, red; **R5 across the restore: the restored notice is not longer than the logged one**; `restored_from_log_at` in diagnostics; **the old chime played again → `key_bad replay`** (restore floor); metrics loans_interrupted 1, restored 1 |
| S20 | bridge-only restart: 503 `bridge_not_connected` while down; `bound adopted:true`, 0 `bind_session` lines, no new ack id 1 / `bound` / `boot`; the adopt probe and the next id continue; this session's ids are contiguous (no reuse, no gap) |
| S21 | backend restart: `id_origin:"stored"`, probe accepted (no `stale_id`), role tokens survive, SSE reconnects, the board kept RETURN_NOTICE L2 |
| S22 | set_clock past the notice end with the hold → **`handover_check{cause:notice_expired}` → HANDOVER_CHECK amber** (a timer never frees the room) → `resolve_handover owner_takes_over` → `manual_resolution` → OWNER_READY |
| S23 | **(g) R14**: hero reset 14:00 ×1 → **skip the board clock 301 s** → frame `sync_stale:true` + `key.clock_stale:true`, still **yellow**; diagnostics `board_sync_stale:true`; 14:13 ×20 (grace + vacancy over, room empty) → **no OFFERED frame for 6 s**, borrow `not_offered`, a valid code → `key_bad clock_stale`; **the backend's periodic `time_sync` (acked)** → `sync_stale:false` → OFFERED purple |
| S24 | **(b) 5 bad keys** (crc, invalid, crc, invalid, expired via `inject_key`, `source:injected_observation`) within 60 real s → **a valid code → `key_bad cooldown`**, frame `key.cooldown_s` 60, no claim, no `key_ok` |
| S25 | **(e) audit**: the `color` of every bound state frame (≈ 220) equals an independent §11.2 derivation from the frame's own fields, 0 mismatches, and **all 7 colours appeared**; every request settled (only the queued one failed, `board_reset`); every verdict is the board's own ack; the periodic `time_sync`s were acked; 0 `rev_mismatch` |
| S26 | every process stopped, no listener left on the three ports |

`{"uart":"stall"}` / `{"uart":"resume"}` (T16) and `{"advance_real_ms":N}` (R14) are sim-only control lines. Booking id 7 is re-used by every demo-day reset, and the board keeps its Sound Key replay ring and the restore floor across `reset_scenario` (by design), so S24 waits until an expired code's window is above that floor (a real booking system never re-uses ids).

## 2. Manual: the same stack in PowerShell terminals
**Historical (v1.0.1, Fri 27 Nov ~20:50).** Under v1.2 the same commands still work with three differences: OFFERED appears about 6 s after the 14:13 clock jump (R3 vacancy_s), `sync_policy` in OWNER_READY answers `busy` (use `POST /api/demo/scenario` with `"reset":true`), and the backend needs `SOUNDKEY_ROOM_KEY_HEX` (or `SOUNDKEY_DEV=1`) for the chime. The automated run in section 1 is the v1.2 reference. These exact commands were run on this laptop on Fri 27 Nov ~20:50. Terminals 1–3 were started with `Start-Process` and `sim.server --no-console`. Terminal 5 was pasted as one script, with ~1 s waits between steps. The output below is from that run.

**Terminal 1, board simulator** (interactive console: `help`, `b1`, `p`, `n`, `desk window`, `clear`, `reset`, `stall`, `resume`, `quit`):
```powershell
cd C:\Users\chris\Desktop\hackathon
.\.venv\Scripts\python -m sim.server
```
**Terminal 2, backend** on :8000 (`backend\data\events.db` is the default event log):
```powershell
cd C:\Users\chris\Desktop\hackathon
$env:BRIDGE_TOKEN = 'local-dev-bridge-token-0123456789'
.\.venv\Scripts\python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000 --timeout-graceful-shutdown 2
```
**Terminal 3, bridge** (look for `board is UNBOUND ... sending bind_session once`, then `board BOUND boot=... (bound with our nonce)`):
```powershell
cd C:\Users\chris\Desktop\hackathon
$env:BRIDGE_TOKEN = 'local-dev-bridge-token-0123456789'
.\.venv\Scripts\python bridge\serial_bridge.py --tcp 127.0.0.1:7001 --backend "ws://127.0.0.1:8000/ws/bridge?token=$env:BRIDGE_TOKEN"
```
**Terminal 4, watch SSE** (optional): `curl.exe -N http://127.0.0.1:8000/api/events`

**Terminal 5, drive it** (paste the helpers once):
```powershell
$B = 'http://127.0.0.1:8000'
$T = (Invoke-RestMethod "$B/api/demo/tokens").tokens          # localhost only; random per backend run unless set in backend\.env
function Send-Ctl([string]$line) {                              # the room + hardware (sim control port 7002)
  $c = New-Object Net.Sockets.TcpClient('127.0.0.1', 7002); $s = $c.GetStream()
  $w = New-Object IO.StreamWriter($s); $w.AutoFlush = $true; $r = New-Object IO.StreamReader($s)
  $w.WriteLine($line); $reply = $r.ReadLine(); $c.Close(); $reply
}
function Send-Action([string]$action, [hashtable]$params, [string]$role) {   # a phone / the director
  $body = @{action = $action; params = $params; token = $T.$role} | ConvertTo-Json -Depth 5
  $r = Invoke-RestMethod -Method Post "$B/api/rooms/Z.2.11b/actions" -ContentType 'application/json' -Body $body
  Start-Sleep -Milliseconds 400
  $q = Invoke-RestMethod "$B/api/requests/$($r.request_id)"
  "request $($q.request_id) cmd_id $($q.cmd_id) $($q.action) as $role -> $($q.status):$($q.reason)"
}
function Get-Board {
  $s = (Invoke-RestMethod "$B/api/rooms/Z.2.11b").state
  "board: $($s.state) presence=$($s.presence) hold=$($s.local_hold) $($s.policy_time) x$($s.clock_scale) dial=$($s.dial_min) lease=$($s.lease.id) notice=$($s.notice_remaining_s) desk=$($s.desk.zone)/$($s.desk.status) rev=$($s.rev) boot=$($s.boot.Substring(0,8))"
}
```
PLAN §2 flow. The policy clock runs ×20, so a 20-min loan lasts 60 real seconds and the 300 s notice lasts 15 real seconds. **Paste the "owner arrives" and "borrower leaves" blocks back to back.** If you are slower, the board correctly goes to HANDOVER_CHECK (T13).
```powershell
$rooms = Invoke-RestMethod "$B/api/rooms"
$rooms | Select-Object room, fixture, @{n='state';e={$_.state.state}}, @{n='bound';e={$_.link.bound}} | Format-Table
# empty, clean desk -> hero sync -> baseline -> 14:13 -> OFFERED
Send-Ctl '{"obs":"none"}'; Send-Ctl '{"desk":"clear"}'
$h = Invoke-RestMethod -Method Post "$B/api/demo/scenario" -ContentType 'application/json' -Body (@{name='hero'; token=$T.director} | ConvertTo-Json)
"hero: request $($h.request_id) cmd_id $($h.cmd_id) $($h.status)"
Start-Sleep 1
Send-Action 'capture_baseline' @{confirmed_clean = $true} 'director'      # not_fresh -> wait 3 s, run again
$c = Invoke-RestMethod -Method Post "$B/api/demo/clock" -ContentType 'application/json' -Body (@{policy_time='14:13'; clock_scale=20; token=$T.director} | ConvertTo-Json)
"clock: request $($c.request_id) cmd_id $($c.cmd_id) $($c.status)"
Start-Sleep 1; Get-Board
# BTN1 veto -> director checkout
Send-Ctl '{"hw":"btn1"}'; Start-Sleep -Milliseconds 300; Get-Board
Send-Action 'checkout' @{} 'director'; Get-Board
# dial 20 -> borrow -> second borrow refused
Send-Ctl '{"hw":"pot","min":20}'
Send-Action 'borrow' @{session = 's-mira'} 'borrower'
Send-Action 'borrow' @{session = 's-jonas'} 'borrower'
Get-Board
# owner arrives with a person present (full notice)
Send-Ctl '{"obs":"person"}'; Start-Sleep 1.5; Send-Ctl '{"desk":"changed","zone":"window"}'
Send-Action 'owner_arrived' @{} 'owner'; Get-Board
# borrower leaves, umbrella stays -> DESK_CHECK -> resolve -> OWNER_READY
Send-Action 'borrower_left' @{session = 's-mira'} 'borrower'
Send-Ctl '{"obs":"none"}'; Start-Sleep 4.5; Get-Board
Send-Action 'resolve_desk' @{} 'owner'; Get-Board
$m = Invoke-RestMethod "$B/api/metrics"; "metrics: $($m.reclaimed_min) min reclaimed, $($m.desk_checks_resolved) desk check resolved, $($m.conflicts) conflicts"
```
Real output of that block (the rooms table and the sim's `{"ok":true,"camera":{...}}` replies to `obs`/`desk` are left out):
```
hero: request 100002 cmd_id 3 pending
request 100003 cmd_id 4 capture_baseline as director -> acked:accepted
clock: request 100004 cmd_id 5 pending
board: OFFERED presence=none hold=False 14:13 x20 dial=20 lease= notice=0 desk=none/clear rev=3 boot=3b384c46
{"ok":true,"hw":"btn1","dial_min":20}
board: BOOKED_HELD presence=none hold=True 14:13 x20 dial=20 lease= notice=0 desk=none/clear rev=4 boot=3b384c46
request 100005 cmd_id 6 checkout as director -> acked:accepted
board: OFFERED presence=none hold=False 14:13 x20 dial=20 lease= notice=0 desk=none/clear rev=5 boot=3b384c46
{"ok":true,"hw":"pot","dial_min":20}
request 100006 cmd_id 7 borrow as borrower -> acked:accepted
request 100007 cmd_id 8 borrow as borrower -> refused:already_lent
board: LENT presence=none hold=False 14:13 x20 dial=20 lease=L1 notice=0 desk=none/clear rev=6 boot=3b384c46
request 100008 cmd_id 9 owner_arrived as owner -> acked:accepted
board: RETURN_NOTICE presence=person hold=False 14:14 x20 dial=20 lease=L1 notice=300 desk=none/clear rev=7 boot=3b384c46
request 100009 cmd_id 10 borrower_left as borrower -> acked:accepted
board: DESK_CHECK presence=none hold=False 14:15 x20 dial=20 lease= notice=0 desk=window/changed rev=9 boot=3b384c46
request 100010 cmd_id 11 resolve_desk as owner -> acked:accepted
board: OWNER_READY presence=none hold=False 14:16 x20 dial=20 lease= notice=0 desk=window/resolved rev=10 boot=3b384c46
metrics: 20 min reclaimed, 1 desk check resolved, 0 conflicts
```
Reset mid-loan (T16), then re-sync:
```powershell
Send-Ctl '{"desk":"clear"}' | Out-Null
$h = Invoke-RestMethod -Method Post "$B/api/demo/scenario" -ContentType 'application/json' -Body (@{name='hero'; policy_time='14:13'; token=$T.director} | ConvertTo-Json)
Start-Sleep 1; Get-Board
Send-Action 'borrow' @{session = 's-lea'} 'borrower'; Get-Board
Send-Ctl '{"uart":"stall"}'                                   # the next command waits in the board RX
$q = Invoke-RestMethod -Method Post "$B/api/rooms/Z.2.11b/actions" -ContentType 'application/json' -Body (@{action='still_here'; params=@{}; token=$T.borrower} | ConvertTo-Json)
Start-Sleep -Milliseconds 500; "queued: " + (Invoke-RestMethod "$B/api/requests/$($q.request_id)").status
Send-Ctl '{"reset":true}'; Start-Sleep 2
$f = Invoke-RestMethod "$B/api/requests/$($q.request_id)"; "after reset: $($f.status):$($f.reason)"
$l = (Invoke-RestMethod "$B/api/health").link; "link: bound=$($l.bound) boot=$($l.boot) next_cmd_id=$($l.next_cmd_id) id_origin=$($l.id_origin)"
Get-Board
try { Invoke-RestMethod -Method Post "$B/api/requests/$($q.request_id)/retry" -ContentType 'application/json' -Body (@{token=$T.borrower} | ConvertTo-Json) } catch { "retry: HTTP $($_.Exception.Response.StatusCode.value__) $($_.ErrorDetails.Message)" }
$h = Invoke-RestMethod -Method Post "$B/api/demo/scenario" -ContentType 'application/json' -Body (@{name='hero'; policy_time='14:13'; token=$T.director} | ConvertTo-Json)
Start-Sleep 1; "re-sync: " + (Invoke-RestMethod "$B/api/requests/$($h.request_id)").status; Get-Board
```
```
board: OFFERED presence=none hold=False 14:13 x20 dial=20 lease= notice=0 desk=window/resolved rev=11 boot=3b384c46
request 100012 cmd_id 13 borrow as borrower -> acked:accepted
board: LENT presence=none hold=False 14:13 x20 dial=20 lease=L2 notice=0 desk=window/resolved rev=12 boot=3b384c46
{"ok":true,"uart":{"stalled":true,"held":0,"dropped_on_reset":0}}
queued: pending
{"ok":true,"reset":true,"boots":2}
after reset: failed:board_reset
link: bound=True boot=ada8dd41e3abb573a7bd77db2ce4ff41 next_cmd_id=3 id_origin=fresh
board: CHECKING presence=none hold=False 00:00 x1 dial=20 lease= notice=0 desk=none/no_baseline rev=0 boot=ada8dd41
retry: HTTP 409 {"error":"not_retryable","detail":"status is failed:board_reset"}
re-sync: acked
board: OFFERED presence=none hold=False 14:13 x20 dial=20 lease= notice=0 desk=none/no_baseline rev=2 boot=ada8dd41
```
Bridge-only restart: press Ctrl+C in terminal 3 and run the same bridge command again. (For the verification run, the bridge process was killed and started again.) The bridge prints `board BOUND boot=... (adopted from the board heartbeat (no rebind))`. Then:
```powershell
(Invoke-RestMethod "$B/api/requests?limit=2") | ForEach-Object { "request $($_.request_id) cmd_id $($_.cmd_id) $($_.action) origin=$($_.origin) -> $($_.status):$($_.reason)" }
```
```
request 100016 cmd_id 4 query_state origin=bridge:bound -> acked:accepted
request 100015 cmd_id 3 sync_policy origin=demo:hero -> acked:accepted
```
**Stop:** Ctrl+C in terminals 2–4, `quit` (or Ctrl+C) in terminal 1. Check that nothing is left:
```powershell
Get-NetTCPConnection -State Listen -LocalPort 7001,7002,8000 -ErrorAction SilentlyContinue   # prints nothing
```
PowerShell 5.1 notes: wrap array results in parentheses before piping (`(Invoke-RestMethod ...) | ForEach-Object`), or `Select-Object` sees one array object. An HTTP 4xx from `Invoke-RestMethod` is an exception; use `try/catch` as above to read the body.

## 3. Real output of `run_e2e.py`
### 3a. v1.2 integration run (Sat 28 Nov 2026 ~02:00–02:10, integrator; Windows 11, Python 3.12.10, `.venv`)
Both runs were started at the same time on separate ports, against the bridge + backend + web on disk at that moment (after the integrator's fixes in §5). Exit code 0 for both. `%SCRATCH%` = the session scratchpad directory (logs, SSE capture, event DB, chime WAVs). The console printed `§` as U+FFFD; restored here.

**Python reference policy (`sim/policy.py`) as the board:**
`.\.venv\Scripts\python -m sim.run_e2e --sim-port 7601 --ctl-port 7602 --api-port 8601 --log-dir %SCRATCH%\e2e_pyF --trace %SCRATCH%\e2e_pyF.trace.json`

<details><summary>full output (361 lines)</summary>

```
# HANDOVER e2e: sim :7601/:7602 + backend :8601 + bridge --tcp
# python C:\Users\chris\Desktop\hackathon\.venv\Scripts\python.exe
# logs   %SCRATCH%\e2e_pyF
# every board frame here is source=simulator; no E84 hardware is involved

== S01 ports free
    ok   127.0.0.1:7601 is free (nothing else listening)
    ok   127.0.0.1:7602 is free (nothing else listening)
    ok   127.0.0.1:8601 is free (nothing else listening)
PASS S01 ports free  (3 checks, 1.0 s)

== S02 start sim + backend + bridge
    ok   sim.server up: board :7601, control :7602 (Sound Key room key: random per run via env, not printed)
    ok   backend up on :8601 (BRIDGE_TOKEN + fixed role tokens via env, TIME_SYNC_S=30, SMTP off, --no-access-log)
    ok   SSE client connected to /api/events before the bridge starts
    ok   bridge started: --tcp sim -> --backend ws://.../ws/bridge?token=***
PASS S02 start sim + backend + bridge  (4 checks, 2.2 s)

== S03 binding happens exactly once (+ backend probe id 2)
    ok   board bound to a fresh 128-bit nonce boot=7cc1e7a0... (32 hex)
    ok   backend saw the session start: id_origin=fresh
    ok   backend answered 'bound' with query_state id=2 -> acked (ordinary ids start at 2)
    ok   bridge log: bind_session written to the board exactly once (1 TX line)
    ok   board acked id 1 (bind_session) exactly once: 1 ack(s), reason accepted
    ok   board evt 'bound' x1
    ok   SSE bridge: board_unbound -> bound (not adopted)
PASS S03 binding happens exactly once (+ backend probe id 2)  (7 checks, 3.9 s)

== S04 /api/rooms: Z.2.11b bound + live state, fixtures labelled
    ok   /api/rooms[0] is Z.2.11b (instrumented, fixture=false)
    ok   link: bound, boot=7cc1e7a0..., stale=False, state_age_ms=516
    ok   live state: CHECKING (not synced yet), source=simulator, seq=12, rev=0
    ok   colour CHECKING -> grey (expected grey, CHECKING is never green)
    ok   5 fixture rooms, all fixture=true: Z.3.04a, Smart Box 1, Smart Box 2, Smart Box 3, Smart Box 4
    ok   1 Hz heartbeat reaches the backend: seq 12 -> 13 in 1.3 s
PASS S04 /api/rooms: Z.2.11b bound + live state, fixtures labelled  (6 checks, 1.3 s)

== S05 web app at / + judge diagnostics endpoint
    ok   GET / -> HTTP 200 text/html; charset=utf-8: the web app (index.html, 29585 bytes)
    ok   GET / Cache-Control: no-cache (phones revalidate, never a stale app)
    ok   index.html references ['styles.css?v=1.2.3', 'app.js?v=1.2.3']
    ok   GET /styles.css?v=1.2.3 -> HTTP 200 text/css; charset=utf-8
    ok   GET /app.js?v=1.2.3 -> HTTP 200 text/javascript; charset=utf-8
    ok   unknown /api path -> HTTP 404 JSON 'not_found' (the static mount never shadows the API)
    ok   GET /api/rooms/Z.2.11b/diagnostics: infer_ms, mask_pct, sensor_age_ms, frame_id, boot, seq, rev, source, scene, key, link, sync, restore, metrics present, computed_from=board_frames
    ok   diagnostics = the board's own numbers: frame_id 10032, infer_ms 73, mask_pct 0.0, sensor_age_ms 3, seq 13, rev 0
    ok   Sound Key configured with a room key from env (dev_key=False, codec soundkey.py.codec)
    ok   a fixture room's diagnostics say fixture (nothing is claimed for it)
PASS S05 web app at / + judge diagnostics endpoint  (10 checks, 0.1 s)

== S06 hero + baseline: yellow -> no-show email -> empty room OFFERED purple
    ok   GET /api/demo/tokens (localhost) returns the 4 fixed role tokens
    ..   room: empty, clean desk in front of the webcam (control :7002 obs none, desk clear)
    ok   POST /api/demo/scenario hero 14:00 x20 -> board acked:accepted (cmd_id 3, expect_rev 0)
    ok   board: BOOKED_HELD (grace running) booking {'id': 7, 'start': '14:00', 'end': '15:00', 'lend_ok': True} next {'id': 8, 'start': '15:00', 'end': '16:00'} at 14:00 x20
    ok   colour BOOKED_HELD -> yellow (expected yellow, booked, not claimed, nobody inside)
    ok   room.policy shows the acked sync_policy (booking id 7)
    ok   board evt no_show_suspected booking=7 (unclaimed, no hold, fresh absence in grace)
    ok   SSE 'email' is a summary only (no link tokens on the unauthenticated stream): 'Nobody has checked in to Z.2.11b (14:00-15:00) / Niemand eingecheckt'
    ok   demo inbox: no-show email #1 with links ['owner_on_way', 'release'], smtp=not_configured (no real email sent)
    ok   the demo inbox with a borrower token -> HTTP 403 (owner/director only)
    ok   capture_baseline confirmed_clean as director -> acked:accepted
    ok   POST /api/demo/clock 14:13 x20 (grace over) -> board acked:accepted (cmd_id 5, expect_rev 3)
    ok   empty -> OFFERED at 14:14: presence=none, hold=False, lend_ok
    ok   colour OFFERED -> purple (expected purple, unclaimed, lendable)
    ok   SSE evt offer_open
PASS S06 hero + baseline: yellow -> no-show email -> empty room OFFERED purple  (14 checks, 5.9 s)

== S07 BTN1 hold withdraws the offer (red)
    ok   real BTN1 (control hw btn1) -> BOOKED_HELD local_hold=True (offer withdrawn)
    ok   colour BOOKED_HELD -> red (expected red, someone pressed 'still here')
    ok   SSE evt btn1 + offer_closed
    ok   hold persists with presence=none (camera/timers never clear it)
PASS S07 BTN1 hold withdraws the offer (red)  (4 checks, 1.6 s)

== S08 director checkout restores the offer
    ok   director checkout (clears the unleased button hold) as director -> board acked:accepted (cmd_id 6, expect_rev 7)
    ok   -> OFFERED local_hold=False (offer restored)
    ok   colour OFFERED -> purple (expected purple)
PASS S08 director checkout restores the offer  (3 checks, 0.0 s)

== S09 pot -> dial 20 -> borrow acked -> LENT red
    ok   real pot (control hw pot) -> dial_min 30
    ok   real pot (control hw pot) -> dial_min 10
    ok   real pot (control hw pot) -> dial_min 20
    ok   borrow s-mira (no duration -> dial 20) as borrower -> board acked:accepted (cmd_id 7, expect_rev 9, lease L1)
    ok   board ack carries lease_id L1
    ok   LENT: lease L1 s-mira until 14:35, remaining_s=1200 (20 min, R4: never past the booking end 15:00)
    ok   colour LENT -> red (expected red, lent)
    ok   SSE ack id=7 (boot+id match) x1
    ok   SSE request 100006: pending -> acked
    ok   SSE evt lent + audio clip 'lent' (speaker)
PASS S09 pot -> dial 20 -> borrow acked -> LENT red  (10 checks, 0.2 s)

== S10 second borrow refused already_lent (+T14 busy, R10 already_lent)
    ok   second phone: borrow s-jonas as borrower -> board refused:already_lent (cmd_id 8, expect_rev 10)
    ok   still LENT to s-mira under L1 (no second lease); SSE evt refused
    ok   T14 sync_policy during LENT as director -> board refused:busy (cmd_id 9, expect_rev 10)
    ok   R10 release during a loan as owner -> board refused:already_lent (cmd_id 10, expect_rev 10)
PASS S10 second borrow refused already_lent (+T14 busy, R10 already_lent)  (4 checks, 0.5 s)

== S11 Sound Key: chime.wav -> mic -> key_ok -> RETURN_NOTICE + key_handback (person present)
    ok   POST /api/demo/clock 14:15 x1 (beats 1-2 run in real time) -> board acked:accepted (cmd_id 11, expect_rev 10)
    ok   teammate sits down: LENT presence=person
    ..   umbrella lands on the window desk (control desk changed window)
    ok   chime.wav with a borrower token -> HTTP 403 (only the booker's account)
    ok   chime.wav without a token -> HTTP 401
    ok   owner GET chime.wav -> audio/wav 2.44 s (2 copies + 0.2 s gap), booking 7, window 59860901, valid until epoch 1795827090
    ok   /current: payload 0x7b3a5978, valid_for_s 53, already_used False, 'valid ~1 min, single use'
    ok   the booker's phone plays the chime at the door: the sim's mic 1 decoded ['0x7b3a5978'] from the 2.44 s playback (muted=False, garbled=0)
    ok   decoded payload 0x7b3a5978 == the served code
    ok   board evt key_ok booking=7 window=59860901 source=simulator (decode + HMAC verify on the board)
    ok   evt claimed by=sound_key (booker proof)
    ok   evt return_notice notice_for=loan by=sound_key until=14:20
    ok   SSE audio clip 'key_handback' (the room announces the hand-back, not the booker)
    ok   RETURN_NOTICE with the FULL notice: notice_remaining_s=300 while presence=person, claimed=True, key.last=ok
    ok   colour RETURN_NOTICE -> red (expected red, hand-back running)
    ok   the identical 2nd copy in the same playback was ignored (1 key evt)
    ok   /current now says already_used=True (window 59860901)
    ok   diagnostics: key.last=ok, key_last_evt=key_ok window 59860901
PASS S11 Sound Key: chime.wav -> mic -> key_ok -> RETURN_NOTICE + key_handback (person present)  (17 checks, 2.5 s)

== S12 same chime -> replay; director expired.wav -> expired
    ok   the SAME chime played again (a recording): the sim's mic 1 decoded ['0x7b3a5978'] from the 2.44 s playback (muted=False, garbled=0)
    ok   board evt key_bad reason=replay ("already used")
    ok   no state change: still RETURN_NOTICE L1, key.last=replay, rev 12 -> 13 (one key result)
    ok   expired.wav with an owner token -> HTTP 403 (director demo only)
    ok   director GET expired.wav: a correctly signed code of window 59860898 (now - 75 s)
    ok   the director plays a chime from 75 s ago: the sim's mic 1 decoded ['0x7172e12d'] from the 2.44 s playback (muted=False, garbled=0)
    ok   board evt key_bad reason=expired ("code expired")
    ok   no state change (still the booker's hand-back)
PASS S12 same chime -> replay; director expired.wav -> expired  (8 checks, 2.1 s)

== S13 borrower_left + absence + umbrella -> DESK_CHECK coral
    ok   borrower taps "I've left": borrower_left as borrower -> board acked:accepted (cmd_id 12, expect_rev 14)
    ok   still RETURN_NOTICE while presence=person (completion needs absence)
    ..   teammate walks out of frame, LEAVING THE UMBRELLA (obs none, desk still changed)
    ok   absence window + desk diff -> DESK_CHECK desk={'zone': 'window', 'status': 'changed'} (lease closed)
    ok   colour DESK_CHECK -> coral (expected coral, desk alert overlay)
    ok   SSE evt desk_changed zone=window + audio 'check_desk_window' ("Please check the window desk")
    ok   DESK_CHECK holds while the zone still differs
PASS S13 borrower_left + absence + umbrella -> DESK_CHECK coral  (6 checks, 4.8 s)

== S14 umbrella collected -> auto-resolve by diff -> OWNER_READY red + metrics
    ..   the teammate comes back and takes the umbrella (desk clear)
    ok   evt desk_resolved by=diff zone=window (auto, v1.0.2)
    ok   audio 'desk_clear' ("No change detected in checked zones")
    ok   OWNER_READY, booking protected until 15:00, claimed=True
    ok   colour OWNER_READY -> red (expected red, claimed by the booker)
    ok   SSE evt owner_ready
    ok   staff strip from board frames: 20 min reclaimed, 1 desk check resolved, 0 conflicts
    ok   metrics from board evts: keys_ok 1, keys_bad {'replay': 1, 'expired': 1}, claims {'sound_key': 1}, no_show_suspected 1
PASS S14 umbrella collected -> auto-resolve by diff -> OWNER_READY red + metrics  (7 checks, 0.3 s)

== S15 R11: no-show [Cancel] after the key check-in -> busy 'you're checked in'
    ok   GET release magic link -> HTTP 200, a confirmation page with a POST form
    ok   GET changed nothing: no request sent, board rev 17 -> 17, state OWNER_READY (link previews/scanners cannot act, §12.3)
    ok   POST the no-show [Cancel booking] after the key check-in -> board refused:busy (R11: the booker re-claimed)
    ok   the page says "You're checked in" (nothing to release)
    ok   the booking stays the owner's
    ok   the link is single-use: a second POST -> HTTP 409
PASS S15 R11: no-show [Cancel] after the key check-in -> busy 'you're checked in'  (6 checks, 0.8 s)

== S16 SSE delivered state/ack/evt/request/bridge/email
    ok   SSE delivered every event type: {'state': 40, 'ack': 13, 'evt': 28, 'request': 24, 'bridge': 6, 'email': 1}
    ok   all 10 API requests: SSE 'request' pending -> final status, each verdict backed by the board's own ack (boot+id)
    ok   no request left open / timed out (7 acked, 3 refused)
    ok   39 live state frames of this session in strictly increasing seq
    ..   periodic time_sync so far: 0 ()
PASS S16 SSE delivered state/ack/evt/request/bridge/email  (4 checks, 0.2 s)

== S17 left early: desk check -> BTN2 -> early-leave email -> GET inert -> POST release -> FREE green
    ok   POST /api/demo/clock 14:15 x20 (beat 3) -> board acked:accepted (cmd_id 14, expect_rev 17)
    ..   the booker works in the room, his bag on the window desk
    ..   the booker leaves early (obs none), the bag still on the desk
    ok   last-out -> the desk check runs first: DESK_CHECK desk={'zone': 'window', 'status': 'changed'}
    ok   colour DESK_CHECK -> coral (expected coral)
    ok   BTN2 in DESK_CHECK = "checked, all fine": desk_resolved by=manual
    ok   colour OWNER_READY -> red (expected red, still claimed)
    ..   he came back for the bag at the door (desk clear); the room stays empty
    ok   evt early_leave_suspected booking=7 desk=resolved AFTER the desk check (R13) at 14:26
    ok   demo inbox: early-leave email #2 'Release the remaining 34 min of Z.2.11b? / Restzeit freigeben?' links ['keep', 'release']
    ok   GET release magic link -> HTTP 200, a confirmation page with a POST form
    ok   GET changed nothing: no request sent, board rev 21 -> 21, state OWNER_READY (link previews/scanners cannot act, §12.3)
    ok   POST [Release] -> board acked:accepted, page 'Released'
    ok   R10: fresh absence + clear desk -> FREE (booking released), desk={'zone': 'none', 'status': 'clear'}
    ok   colour FREE -> green (expected green, free; next booking 15:00 is > soon_s away at 14:26)
    ok   booking system write-back: booking 7 released 14:00-14:26
    ok   R12: exactly one no-show + one early-leave email for booking 7
PASS S17 left early: desk check -> BTN2 -> early-leave email -> GET inert -> POST release -> FREE green  (14 checks, 34.6 s)

== S18 no-show: email -> GET inert -> POST cancel -> grey (unknown) -> DESK_CHECK -> FREE green
    ok   POST /api/demo/scenario hero 14:00 x20 reset -> board acked:accepted (cmd_id 18, expect_rev 24)
    ok   a fresh demo day: BOOKED_HELD, not claimed, no lease
    ok   colour BOOKED_HELD -> yellow (expected yellow)
    ok   a magic link from before the demo reset -> HTTP 404 (refused page; it can never act)
    ok   a new no-show email #1 (new single-use link) is the only email of the new demo day
    ok   GET release magic link -> HTTP 200, a confirmation page with a POST form
    ok   GET changed nothing: no request sent, board rev 26 -> 26, state BOOKED_HELD (link previews/scanners cannot act, §12.3)
    ..   a jacket was left on the window desk, and the camera view is blocked (no valid frames)
    ok   colour BOOKED_HELD -> yellow (expected yellow, presence unknown is never 'none')
    ok   POST [Cancel booking] -> board acked:accepted, page 'Booking cancelled'
    ok   R10: released, but presence unknown -> CHECKING (never green)
    ok   colour CHECKING -> grey (expected grey)
    ..   the camera sees the room again: empty
    ok   fresh absence -> the desk check runs before FREE: DESK_CHECK desk={'zone': 'window', 'status': 'changed'}
    ok   colour DESK_CHECK -> coral (expected coral)
    ok   no FREE frame while the desk differed or presence was unknown
    ok   colour FREE -> green (expected green, fresh absence + clear desk)
    ok   booking system write-back: booking 7 cancelled
PASS S18 no-show: email -> GET inert -> POST cancel -> grey (unknown) -> DESK_CHECK -> FREE green  (16 checks, 9.4 s)

== S19 reset mid-loan -> failed:board_reset -> new nonce -> auto-restore (lease, hold, claimed, key window)
    ok   POST /api/demo/scenario hero 14:13 x20 reset -> board acked:accepted (cmd_id 21, expect_rev 31)
    ok   borrow s-lea as borrower -> board acked:accepted (cmd_id 22, expect_rev 34, lease L2)
    ok   mid-loan: LENT under lease L2
    ok   POST /api/demo/clock 14:14 x1 -> board acked:accepted (cmd_id 23, expect_rev 35)
    ok   the booker's chime: the sim's mic 1 decoded ['0x72e3f21d'] from the 2.44 s playback (muted=False, garbled=0)
    ok   key_ok -> RETURN_NOTICE claimed, lease L2 until 14:19, notice 300 s
    ok   BTN1 during the hand-back: local_hold=true, the notice and the lease are kept
    ok   director checkout -> 202 pending, cmd_id 24
    ok   the command is queued in the board RX (sim uart stall, held=1); request pending
    ..   BOARD RESET mid-loan (control reset = pull the plug)
    ok   SSE bridge board_unbound
    ok   queued request 100023 -> failed:board_reset (never resent)
    ok   rebound with a NEW nonce: 7cc1e7a0... -> d2378f11...
    ok   bridge wrote bind_session once for this startup (2 in total)
    ok   new session starts CHECKING, no lease, no booking (the board keeps no persistent state)
    ok   colour CHECKING -> grey (expected grey)
    ok   backend probe of the new session: query_state id 2 acked (id_origin fresh)
    ok   sim: the queued line(s) were discarded by the reset (RX cleared at startup)
    ok   retry of the failed request -> HTTP 409 not_retryable: status is failed:board_reset
    ok   exactly one auto:restore sync_policy, acked
    ok   restore = the last logged state: claimed=True, lease={'id': 'L2', 'session': 's-lea', 'until': '14:19'}, local_hold=True, notice_until=14:19:01, last_key_window=59860903 (= the chime's window 59860903)
    ok   restored 0.0 s after bound (limit 60 real s)
    ok   board evt restored lease_id=L2 claimed=True hold=True notice=True
    ok   recovered to the last confirmed state: RETURN_NOTICE lease L2 s-lea until 14:19, hold True, claimed True, notice 301 s (the queued checkout never ran)
    ok   colour RETURN_NOTICE -> red (expected red)
    ok   R5 across the restore: notice 301 s <= the logged hand-back's 299 s left (+3 s tolerance; restore.notice_until is sent to the second)
    ok   staff/judge view: restored_from_log_at 01:51:38
    ok   the OLD chime (accepted before the power cut) played again: the sim's mic 1 decoded ['0x72e3f21d'] from the 2.44 s playback (muted=False, garbled=0)
    ok   after the restore the old code -> key_bad replay (replay floor = last_key_window)
    ok   metrics: loans_interrupted=1 (reset cut L2), restored=1
    ok   the queued checkout can never succeed after rebinding: still failed:board_reset, no ack ever
PASS S19 reset mid-loan -> failed:board_reset -> new nonce -> auto-restore (lease, hold, claimed, key window)  (30 checks, 9.0 s)

== S20 bridge-only restart -> adopt, no rebind, backend query_state
    ..   bridge process stopped (exit 1); board stays bound in RETURN_NOTICE
    ok   while the bridge is down the API says HTTP 503 bridge_not_connected (nothing invented)
    ok   restarted bridge reports bound boot=d2378f11... adopted=True
    ok   backend sent query_state id 4 (previous max 3) -> acked
    ok   no rebind: the new bridge wrote 0 bind_session lines (total stays 2)
    ok   board saw no new bind/boot (ack id 1, evt bound, evt boot counts unchanged)
    ok   same session kept: boot d2378f11..., state RETURN_NOTICE
    ok   query_state after adopt as staff -> board acked:accepted (cmd_id 5, expect_rev 2)
    ok   ids continue: 5; this session's ids are contiguous 2..5 (no reuse, no gap)
PASS S20 bridge-only restart -> adopt, no rebind, backend query_state  (8 checks, 2.7 s)

== S21 backend restart -> stored id counter, probe accepted
    ..   backend stopped (board + bridge keep running; the bridge buffers board frames)
    ok   backend restarted: same boot adopted, id_origin=stored (per-boot counter from the event log)
    ok   probe query_state id 6 -> acked (no stale_id; previous max 5)
    ok   fixed role tokens survive the restart (whoami director)
    ok   SSE client reconnected to the new backend
    ok   query_state after backend restart as staff -> board acked:accepted (cmd_id 7, expect_rev 2)
    ok   next id 7
    ok   the board kept RETURN_NOTICE L2
PASS S21 backend restart -> stored id counter, probe accepted  (7 checks, 2.6 s)

== S22 notice ends with a hold -> HANDOVER_CHECK amber -> resolve_handover
    ok   POST /api/demo/clock 14:20 x1 (past the notice end) -> board acked:accepted (cmd_id 8, expect_rev 2)
    ok   R6: the notice ended with someone inside/held -> evt handover_check cause=notice_expired evidence=hold (a timer never frees the room)
    ok   colour HANDOVER_CHECK -> amber (expected amber, a human decides)
    ok   resolve_handover owner_takes_over as owner -> board acked:accepted (cmd_id 9, expect_rev 4)
    ok   -> OWNER_READY, lease closed (logged as a human resolution, not detected emptiness)
    ok   colour OWNER_READY -> red (expected red)
PASS S22 notice ends with a hold -> HANDOVER_CHECK amber -> resolve_handover  (6 checks, 0.2 s)

== S23 R14 sync stale -> no new offers, key clock_stale -> periodic time_sync -> OFFERED
    ok   POST /api/demo/scenario hero 14:00 x1 reset -> board acked:accepted (cmd_id 12, expect_rev 6)
    ok   after the hero sync: sync_stale=False, key.clock_stale=False
    ..   TEST: the board's monotonic clock skips 301000 ms (5 min 1 s with no sync reaching it)
    ok   R14: no sync for > 5 real min -> frame sync_stale=True, Sound Key clock_stale=True (policy time 14:05, x1)
    ok   colour BOOKED_HELD -> yellow (expected yellow, colours are still shown while stale)
    ok   diagnostics: board_sync_stale=True
    ok   POST /api/demo/clock 14:13 x20 (grace + vacancy over) -> board acked:accepted (cmd_id 13, expect_rev 9)
    ok   no new offer while stale: still BOOKED_HELD at 14:14 (grace over, room empty, 0 OFFERED frames)
    ok   borrow while sync stale as borrower -> board refused:not_offered (cmd_id 14, expect_rev 10)
    ok   inject_key current (0x72e3f21d) -> board acked:accepted
    ok   a valid code while the clock is stale -> key_bad clock_stale (the door says 'use the app')
    ok   periodic time_sync (every 30 s here, 60 s default) -> acked:accepted
    ok   sync fresh again -> OFFERED at 14:22, key.clock_stale=False
    ok   colour OFFERED -> purple (expected purple)
PASS S23 R14 sync stale -> no new offers, key clock_stale -> periodic time_sync -> OFFERED  (13 checks, 30.3 s)

== S24 5 bad keys within 60 s -> cooldown (even a valid code)
    ..   waiting 25 s so no earlier non-ok key result is inside the 60-s window
    ok   inject_key garbled (0x7c09c67d) -> board acked:accepted
    ok   inject garbled -> key_bad crc (source injected_observation)
    ok   inject_key wrong_booking (0x70d2acba) -> board acked:accepted
    ok   inject wrong_booking -> key_bad invalid (source injected_observation)
    ok   inject_key garbled (0x7c09c67d) -> board acked:accepted
    ok   inject garbled -> key_bad crc (source injected_observation)
    ok   inject_key wrong_booking (0x70d2acba) -> board acked:accepted
    ok   inject wrong_booking -> key_bad invalid (source injected_observation)
    ..   waiting 34 s until now-75 s is past the restore floor window 59860903
    ok   inject_key expired (0x77624475) -> board acked:accepted
    ok   inject expired -> key_bad expired (source injected_observation)
    ok   inject_key current (0x7b7bdda3) -> board acked:accepted
    ok   after 5 non-ok results within 60 real s even a VALID code -> key_bad cooldown
    ok   frame key.cooldown_s=60 (60 real s), no claim, still OFFERED
    ok   no key_ok during the cooldown
PASS S24 5 bad keys within 60 s -> cooldown (even a valid code)  (14 checks, 59.6 s)

== S25 audit: colour field per §11.2 on every frame, every request settled
    ok   colour field on 227 state frames: 227 judged against an independent §11.2 derivation, 0 mismatches
    ok   every §11.2 colour appeared on the board: ['amber', 'coral', 'green', 'grey', 'purple', 'red', 'yellow']
    ..   colour per phase: CHECKING:grey | BOOKED_HELD:yellow | OFFERED:purple | BOOKED_HELD:red | OFFERED:purple | LENT:red | RETURN_NOTICE:red | DESK_CHECK:coral | OWNER_READY:red | DESK_CHECK:coral | OWNER_READY:red | FREE:green | BOOKED_HELD:yellow | BOOKED_HELD:yellow | CHECKING:grey | DESK_CHECK:coral | FREE:green | CHECKING:grey | RETURN_NOTICE:red | HANDOVER_CHECK:amber | OWNER_READY:red | BOOKED_HELD:yellow | OFFERED:purple
    ok   all 30 requests settled: 25 acked, 4 refused (expected), failed only the queued one across the reset [100023]
    ok   every verdict is the board's own ack (boot+id) on SSE (29 checked)
    ok   periodic time_sync: 3 sent, 3 acked (0 failed across the reset)
    ok   0 rev_mismatch refusals (never re-sent); 0 same-id retries
PASS S25 audit: colour field per §11.2 on every frame, every request settled  (6 checks, 0.1 s)

== S26 stop every process, no listener left
    ok   stopped sim, bridge, backend
    ok   no listener left on 127.0.0.1:7601
    ok   no listener left on 127.0.0.1:7602
    ok   no listener left on 127.0.0.1:8601
PASS S26 stop every process, no listener left  (4 checks, 2.0 s)

==== E2E SUMMARY (sim + real bridge + real backend; source=simulator)
PASS  S01 ports free
PASS  S02 start sim + backend + bridge
PASS  S03 binding happens exactly once (+ backend probe id 2)
PASS  S04 /api/rooms: Z.2.11b bound + live state, fixtures labelled
PASS  S05 web app at / + judge diagnostics endpoint
PASS  S06 hero + baseline: yellow -> no-show email -> empty room OFFERED purple
PASS  S07 BTN1 hold withdraws the offer (red)
PASS  S08 director checkout restores the offer
PASS  S09 pot -> dial 20 -> borrow acked -> LENT red
PASS  S10 second borrow refused already_lent (+T14 busy, R10 already_lent)
PASS  S11 Sound Key: chime.wav -> mic -> key_ok -> RETURN_NOTICE + key_handback (person present)
PASS  S12 same chime -> replay; director expired.wav -> expired
PASS  S13 borrower_left + absence + umbrella -> DESK_CHECK coral
PASS  S14 umbrella collected -> auto-resolve by diff -> OWNER_READY red + metrics
PASS  S15 R11: no-show [Cancel] after the key check-in -> busy 'you're checked in'
PASS  S16 SSE delivered state/ack/evt/request/bridge/email
PASS  S17 left early: desk check -> BTN2 -> early-leave email -> GET inert -> POST release -> FREE green
PASS  S18 no-show: email -> GET inert -> POST cancel -> grey (unknown) -> DESK_CHECK -> FREE green
PASS  S19 reset mid-loan -> failed:board_reset -> new nonce -> auto-restore (lease, hold, claimed, key window)
PASS  S20 bridge-only restart -> adopt, no rebind, backend query_state
PASS  S21 backend restart -> stored id counter, probe accepted
PASS  S22 notice ends with a hold -> HANDOVER_CHECK amber -> resolve_handover
PASS  S23 R14 sync stale -> no new offers, key clock_stale -> periodic time_sync -> OFFERED
PASS  S24 5 bad keys within 60 s -> cooldown (even a valid code)
PASS  S25 audit: colour field per §11.2 on every frame, every request settled
PASS  S26 stop every process, no listener left
RESULT: 26/26 steps PASS, 231 checks, 0 rev_mismatch refusals (never re-sent), 178.4 s
logs: %SCRATCH%\e2e_pyF
trace: %SCRATCH%/e2e_pyF.trace.json
```
</details>

**C policy core (`firmware/app/proj_cm55/source/handover/ho_core.c`, TinyCC x86-64 DLL inside `sim/server.py`) as the board, same 26 steps:**
`.\.venv\Scripts\python firmware	ests
un_e2e_c.py --sim-port 7621 --ctl-port 7622 --api-port 8621 --log-dir %SCRATCH%\e2e_cF --trace %SCRATCH%\e2e_cF.trace.json`
```
==== E2E SUMMARY (sim + real bridge + real backend; source=simulator)
PASS  S01 ports free
PASS  S02 start sim + backend + bridge
PASS  S03 binding happens exactly once (+ backend probe id 2)
PASS  S04 /api/rooms: Z.2.11b bound + live state, fixtures labelled
PASS  S05 web app at / + judge diagnostics endpoint
PASS  S06 hero + baseline: yellow -> no-show email -> empty room OFFERED purple
PASS  S07 BTN1 hold withdraws the offer (red)
PASS  S08 director checkout restores the offer
PASS  S09 pot -> dial 20 -> borrow acked -> LENT red
PASS  S10 second borrow refused already_lent (+T14 busy, R10 already_lent)
PASS  S11 Sound Key: chime.wav -> mic -> key_ok -> RETURN_NOTICE + key_handback (person present)
PASS  S12 same chime -> replay; director expired.wav -> expired
PASS  S13 borrower_left + absence + umbrella -> DESK_CHECK coral
PASS  S14 umbrella collected -> auto-resolve by diff -> OWNER_READY red + metrics
PASS  S15 R11: no-show [Cancel] after the key check-in -> busy 'you're checked in'
PASS  S16 SSE delivered state/ack/evt/request/bridge/email
PASS  S17 left early: desk check -> BTN2 -> early-leave email -> GET inert -> POST release -> FREE green
PASS  S18 no-show: email -> GET inert -> POST cancel -> grey (unknown) -> DESK_CHECK -> FREE green
PASS  S19 reset mid-loan -> failed:board_reset -> new nonce -> auto-restore (lease, hold, claimed, key window)
PASS  S20 bridge-only restart -> adopt, no rebind, backend query_state
PASS  S21 backend restart -> stored id counter, probe accepted
PASS  S22 notice ends with a hold -> HANDOVER_CHECK amber -> resolve_handover
PASS  S23 R14 sync stale -> no new offers, key clock_stale -> periodic time_sync -> OFFERED
PASS  S24 5 bad keys within 60 s -> cooldown (even a valid code)
PASS  S25 audit: colour field per §11.2 on every frame, every request settled
PASS  S26 stop every process, no listener left
RESULT: 26/26 steps PASS, 231 checks, 0 rev_mismatch refusals (never re-sent), 178.4 s
logs: %SCRATCH%\e2e_cF
trace: %SCRATCH%/e2e_cF.trace.json
```
S19 of the C run (reset + auto-restore), verbatim:
```
== S19 reset mid-loan -> failed:board_reset -> new nonce -> auto-restore (lease, hold, claimed, key window)
    ok   POST /api/demo/scenario hero 14:13 x20 reset -> board acked:accepted (cmd_id 21, expect_rev 31)
    ok   borrow s-lea as borrower -> board acked:accepted (cmd_id 22, expect_rev 34, lease L2)
    ok   mid-loan: LENT under lease L2
    ok   POST /api/demo/clock 14:14 x1 -> board acked:accepted (cmd_id 23, expect_rev 35)
    ok   the booker's chime: the sim's mic 1 decoded ['0x7bdfa392'] from the 2.44 s playback (muted=False, garbled=0)
    ok   key_ok -> RETURN_NOTICE claimed, lease L2 until 14:19, notice 300 s
    ok   BTN1 during the hand-back: local_hold=true, the notice and the lease are kept
    ok   director checkout -> 202 pending, cmd_id 24
    ok   the command is queued in the board RX (sim uart stall, held=1); request pending
    ..   BOARD RESET mid-loan (control reset = pull the plug)
    ok   SSE bridge board_unbound
    ok   queued request 100023 -> failed:board_reset (never resent)
    ok   rebound with a NEW nonce: 259bc8bf... -> cca6e960...
    ok   bridge wrote bind_session once for this startup (2 in total)
    ok   new session starts CHECKING, no lease, no booking (the board keeps no persistent state)
    ok   colour CHECKING -> grey (expected grey)
    ok   backend probe of the new session: query_state id 2 acked (id_origin fresh)
    ok   sim: the queued line(s) were discarded by the reset (RX cleared at startup)
    ok   retry of the failed request -> HTTP 409 not_retryable: status is failed:board_reset
    ok   exactly one auto:restore sync_policy, acked
    ok   restore = the last logged state: claimed=True, lease={'id': 'L2', 'session': 's-lea', 'until': '14:19'}, local_hold=True, notice_until=14:19:01, last_key_window=59860903 (= the chime's window 59860903)
    ok   restored 0.0 s after bound (limit 60 real s)
    ok   board evt restored lease_id=L2 claimed=True hold=True notice=True
    ok   recovered to the last confirmed state: RETURN_NOTICE lease L2 s-lea until 14:19, hold True, claimed True, notice 301 s (the queued checkout never ran)
    ok   colour RETURN_NOTICE -> red (expected red)
    ok   R5 across the restore: notice 301 s <= the logged hand-back's 299 s left (+3 s tolerance; restore.notice_until is sent to the second)
    ok   staff/judge view: restored_from_log_at 01:51:38
    ok   the OLD chime (accepted before the power cut) played again: the sim's mic 1 decoded ['0x7bdfa392'] from the 2.44 s playback (muted=False, garbled=0)
    ok   after the restore the old code -> key_bad replay (replay floor = last_key_window)
    ok   metrics: loans_interrupted=1 (reset cut L2), restored=1
    ok   the queued checkout can never succeed after rebinding: still failed:board_reset, no ack ever
```

**C ↔ Python parity** (`.\.venv\Scripts\python -m sim.run_e2e --compare %SCRATCH%\e2e_pyF.trace.json %SCRATCH%\e2e_cF.trace.json`, exit 0):
```
# parity: A=python %SCRATCH%/e2e_pyF.trace.json
#         B=c %SCRATCH%/e2e_cF.trace.json
requests: A 35, B 35
steps: 26; identical end states 26/26; identical evt sets 26/26; request verdicts identical True (35 requests)
PARITY: IDENTICAL
```
Compared per step: the end state (state, colour, claimed, presence, hold, lease, booking id, desk, key.last, sync_stale), the set of board-evt signatures (type + reason/by/zone/clip/notice_for/cause/evidence/outcome/lease_id/claimed/hold/booking), and all 35 request verdicts (status:reason) in order. Timing-only differences (227 vs 228 state frames, 3 vs 2 periodic `time_sync`s) are not part of the trace. Earlier the same night: run 3 (before the restore-precision fix) was also 26/26 + 26/26, parity IDENTICAL; run 2 found the colour transient (§5.1, 25/26).

### 3b. Earlier v1.2 sim-agent run (Sat 28 Nov 2026 ~00:06, ports 7461/7462/8961, against the bridge + backend as they were on disk then)
`.\.venv\Scripts\python -m sim.run_e2e --sim-port 7461 --ctl-port 7462 --api-port 8961`, exit code 0 (the default 7001 and a first alternative 7301 were held by other processes; S01 refused and touched nothing). Changes vs the v1.0.1 run: single-shot requests (no re-send), the booking `id`, `vacancy_s` before OFFERED, and S14 now ends with the **backend's auto-restore**: after the rebind the backend sent `sync_policy` id 3 with `restore{lease L2 s-lea until 14:34}` within 60 s of `bound`, the sim answered `evt restored lease_id L2`, and the room was LENT to s-lea again (the never-acked `still_here` stayed lost).
```
PASS  S01 ports free
PASS  S02 start sim + backend + bridge
PASS  S03 binding happens exactly once (+ backend probe id 2)
PASS  S04 /api/rooms: Z.2.11b bound + live state, fixtures labelled
PASS  S05 demo scenario hero + baseline -> empty room OFFERED
PASS  S06 BTN1 hold withdraws the offer
PASS  S07 director checkout restores the offer
PASS  S08 pot -> dial 20 -> borrow acked -> LENT
PASS  S09 second borrow refused already_lent (+T14 busy)
PASS  S10 owner_arrived -> RETURN_NOTICE full notice with a person present
PASS  S11 borrower_left + absence + desk changed -> DESK_CHECK
PASS  S12 resolve_desk -> OWNER_READY + metrics 20/1/0
PASS  S13 SSE delivered state/ack/evt/request/bridge
PASS  S14 reset mid-loan -> failed:board_reset -> new nonce -> CHECKING -> auto-restore L2
PASS  S15 bridge-only restart -> adopt, no rebind, backend query_state
PASS  S16 backend restart (extra) -> stored id counter, probe accepted
PASS  S17 stop every process, no listener left
RESULT: 17/17 steps PASS, 100 checks, 0 rev_mismatch refusals (never re-sent), 37.7 s
```
The backend and bridge are owned and being changed by other agents tonight, so re-run before relying on this.

### 3c. Historical v1.0.1 run (Fri 27 Nov 2026, Windows 11, Python 3.12.10, `.venv`)
`.\.venv\Scripts\python -m sim.run_e2e`, exit code 0. It was run 3 times, all 17/17 PASS: 25.7 s, 23.2 s on ports 7101/7102/8765, then the 23.6 s run below. A negative control with port 7201 held by another process gave S01 FAIL, S02–S16 SKIP, exit code 1, and touched nothing.
```
# HANDOVER e2e: sim :7001/:7002 + backend :8000 + bridge --tcp
# python C:\Users\chris\Desktop\hackathon\.venv\Scripts\python.exe
# logs   C:\Users\chris\AppData\Local\Temp\handover_e2e\20261127-204444
# every board frame here is source=simulator; no E84 hardware is involved

== S01 ports free
    ok   127.0.0.1:7001 is free (nothing else listening)
    ok   127.0.0.1:7002 is free (nothing else listening)
    ok   127.0.0.1:8000 is free (nothing else listening)
PASS S01 ports free  (3 checks, 0.9 s)

== S02 start sim + backend + bridge
    ok   sim.server up: board :7001, control :7002
    ok   backend up on :8000 (BRIDGE_TOKEN + fixed role tokens via env)
    ok   SSE client connected to /api/events before the bridge starts
    ok   bridge started: --tcp sim -> --backend ws://.../ws/bridge?token=***
PASS S02 start sim + backend + bridge  (4 checks, 1.7 s)

== S03 binding happens exactly once (+ backend probe id 2)
    ok   board bound to a fresh 128-bit nonce boot=f74de330... (32 hex)
    ok   backend saw the session start: id_origin=fresh
    ok   backend answered 'bound' with query_state id=2 -> acked (ordinary ids start at 2)
    ok   bridge log: bind_session written to the board exactly once (1 TX line)
    ok   board acked id 1 (bind_session) exactly once: 1 ack(s), reason accepted
    ok   board evt 'bound' x1
    ok   SSE bridge: board_unbound -> bound (not adopted)
PASS S03 binding happens exactly once (+ backend probe id 2)  (7 checks, 3.3 s)

== S04 /api/rooms: Z.2.11b bound + live state, fixtures labelled
    ok   /api/rooms[0] is Z.2.11b (instrumented, fixture=false)
    ok   link: bound, boot=f74de330..., stale=False, state_age_ms=547
    ok   live state: CHECKING (not synced yet), source=simulator, seq=12, rev=0
    ok   5 fixture rooms, all fixture=true: Z.3.04a, Smart Box 1, Smart Box 2, Smart Box 3, Smart Box 4
    ok   1 Hz heartbeat reaches the backend: seq 12 -> 13 in 1.3 s
PASS S04 /api/rooms: Z.2.11b bound + live state, fixtures labelled  (5 checks, 1.3 s)

== S05 demo scenario hero + baseline -> empty room OFFERED
    ok   GET /api/demo/tokens (localhost) returns the 4 fixed role tokens
    ..   room: empty, clean desk in front of the webcam (control :7002 obs none, desk clear)
    ok   POST /api/demo/scenario hero (sync_policy) -> board acked:accepted (cmd_id 3, expect_rev 0)
    ok   board: BOOKED_HELD (grace running) 14:00-15:00 at 14:00 x20
    ok   room.policy shows the acked sync_policy
    ok   capture_baseline confirmed_clean as director -> acked:accepted
    ok   POST /api/demo/clock 14:13 x20 -> board acked:accepted (cmd_id 5, expect_rev 2)
    ok   empty -> OFFERED at 14:13: presence=none, hold=False, lend_ok
    ok   SSE evt offer_open
PASS S05 demo scenario hero + baseline -> empty room OFFERED  (8 checks, 0.1 s)

== S06 BTN1 hold withdraws the offer
    ok   real BTN1 (control hw btn1) -> BOOKED_HELD local_hold=True (offer withdrawn)
    ok   SSE evt btn1 + offer_closed
    ok   hold persists with presence=none (camera/timers never clear it)
PASS S06 BTN1 hold withdraws the offer  (3 checks, 1.5 s)

== S07 director checkout restores the offer
    ok   director checkout (clears the unleased button hold) as director -> board acked:accepted (cmd_id 6, expect_rev 4)
    ok   -> OFFERED local_hold=False (offer restored)
PASS S07 director checkout restores the offer  (2 checks, 0.0 s)

== S08 pot -> dial 20 -> borrow acked -> LENT
    ok   real pot (control hw pot) -> dial_min 30
    ok   real pot (control hw pot) -> dial_min 10
    ok   real pot (control hw pot) -> dial_min 20
    ok   borrow s-mira (no duration -> dial 20) as borrower -> board acked:accepted (cmd_id 7, expect_rev 5, lease L1)
    ok   board ack carries lease_id L1
    ok   LENT: lease L1 s-mira until 14:33, remaining_s=1200 (20 min)
    ok   SSE ack id=7 (boot+id match) x1
    ok   SSE request 100006: pending -> acked
    ok   SSE evt lent + audio clip 'lent' (speaker)
PASS S08 pot -> dial 20 -> borrow acked -> LENT  (9 checks, 0.1 s)

== S09 second borrow refused already_lent (+T14 busy)
    ok   second phone: borrow s-jonas as borrower -> board refused:already_lent (cmd_id 8, expect_rev 6)
    ok   still LENT to s-mira under L1 (no second lease); SSE evt refused
    ok   T14 sync_policy during LENT as director -> board refused:busy (cmd_id 9, expect_rev 6)
PASS S09 second borrow refused already_lent (+T14 busy)  (3 checks, 0.1 s)

== S10 owner_arrived -> RETURN_NOTICE full notice with a person present
    ok   teammate sits down: LENT presence=person
    ..   umbrella lands on the window desk (control desk changed window)
    ok   owner_arrived with a borrower token -> HTTP 403 role_not_allowed (nothing sent)
    ok   owner taps "I'm here": owner_arrived as owner -> board acked:accepted (cmd_id 10, expect_rev 6)
    ok   RETURN_NOTICE with the FULL notice: notice_remaining_s=300 while presence=person
    ok   SSE evt return_notice + audio 'return_notice'
PASS S10 owner_arrived -> RETURN_NOTICE full notice with a person present  (5 checks, 0.2 s)

== S11 borrower_left + absence + desk changed -> DESK_CHECK
    ok   borrower taps "I've left": borrower_left as borrower -> board acked:accepted (cmd_id 11, expect_rev 7)
    ok   still RETURN_NOTICE while presence=person (completion needs absence)
    ..   teammate walks out of frame, LEAVING THE UMBRELLA (obs none, desk still changed)
    ok   absence window + desk diff -> DESK_CHECK desk={'zone': 'window', 'status': 'changed'} (lease closed)
    ok   SSE evt desk_changed zone=window + audio 'check_desk_window' ("Please check the window desk")
PASS S11 borrower_left + absence + desk changed -> DESK_CHECK  (4 checks, 3.8 s)

== S12 resolve_desk -> OWNER_READY + metrics 20/1/0
    ok   resolve_desk as owner -> board acked:accepted (cmd_id 12, expect_rev 9)
    ok   OWNER_READY, booking protected until 15:00
    ok   SSE evt desk_resolved + owner_ready
    ok   staff strip from board frames: 20 min reclaimed, 1 desk check resolved, 0 conflicts
PASS S12 resolve_desk -> OWNER_READY + metrics 20/1/0  (4 checks, 0.0 s)

== S13 SSE delivered state/ack/evt/request/bridge
    ok   SSE delivered every event type: {'state': 24, 'ack': 12, 'evt': 20, 'request': 22, 'bridge': 6}
    ok   all 10 API requests: SSE 'request' pending -> final status, each verdict backed by the board's own ack (boot+id)
    ok   no request left open / timed out (8 acked, 2 refused)
    ok   23 live state frames of this session in strictly increasing seq
PASS S13 SSE delivered state/ack/evt/request/bridge  (4 checks, 0.1 s)

== S14 reset mid-loan -> failed:board_reset -> new nonce -> CHECKING -> re-sync
    ..   umbrella collected (desk clear); director re-syncs for a second loan
    ok   hero re-sync at 14:13 from OWNER_READY -> board acked:accepted (cmd_id 13, expect_rev 10)
    ok   borrow s-lea as borrower -> board acked:accepted (cmd_id 14, expect_rev 11, lease L2)
    ok   mid-loan: LENT under lease L2
    ok   still_here -> 202 pending, cmd_id 15
    ok   the command is queued in the board RX (sim uart stall, held=1); request pending
    ..   BOARD RESET mid-loan (control reset)
    ok   SSE bridge board_unbound
    ok   queued request 100014 -> failed:board_reset (never resent)
    ok   SSE request 100014: pending:None -> failed:board_reset
    ok   rebound with a NEW nonce: f74de330... -> 2f97b2c9...
    ok   bridge wrote bind_session once for this startup (2 in total)
    ok   new session starts CHECKING, no lease, no booking, local_hold=False (the queued still_here never ran)
    ok   backend probe of the new session: query_state id 2 acked (id_origin fresh)
    ok   sim: the queued line was discarded by the reset (RX cleared at startup)
    ok   retry of the failed request -> HTTP 409 not_retryable: status is failed:board_reset
    ok   it cannot succeed after rebinding: still failed:board_reset, no ack for it ever
    ok   metrics: loans_interrupted=1 (reset cut L2)
    ok   re-sync (hero) in the new session -> board acked:accepted (cmd_id 3, expect_rev 0)
    ok   re-sync used id 3 under the new boot
    ok   new session evaluated: CHECKING -> OFFERED at 14:13
PASS S14 reset mid-loan -> failed:board_reset -> new nonce -> CHECKING -> re-sync  (19 checks, 3.9 s)

== S15 bridge-only restart -> adopt, no rebind, backend query_state
    ..   bridge process stopped (exit 1); board stays bound in OFFERED
    ok   while the bridge is down the API says HTTP 503 bridge_not_connected (nothing invented)
    ok   restarted bridge reports bound boot=2f97b2c9... adopted=True
    ok   backend sent query_state id 4 (= previous max 3 + 1) -> acked
    ok   no rebind: the new bridge wrote 0 bind_session lines (total stays 2)
    ok   board saw no new bind/boot (ack id 1, evt bound, evt boot counts unchanged)
    ok   same session kept: boot 2f97b2c9..., state OFFERED
    ok   query_state after adopt as staff -> board acked:accepted (cmd_id 5, expect_rev 2)
    ok   ids continue: 5
PASS S15 bridge-only restart -> adopt, no rebind, backend query_state  (8 checks, 2.6 s)

== S16 backend restart (extra) -> stored id counter, probe accepted
    ..   backend stopped (board + bridge keep running; the bridge buffers board frames)
    ok   backend restarted: same boot adopted, id_origin=stored (per-boot counter from the event log)
    ok   probe query_state id 6 -> acked (no stale_id; previous max 5)
    ok   fixed role tokens survive the restart (whoami director)
    ok   SSE client reconnected to the new backend
    ok   query_state after backend restart as staff -> board acked:accepted (cmd_id 7, expect_rev 2)
    ok   next id 7
PASS S16 backend restart (extra) -> stored id counter, probe accepted  (6 checks, 2.1 s)

== S17 stop every process, no listener left
    ok   stopped sim, bridge, backend
    ok   no listener left on 127.0.0.1:7001
    ok   no listener left on 127.0.0.1:7002
    ok   no listener left on 127.0.0.1:8000
PASS S17 stop every process, no listener left  (4 checks, 1.9 s)

==== E2E SUMMARY (sim + real bridge + real backend; source=simulator)
PASS  S01 ports free
PASS  S02 start sim + backend + bridge
PASS  S03 binding happens exactly once (+ backend probe id 2)
PASS  S04 /api/rooms: Z.2.11b bound + live state, fixtures labelled
PASS  S05 demo scenario hero + baseline -> empty room OFFERED
PASS  S06 BTN1 hold withdraws the offer
PASS  S07 director checkout restores the offer
PASS  S08 pot -> dial 20 -> borrow acked -> LENT
PASS  S09 second borrow refused already_lent (+T14 busy)
PASS  S10 owner_arrived -> RETURN_NOTICE full notice with a person present
PASS  S11 borrower_left + absence + desk changed -> DESK_CHECK
PASS  S12 resolve_desk -> OWNER_READY + metrics 20/1/0
PASS  S13 SSE delivered state/ack/evt/request/bridge
PASS  S14 reset mid-loan -> failed:board_reset -> new nonce -> CHECKING -> re-sync
PASS  S15 bridge-only restart -> adopt, no rebind, backend query_state
PASS  S16 backend restart (extra) -> stored id counter, probe accepted
PASS  S17 stop every process, no listener left
RESULT: 17/17 steps PASS, 98 checks, 0 rev_mismatch re-requests, 23.6 s
logs: C:\Users\chris\AppData\Local\Temp\handover_e2e\20261127-204444
```

## 4. C core vs the Python reference (v1.2)
The v1.0 divergences D1–D9 listed here before are gone: `firmware/app/proj_cm55/source/handover/ho_core.c` is now a port of `sim/policy.py` v1.2. Host evidence only (TinyCC x86-64; nothing here ran on the E84):
- **The same 26 e2e steps through the real bridge + backend: 26/26 PASS on both cores; parity IDENTICAL** (26/26 end states, 26/26 evt sets, 35/35 request verdicts, §3a).
- **The sim's own test-suite against the C core** (`firmware/tests/test_c_policy_parity.py`): 92 passed (the same 92 the Python reference passes, incl. the new `advance_real_ms` test).
- Not covered by any host run: PDM capture, the real mask/desk zones, UART/RTOS timing, the DSI card, the buttons' GPIO, the speaker.

## 5. What the integrator changed to get here (Sat 28 Nov ~01:30–02:10)
1. **Colour transient (sim + C core, display only).** The audit (S25) found one frame per release from OWNER_READY saying `OWNER_READY`, `booking:null`, `claimed:false` but `color:red` (the web agent had seen the same transient). §11.2 derives the colour from "claimed", and the frame's `claimed` is false once the booking is released. `color()` in `sim/policy.py` and `ho_color_now()` in `ho_core.c` now use the frame's `claimed` (claimed_by ∧ a visible booking), so `color` is a pure function of the frame's own fields. POLICY_SPEC §9 says so. After the fix: 0 mismatches on ≈ 220 frames per run. `esp32_velxio/` re-synced (`sync_core.py`, no drift), its Velxio bundle rebuilt, the lab kit re-packed.
2. **Restore precision (backend).** `restore.notice_until` was rounded up to the minute, so a restored hand-back could run up to 59 s longer than the logged one (R5: never longer). It is now sent as `HH:MM:SS` (POLICY_SPEC 4b already allowed it; both cores parse it; the backend validator accepts it). S19 checks it: restored notice 301 s vs 299 s logged (≤ 3 s tolerance), before the fix 360 s.
3. **`Cache-Control: no-cache` on the web app** (backend static mount; asked for by the web agent after a stale `app.js` in a real browser). S05 + `backend/tests/test_v12_core.py` check it.
4. **Test-only sim control `{"advance_real_ms":N}`** + `sim/tests/test_tcp.py::test_tcp_advance_real_ms_sync_stale_then_time_sync` (passes on both cores).
5. `sim/run_e2e.py` extended from 17 to 26 steps (§1), with `--trace` / `--compare`; `firmware/tests/run_e2e_c.py` passes the run's room key to the C board and tags its trace `c`.

## 5b. Review fixes (Sat 28 Nov ~02:20–03:10, fixer)
After the v1.2 contract + security reviews: restore `policy_time` / `notice_until` to the second (R5), restore scope `claimed_by` / `hold_session` / `on_way_used` (POLICY_SPEC I29), a weak presence claim + key = `key_welcome` (I5), R11 across a reset (backend), the post-reset sync when nothing was restored, the desk-baseline notice, sync-stale counting `time_sync`, single-use magic links under concurrency, bridge header auth. S19 now checks `notice <= due + 1` (was +3) and that the restore carries `policy_time` HH:MM:SS + `hold_session`.
Real results: Python core **26/26 PASS, 232 checks, 0 rev_mismatch, 165.7 s** (restored notice 298 s vs 299.1 s logged); C core (`firmware/tests/run_e2e_c.py`) **26/26 PASS, 232 checks, 179.4 s**; `--compare` **PARITY: IDENTICAL** (35 request verdicts, 26/26 end states, 26/26 evt sets).

## 6. Remaining issues (found, not fixed here)
- **Booking id re-use across demo resets.** The board keeps its replay ring and the restore floor across `reset_scenario`, and the hero always uses booking id 7. A code from a window ≤ the floor of an earlier demo day reads `replay`, not `expired`. Correct for real bookings (ids are unique); in rehearsals, wait ~2 min after a restore before demonstrating "code expired", or give each demo day a new booking id (backend `HERO_BOOKING_ID`).
- **The desk baseline is RAM only.** After a reset/power cut the restore brings back the loan, hold, claim and key window, but not the baseline (`desk.status:no_baseline`), so the umbrella call-back is off until the director captures a new baseline (§12.4 lists only the desk alert as not restored; the baseline should be added to that list, or to the restore). *Since 5b: the backend posts `notice desk_baseline_lost` + diagnostics `desk_baseline_lost_on_reset`; "never green on release without a baseline" is still a contract decision (R10 vs §12.7).*
- A restored lease's `until` is the frame's `HH:MM` (floored), so the loan can come back up to 59 s shorter (allowed by R5). *Since 5b: `policy_time` is sent to the second too, and the until is capped by the logged `remaining_s`, so it can no longer come back longer.*
- ~~The backend's fallback `derive_color()` says OWNER_READY → red unconditionally~~ fixed in 5b (yellow when unclaimed and empty, as the board).
