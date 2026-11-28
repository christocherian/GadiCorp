# OVERNIGHT PLAN: the 12 tasks, with how to check whether each is DONE
The full task instructions (the exact prompts Claude's agents got) are in `01_plan/overnight_workflow_tasks.js`; search for each label. The specs are `01_plan/CONTRACTS.md` (**§12 v1.2 wins**, then §11 and v1.0.2), `01_plan/BLUEPRINT.md` (§0 first) and `01_plan/V1_1_DELTA.md`.
Python tests: `.venv\Scripts\python -m pytest <folder>` from `C:\Users\chris\Desktop\hackathon`.

| # | Label | Folder(s) | DONE when |
|---|---|---|---|
| 1 | A:soundkey | soundkey/ | `pytest soundkey` is green, `soundkey/vectors.json` exists, and the C harness result is noted in soundkey/README.md |
| 2 | A:backend | backend/ | `pytest backend` is green; the endpoints chime.wav, inbox, magic (GET confirm / POST act), time_sync, restore and diagnostics exist; web is served at `/` |
| 3 | A:sim | sim/ | `pytest sim` is green incl. T17–T25 + R1–R14 tests; `sim/POLICY_SPEC.md` says v1.2 |
| 4 | A:bridge | bridge/ | `pytest bridge` is green; `--probe` and `--mqtt` modes are documented in bridge/README.md |
| 5 | A:web-design-demo | web/ design/ demo/ | web has the booker chime, inbox, colours, judge drawer and staff view; no mock acks in normal mode; demo/CHOREOGRAPHY.md is the v1.2 3-beat version; demo/audio has the clips |
| 6 | B:firmware | firmware/ hardware_checks/ | the C host harness passes the v1.2 scenarios; `firmware/handover-lab-source-kit.zip` is refreshed; `hardware_checks/slot1.md` + `slot2.md` exist |
| 7 | B:esp32-velxio | esp32_velxio/ | `esp32_velxio/handover_xiao/` sketch + README with the exact Velxio steps; the portable C parts compile with TinyCC |
| 8 | integrate | sim/ backend/ bridge/ soundkey/ web/ firmware/host/ esp32_velxio/ | `sim/E2E.md` contains a real `run_e2e.py` output covering steps (a)–(h) |
| 9 | review:contract | read-only | a defect list exists (in the workflow result or `02_debate/`) |
| 10 | review:security | read-only | same |
| 11 | fix | as above | the review findings are fixed and all suites are re-run green |
| 12 | ship | repo root | `.gitignore`, `git init` + an initial commit (NO remote, NO push), `README.md`, `MORNING_REPORT.md` |

**Hard rules for whoever works on this:**
- Honest test results only.
- No secrets in files; no push.
- Don't send emails or create accounts.
- Append what you did to `01_plan/OVERNIGHT_LOG.md`.
- Only edit the folders of the task you're doing.
