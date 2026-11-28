## Contract-conformance review: sim/, backend/, bridge/ against CONTRACTS v1.0.1 (read-only, no files edited)

### Confirmed results (re-run by me)
- **Test suites:** all of the integrator's numbers hold.
  - sim: 49 passed (20.0 s)
  - backend: 74 passed (10.6 s)
  - bridge: 21 passed (6.6 s)
  - all three in one run: 144 passed (37.5 s)
- **`sim/run_e2e.py`** on ports 7201/7202/8865: **17/17 PASS, 98 checks, 0 rev_mismatch re-requests, 25.3 s**. Logs are in `C:\Users\chris\AppData\Local\Temp\claude\524e40a7ceb1491a\431373ce-b38f-45fa-9d3b-97828ed7b1a9\scratchpad\review_e2e\`.
- **Bridge TX logs:**
  - There are exactly 2 `bind_session` lines, one per board startup, both with id 1.
  - Ordinary ids are 2–15 in session 1 and 2, 3 in session 2. The restarted bridge sent ids 4–7 with 0 binds (adopt).
  - Every mutating command carried `expect_rev`.
- **SSE capture:**
  - Event names were `state`, `ack`, `evt`, `bridge` and `request`.
  - `state`, `ack` and `evt` data are the board frames unchanged.
  - `bridge` values seen: disconnected, ws_open, connected, board_unbound, bound.
- **Integrator's web/ claims, confirmed:**
  - `web/app.js:23,447,480`: `resolvedCmdIds` is keyed by cmd_id only.
  - `:456`: compares `ack.id` with `request_id`.
  - `:522`: `cmd_id ?? reqId`.
  - Extra finding: `web/app.js:545-588` makes up acks in the browser under `?mock=1`. It is preview-only, but it must never be on in the demo.
- **Integrator's firmware claims, confirmed (read-only):**
  - `ho_core.c:343` replays the cached ack by id alone.
  - `ho_core.c:92` (`owner_protected`) keeps OWNER_READY after a sync.

### Verified conformant
- **Order of checks in `policy.py:340-382`:** bind first, then `unbound`, then `wrong_boot`, then the 32-entry cache, then `stale_id` (high-water mark), then `expect_rev`, then preconditions.
  - `rev_mismatch` has no side effects.
  - Only `say` and `query_state` skip the rev check.
- **Role table:** `ACTION_ROLES` in the sim and `ACTIONS` in the backend both match §4b.
- **`still_here`:** I probed it.
  - It was accepted in OFFERED, LENT, RETURN_NOTICE (notice kept at 300, lease unchanged) and HANDOVER_CHECK.
  - It never creates or extends a loan.
- **Hold clearing:** a hold is cleared only by `checkout`. Notice expiry, absence and `borrower_left` left it set.
- **`owner_arrived`:** always gives the full `notice_s`, with no presence check.
- **HANDOVER_CHECK:**
  - Entered on loan expiry, notice expiry, or when a return is due but evidence is unknown.
  - Left only by a completed return or `resolve_handover`.
- **Borrow:** all six preconditions are checked.
- **unknown ≠ none:** checked by `presence()` against the TTL in real ms.
- **Clocks:** the observation window and TTL use real time; grace, loan, notice and eco use the scaled policy clock.
- **Session binding:**
  - The bridge drops its queue, sends one bind with a `token_hex(16)` nonce, and adopts the boot from the heartbeat.
  - The backend rejects `bind_session` with 403, and so does the bridge.
- **Ids:** start at 2; the probe is id 2.
- **Acks:** the backend sets "acked" only in `_on_ack` from a board frame, matched on boot and id (`hub.py:381-424`).
- **Reset:** `failed:board_reset` covers pending and checking requests, and a retry gets 409.
- **Fixtures:** `fixture:true` and `source:"simulator"`.

### Real deviations, most important first
1. **No automatic exit from DESK_CHECK in the contract, but the hero needs one.** The contract (§4b, §2) only lists `resolve_desk` / BTN1. `sim/policy.py:723-728` adds an automatic resolve ("No change detected", clip `desk_clear`); `ho_core.c` has none.
   - PLAN §2 at 1:45–2:25 (the climax) depends on it. On the board, DESK_CHECK stays until someone presses BTN1.
   - **Fix:** bump CONTRACTS to v1.0.2 with this exit: DESK_CHECK → `desk_resolved` (by=diff) when the diff of every zone is clear after debounce, `local_hold` is false and a fresh absence window is complete. Then implement it in C. Otherwise, change the script to a BTN1 resolve with a chime, never "no change detected".
2. **`sync_policy` in OWNER_READY drops the owner's protection.** `sim/policy.py:909-910` sets `self.state = CHECKING`. That conflicts with §2 OWNER_READY, "the booking is protected until its end", and with C (`ho_core.c:92`).
   - The e2e depends on this sim-only behaviour. In S14, TX id 12 (`resolve_desk`) → OWNER_READY, then id 13 (`sync_policy`, expect_rev 10) → OFFERED, then id 14 (borrow L2). On the board, id 14 would be refused `not_offered`.
   - **Fix:** keep OWNER_READY when the booking is active and the same. Only re-evaluate if the booking changed or after a reset. Change S14 to reset or use a new booking window before the second loan. Otherwise, define the reset in a contract bump and have Codex match.
3. **Same id with a different body.** `sim/policy.py:356-363` answers `duplicate` when the cached id comes with a different fingerprint. §4b step 2 literally says "resend the cached ack (same ok/reason as the original)", which is what C does.
   - **Fix:** follow §4b.2 in the sim. Otherwise, bump the contract to define `duplicate` and make C match. As it stands, the sim tests pass a behaviour the board does not have. It only matters if an id is re-used.
4. **The sim can mislabel its input.** `sim/policy.py:43,1078` lets `set_source_mode` set `recorded_input_on_board` on the simulator, while `on_observation` (`:392`) keeps feeding presence from the scripted camera.
   - That breaks §3 ("source is set by the firmware from the actual input path"), the PLAN §9 honesty labels, and the sim's own README Q13 reasoning.
   - **Fix:** on a native `simulator` image, accept only `injected_observation` or the native source, and refuse the rest with `bad_params`.
5. **Automatic re-send after `rev_mismatch`.** `sim/run_e2e.py:368-383` models, and `sim/README.md:101` (Q15) recommends, that the web re-sends a refused intent automatically with a NEW id. That breaks §6 ("a new id is never invented for the same intent") and makes `expect_rev` pointless.
   - **Fix:** re-request only on an explicit new tap. In the e2e, report a `rev_mismatch` as WARN/FAIL instead of retrying silently. It did not occur in this run, so the PASS is genuine.
6. **The backend can ignore a new startup's unbound frames.**
   - `backend/hub.py:298-311` (`_board_reset` resets `state_seq` only if a boot was bound) and `:354-355` drop the unbound state frames of a new startup when the earlier startup was never bound. That is exactly the "lost bind → press RESET" recovery.
   - Probe: after 300 unbound frames and a new `evt boot`, the frame with seq 2 is ignored. Those frames are neither published nor shown until the bind.
   - **Fix:** on `evt type=boot` (`hub.py:374-375`), reset `self.state_seq = -1` unconditionally.
7. **Second bind after a link drop.** In `bridge/serial_bridge.py:559-564` and `:612-616`, if the board link drops while BINDING, the reconnect sends a second `bind_session` with a new nonce for the same startup. §4a says "sends once". It is safe, because a bind is accepted only while unbound.
   - **Fix:** list it under the bridge's contract questions, or keep the binding state across a link reconnect while the unbound `seq` keeps increasing.
8. **The dial is used for extensions too.** `sim/policy.py:1063` uses `dial_min` for the `borrower_extends` length. §4b says the pot is "used only as the default `duration_s`".
   - **Fix:** extend by `max_loan_s` capped at the booking end (C extends by `max_loan_s` without the cap), or specify the extension in the contract.
9. **Contract gap: `session` works as the borrower's credential but is broadcast.** It appears in every state frame (§3, `policy.py:533-536`), in SSE, and in `/api/requests` params (`hub.py:100-122`). All borrowers share one role token, so any borrower token can send `borrower_left` or `checkout` for someone else's loan.
   - The backend follows the contract here.
   - **Fix:** add it to the contract questions, and possibly give each borrow a per-session secret.
10. **Nits:**
    - `bridge/serial_bridge.py:4,37` still says "CONTRACTS v1.0-rc"; it should say v1.0.1.
    - §1 says "the bridge closes Tera Term". The bridge only detects that COM4 is busy and tells the operator (`:529-531`). Record that as a contract question.
    - Board frames over 768 bytes are still forwarded upstream (`:593-596`).
    - The SSE `request` event and the `bridge` values `ws_open`/`disconnected` go beyond §6/§7. They are already documented in backend Q6.

**No new problems with:** the processing order, the role table, `expect_rev` coverage, ids starting at 2, binding exactly once in the normal path, adopt, the queue drop, `failed:board_reset`, fixture labels, or the SSE frame shapes. The backend never invents an ack.

### Files
- Probe scripts, scratch only:
  - `C:\Users\chris\AppData\Local\Temp\claude\524e40a7ceb1491a\431373ce-b38f-45fa-9d3b-97828ed7b1a9\scratchpad\probe\probe_sim.py`
  - `C:\Users\chris\AppData\Local\Temp\claude\524e40a7ceb1491a\431373ce-b38f-45fa-9d3b-97828ed7b1a9\scratchpad\probe\probe_hub.py`
- Code reviewed:
  - `C:\Users\chris\Desktop\hackathon\sim\policy.py`
  - `C:\Users\chris\Desktop\hackathon\sim\server.py`
  - `C:\Users\chris\Desktop\hackathon\backend\hub.py`, `app.py`, `protocol.py`, `bus.py`, `metrics.py`, `fixtures.py`, `eventlog.py`, `config.py`
  - `C:\Users\chris\Desktop\hackathon\bridge\serial_bridge.py`