# sim/: HANDOVER board simulator + reference policy   (owner: Claude)

The board side of `01_plan/CONTRACTS.md` **v1.2** as runnable Python (§1–§10 = v1.0.2, §11 = v1.1 additions, **§12 = v1.2 normative rules, which win**). It does three jobs:
1. **`policy.py`**: the reference policy and protocol endpoint (pure, deterministic, no I/O). `sim/POLICY_SPEC.md` is the same thing as a state × event table with guards, for Codex's C port.
2. **`server.py`**: a simulated board over TCP, speaking exactly the COM4 NDJSON, plus a control port that stands in for the room and the hardware (webcam scene, desk, BTN1/BTN2, pot, the mic hearing a Sound Key chime, reset).
3. **`scenarios/hero.py`**: the hero demo driven through those ports, printed as a readable transcript.

Everything the simulator outputs is labelled `"source":"simulator"`. It is **not** hardware evidence (see "What this does not prove").
The Sound Key verification is the shared codec `soundkey/py/codec.py` (`from soundkey.py import codec`), the same algorithm the firmware runs from `soundkey/c`.

## Run (PowerShell, from `C:\Users\chris\Desktop\hackathon`)
```powershell
# once: deps (stdlib only at runtime; pytest for the tests)
.venv\Scripts\python -m pip install -r sim\requirements.txt

# tests: T1-T25, R1-R14, buttons/holds, sensing, Sound Key limits, precedence, TCP (~55 s)
.venv\Scripts\python -m pytest sim
.venv\Scripts\python -m pytest sim -m "not slow"        # skip the hero-over-TCP and the 20-chime decoder test

# the simulated board: NDJSON on 127.0.0.1:7001, control on 127.0.0.1:7002
.venv\Scripts\python -m sim.server                      # with an interactive console (type: help)
.venv\Scripts\python -m sim.server --no-console --echo all
.venv\Scripts\python -m sim.server --scenario leave_item # camera script at start (see observations.py)

# hero demo against the running sim (it resets the board, binds, then plays the hero flow)
.venv\Scripts\python -m sim.scenarios.hero                       # the owner arrives with the phone tap fallback
.venv\Scripts\python -m sim.scenarios.hero --spawn --pace 0.5    # own sim in-process: the owner arrives with the Sound Key
.venv\Scripts\python -m sim.scenarios.hero --no-reset            # adopt an already-bound board

# full host stack against the sim (only ONE client per board port, like COM4)
.venv\Scripts\python bridge\serial_bridge.py --tcp 127.0.0.1:7001 --local

# automated end-to-end: sim + real backend + real bridge, the hero + reset/restore + restarts, stops all
.venv\Scripts\python -m sim.run_e2e                     # see E2E.md; --sim-port/--ctl-port/--api-port if busy
```
**Sound Key room key:** the sim reads `SOUNDKEY_ROOM_KEY_HEX` from the environment (as the backend does from `.env`; see `sim/.env.example` and `backend/.env.example`, never commit the real value). Without it, it uses the codec's **PUBLIC test key** (`codec.TEST_KEY_HEX`, test-only) and prints `# sim: sound key room key = PUBLIC test key ...` at power-on. The key itself is never printed.

Send one control line from PowerShell (each line gets exactly one JSON reply line):
```powershell
$c=New-Object Net.Sockets.TcpClient('127.0.0.1',7002); $s=$c.GetStream()
$w=New-Object IO.StreamWriter($s); $w.AutoFlush=$true; $r=New-Object IO.StreamReader($s)
$w.WriteLine('{"hw":"btn1"}'); $r.ReadLine(); $c.Close()
```

