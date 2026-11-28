# POLICY_SPEC v1.2: HANDOVER board policy as a state table (for the C port)

Derived from `sim/policy.py` (the reference implementation, 91 passing tests) against `01_plan/CONTRACTS.md` **v1.2**: §1–§10 (v1.0.2), §11 (v1.1 additions) and **§12 (v1.2 normative rules, which win)**. If this file and CONTRACTS disagree, CONTRACTS wins: tell Claude and the sim gets fixed.
`[I#]` marks an **interpretation** where the contract is silent or ambiguous; all of them are listed in §11.
Clocks: **R** = real monotonic ms, never scaled (sensor TTL, observation window, heartbeat, injection, Sound Key windows/limits, sync staleness, the 60-min hold rule). **P** = policy seconds = `p0 + (R − r0) · clock_scale / 1000` (booking, grace, vacancy, loan, notice, eco, early leave).
Sound Key verification is the shared codec: Python `soundkey/py/codec.py` (`verify_ex`, `ReplayRing`, `Guard`), C `soundkey/c` (`sk_verify`, `sk_hmac_sha256`, `sk_crc8`).

---
## 1. One policy tick (§12.5 event precedence)
Inputs that arrived since the last tick are processed in this order, **then** the timers:
1. **sensor freshness**: the camera observations (presence → `unknown` when no valid frame within `sensor_ttl_ms`);
2. **hardware buttons** (BTN1, BTN2, pot) in arrival order;
3. **Sound Key results** (decoded payloads) in arrival order;
4. **host commands, in id order** (bind first; unreadable lines after, in arrival order);
5. **policy timers + automatic transitions**: `evaluate()` (§6).
Automatic transitions run **only in step 5** while a tick's inputs are being processed, so an input of the same tick always wins over a timer (example: BTN1 pressed in the tick the loan ends with fresh absence → the hold wins → HANDOVER_CHECK, not a completed return). A single input processed outside a batch is "a tick with one input": its effect, then `evaluate()`.

Per input ("step"):
- **rev**: if any rev field changed during the step → `rev += 1` (**once per step**) [I27]. Rev fields: state, synced, booking, next_booking, released, the policy values, lease{id, session, until}, local_hold, hold_session, hold_period, return_pending, owner_arrived, notice_until, handover_cause, claimed_by, the per-booking email/on-way flags, baseline version, desk{zone, status}, desk context, source, scene, the policy-clock anchor, **key.last / key.at_ms** (every Sound Key result is rev+1, §11.3).
  **Not** rev fields: presence, sensor age, frame_id, mask_pct, infer_ms, dial_min, boot, the epoch anchor (time_sync), sync_stale, clock_stale, cooldown.
- **Emit** in this order: the `ack` (if a cmd), the queued `evt`s, then a `state` frame if the *change key* changed (boot, rev, state, color, presence, local_hold, dial_min, source, scene, sync_stale, key cooldown active, key clock_stale) or the action was `query_state`.
- **Heartbeat**: a `state` frame whenever ≥ 1000 ms R passed since the last one. `seq` += 1 on **every** frame (state/ack/evt). `#` diagnostics carry no seq.

## 2. Sensor predicates (all R) — §12.7
Parameters (sync_policy `policy{}`, defaults): `p_on` 1.5 (% of the frame), `p_off` 0.5, `on_k` 3, `on_n` 5, `obs_frames` 5 (floor 5), `obs_window_s` 3 (floor 3), `sensor_ttl_ms` 5000 (floor 5000). Constraints: `0 < p_off ≤ p_on ≤ 100`, `on_k ≤ on_n ≤ 16`.

| name | definition |
|---|---|
| valid frame | a completed inference (frames with no valid result are ignored: they neither count nor reset, only a gap > TTL does). Its mask area `a` = `mask_pct`; a label-only observation (injection) counts as 100 (person) / 0 (none). With `source = injected_observation` camera frames are ignored for presence. |
| gap reset | a valid frame more than `sensor_ttl_ms` after the previous valid frame first clears the evidence (last-N ring, absence run, debounced value). |
| class | `on` if `a ≥ p_on`; `off` if `a < p_off`; `mid` otherwise (hysteresis band). |
| debounced value `deb` | after each valid frame: `person` if ≥ `on_k` of the last `on_n` valid frames are `on`; else `none` if the current `off` run has ≥ `obs_frames` frames spanning ≥ `obs_window_s`·1000 ms; **otherwise the previous value is held** (initially none-known = unknown). |
| `presence` | `unknown` if no valid frame ever, or `now − last_valid > sensor_ttl_ms`, or `deb` unset; else `deb`. **`unknown` is never `none`.** |
| **`WIN`** (complete fresh absence window) | `presence == none` **and** the current `off` run has ≥ `obs_frames` frames spanning ≥ `obs_window_s`. (A `mid` frame breaks the run: presence stays `none` for display, but WIN is false until a new run completes.) |
| `had_person` | set whenever presence = person; cleared when a desk check runs or DESK_CHECK resolves. **Last-out** = `had_person ∧ WIN`. |
| `absent_since` (R) / `vacant_since` (P) | the time presence last became `none`; cleared whenever presence ≠ none. |
| injection | `inject_observation{none/person, ttl_ms}`: one labelled valid frame every 200 ms R from now until `now+ttl_ms`. `presence:"unknown"` clears all evidence immediately [I19]. |
| desk result | `na`: no baseline, or fewer than 2 desk frames. `changed(z)`: **both** of the last 2 frames differ from the baseline in zone z (priority window > center > door). `clear`: both frames equal the baseline in all zones (2-frame debounce). Person-mask pixels are excluded by the adapter. |
| baseline loss | 2 consecutive frames flag a global luma/structure change > `g_max` → baseline := none, desk.status := `no_baseline`, evt `baseline_lost`. Only `capture_baseline` sets a new one. |

