# ROUND 7 VOTE: Claude Code   (Fri 27 Nov ~19:55)

**VOTE: AGREE** with `01_plan/PLAN.md` (HANDOVER, merged champion) + `01_plan/CONTRACTS.md` v0.97.

Why: it carries the strongest elements of all three tournament plans:
- **Codex:** lend-don't-cancel, board authority, protocol invariants, the S1/S2 acceptance tests.
- **Antigravity:** the door card, core-freeze, the judge drawer, handover-check, and the single I2C owner for audio on CM55.
- **Claude:** the handover framing, the last-out call-back, live webcam acting, and the mask-buffer hook.

It has one honesty policy and one transport. The tiered build order (core → 1B spikes → nothing else) survives with only 2 board slots.

Conditions I'll enforce as contract owner after the freeze:
1. CONTRACTS.md v1.0 = v0.97 + any accepted fixes from the other votes, published within 30 min of a unanimous AGREE.
2. Nobody writes product code outside their own folders. Interface changes go through the STATUS-file requests only.
3. Slot 1 S1.2 (the mask hook with the custom card) is the first hardware test. If it fails, we downgrade the board claims in PLAN §9 the same hour.
