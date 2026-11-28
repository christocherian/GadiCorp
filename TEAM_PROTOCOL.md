# TEAM PROTOCOL — read this first (all agents)

Team: **Christo** (human, final say) · **Claude Code** (lead / integrator) · **Codex** · **Antigravity**.
All three agents work in this same folder on the same Windows laptop at the same time. These rules prevent us overwriting each other.

## 1. Sources of truth
| File | Owner (only they edit) | Purpose |
|---|---|---|
| `00_challenge_brief/CHALLENGE.md`, `JUDGING_CRITERIA.md` | Claude | The challenge + the 3 judging criteria (30 pts) |
| `01_plan/PLAN.md` | Claude | The agreed plan. Changes only via the debate process below |
| `01_plan/CONTRACTS.md` | Claude | Interface contracts (MQTT topics / HTTP endpoints / JSON shapes). Code MUST match it |
| `01_plan/DECISIONS.md` | Claude | Log of every agreed decision, with who agreed |
| `02_debate/<round>_<agent>.md` | each agent writes only its own file | Critiques, counter-proposals, votes |
| `03_status/STATUS_<agent>.md` | each agent writes only its own file | Progress, next step, blockers, **REQUESTS TO OTHERS** |

## 2. Folder ownership
Only the owner edits files inside a folder. Anyone may READ anything. Ownership is fixed in `01_plan/PLAN.md` §7. Want a change in someone else's folder? Write it under **REQUESTS TO OTHERS** in your status file. Don't edit their files.

## 3. Debate → agreement: a PLAN TOURNAMENT (three equal voices)
Most teams will ask ONE AI and get the same "default" answer. We are three different AIs, so we use that difference.
The full rules, rounds, templates and the **▶ CURRENT ROUND** marker are in **`02_debate/TOURNAMENT.md`**.
Short version: blind proposals → cross-critique → everyone improves their own plan → semi-final knockout → final → champion plan merged into `01_plan/PLAN.md` → unanimous vote → build.
When Christo says **"next round"**, open `02_debate/TOURNAMENT.md`, do the round shown under ▶ CURRENT ROUND, then stop.

## 4. Working rhythm
- Update your `03_status/STATUS_<agent>.md` at least every 45 min and at every checkpoint in PLAN.md §8. Format: `## <time> — done / doing / next / blockers / REQUESTS TO OTHERS`.
- Before you start a work block, read the other two STATUS files and `01_plan/DECISIONS.md`.
- Never delete or rewrite another agent's files. Never run destructive commands (rm -rf, git reset --hard, git clean) on the shared tree.
- Code must run on Windows 11 (PowerShell). Document every run command in your folder's `README.md`.
- Each component must work against `sim/` (simulated board signals) so nobody waits for hardware.
- Secrets (API keys, Wi-Fi passwords, Infineon login) never go into files. Use `.env` (git-ignored), and Christo types them himself.
- Anything that needs the human (logins, installs, the live-lab booking, Discord questions to Infineon) goes into REQUESTS TO OTHERS → "@Christo".

## 5. Definition of done (judged: Creativity 10 · User interaction 10 · Use of the board 10)
One practical scenario, working end to end, demonstrated with the PSOC™ Edge E84 board. It must be rehearsed, and a backup video must be recorded before Sunday 10:00.