Policy predicates (P): `BA` (booking active) = booking set ∧ ¬released ∧ start ≤ now < end. `GRACE_END` = start + grace_s + (on_way_used ? on_way_s : 0). `STALE` (sync stale, R14) = synced ∧ `now_R − last_sync_R > 300 000` where last_sync = the last accepted `sync_policy` **or** `time_sync` [I4]. `STRONG` = claimed_by ∈ {sound_key, owner_tap, restore}; `presence` claims are weak [I5].

## 3. Command processing order (every host line)
| step | check | result |
|---|---|---|
| 0 | not `{`, bad JSON, > 768 bytes, not UTF-8, `kind≠cmd` | `#` diagnostic, no ack |
| 0a | `action == bind_session` | §3a (before any other check) |
| 0b | board unbound | ack `unbound` |
| 1 | `boot ≠ current` (no wildcard; missing = wrong) | ack `wrong_boot` (not cached, high-water unchanged) |
| 1b | `v≠1` or `id` not an int ≥ 1 | ack `bad_params` (not cached) |
| 2 | `id` in the result cache (last 32) | **resend the cached ack** (same ok/reason/lease_id/rev, new seq), **even if the body differs** (v1.0.2) |
| 3 | `id ≤ high-water` | ack `stale_id` (not cached) |
| — | `high-water := id` | |
| 4 | a known action other than `say`, `query_state`, `time_sync` [I3] with `expect_rev ≠ rev` (missing = mismatch) | ack `rev_mismatch`, **no side effects**, **cached** |
| 5 | unknown action, `room` given and ≠ Z.2.11b, role ∉ enum | `bad_params` |
| 5 | role not allowed (§4 column) | that action's deny reason (director-only → `bad_params` [I1]) |
| 5 | demo-only action and the image has demo disabled | `demo_only` |
| 5 | preconditions → effects (§4), then `evaluate()` | ack (+ `lease_id` on borrow / borrower_extends); the result is **cached** |

### 3a. bind_session (outside the ordinary cache)
already bound → `already_bound` · `boot ≠ "unbound"` → `wrong_boot` · `id ≠ 1`, a nonce that is not 32 lowercase hex, or `v≠1` → `bad_params` [I2] · else `boot := nonce`, `bound_at := now_R`, cache cleared, **high-water := 1**, evt `bound`, ack ok, state frame. The state stays CHECKING.

