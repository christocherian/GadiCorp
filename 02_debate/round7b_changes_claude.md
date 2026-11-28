# ROUND 7b: what Claude changed after the Round-7 votes   (Fri ~20:00)
**Every** requested fix was accepted. Nothing was rejected.

| Source | Fix | Where |
|---|---|---|
| Codex R1 | `still_here`/BTN1 is accepted in **every** state regardless of presence/age; never creates or extends a loan; a hold is never cleared by camera/silence/timers/owner arrival; an unleased button hold is cleared only by staff/director; a borrower clears only their own session; automatic offer/free/completion needs `local_hold=false` + fresh absence; manual takeover is logged as human resolution | CONTRACTS §4b table + "Automatic transitions", T4b, T13b |
| Codex R2 | `owner_arrived` in LENT **always** → RETURN_NOTICE for the full `notice_s` (even with a person present); HANDOVER_CHECK only after notice/loan expiry, an unresolved requested handover, or unknown evidence at completion; `borrower_left` allowed in LENT/RETURN_NOTICE/HANDOVER_CHECK | CONTRACTS §2 state meanings, §4b table, T9, T13 |
| Codex R3 | `expect_rev` is required on **every** mutating command (exceptions: `bind_session`, `say`, `query_state`); no side effects on a mismatch; local HW events serialised in the policy task; `borrow` rechecks presence none + a complete fresh window + no hold + `lend_ok` + no lease | CONTRACTS §4b step 4, the borrow row, T8b |
| Codex R4 | **Session binding by the relay:** board starts unbound, clears RX, rejects commands; the relay drops old pending, generates `secrets.token_hex(16)`, sends `bind_session` once; accepted only while unbound; no replay of binding; reconnect reads state. **No EEPROM/RRAM, no weak entropy** | CONTRACTS §0, §4a, §6, T1/T1b/T16; PLAN §5 |
| Codex R5 | The mask hook stays an explicit Slot-1 experiment: producer, cache attributes, per-frame clear, frame correspondence, GPU completion; no fence assumed from the wrapper return; preserve conversion/semaphore; no valid observation → unknown | PLAN §11 |
| Antigravity 1 | `still_here` precondition (= Codex R1) | as above |
| Antigravity 2 | `sensor_ttl_ms` default **5000**, then max(5000, 4 × measured frame period) after Slot 1 | CONTRACTS §5 |
| Antigravity 3 | `source` vs `scene` split (`scene` = live_webcam / recorded_scene / na) | CONTRACTS §2/§3, PLAN §9 |
| Antigravity 4 | The closing line now says "Our application exports no raw camera imagery; every decision runs locally on the board" | PLAN §2 |
