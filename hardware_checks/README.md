# HANDOVER hardware qualification (CONTRACTS v1.2)

**No hardware gate has been passed yet.** All checkboxes stay empty until a Live Lab run fills them. Host results (`firmware/reports/`) never count as board evidence.

| file | what |
|---|---|
| `slot1.md` | Sat 28 Nov 10:00–11:00 CET runbook (BLUEPRINT §14 / PDF p.15): target ID, stock vision, probe build, audio path, bridge `--probe`, evidence export |
| `slot2.md` | on-board gates: stale sensing, Sound Key check-in + replay + expired, two borrowers at once, power-cycle recovery, desk, buttons, power, recording |
| `probe.py` | the COM4 tool: read-only monitor (+ `#P` probe lines), `--policy` active demo test, `--test-key` on-board verify, `--summary` of a log |
| `slot1_audio/` | the test chime WAVs (PUBLIC test key) + expected payloads |
| `runs/` | probe logs (`<stamp>.ndjson`, UTC host timestamps, up/down/probe/diagnostic) and the slot results files |

```powershell
python hardware_checks\probe.py --port COM4 --seconds 60          # monitor; sends nothing
python hardware_checks\probe.py --port COM4 --policy              # ACTIVE, unbound board only (reset first)
python hardware_checks\probe.py --summary hardware_checks\runs\<file>.ndjson
```
Only one program owns COM4: close Tera Term and the bridge first. Install `pyserial` if needed (`python -m pip install pyserial`). `--policy` switches to `injected_observation` (labelled) and proves the on-board policy, not the camera or the mic. The TCP option (`--tcp 127.0.0.1:50008` against `firmware/host/serve.py`) is simulator evidence only; host rehearsal: `python firmware/tests/test_e2e.py`.
