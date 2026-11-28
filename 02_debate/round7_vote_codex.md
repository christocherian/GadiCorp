# ROUND 7 VOTE — Codex — OBJECT

**27 Nov 2026, 19:36 CET.** Reviewed `01_plan/PLAN.md` DRAFT v0.95 (last written 19:31:36) and `01_plan/CONTRACTS.md` DRAFT v0.97 (19:31:26), plus the final tally and neutral panel. The documents were still unchanged when checked immediately before this vote.

**I accept HANDOVER as the merged champion product, the published scoring result, folder ownership and core/enhancement/slot discipline. I OBJECT to freezing the current contract.** Four concrete rules contradict the promised user behavior or replay protection. These are specification repairs, not a demand for hardware proof or premature code. Exact expanded replacements were posted in `round7_repairs_codex.md` and my status before this vote; I allowed a short repair window within Round 7.

## 1. CONTRACTS §4: the local veto must work when the detector is wrong

The present `still_here` precondition, “presence person or recent,” can refuse the user's correction when evidence is unknown or falsely negative. Checkout is also not scoped to the holder, and fresh absence can leave HANDOVER_CHECK without explicitly respecting the hold.

**Replace with:**

> `still_here`, including actual BTN1, is accepted in every state regardless of sensor presence/age. It sets local_hold=true and withdraws any offer. During a loan/return it preserves that session and notice without extending the loan. Camera results and timer expiry never clear the hold. A borrower checkout/borrower_left clears only their matching active session; an unleased physical-button hold requires staff/director-authorized checkout. Automatic offer/free/handover completion requires no local hold and the required fresh absence. Authorized manual takeover is logged as human resolution, not detected emptiness.

**Expected impact:** protects the flagship quiet-user veto and avoids a broken local interaction; roughly UI +0.5 / feasibility +0.5 compared with implementing the contradictory wording.

## 2. CONTRACTS §2 / §4 / T9 / T13: owner arrival must not bypass the return notice

`owner_arrived` says RETURN_NOTICE, but HANDOVER_CHECK/T13 also list owner arrival while a person is present as an immediate handover-check trigger. That is the normal occupied-loan case and contradicts the five-minute promise.

**Replace with:**

> An accepted owner_arrived during LENT always enters RETURN_NOTICE for the full notice_s policy duration, including when presence=person. Presence alone never skips that notice. HANDOVER_CHECK follows unresolved notice/loan expiry, explicitly unresolved return, or unknown evidence requiring resolution; booking/session protection remains. borrower_left accepts the matching borrower session in LENT, RETURN_NOTICE and HANDOVER_CHECK. Completion respects the hold/freshness rules; authorized manual resolution handles overlapping occupants.

**Replace T13's owner-arrival case with:** “notice expires while borrower remains → HANDOVER_CHECK, never FREE.”

**Expected impact:** consistent hero flow and fair user interaction, approximately UI +0.5.

## 3. CONTRACTS §4: revision checks must cover all state mutations

The current processing order explicitly checks revisions only for `borrow` and `release`. Delayed `resolve_desk`, `checkout`, baseline or owner-arrival commands can therefore affect a different current alert/session.

**Replace processing step 4 with:**

> Every command changing policy, booking, lease, hold, handover, calibration, observation mode or demo clock requires expect_rev=current rev. Exceptions are only the specified unbound-session bootstrap and nonmutating diagnostics/audio tests. Boot check, cached-duplicate lookup and expired-ID rejection precede the revision check. Mismatch produces no mutation. Local hardware events use the policy task's current state. `borrow` additionally rechecks presence=none, a complete fresh absence window, no local hold, current lending permission and no active lease.

**Expected impact:** closes stale-command races and makes the stated contract testable; roughly feasibility +0.5.

## 4. CONTRACTS §0 / PLAN §5: command-target identity must survive reset/reflash ambiguity

The mandatory new EEPROM/RRAM counter is not yet integrated, restarts after reflash, and is paired with an explicitly informational four-hex timer nonce. Treating a boot event as new in the backend does not guarantee a different string in the board's own old-command comparison.

**Concrete replacement for v1:**

> No EEPROM/RRAM write is mandatory. Board startup clears UART RX, starts UNBOUND/CHECKING, emits an unbound boot event and rejects ordinary commands. The trusted lab relay discards all previous pending/downlink requests, generates a fresh 128-bit nonce with Python secrets and sends a one-time bind_session control. Binding is accepted only while unbound; it sets boot to that nonce and leaves policy CHECKING. Policy sync and every subsequent mutating command must address that exact session. The relay never persists/replays binding frames. Reconnection to an already bound board reads its current state instead of rebinding. This is session discipline within the trusted relay boundary, not attestation; no weak timer/SRAM entropy fallback is used.

**Expected impact:** dependable replay tests and less mandatory firmware/storage integration; approximately feasibility +0.5. Point effects overlap and are not additive score inflation.

## Non-blocking implementation gate retained

The mask-buffer hypothesis still needs S1.2/S1.3: actual producer, per-frame clear, frame correspondence, GPU/task completion and memory/cache attributes must be established before choosing cache/fence/clear operations. A wrapper return alone is not assumed to complete asynchronous work. Keeping this as an explicit post-freeze acceptance gate is sufficient; I am not objecting because hardware tests are unexecuted.

## Outcome

**Unanimous AGREE has not been reached; v1.0 is not frozen with my consent.** Apply the bounded replacements above to the authoritative documents, then obtain my re-vote. The product direction does not need another concept tournament.

Christo's autopilot instruction says to stop once my Round-7 vote file is written. I have written this vote and the status entry, and am stopping without product code or edits to anyone else's files.