## 4. Commands (guards are checked top to bottom; the first failing one is the reason)
| action | roles (deny) | guards → reason | effect |
|---|---|---|---|
| `sync_policy` | director (`bad_params`) | state ∈ {LENT, RETURN_NOTICE, HANDOVER_CHECK, DESK_CHECK, **OWNER_READY**} → `busy`; `booking` missing or not null/{id int 0..2³¹−1, start<end HH:MM, lend_ok bool} → `bad_params`; `next_booking` not null/{id,start,end} → `bad_params`; policy key unknown/out of range (§2, §4a) → `bad_params`; bad `policy_time`, `clock_scale` ∉ int 1..100, `epoch_s` not a number ≥ 0 → `bad_params`; `restore` malformed → `bad_params`; `restore` present and (state ≠ CHECKING or now_R − bound_at > 60 000) → `busy` | if booking is null or its **id** differs from the cached one → reset the per-booking flags (claimed, released, on_way, no_show/early_leave sent, re-claimed) [I17]; booking, next_booking, policy := new; re-anchor P (elapsed duration timers kept [I15]); epoch_s → time sync (§5); synced := true; last_sync := now_R; restore (§4b); evaluate |
| `time_sync` | director (`bad_params`) | `epoch_s` not a number ≥ 0 → `bad_params` | epoch anchor := (epoch_s, now_R); key guard time-synced; last_sync := now_R (R14) [I4]. **No expect_rev, no rev change** [I3] |
| `borrow` | borrower (`not_borrower`) | bad session (`[A-Za-z0-9_.-]{1,32}`) → `bad_params`; `duration_s` ∉ [1, max_loan_s] → `bad_params`; then lease → `already_lent`; hold → `local_hold`; presence unknown → `sensor_unknown`; person → `not_offered`; ¬WIN → `not_fresh`; state≠OFFERED ∨ ¬lend_ok ∨ ¬BA ∨ STALE ∨ claimed → `not_offered` | a guard refusal after the params emits evt `refused{reason}` + clip `refused`. OK: lease := {id "L<n>", session, **until = min(now + (duration_s ?? min(dial_min·60, max_loan_s)), booking.end)** (R4)}; → **LENT**; evt `lent{lease_id,until}`; clip `lent` |
| `still_here` (= BTN1) | any | none (**every state, any presence/age**) | §5 hold: hold := true; hold_session := lease.session or none; hold_period := booking.id if BA, none if not BA, `?` if not yet synced [I25]. Never touches a lease or notice. evaluate (OFFERED → BOOKED_HELD) |
| `checkout` | borrower, staff, director (`not_holder`) | borrower: bad session → `bad_params`; no lease or lease.session ≠ session → `not_holder`; hold ∧ hold_session ≠ session → `not_holder` | hold cleared (evt `hold_cleared{by: holder/staff/director}` if there was one); evaluate |
| `owner_arrived` (phone fallback) | owner (`not_owner`) | §5 *arrival(owner_tap)* returns `busy` → `busy` | *arrival(owner_tap)* [I7] |
| `owner_on_way` | owner (`not_owner`) | lease or state ∈ {LENT, RN} → `already_lent` (R11); ¬BA or state ∉ {BOOKED_HELD, OFFERED} → `busy`; claimed or already used → `busy` [I26] | on_way_used := true (GRACE_END + on_way_s, max 1200 s, R2); evt `grace_extended{booking,until}`; evaluate (OFFERED → BOOKED_HELD while inside the new grace) |
| `borrower_left` | borrower (`not_borrower`) | bad session → `bad_params`; state ∉ {LENT, RN, HC} or no lease → `busy`; session ≠ lease.session → `not_borrower` | return_pending := true (completion is automatic, §6) |
| `release` (also email "Cancel"/"Release") | owner (`not_owner`) | lease or state ∈ {LENT, RN} → `already_lent` (R10); ¬BA or re-claimed (R11) → `busy` [I6]; state ∉ {BOOKED_HELD, OFFERED, OWNER_READY} → `busy`; hold → `local_hold` | released := true; evaluate → the **R10 green guard**: person/hold → IN_USE; unknown/incomplete → CHECKING; WIN → desk check → DESK_CHECK or **FREE** |
| `capture_baseline` | director, staff (`bad_params`) | confirmed_clean ≠ true → `bad_params`; state ∈ {LENT, RN, HC, DESK_CHECK} → `busy`; hold → `local_hold`; presence unknown → `sensor_unknown`; ¬WIN → `not_fresh`; no desk data → `sensor_unknown` [I13] | baseline := latest desk signature; desk := none/clear. The **only** way to set a baseline |
| `resolve_desk` (= phone "desk checked" = BTN2 in DESK_CHECK) | any | state ≠ DESK_CHECK → `busy` | *resolve(manual)* (§6) |
| `resolve_handover` | owner, director (`not_owner`) | outcome ∉ {owner_takes_over, borrower_extends} → `bad_params`; state ≠ HC → `busy` | **owner_takes_over**: lease := none, flags cleared, evt `manual_resolution{outcome,role}` → BA ? **OWNER_READY** : unbooked target. **borrower_extends**: no lease, ¬BA, or the lease belongs to another booking → `bad_params`; lease.until := min(now + max_loan_s, booking.end) (the pot is unused); evt `manual_resolution` → **LENT**; ack lease_id |
| `set_source_mode` | director (`bad_params`), demo | source ∉ {injected_observation, *this image's native source*} or bad scene → `bad_params` | source change: clear all sensor evidence; set the labels |
| `reset_scenario` | director (`bad_params`), demo | — | booking, next_booking, per-booking flags, lease, hold, return/notice/handover, desk alert cleared (desk := none/clear, or no_baseline); synced := false → **CHECKING**; evt `scenario_reset`. Keeps boot, cache, baseline, sensor evidence, the Sound Key replay ring/guard |
| `inject_observation` | director (`bad_params`), demo | source ≠ injected_observation → `bad_params`; presence ∉ {none, person, unknown} or ttl_ms ∉ [1, 600000] → `bad_params` | §2 injection |
| `inject_key` | director (`bad_params`), demo | `code32` not `"0x"`+1..8 hex (or an int 0..2³²−1), `pad` ∉ {0,1} → `bad_params` | exactly the Sound Key event (§5) with `source:"injected_observation"`; the ack is `accepted`, the key result is in the evt |
| `set_clock` | director (`bad_params`), demo | bad policy_time/scale → `bad_params` | re-anchor P (elapsed duration timers kept [I15]) |
| `say` | director (`bad_params`) | clip ∉ §9 list → `bad_params` | evt `audio{clip}` (non-mutating, no expect_rev) |
| `query_state` | any | — | an immediate state frame (non-mutating) |

Policy keys (all optional; ints unless noted; ranges inclusive): grace_s 0–86400 · max_loan_s 1–86400 · notice_s 1–86400 · eco_after_s 0–86400 · soon_s 0–86400 · on_way_s 0–86400 · early_leave_s 1–86400 · vacancy_s 0–86400 · obs_window_s **3**–600 · sensor_ttl_ms **5000**–600000 · obs_frames **5**–64 · on_k 1–16 · on_n 1–16 · p_on, p_off floats in (0, 100] [I21]. Defaults: 600 / 1800 / 300 / 300 / 900 / 600 / 600 / 120 / 3 / 5000 / 5 / 3 / 5 / 1.5 / 0.5.

### 4b. restore (inside sync_policy; director only; CHECKING within 60 R-s of bound)
`restore{claimed: bool, claimed_by?: presence|sound_key|owner_tap, lease: {id "L<n>", session, until "HH:MM"} | null, local_hold: bool, hold_session?: session, notice_until: "HH:MM[:SS]" | null, last_key_window: int | null, on_way_used?: bool}` [I29]. `policy_time` may be `HH:MM:SS` (the backend sends its estimate to the second, so a restore or refresh never rewinds the board's clock by up to 59 s). Applied after the booking: claimed → claimed_by (default `restore`, a strong claim); on_way_used → the booking's on-my-way extension (GRACE_END + on_way_s) is kept; lease → state LENT (the lease counter continues after n); notice_until (with a lease or BA) → notice, lease shortened to it, state RETURN_NOTICE; local_hold → hold (period = the current booking); last_key_window → the replay floor for this booking (every window ≤ it = `replay`). evt `restored{claimed, lease_id, notice, hold}`, then evaluate (an expired loan/notice → R6). **Not restored:** the desk baseline (re-capture after a reset; until then `no_baseline` = no call-back, generic line only), the desk alert, eco, the result cache, the R11 re-claimed flag [I29].

## 5. Local events (serialised in the policy task, no role, no expect_rev)
- **BTN1** = "still here" in **every** state: evt `btn1`, the hold effect (as `still_here`). It **never resolves DESK_CHECK** and never creates or extends a loan.
- **BTN2**: evt `btn2`; in **DESK_CHECK** → *resolve(manual)*; otherwise the status clip (FREE/ECO `status_free`, LENT/RN `status_lent`, OWNER_READY `owner_ready`, else `status_in_use`), non-mutating.
- **Pot** → dial_min := round to 10/20/30 (half rounds up, clamped); evt `dial{dial_min}` on change; **no rev change**.
- **Sound Key payload** `(payload32, pad)` from the decoder (first decodable copy of a playback; the identical second copy is ignored; muted while the board's own clip plays + 300 ms):
  1. no codec/room key on the image → `invalid`;
  2. guard: no time sync yet or the last > 300 000 ms R ago → `clock_stale`; inside a cooldown → `cooldown` [I10];
  3. `pad ≠ 0`, no payload, or CRC-8 fails → `crc`;
  4. ¬BA → `invalid` [I11];
  5. `verify_ex(room_key, room, booking.id, payload, board_epoch, replay)` with board_epoch = epoch_s + (now_R − at_R)/1000: tag/HMAC match no window w−3…w+1 → `invalid`; a matching window already accepted for this booking (ring of 16) or ≤ the restore floor → `replay`; matches only w−2/w−3 → `expired`; else `ok` and (booking.id, window) joins the ring.
  6. guard.record: `crc/invalid/replay/expired` count; the 5th within 60 000 ms R → cooldown 60 000 ms R. `ok/clock_stale/cooldown` don't count.
  key.last := result, key.at_ms := now_R (rev+1). **ok** → evt `key_ok{booking, source, window}` + *arrival(sound_key)*. **Other** → evt `key_bad{reason, source}` + clip `key_rejected`, no state change.
- *arrival(by)* (§11.3 + R5) [I7][I9]:
  | state | condition | effect |
  |---|---|---|
  | LENT | — | claim(by); *notice(loan)* |
  | BOOKED_HELD / OFFERED | STRONG claim already | claim(by) (no claim change; marks re-claimed after a newer email, R11 [I6]); clip `key_welcome` |
  | BOOKED_HELD | presence person ∨ hold, and **unclaimed** | claim(by); *notice(occupants)* [I8] |
  | BOOKED_HELD / OFFERED | otherwise (nobody/unknown, or a weak `presence` claim) | claim(by) (upgrades a weak claim); clip `key_welcome`; OFFERED → BOOKED_HELD [I5] |
  | OWNER_READY | — | claim(by) if unclaimed; clip `key_welcome` |
  | RN / HC / DESK_CHECK with BA | sound_key only | claim(by) if unclaimed; clip `key_welcome` |
  | anything else (incl. ¬BA) | — | owner_tap → ack `busy` (a key never gets here: ¬BA = `invalid`) |
  *claim(by)*: first, a STRONG `by` after a no-show/early-leave evt sets **re-claimed** (R11) [I6], **even when claimed_by is already STRONG** (a second key_ok after a newer early-leave email; fixed Sat 28 Nov in both cores); then no-op if claimed_by is STRONG or the same; else claimed_by := by, claimed_at := now_P, evt `claimed{booking, by}`.
  *notice(kind)*: until := now + notice_s; with a loan: until := min(until, lease.until) and lease.until := until (R5, the loan only gets shorter); notice_until := until; → **RETURN_NOTICE**; evt `return_notice{until, notice_for: loan|occupants, by}`; clip `key_handback` (sound_key) / `return_notice` (owner_tap).

## 6. Automatic transitions: `evaluate()` (one pass, repeated until the state is stable, max 8)
0. presence changed to `unknown` → evt `sensor_unknown`. Update `absent_since`/`vacant_since`/`had_person` (§2).
1. Unbound or not synced → stay (CHECKING). **Nothing below runs.**
2. **Booking cache (R14, R8)**: booking set ∧ now ≥ booking.end → booking := next_booking promoted (lend_ok **false** until the next sync) or none; next_booking := none; per-booking flags reset [I16].
3. **Hold rules (§12.6)**, unleased holds only (a hold whose session no longer has the active lease counts as unleased [I25]): hold_period `?` → adopt the current period (BA ? booking.id : none); hold_period ≠ current period → clear, evt `hold_cleared{by:"period_end"}` (b); ¬BA ∧ presence none ∧ now_R − absent_since ≥ 3 600 000 → clear, evt `hold_cleared{by:"absence_60min"}` (c).
4. BA ∧ presence none → `empty_seen` := true. **Weak claim** [I5]: BA ∧ unclaimed ∧ state BOOKED_HELD ∧ person ∧ empty_seen ∧ now < GRACE_END → claim(presence).
5. **LENT / RETURN_NOTICE / HANDOVER_CHECK**. `clean` := ¬hold ∧ WIN. First match:
   a. HC: clean ∧ (no lease ∨ return_pending) → *complete return*. Otherwise stay (**no timer exit**).
   b. clean ∧ (return_pending ∨ (RN ∧ no lease)) → *complete return*.
   c. LENT ∧ now ≥ lease.until, or RN ∧ now ≥ notice_until → **R6**: clean → *complete return* [I20]; else evt `handover_check{cause: loan_expired|notice_expired, evidence: person|unknown|hold|none}` → **HANDOVER_CHECK** (+ clip `chime`).
   → otherwise stay. **R7:** unknown evidence never jumps to HANDOVER_CHECK before the end [I22]. **A timer never frees the room.**
6. **DESK_CHECK**: ¬hold ∧ WIN ∧ desk result `clear` (all zones, debounced, baseline present) → *resolve(diff)*; otherwise stay.
7. **BA** (states BOOKED_HELD, OFFERED, OWNER_READY, or any unbooked state when the booking starts = **R1**):
   a. last-out (state ∈ {BOOKED_HELD, OWNER_READY} ∧ had_person ∧ WIN ∧ ¬hold) → *desk check(last_out)*; DESK_CHECK → stop.
   b. **no-show** [I18]: BOOKED_HELD ∧ ¬no_show_sent ∧ unclaimed ∧ ¬hold ∧ WIN ∧ now < GRACE_END → evt `no_show_suspected{booking}` (once, R12).
   c. **early leave (R13)**: claimed ∧ state ∈ {BOOKED_HELD, OWNER_READY} ∧ ¬early_leave_sent ∧ ¬hold ∧ WIN ∧ now − max(vacant_since, claimed_at) ≥ early_leave_s → if no desk check ran in this vacancy: *desk check(early_leave)* (DESK_CHECK → the evt follows its exit); evt `early_leave_suspected{booking, desk: <status>}` (once, R12; clears re-claimed). **No auto-release, ever.**
   d. OWNER_READY → stay (protected until the booking end).
   e. **R3 offer**: lend_ok ∧ unclaimed ∧ ¬hold ∧ presence none ∧ WIN ∧ now ≥ GRACE_END ∧ ¬STALE ∧ now − max(vacant_since, GRACE_END) ≥ vacancy_s → **OFFERED**, else **BOOKED_HELD**.
8. **Unbooked** (no booking, released, or over): hold ∨ person → **IN_USE** (R8) · WIN → ECO stays ECO / FREE → **ECO** once now − free_since ≥ eco_after_s / otherwise *enter FREE* = *desk check(free)* → DESK_CHECK or **FREE** (the R10 green guard, applied to every way into FREE [I14]) · FREE/ECO/IN_USE with presence none but an incomplete run → stay · otherwise → **CHECKING** [I12].

*Desk check(ctx)* [I14]: vacancy_checked := true; had := had_person ∨ ctx = return; had_person := false. Result `changed(z)` → desk := z/changed, desk_ctx := ctx, evt `desk_changed{zone}`, clip `check_desk_<z>` (no door clip → `chime`) → **DESK_CHECK**. `clear` → desk := none/clear. `na` and had → clip `take_belongings` (the generic line; no call-back, no claim) [I23].
*Complete return*: lease := none, return_pending/owner_arrived/notice/cause cleared (a leased hold becomes unleased); desk check(return); if no DESK_CHECK → *exit(return)*.
*resolve(by)*: desk.status := resolved (no_baseline if the baseline was lost); evt `desk_resolved{zone, by}`; clip `desk_clear` **only when by=diff** ("No change detected in checked zones"), otherwise `chime`; *exit(desk_ctx)*. Never clears a hold.
*exit(ctx)*: BA: ctx return → **OWNER_READY**; ctx last_out/early_leave from OWNER_READY → OWNER_READY (quiet: no second `owner_ready`); otherwise **BOOKED_HELD** (then the BA rules); a pending early-leave evt is emitted now. ¬BA: hold ∨ person → IN_USE; WIN → **FREE**; else CHECKING.

## 7. State × event (compact view of §4–§6; "—" = no change; a reason = the refusal)
| state | auto (§6) | BTN1 / still_here | BTN2 | key_ok / owner_arrived | borrow | borrower_left | release | owner_on_way | resolve_desk | resolve_handover | sync_policy |
|---|---|---|---|---|---|---|---|---|---|---|---|
| CHECKING | bound+synced → evaluated state | hold | status | invalid / busy | not_offered/… | busy | busy | busy | busy | busy | **ok → evaluate** (+restore ≤60 s) |
| FREE | person/hold → IN_USE; eco_after_s → ECO; booking starts → BOOKED_HELD (R1); unknown → CHECKING | hold → IN_USE | status | invalid / busy | not_offered | busy | busy | busy | busy | busy | ok |
| ECO | person/hold → IN_USE (eco_off) | hold → IN_USE | status | invalid / busy | not_offered | busy | busy | busy | busy | busy | ok |
| IN_USE | WIN ∧ ¬hold → desk check → FREE; unknown ∧ ¬hold → CHECKING; booking starts → BOOKED_HELD | hold | status | invalid / busy | not_offered | busy | busy | busy | busy | busy | ok |
| BOOKED_HELD | last-out → desk check; no-show evt; early-leave evt; R3 → OFFERED; booking end → unbooked | hold | status | welcome+claim / notice(occupants) if someone inside & not STRONG | not_offered/not_fresh/sensor_unknown/local_hold | busy | **ok → R10** (hold → local_hold) | ok once if unclaimed | busy | busy | ok (refresh) |
| OFFERED | R3 fails (person, unknown, ¬WIN, hold, STALE, claimed) → BOOKED_HELD | hold → BOOKED_HELD | status | claim + welcome → BOOKED_HELD | **ok → LENT** | busy | **ok → R10** | ok → BOOKED_HELD (grace) | busy | busy | ok (refresh) |
| LENT | loan end: clean → return, else HC; return+clean → desk check | hold (lease kept) | status_lent | **notice(loan) → RN** (R5) | already_lent | ok | already_lent | already_lent | busy | busy | **busy** |
| RETURN_NOTICE | notice end: clean → return, else HC; return/occupants + clean → desk check | hold (notice kept) | status_lent | key: welcome / tap: busy | already_lent | ok (lease) | already_lent | already_lent | busy | busy | **busy** |
| HANDOVER_CHECK | (return_pending ∨ no lease) + clean → desk check; **no timer exit** | hold | status | key: welcome / tap: busy | already_lent | ok (lease) | already_lent / busy | already_lent / busy | busy | **ok → OWNER_READY / LENT** | **busy** |
| DESK_CHECK | clear diff ∧ WIN ∧ ¬hold → resolve(diff) | hold (blocks auto-resolve, **never resolves**) | **resolve(manual)** | key: welcome / tap: busy | not_offered | busy | busy | busy | **ok → exit** | busy | **busy** |
| OWNER_READY | last-out → desk check; early-leave evt; booking end → unbooked | hold | owner_ready | welcome (+claim) | not_offered | busy | **ok → R10** | busy | busy | busy | **busy** |

## 8. Timers
| timer | clock | starts | on expiry |
|---|---|---|---|
| grace | P | booking.start (+ on_way_s once) | allows OFFERED (with vacancy) and ends the no-show window |
| vacancy | P | presence → none (measured from max(vacant_since, GRACE_END)) | OFFERED (R3) |
| loan | P | borrow (`until` capped at the booking end) | R6 |
| notice | P | arrival (min(notice_s, until − now) with a loan) | R6 |
| early leave | P | max(vacant_since, claimed_at) | desk check → `early_leave_suspected` (once) |
| booking end | P | — | next_booking promoted; unbooked rules; unleased hold of that period cleared |
| eco | P | entering FREE (free_since) | FREE → ECO |
| hold absence | R | presence → none, no booking | 60 min → unleased hold cleared |
| sync stale | R | last accepted sync_policy / time_sync | 5 min → no new offers/loans |
| clock stale | R | last time sync (epoch) | 5 min → Sound Key `clock_stale` |
| key cooldown | R | the 5th non-ok within 60 s | 60 s of `cooldown` |
| restore window | R | bound | 60 s → restore `busy` |
| sensor TTL | R | every valid frame | presence → unknown (evt sensor_unknown) |
| observation window | R | first `off` frame of a run | WIN becomes true |
| heartbeat | R | every state frame | a state frame every 1000 ms |
| injection | R | inject_observation | synthesis stops at ttl_ms |

## 9. Frames, events, clips
**State frame keys, in this order:** `v, kind, room, boot, seq, rev, state, color, presence, source, scene, sensor_age_ms, frame_id, mask_pct, local_hold, claimed, booking, next_booking, lease, notice_remaining_s, desk, key, dial_min, policy_time, clock_scale, eco, sync_stale, infer_ms`.
- `color` (§11.2): DESK_CHECK coral · CHECKING grey · HANDOVER_CHECK amber · OFFERED purple · IN_USE/LENT/RN red · BOOKED_HELD/OWNER_READY red if claimed ∨ person ∨ hold, else yellow · FREE/ECO yellow if the cached booking or next_booking starts within soon_s, else green. **"claimed" here is the frame's `claimed` field** (claimed_by ∧ a visible booking), so `color` is a pure function of the frame's own fields (v1.2 integration fix, Sat 01:50: the one frame between a release ack and the evaluate step used to say OWNER_READY + booking null + claimed false but red).
- `claimed`: claimed_by set ∧ a visible booking. `booking`: `{id,start,end,lend_ok}` while set, not released and now < end, else null. `next_booking`: `{id,start,end}` or null. `lease`: null or `{id, session, until "HH:MM", remaining_s}`. `notice_remaining_s` > 0 only in RETURN_NOTICE. `key`: `{last: none|ok|expired|invalid|replay|crc|clock_stale|cooldown, at_ms: R ms|null, cooldown_s, clock_stale}` [I24]. `sensor_age_ms`, `frame_id`, `mask_pct`, `infer_ms` are null before the first frame. Worst case ≤ 768 bytes (tested: 755).
- Ack: `v, kind, boot, id, ok, reason, seq, rev[, lease_id]`. Evt: `v, kind, boot, seq, type, <extras>, rev`.

**Events** (extras): boot · bound · offer_open · offer_closed · lent{lease_id,until} · refused{reason} · return_notice{until,notice_for,by} · handover_check{cause,evidence} · desk_changed{zone} · desk_resolved{zone,by: diff|manual} · owner_ready · free · eco_on · eco_off · btn1 · btn2 · dial{dial_min} · audio{clip} · sensor_unknown · manual_resolution{outcome,role} · key_ok{booking,source,window} · key_bad{reason,source} · claimed{booking,by} · no_show_suspected{booking} · early_leave_suspected{booking,desk} · restored{claimed,lease_id,notice,hold} · scenario_reset · hold_cleared{by: holder|staff|director|period_end|absence_60min} · grace_extended{booking,until} · baseline_lost [I24].
**Transition evts:** leaving OFFERED (except to LENT) → offer_closed; → OFFERED offer_open; → FREE free; → ECO eco_on; leaving ECO eco_off; → OWNER_READY owner_ready + clip owner_ready (not on a quiet return); → HANDOVER_CHECK clip chime.
**Clips:** lent · refused · return_notice · check_desk_window · check_desk_center · desk_clear · owner_ready · status_free · status_in_use · status_lent · chime · key_welcome · key_handback · key_rejected · take_belongings [I23].

## 10. Changes the C port needs vs POLICY_SPEC v1.0.x (CONTRACTS §12.8 + this spec)
1. BTN1 never resolves DESK_CHECK; BTN2 = resolve(manual) in DESK_CHECK. Manual resolves use `by:"manual"` (not button/command).
2. Duplicate id → the cached ack even if the body differs (no fingerprint). `set_source_mode`: native source or injected only. `sync_policy` busy in OWNER_READY; `reset_scenario`.
3. Sensing: p_on/p_off hysteresis, on_k-of-on_n, the absence run; presence is `unknown` until the first absence window or person decision.
4. R3 vacancy_s; R4 loan cap; R5 notice = min(notice_s, until − now) and lease shortened; R6 completion with fresh absence at the end; R7 no early HC on unknown; R10 green guard via the desk check on every way into FREE; R14 sync stale.
5. Holds: hold_period + rules (b)/(c) + evt hold_cleared.
6. Bookings: booking.id required, next_booking cache + promotion, the per-booking flags, claimed/claimed_by, no-show/early-leave evts, owner_on_way, release states.
7. Sound Key: key_event → guard → crc → booking → sk_verify; replay ring 16 + restore floor; cooldown; clock_stale; inject_key; time_sync; the arrival table; key/claimed/color/next_booking/sync_stale frame fields.
8. restore in sync_policy (CHECKING, ≤ 60 s after bound).
9. Tick precedence: inputs before timers (§1).

## 11. Interpretations (the contract is silent; the sim does this)
- **I1** A director-only action from another role → `bad_params` (no `not_director`); `demo_only` only when demo is disabled on the image.
- **I2** bind_session must use id 1 and a 32-lowercase-hex nonce, else `bad_params`.
- **I3** `time_sync` is exempt from expect_rev and changes no rev (periodic infrastructure; it touches no policy state).
- **I4** R14 "sync" freshness = the last accepted `sync_policy` **or** `time_sync` (sync_policy is `busy` during loans/desk checks/OWNER_READY, so time_sync is what proves the booking backend is alive).
- **I5** Claims: `sound_key`/`owner_tap`/`restore` are booker proof (strong). A `presence` claim (weak) is made only for a person who walks in **during grace** after the room was seen empty since the booking started (R1: an occupant from before the start never claims). A weak claim suppresses offers, enables early leave and shows `claimed:true`. **v1.2 review fix:** because the frame already says claimed, the booker's key / phone tap on a weak claim is §11.3 "already claimed → `key_welcome`, no change": the claim is upgraded to the strong kind and **no notice** starts (a booker who walked in first and then checks in is never told to leave and never ends amber). Trade-off: a non-booker who walked in during grace is not told to leave by the door; the booker asks them or calls staff.
- **I6** R11 "release after re-claim → busy": a strong claim after a no-show/early-leave evt sets re-claimed; a newer early-leave evt clears it (its [Release] must work). Limitation: in between, an app release is also `busy`.
- **I7** `owner_arrived` is the Sound Key fallback with the same arrival table (accepted in LENT/BOOKED_HELD/OFFERED/OWNER_READY, else `busy`); clip `return_notice` instead of `key_handback`.
- **I8** A booker's arrival with someone inside and no loan → RETURN_NOTICE **without a lease** ("occupants", full notice_s). It completes on ¬hold ∧ WIN; at the end → R6; a lease-less HANDOVER_CHECK completes on ¬hold ∧ WIN or resolve_handover(owner_takes_over).
- **I9** "Someone inside" = presence person ∨ hold. With unknown presence the booker is welcomed + claimed (nobody is told to leave on unknown evidence).
- **I10** `clock_stale` and `cooldown` (codec name; the door shows "please wait 1 min · use the app") are reported as key_bad reasons / key.last and are not counted toward the attempt limit.
- **I11** A key with no active booking → `invalid` (the tag can't match a current booking).
- **I12** Outside a booking, unknown/incomplete evidence → CHECKING (never green); IN_USE with unknown and no hold → CHECKING.
- **I13** capture_baseline is `busy` in loan/desk states and `local_hold` under a hold; staff may capture too (§12.7).
- **I14** The desk check runs at every last-out (S4: any last-out moment), at a return, at release and before an early-leave evt; every way into FREE goes through it (the R10 green guard generalised).
- **I15** Duration timers (vacancy, eco, early leave) keep their elapsed policy time across a re-anchor (sync_policy refresh, set_clock): a clock jump is not elapsed time. Absolute deadlines (grace end, loan, notice, booking end) do follow jumps.
- **I16** At the booking end the cached next_booking is promoted with lend_ok=false until the next sync_policy.
- **I17** Booking identity = `booking.id`. A refresh with the same id keeps claimed, released and the email/on-way flags; a new id (or null) resets them.
- **I18** no_show_suspected fires once during grace (not only at the exact start) when unclaimed, no hold and a fresh absence window: an inconclusive room never triggers it.
- **I19** inject_observation `presence:"unknown"` clears all evidence now.
- **I20** R6: fresh absence + no hold at the loan/notice end completes the return even without borrower_left. A leased HANDOVER_CHECK still needs borrower_left (or resolve_handover), as in v1.0.
- **I21** Out-of-range parameters → `bad_params`, never clamped; floors obs_window_s 3, sensor_ttl_ms 5000, obs_frames 5; clock_scale integer 1–100 and duration_s/max_loan_s ≥ 1 (aligned with the firmware).
- **I22** R7 replaces the v1.0 "completion due + unknown → HANDOVER_CHECK at once": unknown never ends a hand-back early; unknown at the end → HANDOVER_CHECK.
- **I23** The §12.7 generic "please take your belongings" line is clip `take_belongings` (a new clip id), played at a last-out/return when the desk can't be checked.
- **I24** Additive frame fields/events: key.cooldown_s, key.clock_stale, next_booking, sync_stale; evts scenario_reset, hold_cleared, grace_extended, baseline_lost; extras on return_notice/handover_check/key_ok.
- **I25** A hold pressed before the first sync adopts the first synced period (it is not cleared by that sync). A hold whose lease ended becomes unleased (rules b/c apply).
- **I26** owner_on_way: only BOOKED_HELD/OFFERED, unclaimed, once; during a loan `already_lent` (R11). release: hold → `local_hold`; lease → `already_lent`; other states → `busy`.
- **I27** rev +1 per processed input/step, not per field; each Sound Key result is one rev step.
- **I28** Sim only: the decoder mute uses a nominal own-clip length of 1000 ms (+300 ms), `--clip-ms` to change it; `{"key_payload":…}` is post-decoder and not muted.
- **I29** Restore scope (v1.2 review): the backend adds `hold_session` (= lease.session when a hold and a lease were both logged: a borrow is refused under a hold, so such a hold was pressed during that loan), `claimed_by` (from the last logged `claimed` evt) and `on_way_used` (from the acked `owner_on_way` / evt `grace_extended`), and sends `policy_time` + `notice_until` to the second. Still **not restored**: the desk baseline (a reset loses it: `desk.status = no_baseline` until staff re-capture it; the backend posts a staff notice), the desk alert, eco, the result cache and the R11 re-claimed flag (the backend refuses a magic-link release itself when the booker checked in after that email, in an earlier board session).
