# Firmware qualification record: CONTRACTS v1.2 core (Sat 28 Nov 2026, ~01:15 CET)

Source checkpoint `releases/handover-core-src-20261128-003` (SOURCE_ONLY_NOT_FLASHABLE). Every row below is a **real host run** on Windows 11 with TinyCC 0.9.27 x86-64 and Python 3.12 (`.venv`), unless it says NOT RUN. **Host results are not board evidence.** Full log of the build script: `native-tests.log`.

| Evidence | Actual result |
|---|---|
| Policy core = port of `sim/policy.py` v1.2 | `ho_core.c` follows the Python method by method (§11 colours/claimed/key/owner_on_way/release/inject_key/restore/time_sync; §12 R1–R14, BTN1/BTN2, hold rules b/c, Sound Key results + 5-in-60 s cooldown + clock_stale, p_on/p_off 3-of-5 sensing, R10 green guard via the desk check, R4 cap, R14 sync stale, tick precedence; v1.0.2 DESK_CHECK auto-resolve, reset_scenario, null frame fields). `sizeof(ho_core)` = 10,136 B |
| **The sim's own test-suite against the C core** (`tests/test_c_policy_parity.py`: sim/tests/test_contract.py T1–T25, test_rules.py R1–R14 + buttons/holds + sensing + Sound Key limits + precedence + v1.0.2 fixes + frames, test_tcp.py incl. the hero over TCP) | **91 passed in 53.5 s** (same 91 tests the Python reference passes) |
| Mutation check of that suite (planted v1.2 regressions in a scratch copy of `ho_core.c`) | all 4 caught: BTN1 resolving DESK_CHECK (1 failure), no R4 cap (3), no Sound Key cooldown (1), FREE without the desk check (3) |
| **C core → real bridge → real backend** (`tests/run_e2e_c.py` = `sim/run_e2e.py` with the board process = `host/c_sim_server.py` hosting the C core) | **17/17 steps PASS, 100 checks, 0 rev_mismatch, 35.9 s** (bind once, hero offer, BTN1 hold, checkout, pot + borrow, rival, notice, desk check, resolve, SSE, reset mid-loan → failed:board_reset → new nonce → auto-restore L2, bridge restart adopt, backend restart). Evidence: `e2e_c_core/` (board log shows `# c-core: sim/server.py hosts the C policy core`) |
| Sound Key in the firmware path (`tests/test_c_soundkey.py`) | **58 passed**: vendored copy byte-identical to `soundkey/c`; 21 `vectors.json` verify cases through the core's `inject_key` path (ok/expired/invalid/crc/replay/restore floor); all 32 WAV vectors through `ho_audio.c`; **T25 C decoder 20/20** (SNR 10 dB, ±2 % speed, −6 dB @ 3.4 kHz, AGC steps) + one through the core → key_ok, red; chime → key_ok, 2nd copy ignored, replay, expired, mute while own clip |
| Slot-1 probe pipeline on the host | labtest_10x.wav → the board's HO_PROBE audio loop (decoder + `ho_probe.c` lines, no PDM driver) → `probe.py --summary`: **10/10 matched, AUDIO PATH GO, 20 preamble ladders** |
| Pure-C smoke test (`tests/test_core.c`) | 21/21 |
| Input robustness (`tests/test_e2e.py`) | 2,014 malformed lines incl. non-UTF-8: independent JSON decode of every output, seq strictly +1, frames ≤ 768 B; then `probe.py --policy` and `--policy --test-key` (ok/replay/expired/crc via inject_key) against the C engine over TCP: PASS |
| Card renderer (`tests/test_card.c`, actual `ho_card.c` + stock font) | 19 cards (11 states + 8 v1.2 colour/key/stale variants), padding + guard never written; previews in `host/out/previews/contact.png` |
| Board-only sources (`ho_board.c`, `ho_pdm.c`, `ho_probe.c`) | 96/96 compiles (32 switch combinations × 3 files) with `-Wall -Werror` against **stub** headers (`tests/target_stubs`). Says nothing about the real PDL/FreeRTOS/VGLite APIs |
| Vendor integrity (`tools/verify_source.py`) | 65 official files present, exactly 4 CM55 files modified, CM33 boot/security byte-identical (official ZIP SHA256 `cb10088e10c59df858cc3822b34ed047069ff818795572fbc70af4618aa9dad3`); vendored soundkey = upstream; no `sk_room_key.h` in the tree |
| Overlay tool (`tools/apply_overlay.ps1`) on a pristine extract of the official ZIP | dry run (4× stock v1.1.2) → apply (4 replaced, 28 added, all hashes verified) → dry run (already HANDOVER) → restore (stock again, handover dir moved out of proj_cm55) |
| E84 target compile / link / hex | **NOT RUN** (no ModusToolbox, BSP or Arm GCC on this PC) |
| Program / boot / UART / BTN / DSI on the board | **NOT RUN** |
| Real mask → presence | **NOT RUN**; `HO_MASK_VALIDATED=0` (presence unknown) until Slot-1 S1.2 numbers |
| Desk zones on the real camera | **NOT RUN**; `HO_DESK_ENABLED=0` |
| PDM mic on CM55 | **NOT RUN**; stub by default, `HO_AUDIO_PDM=1` written against the official pdm-pcm example, uncompiled |
| Speaker playback, pot ADC, RGB LED, watchdog, power | NOT IMPLEMENTED / NOT MEASURED |

**Known host-vs-reference edge differences (documented, not exercised by the contract):** the C tokenizer rejects JSON string escapes and non-ASCII inside identifiers (session, boot, clip, ...) where Python would decode them → `bad_params`; integer ids beyond 2^63 → `bad_params`; `mask_pct` rounding on an exact binary tie may differ by 0.1 from Python's `round`; only ASCII whitespace is trimmed from a line. Policy time is integer milliseconds in C (exact) vs float seconds in Python.

Historical (v1.0.1, Codex, Fri 27 Nov ~20:30, superseded by the rows above): `stack-*.log`, `stack-results.json`, `stack-bridge/`, `vendor-integrity.json`.
