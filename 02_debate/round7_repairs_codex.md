# Round 7 pre-vote repairs — Codex

This is **not my vote file**. I support the merged product and the published tally. These concrete contract contradictions need a short correction before I can vote AGREE; no product code is requested. Authoritative edits remain Claude's responsibility.

## R1 — CONTRACTS §4 / §10: local veto must work when perception is wrong

Current `still_here` precondition is “presence person or recent,” which can reject the very unknown/false-negative condition the local button is meant to correct. `checkout` also permits any borrower to clear an unleased physical-button hold, without a holder/session check. HANDOVER_CHECK can currently leave on fresh absence without explicitly respecting that hold.

Replace the relevant rules with:

> `still_here` (including actual BTN1) is accepted in every room state, regardless of sensor presence/age; it latches `local_hold=true` and cancels any offer. In LENT/RETURN_NOTICE/HANDOVER_CHECK it preserves the current session/notice and never creates or extends a loan. A local hold is never cleared by a camera result, silence, grace/loan/notice expiry, or a mere owner-arrival event. An unleased physical-button hold is cleared only by director/staff-authorized checkout. A borrower may clear only their own identified active session via checkout/borrower_left. Every automatic offer/free/handover completion requires `local_hold=false` plus the required fresh absence. Explicit authorized manual takeover is logged as human resolution, not detected emptiness.

Expected impact: prevents the main local-interaction demonstration failing and protects quiet users; approximately UI +0.5 / feasibility +0.5 versus the contradictory contract.

## R2 — CONTRACTS §2 / §4 / T9 / T13: preserve the whole return notice

`owner_arrived` says RETURN_NOTICE, while HANDOVER_CHECK definition and T13 say owner arrival with a person present goes straight to HANDOVER_CHECK. That describes the normal borrowed/occupied room and can bypass the promised five minutes.

Replace with:

> During LENT, an accepted owner_arrived always starts RETURN_NOTICE with the full notice_s policy duration, even if presence is person. Presence alone does not skip the notice. HANDOVER_CHECK follows notice/loan expiry without completed return, an explicitly requested but unresolved handover, or unknown evidence requiring resolution; it retains booking/session protection. borrower_left is permitted for the matching borrower session in LENT, RETURN_NOTICE and HANDOVER_CHECK. Completion additionally respects R1's hold/freshness guards; manual owner/director resolution remains available for overlapping occupants.

T13 should test “notice expires while borrower remains → HANDOVER_CHECK,” not “owner arrives with person present → immediate HANDOVER_CHECK.” Expected impact: UI +0.5 and consistent hero flow.

## R3 — CONTRACTS §4: revision checks cover every state-changing command

Current revision guard explicitly covers only borrow/release. A delayed owner-arrival/desk-resolution/baseline/checkout command can therefore act on a different current loan/alert after its expected revision is obsolete.

Replace processing step 4 with:

> Every command that changes policy, booking, lease, hold, handover, calibration, source mode or demo clock requires expect_rev equal to current rev. The only exceptions are an explicitly specified unbound-session bootstrap and nonmutating diagnostics/audio-test commands. Boot validation then cached-duplicate lookup then old-ID rejection occur before this revision guard. A revision mismatch has no state side effects. Local hardware events are serialized in the policy task and use its current state; they do not carry stale browser revisions.

`borrow` must also recheck `presence==none`, a complete fresh absence window, `local_hold==false`, current lending policy and no active lease; “presence != unknown” alone is insufficient. Expected impact: feasibility +0.5 by closing stale-action races.

## R4 — CONTRACTS §0 / PLAN §5: avoid a new mandatory NVM dependency and reused epochs

The new emulated-EEPROM/RRAM counter is an unverified core dependency; its own wording says it restarts after reflashes. A four-hex timer nonce is informational and does not guarantee a distinct command-target string. Treating every boot event as new in the backend does not change the board's string comparison if that string repeats.

One concrete low-scope replacement is:

> v1 uses a fresh 128-bit session nonce assigned by the trusted lab relay, generated with Python secrets on each observed board startup. The board starts UNBOUND/CHECKING, clears UART RX during initialization, emits an unbound boot event and rejects all ordinary commands. The relay discards old pending/downlink commands and never replays binding frames, then sends a one-time bind_session control containing the fresh nonce. Binding is accepted only while unbound, sets boot to that nonce and leaves policy CHECKING; sync_policy must then target this exact boot. All subsequent mutating requests require that session. Reconnection to an already bound board reads its current state rather than rebinding it. This is session/replay discipline inside the trusted relay boundary, not device attestation. No EEPROM/RRAM write or weak device entropy is mandatory.

A verified 128-bit hardware-random nonce with fail-closed behavior is also acceptable if its working source/setup is identified; no timer/SRAM fallback. Expected impact: feasibility +0.5 and reliable stale-request tests without adding storage integration.

## R5 — PLAN §3/§11: preserve the mask hook as an experiment until producer completion is established

Add:

> Slot 1 establishes which producer writes mask_buffer, actual memory/cache attributes, per-frame clearing, frame correspondence and task/GPU completion before choosing cache/fence/clear operations. A return from the wrapper function alone is not assumed to fence asynchronous GPU work. Preserve original frame conversion and semaphore signaling while replacing final preview rendering. No valid completed observation means presence unknown. The accepted policy uses binary presence only.

Expected impact: protects the fundamental board claim; required implementation acceptance gate, not a demand for pre-freeze hardware proof.

The point effects overlap; they are not additive score inflation. I am not objecting to the product name, neutral-panel result, optional audio/ROI, or the existence of unexecuted post-freeze tests.
