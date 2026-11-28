# HANDOVER firmware (CM55 policy core + board adapter), CONTRACTS v1.2

Base: the official `mtb-example-psoc-edge-ml-aihub-deploy-vision` v1.1.2 in `app/` (boot/security projects byte-identical; exactly 4 CM55 vendor files modified: `proj_cm55/Makefile`, `source/main.c`, `source/inference_task.c`, `source/lcd_task.c`). Our code is in `app/proj_cm55/source/handover/`.
**Status: SOURCE ONLY. No E84 build, hex, flash or hardware run has happened yet** (ModusToolbox is not installed on the build PC; the build happens on the Live Lab PC, see `hardware_checks/slot1.md`).

## What is in `source/handover/`
| file | role | tested where |
|---|---|---|
| `ho_core.c/.h` | the policy + protocol endpoint: a line-by-line port of `sim/policy.py` (POLICY_SPEC v1.2: §11 colours/claimed/key/owner_on_way/release/inject_key/restore/time_sync, §12 R1–R14, BTN1/BTN2, hold rules, Sound Key results + cooldown + clock_stale, p_on/p_off sensing, R10 green guard, R4 cap, R14 sync stale, tick precedence; v1.0.2 DESK_CHECK auto-resolve, reset_scenario, nulls). Portable C99, no heap/RTOS/libm, integer policy ms | host: the sim's own 91 tests, run against this C code |
| `ho_json.c/.h` | fixed-size JSON tokenizer (192 tokens, depth 12, last duplicate key wins like Python) | host |
| `ho_audio.c/.h` | Sound Key audio adapter: 16 kHz PCM → `sk_decoder` → sink (payload / garbled) → policy key event; mute for own clips | host: vectors, 32 WAVs, T25 20/20 |
| `ho_probe.c/.h` | Slot-1 probe lines `#P {...}` (frame/mask/desk, tone energies, payloads) | host: labtest WAV → 10/10 → `probe.py --summary` |
| `soundkey/` | VENDORED copy of `soundkey/c` (see `soundkey/VERSION.txt`, hashes checked by `tools/verify_source.py`) | upstream 331 checks; here vectors + WAVs |
| `ho_board.c/.h` | CM55 adapter: policy task (sole UART writer, 10 ms tick in §12.5 order: observations → BTN1/BTN2 → keys → host lines sorted by id → timers), mask + desk-zone adapters on the stock pipeline, key queue, audio task | **board only**: compiled on the host against stub headers only |
| `ho_pdm.c/.h` | PDM mic capture: **stub by default**; `HO_AUDIO_PDM=1` = implementation modelled on Infineon's `pdm-pcm` v2.2.0 example (both channels, IRQ on ch 3, ring of 8×320, low-priority task). **Unverified on hardware** | board only, stub-compiled |
| `ho_card.c` | door card: colour table, border patterns, sub-lines, Sound Key banners, BTN2 hint, sync-stale badge (assets copied from `design/generated`) | host: 19 rendered cards |
| `ho_mask.c/.h` | stride-aware mask pixel count | host |

Build switches (`HO_DEFINES="..."`, never `DEFINES=` on the make command line): `HO_PROBE` (probe lines), `HO_AUDIO_PDM` (mic), `HO_PDM_MIC` (0 left/ch2, 1 right/ch3), `HO_MASK_VALIDATED` (use the mask for presence; 0 = presence unknown), `HO_DESK_ENABLED` (+ `HO_DESK_THRESHOLD`, `HO_DESK_Y0/Y1`, `HO_DESK_GMAX`), `HO_HAVE_ROOM_KEY` (set by `-RoomKey env|test`), `HO_DEMO` (default 1). Defaults are the safe ones: no mask claim, no desk claim, no mic, no room key (= every key `invalid`).

## Host build + tests (this PC, TinyCC; from `C:\Users\chris\Desktop\hackathon`)
```powershell
./firmware/host/build.ps1                                 # everything below in one go (~70 s)
.venv\Scripts\python -m pytest firmware\tests\test_c_policy_parity.py -q   # sim/tests (T1-T25, R-rules, TCP) on the C core
.venv\Scripts\python -m pytest firmware\tests\test_c_soundkey.py -q        # vectors.json, WAVs, T25, Slot-1 pipeline
.venv\Scripts\python firmware\tests\run_e2e_c.py --sim-port 7561 --ctl-port 7562 --api-port 8971   # C core -> real bridge -> real backend, 17 steps
.venv\Scripts\python firmware\host\c_sim_server.py --port 7001 --ctl-port 7002   # sim/server.py hosting the C core (control port as in sim/README.md)
python firmware/host/serve.py --port 50008 ; python hardware_checks/probe.py --tcp 127.0.0.1:50008 --policy
```
`cpolicy.py` loads the core as a DLL (`host/out/ho_host.dll`) behind the `BoardPolicy` interface; `HO_HOST_DLL=<dll>` runs the suite against another build (used for the mutation check). TinyCC is a host-only compiler ([official release](https://download.savannah.gnu.org/releases/tinycc/), archive SHA256 `34a721949a2583fdff725312da092fa0f5f1f284b702e6f811c6954714faabb2`); never use it for the Arm image.

## Target build (Live Lab PC with ModusToolbox 3.7+, GCC Arm, KIT_PSE84_EVAL BSP)
Route A, no internet needed: copy the lab's stock vision project and overlay ours, then build:
```powershell
.\firmware\tools\apply_overlay.ps1 -Target $HO -DryRun ; .\firmware\tools\apply_overlay.ps1 -Target $HO
.\firmware\build_target.ps1 -ProjectPath $HO -RoomKey test -HoDefines "HO_PROBE=1 HO_AUDIO_PDM=1" [-Program]
```
Route B: Project Creator → `KIT_PSE84_EVAL_EPC2` → Browse for application → `firmware/app` (needs GitHub for `make getlibs`). The target stays **GCC_ARM Debug hardfp** (the vendor base rejects GCC Release). `build_target.ps1` writes `ho_build_id.h`; the board prints `# HANDOVER build=<id> contract=v1.2 …` at boot. Room key: `-RoomKey env` runs `soundkey/gen_key_header.py` from `SOUNDKEY_ROOM_KEY_HEX` (same value as the backend `.env`; compare `key_fp=`); `-RoomKey test` = the PUBLIC test key, lab only, labelled `-TESTKEY`. `sk_room_key.h` is git-ignored and refused by `verify_source.py`; never commit or share it. `apply_overlay.ps1 -Restore <backup>` puts the stock files back.
Do not provision keys, switch QSPI/OSPI or touch extended boot/security to fix an application build. Slot procedures: `hardware_checks/slot1.md`, `slot2.md`.

## Honest limits (what only the lab can show)
Presence from the real mask (`HO_MASK_VALIDATED` stays 0 until Slot-1 S1.2 numbers), the desk zones on the real camera, PDM on CM55 (symbols/IRQ/channel/rate), the UART/RTOS timing, the card on the real DSI panel, BTN1/BTN2 GPIO, power. Not implemented: speaker playback (clips are events only), the pot ADC (dial 20 min), RGB LED, watchdog, Wi-Fi. ECO adds a 1 s inference delay; no power saving is claimed until measured. The QR asset still points to loopback (`HO_QR_VERIFIED=0` shows DEMO QR).

Releases under `releases/` are source checkpoints marked SOURCE_ONLY_NOT_FLASHABLE until a real combined hex exists (`tools/snapshot_release.py --hex <real.hex> --build-log <log>`). Lab bundle: `python firmware/tools/package_lab.py` → `handover-lab-source-kit.zip` + `.sha256`.
