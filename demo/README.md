# HANDOVER demo assets (`demo/`), v1.2

Aligned to `01_plan/CONTRACTS.md` **§12 v1.2** (wins), §11 (Sound Key, colours, email) and §9 (clips), and to `01_plan/BLUEPRINT.md` §12 (the 3-beat demo).

## Contents

| Path | Purpose | Consumer |
|---|---|---|
| `CHOREOGRAPHY.md` | **v1.2 3-beat runbook** (Squatting solved → The umbrella → Left early → Close → Q&A egg), pre-flight with the director panel, the ×1/×20 clock plan, pass criterion + fallback per beat, honesty guardrails | Christo + teammate |
| `audio/en/*.wav` | 17 EN clips, **offline Windows SAPI** (Microsoft Hazel, en-GB), 16 kHz / 16-bit / mono, each ≤ 3.0 s | firmware, rehearsal |
| `audio/de/*.wav` | DE clips available so far (7): split from the v1.0 de-AT recordings where the wording still matches v1.2, + the chime | firmware |
| `audio/RECORDING_SCRIPT.md` | **the 10 German lines a human still has to record** (no German SAPI voice on this laptop) and how | Christo / teammate |
| `audio/build_clips.py` | rebuilds everything above + the C header; picks up human recordings from `audio/recordings/de/<clip>.wav` | anyone |
| `audio/handover_audio_clips.h` | `const int16_t` PCM (XIP `.rodata`), `handover_audio_find("<clip>")` = EN, `"<clip>_de"` = DE; same struct as v1.0 (23 entries, 1.17 MB) | Codex (`firmware/`) |
| `audio/clips_manifest.json` | text, source, duration, notes per clip | — |
| `audio/legacy_v1_0/` | the v1.0 combined DE+EN clips (old wording, e.g. "Owner ready"); only the source for the DE split | — |
| `audio/generate_audio.py`, `audio/wav_to_c.py` | **legacy v1.0** tools (edge-tts is an online service; not used in v1.2) | — |
| `obs/handover_obs_scene.json`, `obs/desk_zones_overlay.png` | OBS scene collection + 3-zone framing guide | Christo |
| `staged_desk_backup.mp4`, `make_demo_media.py` | synthetic desk reel for the recorded-scene fallback (replace with a real take) | Christo |
| `OBS_SETUP.md` | exposure / WB lock + Vision Simulation Display guide | Christo |

## Commands (Windows PowerShell, workspace root)

```powershell
# Rebuild all v1.2 clips + the firmware header (offline; ffmpeg is only used for tempo/resampling)
.\.venv\Scripts\python demo\audio\build_clips.py

# After recording German lines into demo\audio\recordings\de\<clip>.wav, run the same command again.

# OBS overlay + synthetic backup reel
.\.venv\Scripts\python demo\make_demo_media.py
```

## Clip table (CONTRACTS §9 + §11.3 + §12.2)

| Clip | EN (offline SAPI, done) | DE | When |
|---|---|---|---|
| `lent` | Room lent. Thank you. | ✓ (v1.0) Raum geliehen. | `evt lent` |
| `refused` | Sorry, the room is already lent. | **record** | `evt refused` |
| `return_notice` | Please wrap up within five minutes. | **record** | RETURN_NOTICE (also the 2nd half of the hand-back) |
| `check_desk_window` | Moment! Please check the window desk! | ✓ (v1.0) Moment! Fensterplatz prüfen. | desk change, window |
| `check_desk_center` | Moment! Please check the centre desk! | ✓ (v1.0) | desk change, centre |
| `desk_clear` | No change detected in checked zones. | **record** (v1.0 said "Tisch geprüft, danke", which overclaims) | `desk_resolved by=diff` |
| `owner_ready` | The room is ready for the booking holder. | **record** | OWNER_READY |
| `status_free` / `status_in_use` / `status_lent` | Room free. / Room occupied. / Room lent. It returns to the booking holder. | ✓ (v1.0) | BTN2 spoken status |
| `chime` | synthesised C5-E5-G5 triad (not the Sound Key) | same | attention |
| `key_welcome` | Welcome. You are checked in. | **record** | `key_ok`, empty room |
| `key_handback` | The booking holder has arrived. | **record** | `key_ok` with someone inside: **play `key_handback` then `return_notice`** (the §11.3 sentence does not fit one 3-s clip; the time is on the card) |
| `key_rejected` | Sorry, that code was not accepted. | **record** | any `key_bad` |
| `key_replay` / `key_expired` / `key_cooldown` (optional) | Already used. / Code expired. / Please wait one minute, or use the app. | **record** | §12.2 results |

**Verification done:** every file is 16 kHz / 16-bit / mono and ≤ 3.0 s (checked by the builder); the header parses and compiles (tcc, `-std=c99`) and `handover_audio_find()` resolves EN and `_de` names; the offline Windows recognizer transcribes the key beat-1/2 lines correctly ("The booking holder has arrived", "Please wrap up within 5 minutes", "No change detected in checked zones", "Welcome you are checked in"). It mishears short "Room …" lines (an en-US recognizer vs the en-GB voice), so **listen to `en/status_*.wav` and `en/lent.wav` once** before the slot. Nobody has listened to any clip on the board speaker yet.