## Control port (127.0.0.1:7002, JSON lines)
| line | effect |
|---|---|
| `{"hw":"btn1"}` | BTN1 = "still here" in every state (sets `local_hold`; never resolves DESK_CHECK) |
| `{"hw":"btn2"}` | BTN2 = "desk checked, all fine" in DESK_CHECK (`resolve_desk` by=manual), else spoken status |
| `{"hw":"pot","min":20}` (or `"raw":0..4095`) | the potentiometer; snaps to 10/20/30 |
| `{"obs":"person"}` / `{"obs":"none"}` | what the webcam scene shows |
| `{"obs":{"mask_pct":1.0}}` | frames carry exactly this person-mask area: the board's `p_on`/`p_off` thresholds decide (§12.7) |
| `{"obs":"invalid"}` or `"unknown"` / `{"obs":"valid"}` | frames keep coming but produce no valid inference / back to valid |
| `{"desk":"changed","zone":"window"}` / `{"desk":"clear"}` (`"zone"` optional) | an item appears in a desk zone / the zone(s) look like the clean desk again |
| `{"desk":"global"}` / `{"desk":"global_off"}` | a lighting change / camera moved (> g_max): the baseline is invalidated |
| `{"sensor":"freeze"}` / `{"sensor":"thaw"}` | the camera stops entirely (presence → unknown after 5 s real) / resumes |
| `{"key_payload":"0x7ee60278"}` (+ `"pad":1`) | a decoded Sound Key frame, post-decoder (pad 1 = garbled → `crc`) |
| `{"audio_wav":"C:\\path\\chime.wav"}` | what mic 1 hears: decoded with `codec.decode_pcm`; each distinct payload of the playback = one key event (the 2nd copy is ignored); **muted** while the board's own clip plays + 300 ms (nominal clip 1000 ms, `--clip-ms`) |
| `{"reset":true}` (alias `{"hw":"reset"}`) | board reset: a new power-on, `boot:"unbound"`, seq/rev from 0, RX and pending inputs cleared, the room unchanged |
| `{"uart":"stall"}` / `{"uart":"resume"}` | host lines wait in the board RX / are processed in arrival order. A reset discards them. `{"query":"uart"}` → `{"stalled","held","dropped_on_reset"}` |
| `{"advance_real_ms":301000}` | **test only**: the board's monotonic clock skips N ms (1..3 600 000) as if that much real time passed with no host traffic; the camera delivers the frames of the span and policy timers advance N x clock_scale. `run_e2e` S23 uses it for R14 sync stale + Sound Key clock_stale |
| `{"scenario":"leave_item"}` | a timed camera script (empty, occupied, leave_item, leave_clean, stale, no_inference, flicker) |
| `{"query":"board"}` / `{"query":"camera"}` | a snapshot (doesn't consume a seq) |

**Tick model (§12.5 precedence):** inputs are queued and processed once per 50 ms policy tick: camera frames (sensor freshness) → buttons → Sound Key results → host commands in id order → policy timers. So an input of the same tick always wins over a timer.
Board port (7001): startup = unbound (`evt boot` + `state` CHECKING `"boot":"unbound"`). State heartbeat every 1000 ms real time + immediately on any change. `#` lines are diagnostics. One client at a time (a second one gets `# sim: busy`). Reconnecting does not reset the board, so the bridge adopts the boot from the heartbeat.

## What v1.2 changed in the sim (all from CONTRACTS §11/§12 + the v1.0.2 review fixes)
- **Frames:** `color` (§11.2, derived on the board), `claimed`, `booking.id`, `next_booking`, `key{last,at_ms,cooldown_s,clock_stale}`, `sync_stale`. Worst-case state frame 755 bytes (≤ 768, tested).
- **Sound Key:** `key_event` (decoder) / `inject_key` (director, demo) → guard (`clock_stale`, cooldown after 5 non-ok in 60 s) → `crc` (incl. the pad bit) → `invalid` → `replay` (ring of 16 + restore floor) → `expired` → `ok`; the §11.3 effects table (welcome / hand-back notice / rejected); `time_sync`.
- **Rules R1–R14:** booking start, grace + `owner_on_way` once, offer after `vacancy_s`, the loan cap at the booking end, notice = min(notice_s, loan left), R6/R7 end-of-period handling, R8 next-booking promotion, the R10 green guard (FREE only with fresh absence + a clear desk check), late email responses, once-per-booking emails, early leave without auto-release, sync stale after 5 real min.
- **Buttons/holds (§12.6):** BTN1 = still here everywhere; BTN2 = desk checked in DESK_CHECK; an unleased hold clears at the end of its booking period or after 60 real min of fresh absence with no booking (evt `hold_cleared`), or by staff/director.
- **Sensing (§12.7):** `p_on`/`p_off` hysteresis, 3-of-5 for person, ≥ 5 frames over ≥ 3 real s for absence, all `sync_policy` parameters; baseline loss on a global change → the generic `take_belongings` line, no call-back; a desk check at every last-out.
- **Restore:** `sync_policy.restore{claimed, lease, local_hold, notice_until, last_key_window}`, director, only in CHECKING within 60 real s of `bound` (else `busy`).
- **v1.0.2 fixes:** a duplicate id gets the cached ack even if the body differs; `set_source_mode` = native source or injected only; `sync_policy` in OWNER_READY → `busy`; `reset_scenario`; `borrower_extends` = max_loan_s capped at the booking end; no automatic re-send in `run_e2e.py` (a `rev_mismatch` fails the check) and `host.cmd_retry` is a counted, test-only "user taps again".

## Files
| file | what |
|---|---|
| `policy.py` | `BoardPolicy` (the policy task + protocol endpoint, `run_tick` precedence), `Clock`/`ManualClock`, enums and constants |
| `observations.py` | `ScriptedCamera`: one observation per frame period (real time), mask area, desk-zone signatures, global change, freeze/invalid faults, scenarios |
| `server.py` | `SimServer` (asyncio TCP board + control ports + console, per-tick input queues, mic decode + mute), `ServerThread` (tests/hero) |
| `host.py` | `HostLink`: a minimal host (binds once with `secrets.token_hex(16)`, ids from 2, expect_rev = the newest rev seen, waits for the board ack) |
| `scenarios/hero.py` | the hero flow over TCP with a transcript + summary (Sound Key arrival with `--spawn`, tap fallback otherwise) |
| `run_e2e.py` | the integration run: real sim + real bridge + real backend as subprocesses, 17 steps PASS/FAIL, stops everything |
| `E2E.md` | manual PowerShell commands for the full stack + the real output of `run_e2e.py` |
| `tests/rig.py` | the deterministic rig (ManualClock + camera + policy + the codec's public test key + a fake wall clock) |
| `tests/test_contract.py` | T1–T25 (CONTRACTS §10 + §11.6) |
| `tests/test_rules.py` | R1–R14, BTN1/BTN2 + hold rules, sensing, Sound Key limits, precedence, v1.0.2 fixes, frames |
| `tests/test_tcp.py` | through the TCP server: bind/heartbeat/borrow, T16 resets, uart stall, controls, Sound Key via `key_payload`/`audio_wav` (replay, mute, crc), reset_scenario/time_sync, advance_real_ms -> sync stale -> time_sync, the hero |
| `POLICY_SPEC.md` | **v1.2** state × event table, guards, timers, frames, the C-port change list and interpretations I1–I28 |

## Test results (real runs, Sat 28 Nov 2026 ~00:00, Windows 11, Python 3.12, `.venv`)
- `.venv\Scripts\python -m pytest sim` → **91 passed in 53.81 s** (`-m "not slow"`: 89 passed in 35.3 s) (39 in test_contract.py incl. T25, 44 in test_rules.py, 8 in test_tcp.py incl. the hero).
- `.venv\Scripts\python -m sim.run_e2e --sim-port 7461 --ctl-port 7462 --api-port 8961` → **17/17 steps PASS, 100 checks, 0 rev_mismatch refusals, 37.7 s**, against the backend + bridge as they were on disk at ~00:06 (other agents were still changing them). The default ports were busy (other processes), so S01 refused once without touching anything.
- T25 here is the policy-level replica (20 synthetic chimes through noise SNR 10 dB, ±2 % speed, a −6 dB @ 3.4 kHz low-pass and level steps → `codec.decode_pcm` ≥ 19/20, then one through the board's verify). The codec's own tests live in `soundkey/`.

## What this does not prove
Nothing here touches the PSOC Edge E84. The simulator does not show that the mask hook gives fresh per-frame presence or calibrated `p_on`/`p_off`, that the desk diff works optically, that PDM mic 1 hears the chime through the Live Lab path, that the codec plays clips, or anything about T15 on the real renderer. Those are the Slot 1/2 gates. Simulator runs must be labelled `source=simulator` in any demo material.

## Interpretations
Where the contract is silent, the sim's choice is listed as **I1–I28 in `POLICY_SPEC.md` §11** (each one is marked `[I#]` in `policy.py`). The ones most worth an AGREE from Codex: I3/I4 (`time_sync` has no expect_rev and also counts as R14 freshness), I5 (weak presence claims), I6 (the R11 re-claim block), I7/I8 (the phone tap uses the key's arrival table; the booker's notice to occupants without a loan), I14 (the desk check at every last-out and before every FREE), I15 (duration timers survive clock jumps), I20/I22 (R6 completion without borrower_left; no early HANDOVER_CHECK on unknown).
