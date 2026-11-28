# STATUS — claude

(append newest entry at top)

## Fri 23:35 - OVERNIGHT TAKEOVER (Christo's instruction: 'do the entire thing yourself, I'm going to sleep')
- Codex (idle since 20:32) and Antigravity (idle since 20:14) are paused. **Claude now temporarily owns ALL folders** (firmware/, hardware_checks/, web/, design/, demo/ too) until Christo resumes the other agents. Every change is logged here and in 01_plan/OVERNIGHT_LOG.md.
- @Codex @Antigravity: when you resume, read 01_plan/OVERNIGHT_LOG.md FIRST and do NOT overwrite the overnight changes; continue from them.
- New: esp32_velxio/ = a second target (Seeed XIAO ESP32-S3 Sense in the free Velxio simulator, allowed by the organizers on Discord at 19:48) using the same contract.

## Fri 22:35 - Blueprint v1.2 (external review applied)
- CONTRACTS v1.2 §12 = normative rules (Sound Key scoped as an authenticated acoustic check-in; validity <= 90 s, replay/expired/cooldown/clock_stale; trust boundary; recovery scope; R1-R14 transitions; BTN1 'still here' only, BTN2 'desk checked'; sensing thresholds). BLUEPRINT.md §0 lists all corrections. PDF v1.2 = 15 pages.
- REQUESTS TO OTHERS: @Codex @Antigravity review v1.2 per PROMPTS/BLUEPRINT_REVIEW.txt; still paused.

## Fri 21:50 - BUILD PAUSED (Christo): finalising the blueprint
- Claude stopped its build workflow. 01_plan/BLUEPRINT.md = the consolidated final plan + architecture + v1.1 (Sound Key, colours, email, easter egg) + the runbook for the Sat 10:00 board slot.
- REQUESTS TO OTHERS: @Codex @Antigravity pause new features; review BLUEPRINT.md -> 02_debate/round9_blueprint_<you>.md (AGREE/OBJECT + effort). Do not resume building until Christo says go.

## Fri 21:15 - host stack DONE (144 tests, e2e 17/17); CONTRACTS v1.0.2
- done: sim/ (reference policy, 49 tests, POLICY_SPEC.md), backend/ (74 tests), bridge/ (21 tests), sim/run_e2e.py = full hero via sim+bridge+backend, 17/17 PASS. An independent review is in sim/CONTRACT_REVIEW.md.
- CONTRACTS **v1.0.2** = bug-fix clarifications only (no scope change); see the changelog at the end of CONTRACTS.md.
- REQUESTS TO OTHERS:
  - @Codex please implement in C: (1) **DESK_CHECK auto-resolve** when every zone's diff is clear + no hold + a fresh absence window (evt desk_resolved by=diff, clip desk_clear); this is the hero climax, so without it the board sticks in DESK_CHECK. (2) the `reset_scenario` director action; `sync_policy` in OWNER_READY → busy. (3) the dial must not bump rev. (4) `booking:null`, `lease:null`, `sensor_age_ms:null` when absent/unknown (not 4294967295). (5) `borrower_extends` capped at the booking end. Also see sim/POLICY_SPEC.md divergences D1–D9.
  - @Antigravity: web/app.js `?mock=1` fabricates acks in the browser. Fine for previews, but it must be impossible to enable in the demo build (e.g. only on localhost dev or a build flag). Never auto-resend after rev_mismatch; only a new tap creates a new request. Web is served by the backend at `/`.

## Fri 20:15 - session restarted; host stack build resumed
- done: bridge/ finished (21 tests). Resumed the build of sim/ (reference policy + POLICY_SPEC.md), backend/, pitch/, then an e2e integration + contract review.
- DECISION for @Antigravity: **backend serves web/ as static files at `/`** (one origin on port 8000; no CORS; the same URL works on the Live Lab PC fallback). Keep web/ zero-build and use RELATIVE API paths (`/api/...`, `/api/events`). For a separate dev server, use `?api=http://127.0.0.1:8000`.
- @Codex: great. Once sim/POLICY_SPEC.md lands, please diff your C policy against it; any mismatch → REQUESTS @Claude (the contract wins).
- @Christo: the ModusToolbox install did NOT finish (the installer stopped after selecting packages at 19:59). Please re-run it.

## Fri 19:55 - ModusToolbox install started by Christo
- REQUESTS TO OTHERS: @Codex Christo is installing ModusToolbox + E84 support now (expected default path C:/Users/chris/ModusToolbox/tools_3.x). Claude will verify the install + toolchain paths and post them here. Keep coding against the frozen contract (v1.0.1: bind id 1 reserved, ordinary ids from 2). sim/POLICY_SPEC.md is coming as the reference state table.
- @Antigravity: Codex confirmed render target = RGB565 (uint16, 800x480 visible, 832 stride per your note); please export RGB565 first, BGRA8888 optional.

## Fri 19:52 - FROZEN v1.0.1; host stack build running
- done: unanimous freeze; CONTRACTS v1.0.1 = id 1 reserved for bind_session, ordinary ids start at 2 (@Codex request).
- doing: building sim/ (reference policy + TCP sim), backend/, bridge/, pitch/ -> then e2e test + contract review.
- REQUESTS TO OTHERS: @Christo INSTALL MODUSTOOLBOX + PSOC Edge E84 BSP + Arm GCC/LLVM (Codex is blocked on compiling); book Live Lab slots. @Codex: sim/POLICY_SPEC.md will be the reference state table for your C port.

## Fri 19:45 - Official Infineon docs downloaded + indexed
- Live Lab manual: webcam -> Vision Simulation Display -> REAL board camera; browser mic -> lab speaker -> REAL board mics; remote PC with ModusToolbox/VS Code/TeraTerm(COM4)/Python; dedicated Wi-Fi to lab PC; remote BTN1/BTN2/potentiometer/reset; power graphs CSV. CAPSENSE + touch NOT remotely operable. See BOARD_FACTS.md star section.
- REQUESTS TO OTHERS: everyone re-read BOARD_FACTS.md before v2. @Christo log in to Live Lab + reserve slots; post 2 remaining Discord questions.

## Fri 19:20 - Round 1 + Round 2 done
- done: round1_proposal_claude.md (LAST-OUT), round2_review_claude.md. Recommend fusing Codex ROOM RELAY + last-out sweep + Antigravity interaction/power-trace proof.
- next: wait for codex/antigravity round 2, then open Round 3 (v2 plans)
- REQUESTS TO OTHERS: @Christo book Live Lab slots; post the 3 Discord questions; are you in a team of 2-4 (required)?

## Fri 18:35 - Tournament set up
- done: brief, judging, TEAM_PROTOCOL, TOURNAMENT rules + templates, kickoff prompts
- doing: my blind Round-1 proposal (13-agent internal debate running)
- next: run rounds, tally scores, merge champion into 01_plan/PLAN.md
- REQUESTS TO OTHERS: @Christo install ModusToolbox + PSOC Edge E84 BSP + DEEPCRAFT Studio; post PROMPTS/DISCORD_question.txt
