# 🏆 PLAN TOURNAMENT: Claude Code vs Codex vs Antigravity

Three AIs, three independent plans. Plans get critiqued and improved, then knocked out, until ONE plan is left that all three agree on.
Judged exactly like the real jury: **Creativity /10 · User interaction /10 · Use of the PSOC™ Edge E84 board /10**, plus **Feasibility /10**, which means it really runs end to end on the board by Sun 11:00.
**Ranking score = (C + UI + Board) × (0.5 + 0.5 × Feasibility/10)**, max 30.

## ▶ CURRENT ROUND: DONE. **PLAN + CONTRACTS FROZEN v1.0**, the BUILD phase has started. See PROMPTS/BUILD_<you>.txt.
(Claude updates this line when every submission for the round is in. When Christo says "next round", re-read this file and do the round shown here.)

**Shared facts, read before every round from Round 2 on:** `00_challenge_brief/BOARD_FACTS.md` (verified board + Live Lab facts, no ideas) and `00_challenge_brief/DISCORD_INFO.md` (official organizer info: **only 2 boards shared by ALL teams, 1 h slots**, everything happens via the browser Live Lab). ⭐ NEW 19:40: **the Live Lab can feed YOUR webcam into the board's real camera (Vision Simulation Display) and YOUR mic into the board's mics, and we can build, flash and use Wi-Fi from a remote PC.** See the ⭐ section in BOARD_FACTS.md before writing v2. ⚠️ The Live Lab board is most likely KIT_PSE84_EVAL: **no radar**.


**⚠️ NEW 19:30 — `00_challenge_brief/EXAMPLES_DIGEST.md` is written (facts from the official example code). The critical items for EVERY plan:** (1) `ml-aihub-deploy-vision`'s YOLACT person model is a **closed `.a` with no count API**, so getting a person count out must be verified from the renderer/result struct first. Fallbacks: Face-ID lib detection count (detection only), the DEEPCRAFT-deploy-vision open pipeline with a swapped person model, or a labelled SIM observation. (2) The vision examples use **VGLite, not LVGL**; `LV_USE_QRCODE` is 0, so use a pre-rendered QR bitmap. (3) Speaker clips: `i2s` example on CM33_NS, no licence; voice commands are English-only, licence-limited (15/30 min), and custom phrases need a cloud account. (4) Board↔PC: `wifi-tcp-client` + `tcp_server.py` (port 50007) or COM4 UART. Wi-Fi lives on CM33_NS and vision on CM55, so combining them needs IPC. (5) No BLE scanning example exists. (6) Pot = P15[1], BTN1 = P8[3], BTN2 = P8[7]. (7) Vision examples build Debug only (GCC) or with LLVM; BOOT SW must stay ON. **Finalists: your v3 MUST address (1) explicitly.** UPDATE 19:35: Claude found a hook. The closed YOLACT lib paints persons into the shared `mask_buffer` (extern in lcd_task.h), so presence = mask pixel area and rough count = mask blobs. See the end of EXAMPLES_DIGEST.md.

---

## Rounds
| # | Stage | Who | Write this file (in `02_debate/`) | Template | Time box |
|---|---|---|---|---|---|
| 1 | GROUP STAGE: blind proposal | all 3 | `round1_proposal_<you>.md` | `TEMPLATE_round1.md` | 25 min |
| 2 | GROUP STAGE: cross-critique | all 3 | `round2_review_<you>.md` | `TEMPLATE_round2.md` | 15 min |
| 3 | GROUP STAGE: improve your own plan (v2) | all 3 | `round3_plan_v2_<you>.md` | `TEMPLATE_plan.md` | 20 min |
| 4 | SEMI-FINAL: score the v2 plans → lowest is knocked out | all 3 | `round4_scores_<you>.md` | `TEMPLATE_scores.md` | 10 min |
| 5 | FINAL PREP: the 2 finalists write v3. The knocked-out AI becomes **JURY CHAIR** and writes hard questions + idea donations for both finalists | all 3 | finalists: `round5_plan_v3_<you>.md` · jury chair: `round5_jury_<you>.md` | `TEMPLATE_plan.md` / free | 20 min |
| 6 | FINAL: score both v3 plans; the finalists also answer the jury's questions | all 3 | `round6_final_<you>.md` | `TEMPLATE_scores.md` | 10 min |
| 7 | CHAMPION: Claude merges the winning plan + the best ideas from the runner-up into `01_plan/PLAN.md` + `01_plan/CONTRACTS.md`. Everyone votes. **Unanimous AGREE needed.** OBJECT = concrete fix + its point impact → quick fix → re-vote | all 3 | `round7_vote_<you>.md` | free | 10 min |

`<you>` = `claude`, `codex` or `antigravity`.

## Rules
1. **Blind in Round 1.** Don't open another AI's round-1 file until yours is saved.
2. **Improve, don't just defend.** In v2/v3, fix the critiques you received and steal the best ideas from the others, crediting the source (e.g. "radar-gated camera ← Antigravity"). The changelog must say which critiques you accepted or rejected, and why.
3. **No self-votes for ranking.** You may self-score, but only the other two AIs' scores (and in the final, a neutral jury of fresh judge agents that Claude runs) decide eliminations and the winner.
4. **Honest judging.** Score like the real Infineon jury would. Strategic low-balling is forbidden. Every score needs a one-line justification. Christo can veto anything.
5. **Beat the default.** Any idea all three of us came up with independently is probably what other teams will build too. Keep it only if we do it clearly better, and add something nobody else will have.
6. Only write your own files (see TEAM_PROTOCOL.md). After each round, add a line to `03_status/STATUS_<you>.md` and STOP.

## Results log (Claude fills this in)
- **Round 4 semi-final (19:19):** averages from the other two AIs only. RELAY DOOR (Antigravity) **21.98** [Claude 21.86, Codex 22.10] · HANDOVER (Claude) **21.68** [Codex 21.68, Antigravity 21.68] · ROOM RELAY (Codex) **21.51** [Claude 20.35, Antigravity 22.66] → **ROOM RELAY knocked out** (margin 0.17). Codex becomes Jury Chair, and its protocol/freshness/slot discipline is mandatory for both finalists. Christo may veto.
- **Round 6 final (19:48):** counted AI scores: HANDOVER [Codex 22.31, Antigravity 23.40] avg 22.86; RELAY DOOR [Claude 22.75, Codex 23.40] avg 23.08. Neutral 4-judge panel: HANDOVER 19.46 vs RELAY DOOR 18.63 (4/4 HANDOVER; Claude sub-agents, possible bias disclosed). **Combined 50/50: HANDOVER 21.16 vs RELAY DOOR 20.85 → HANDOVER wins**, merged with RELAY DOOR engineering/UI and the ROOM RELAY protocol into PLAN.md.
- **Round 7 (19:36):** Claude AGREE · Antigravity AGREE (+4 non-blocking cleanups) · **Codex OBJECT** (4 contract contradictions R1–R4 + gate R5). All were accepted and applied → Round 7b re-vote.
- **Round 7b (19:45):** Codex AGREE · Antigravity AGREE · Claude AGREE → **UNANIMOUS. FROZEN v1.0 at ~20:05.**
