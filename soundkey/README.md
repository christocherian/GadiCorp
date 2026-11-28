# soundkey/ : the Sound Key codec (Python reference + portable C)

**What it is (CONTRACTS §12.1 wording):** an *authenticated acoustic check-in*. The booker's
logged-in phone plays a 2.44 s chime that carries a one-time, time-windowed code; the door board
hears it, decodes it and checks the HMAC. Identity comes from the booking account (only the booker
can fetch the chime); proximity comes from the board's microphone. It is **not** encryption, not
identity proof and not certified presence proof: a live accomplice can relay the sound.

Spec sources: `01_plan/CONTRACTS.md` §11.4 + **§12.2 (wins)**, BLUEPRINT §0 + §7.

## Files
| Path | What |
|---|---|
| `py/codec.py` | Python reference: payload, verify, replay ring, guard, modulator, streaming decoder. Stdlib only (the backend imports it). |
| `py/make_chime.py` | CLI: `--room --booking [--epoch] [--key-hex-env] --out x.wav` |
| `py/decode_wav.py` | CLI: decode a WAV (any rate/bit depth, or `--raw 16000` s16le) → payload hex + verify result |
| `py/labtest.py` | Live Lab audio-path test: `make` a 10-chime WAV (public test key), `score` a recording → GO/NO-GO |
| `py/channel.py` | Synthetic channel for T25 (noise, ±2 % speed, 300 Hz HP, 3.4 kHz LP, AGC steps, echo) |
| `py/gen_vectors.py` | Writes `vectors.json` + the WAV set for the C harness (deterministic) |
| `gen_key_header.py` | Env `SOUNDKEY_ROOM_KEY_HEX` → C header (`c/generated/sk_room_key.h` by default; **never commit**) |
| `vectors.json` | Test vectors, **public TEST key only**; checked by pytest and by the C harness |
| `c/sk_sha256.[ch]` `c/sk_hmac.[ch]` `c/sk_crc8.[ch]` | SHA-256, HMAC-SHA256, CRC-8 |
| `c/sk_decoder.[ch]` | Streaming decoder (Goertzel bank, sync, majority vote, dedup, mute) |
| `c/sk_verify.[ch]` | Code derivation, verification, replay ring of 16, attempt guard |
| `c/test/sk_test.c`, `c/test/run_c_tests.sh` | C harness (vectors + WAV decoding + benchmark) |
| `tests/` | pytest suite (also builds and runs the C harness with TinyCC) |
| `.env.example`, `.gitignore` | Key placeholder; ignores the key header, generated WAVs and build output |

C library: **C99, no malloc, no libm, no stdio** (only `<stdint.h> <stddef.h> <string.h>`), `extern "C"` guarded.

## Spec summary (what is implemented, exactly)
**Audio.** 16 kHz mono. 9 tones `f_k = 1000 + 200·k` Hz (k = 0..8, 1.0–2.6 kHz). Symbol 80 ms (1280
samples) with 10 ms raised-cosine ramps at both ends. Preamble = tones 0, 4, 8. Data = 11
differential symbols `t_i = (t_{i-1} + 1 + v_i) mod 9` (first `t_{i-1}` = the last preamble tone 8),
`v_i` = 3 bits, so consecutive tones never repeat. 33 bits MSB first = 32 payload + **1 pad bit
that must be 0**. Frame = 14 symbols = 1.12 s; playback = 2 copies + 0.2 s gap = **2.44 s**
(39 040 samples) at **−12 dBFS peak**. `render_wav(p, 48000)` renders natively at other rates.

**Payload.** `[tag:4][code:20][crc8:8]`, `tag = booking_id & 0xF`,
`code = first 20 bits (big-endian) of HMAC-SHA256(room_key, "{room}|{booking_id}|{window}")`
(decimal integers, ASCII), `window = floor(epoch_s / 30)` in real seconds, CRC-8 poly 0x07 init 0x00
over the first 24 bits (CRC-8/SMBUS, check value 0xF4). Same window → same code.

**Verify** (reason precedence `crc > invalid > replay > expired > ok`):
| Result | When |
|---|---|
| `crc` | CRC-8 mismatch (and: the decoder drops frames whose pad bit ≠ 0 and reports them as garbled → `key_bad{crc}`) |
| `invalid` | tag ≠ `booking_id & 0xF`, or the code matches no window `w−3 … w+1` |
| `replay` | a matching window is in the replay ring (last **16** accepted `(booking_id, window)`) or ≤ the restore floor `last_key_window` for that booking |
| `expired` | matches only `w−2` / `w−3` |
| `ok` | matches `w−1`, `w` or `w+1` → `(booking_id, window)` is added to the ring. Validity ≤ 90 real s (60–90 s), single use. UI: "valid ~1 min, single use" |

All 5 candidate HMACs are always computed; the comparison is constant time (C: XOR mask, Python:
`hmac.compare_digest`). If a code collides with several windows (≈ 5·2⁻²⁰), `replay` wins, then an
accepted window (preference w, w−1, w+1), then `expired`.

**Guard** (`codec.Guard` / `sk_guard_t`, §12.2): before the first `sync_policy`/`time_sync` or > 5 real
min after the last one → `clock_stale` (door: "use the app"). After **5 non-ok results within 60
real s** → **60 real s cooldown** during which every attempt returns `cooldown` without being
verified (door: "please wait 1 min · use the app instead"; `cooldown` is our name, the contract only
names the behaviour). `ok`, `clock_stale` and `cooldown` do not count as failures.

**Accepted residual risk (security review, Sat 28 Nov): acoustic lock-out.** `crc` results count toward the
5-per-60-s limit (CONTRACTS §12.2 "5 non-ok results"), so a speaker near the door that keeps playing
garbled frames can hold the Sound Key in cooldown indefinitely. The app fallback ("I'm here without sound",
`owner_arrived`) still works, and staff can check the room. Counting `crc` adds nothing against guessing
(the CRC is unkeyed, so a guesser always sends a valid CRC and lands in `invalid`); the 3·10⁻⁶ per-attempt
bound is unchanged either way. Not counting `crc` would close the lock-out but is a §12.2 change for the
lead (soundkey/py, soundkey/c, sim/ and ho_core.c together); until then it is documented, not changed.

**Second copy.** The decoder emits the first copy that decodes; the identical second copy of the
same playback is ignored (no `replay`). A *new* playback ≥ 1.6 s later is passed on again (→ `replay`).

## Python API (`from soundkey.py import codec`, with the repo root on `sys.path`)
```python
codec.make_payload(room_key: bytes, room: str, booking_id: int, epoch_s) -> int      # 32-bit
codec.make_payload_for_window(room_key, room, booking_id, window) -> int
codec.verify(room_key, room, booking_id, payload, epoch_s, replay=None) -> str        # "ok"|"expired"|"invalid"|"replay"|"crc"
codec.verify_ex(...) -> (result, matched_window | None)                              # window -> backend's last_key_window
codec.window_of(payload, room_key, room, booking_id, epoch_s) -> int | None
codec.ReplayRing()          # ring of 16 + set_floor(booking_id, last_key_window); a plain set() also works
codec.Guard()               # .time_synced(ms) .check(ms) -> None|"clock_stale"|"cooldown" .record(result, ms)
codec.render_wav(payload, sample_rate=16000) -> bytes                                # 2.44 s WAV
codec.render_pcm(payload, sample_rate=16000, copies=2, pad_bit=0) -> list[float]
codec.decode_pcm(samples, sample_rate=16000, garbled=None) -> list[int]              # floats / int16 / s16le bytes
codec.Decoder(on_payload, on_garbled)  # streaming: .feed(samples) .mute_ms(ms) .flush()
codec.window_index(epoch_s), codec.seconds_left_in_window(epoch_s), codec.valid_until_epoch(epoch_s)
codec.key_from_hex(hex) -> bytes;  codec.TEST_KEY_HEX (public, tests only)
```
Backend: `GET /api/soundkey/{room}/chime.wav` → `codec.render_wav(codec.make_payload(key, room, booking.id, time.time()))`
(Content-Type `audio/wav`); show the 30-s countdown with `seconds_left_in_window`. For
`sync_policy.restore.last_key_window`, log `verify_ex(...)[1]` or `window_of(...)` of each acked `key_ok`.

CLIs (from the repo root; the key is only ever read from the environment, never printed):
```
python soundkey/py/make_chime.py --room Z.2.11b --booking 7 --out chime.wav [--epoch N] [--sample-rate 48000] [--json]
python soundkey/py/decode_wav.py rec.wav [--room Z.2.11b --booking 7 --epoch N] [--json] [--raw 16000]
python soundkey/gen_key_header.py [--out path/sk_room_key.h | --stdout] [--allow-test-key]
python soundkey/py/labtest.py make --out labtest_10x.wav | score recording.wav
python -m soundkey.py.gen_vectors           # after any codec change (pytest checks vectors.json is current)
```

## C API
```c
#include "sk_decoder.h"   /* + sk_verify.h */
static sk_decoder_t dec;                       /* 3.9 KB, static; not thread-safe: one task owns it */
sk_decoder_init(&dec, 16000, on_payload, user);              /* on_payload(uint32_t payload, void *user) */
sk_decoder_set_garbled_cb(&dec, on_garbled);                 /* optional: (raw32, pad_bit, user) -> key_bad{crc} */
sk_decoder_feed(&dec, pcm_int16, n);                         /* or sk_decoder_feed_f32 */
sk_decoder_mute_ms(&dec, clip_ms + 300);                     /* while the board's own clip plays */

sk_replay_t rp; sk_replay_init(&rp); sk_replay_set_floor(&rp, booking_id, last_key_window);   /* restore */
sk_guard_t g;   sk_guard_init(&g);   sk_guard_time_synced(&g, now_ms);                         /* each sync */
sk_result_t r = sk_guard_check(&g, now_ms);
if (r == SK_OK) r = sk_verify_ex(SK_ROOM_KEY, SK_ROOM_KEY_LEN, "Z.2.11b", booking_id, payload, epoch_s, &rp, &win);
sk_guard_record(&g, r, now_ms);              /* r: SK_OK SK_EXPIRED SK_INVALID SK_REPLAY SK_CRC SK_CLOCK_STALE SK_COOLDOWN */
/* also: sk_verify(7 args), sk_make_payload, sk_code20, sk_window_of_epoch, sk_hmac_sha256, sk_sha256, sk_crc8,
   sk_payload_tones(payload, pad, tones[14]) for an on-board chime generator, sk_result_str(r) */
```
`epoch_s` on the board = `epoch_s` of the last `sync_policy`/`time_sync` + (monotonic ms since then)/1000.

## Decoder algorithm (identical in `codec.Decoder` and `sk_decoder.c`)
1. **Goertzel bank**, 9 tones, on non-overlapping **20 ms hops** (320 samples), Hann window. At
   320 samples every tone is an exact 50 Hz bin (bins 20, 24 … 52), and the ±2 % frequency shift
   costs ≤ 6.5 dB at 2.6 kHz while the neighbour tones stay near a Hann null.
2. Per hop the 9 energies are **normalised** by their sum (+ a soft gate ≈ −75 dBFS): level and AGC
   steps cancel out. 64 hops (1.28 s) of history.
3. **Sync**: preamble correlation `S(c) = Σ` of the energy of tones 0/4/8 over the 4 hops of each
   preamble symbol (max 12), threshold 6.0 and each preamble tone ≥ 1.0/4; a local maximum is a
   candidate, and a triangle fit of `S(c−1), S(c), S(c+1)` gives the sub-hop frame start.
4. **Symbol timing** for 5 speed hypotheses (0.98, 0.99, 1.00, 1.01, 1.02); for each data symbol the
   hops lying inside it (±0.15 hop slack, normally 3) **vote** (argmax, the previous tone excluded
   since tones never repeat); majority wins, ties → summed energy. The hypothesis with the highest
   mean decided-tone energy wins.
5. Differential decode → 33 bits; **pad ≠ 0 or CRC fail → garbled**. Valid frames (mean energy ≥ 0.35)
   are emitted ~1.16 s after the frame start; syncs inside an accepted frame are ignored; an identical
   payload ≤ 1.6 s later is the second copy (ignored). A garbled frame (mean ≥ 0.5) is reported only
   if no copy of that playback decodes within ~2.8 s.
6. `mute_ms` zeroes the hops while the board's own clip plays.

## Test results (real runs, Fri 27 Nov ~23:55, this machine)
- `C:\Users\chris\Desktop\hackathon\.venv\Scripts\python -m pytest soundkey -q` → **71 passed** (≈ 20 s), including
  the C harness built with TinyCC 0.9.27 x86-64 **and** i386 (32-bit) and run on the WAVs.
- C harness (`bash soundkey/c/test/run_c_tests.sh`): **331 checks passed, 0 failed** (CRC, SHA-256 incl. 1 M × 'a',
  RFC 4231 HMAC cases 1/2/3/4/6/7, 9 payload vectors incl. tones, 24 verify scenarios, 5 guard scripts, 32 WAVs
  fed in random chunk sizes, mute).
- **T25: Python decoder 20/20, C decoder 20/20** (SNR 10 dB, speed 0.98…1.02, 300 Hz HP, 3.4 kHz LP −6 dB, AGC
  steps ±6 dB, echo 23 ms/−10 dB + 47 ms/−16 dB). Contract target ≥ 19/20.
- Margin (Python, same channel, 20 chimes): SNR 5/0/−3/−6 dB → 20/20 each; −10 dB → 13/20; −13 dB → 4/20.
  Speed ±3 % at 0 dB → 9/20 and ±4 % → 0/20 (outside the ±2 % design). Heavy reverb (5 taps up to 130 ms,
  −4…−14 dB) at 0 dB → 18/20. **No wrong payload in any run.** 60 s of white noise → 0 payloads, 0 garbled; 60 s
  of random chime-alphabet tones → 0 payloads (1 garbled report).

## CPU / RAM estimate
Measured on the host (x86-64 laptop, **TinyCC = no optimiser**): decoder **29–33 ns/sample** (64-bit),
44 ns/sample (32-bit build) → 0.05–0.07 % of one core in real time; `sk_verify` of a valid code
(key setup + 5 HMAC-SHA256) **18–22 µs**. Sizes from `sizeof` in the 32-bit build: **`sk_decoder_t` 3 904 B**
(history 2 304 B + Hann table 1 280 B), `sk_replay_t` 272 B, `sk_guard_t` 36 B, `sk_hmac_ctx` 224 B.

Work per second of audio: ≈ 16 000 × (1 window multiply + 9 × 2 multiply-adds) ≈ 0.3 M FLOP, plus 50
hops × ~100 ops, plus one decode (~2 k compares) per sync. Verify = 12 SHA-256 compressions (2 for the
key, 2 per window), only when a chime decodes.

| Target | Decoder (continuous) | Verify (per chime) | RAM |
|---|---|---|---|
| **PSOC Edge E84, Cortex-M55 @ 400 MHz** (scalar FPU, -O2) | est. 50–80 cycles/sample → 0.8–1.3 Mcycles/s ≈ **0.2–0.3 % of the CM55** (Helium MVE-F on the 9-tone loop: ≈ 0.1 %) | est. 12 × ~3 k cycles ≈ 36 k cycles ≈ **0.1 ms** | decoder 3.9 KB static + replay/guard 0.3 KB + ≤ 1.5 KB stack in verify + PDM ring buffer (e.g. 4 × 320 int16 = 2.5 KB) ≈ **8 KB** |
| **ESP32-S3, Xtensa LX7 @ 240 MHz** (single-precision FPU) | est. 60–100 cycles/sample → 1.0–1.6 Mcycles/s ≈ **0.4–0.7 % of one core** | est. 12 × ~4 k cycles ≈ 50 k cycles ≈ **0.2 ms** (or the S3 SHA accelerator via mbedTLS) | same ≈ 8 KB + the I2S DMA buffers of the driver |

These MCU numbers are **estimates** (derived from the operation count, not measured on target). Measure with
`DWT->CYCCNT` (CM55) or `esp_cpu_get_cycle_count()` (ESP32-S3) around `sk_decoder_feed` / `sk_verify_ex`.
Code size: est. 4–6 KB Thumb-2 at -O2 (not measured). Latency: payload ≈ 1.16 s after the frame starts.

## Integration guide
**Rules for both targets:** one task owns the decoder (not thread-safe); feed 16 kHz mono int16; call
`sk_decoder_mute_ms(clip_ms + 300)` from that task when the board starts its own audio clip (post a message);
in the callback only **queue** the payload to the policy task, which serialises it as a local hardware event
(precedence 3 in §12.5: after sensor freshness and buttons, before host commands), then runs
guard → verify → guard_record and emits `evt key_ok{booking}` / `key_bad{reason}` and the §11.3 effects
(clip `key_welcome` / `key_handback` / `key_rejected`). The garbled callback maps to `key_bad{crc}` through the
same guard. The room key comes from `gen_key_header.py` at build time (same `SOUNDKEY_ROOM_KEY_HEX` as the backend;
compare the printed fingerprint with the backend's). `inject_key{code32}` goes straight to the same verify path.

**PSOC Edge E84 (CM55, ModusToolbox).** PDM-PCM block, **PDM mic 1 only**, 16 kHz, 16-bit. Start from
`mtb-example-psoc-edge-pdm-pcm` v2.2.0 (local copy in `00_challenge_brief/infineon_docs/code-examples/`): it runs
the PDM at **16 000 Hz**, enables PDM channels **2 (left) and 3 (right)**, sets the mic gain to 20 dB and reads
both FIFOs in `pdm_interrupt_handler` (on CM33_NS in the example; move the IRQ to CM55 for us, as the
local-voice example does for its audio). Keep only the channel that is mic 1 (likely the left = index 2:
**confirm in Slot 1**) and enable only that channel if possible. In the IRQ, copy the FIFO samples into a ring
buffer (≥ 4 × 320 int16); a **low-priority FreeRTOS task** waits on a semaphore and calls
`sk_decoder_feed(&dec, block, 320)` per 20 ms block (it can fall behind by the ring size without loss). If a
build runs the PDM at 48 kHz, decimate by 3 first (the decoder accepts only 16 kHz). Use the portable SHA-256 (or PSA Crypto `psa_mac_compute` with the
same HMAC-SHA256 definition if easy; the vectors.json HMAC cases verify either). Mute while the TLV320DAC3100
plays a clip.

**ESP32-S3 (Seeed XIAO ESP32S3 Sense, Velxio simulator or real board).** I2S **PDM RX, CLK = GPIO42,
DATA = GPIO41**, 16 kHz, 16-bit mono. Arduino-ESP32 3.x:
```cpp
#include <ESP_I2S.h>
extern "C" {
#include "sk_decoder.h"
#include "sk_verify.h"
}
I2SClass i2s; static sk_decoder_t dec; static volatile uint32_t g_key32; static volatile bool g_have;
static void on_payload(uint32_t p, void *) { g_key32 = p; g_have = true; }   // hand over to the policy loop
void setup() {
  i2s.setPinsPdmRx(42, 41);
  i2s.begin(I2S_MODE_PDM_RX, 16000, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO);
  sk_decoder_init(&dec, 16000, on_payload, nullptr);
}
void loop() {
  int16_t buf[320];
  size_t n = i2s.readBytes((char *)buf, sizeof buf) / 2;
  sk_decoder_feed(&dec, buf, n);
  if (g_have) { g_have = false; /* guard -> sk_verify_ex(...) -> door/clip/evt */ }
}
```
Copy the five `c/sk_*.c/.h` files into the sketch (or a library folder). ESP-IDF 5.x: `i2s_new_channel` +
`i2s_channel_init_pdm_rx_mode` with `clk = GPIO_NUM_42`, `din = GPIO_NUM_41`, `I2S_PDM_RX_CLK_DEFAULT_CONFIG(16000)`,
16-bit mono, then a FreeRTOS task reading 320-sample blocks. In **Velxio** the PDM mic is fed from the browser
microphone: play the chime from a phone/laptop speaker near that microphone (or loop it back with a virtual
audio device). Velxio Wi-Fi reaches the internet (not localhost), so the board gets `epoch_s` from the hosted
backend's `sync_policy`/`time_sync` (or SNTP) for the clock rule.

## Key handling
- Generate once: `python -c "import secrets; print(secrets.token_hex(32))"` → backend `.env` only
  (`SOUNDKEY_ROOM_KEY_HEX`, see `.env.example`). Never commit, print or paste it.
- Firmware: `python soundkey/gen_key_header.py --out <fw include>/sk_room_key.h` at build time; add
  `sk_room_key.h` to the firmware `.gitignore`. The script refuses the public test key unless `--allow-test-key`.
- `vectors.json` and `labtest.py` use the **public TEST key** (`codec.TEST_KEY_HEX`) only.

## Live Lab audio-path test procedure (Slot 1, Sat 10:00; BLUEPRINT §0.12 and the Slot-1 table)
Goal of Slot 1: prove **the acoustic path** browser → lab speaker → EVK PDM mic 1 carries the chime (≥ 9/10).
Sound Key **GO** itself needs on-board decode + verify incl. a replay and an expired rejection (Slot 2).
1. **Before the slot:** `python soundkey/py/labtest.py make --out labtest_10x.wav` (10 different chimes, 39 s,
   public test key) and, as a single test, `make_chime.py ... --out chime.wav`. Run
   `python soundkey/py/labtest.py score labtest_10x.wav` once locally → must print `10/10 ... GO`.
2. **Board side:** flash the probe image (or the stock PDM-PCM example) so mic 1 is live and its PCM or per-hop
   tone energies come out on COM4. Close Tera Term before any bridge/capture script (one COM4 owner). Note the
   firmware build ID printed at boot in the log.
3. **Play:** in the Live Lab tab, use the same browser → lab-speaker path as Infineon's voice demo; play
   `labtest_10x.wav` at normal volume (no OS "audio enhancements"; laptop volume ~70 %).
4. **Capture** (best first): (a) the board's PCM dump from COM4 saved as raw s16le →
   `python soundkey/py/decode_wav.py dump.pcm --raw 16000` / convert to WAV; (b) the lab-mic return recorded in
   Audacity on the Live Lab PC (File → Export → WAV), which also passes through the board's speaker path; (c)
   the probe's tone-energy lines (each chime must show the 0 → 4 → 8 preamble ladder).
5. **Score:** `python soundkey/py/labtest.py score recording.wav` → **GO if ≥ 9/10** and 0 unexpected.
   If < 9/10: raise the volume, try the single `chime.wav` 10×, check clipping (peak near 0 dBFS → lower it).
   NO-GO → fallback = phone tap "I'm here" (`owner_arrived`, labelled "no presence proof") + the host decoder demo.
6. **Slot 2 on-board GO:** fresh chime from `GET /api/soundkey/Z.2.11b/chime.wav` → `key_ok`; the same file again →
   `key_bad replay` ("already used"); a chime made with `--epoch <now − 70>` → `key_bad expired`; garbage → `crc`.

## Interpretations / limits (documented decisions where the contract is silent)
- "−12 dBFS" is the **peak** level of the rendered chime (sine RMS ≈ −15 dBFS).
- The C callback has a `void *user` argument; garbled frames go to a separate optional callback.
- The decoder runs at 16 kHz only (Python `decode_pcm` resamples other rates; C callers decimate first).
- Speed tolerance is ±2 % by design (fails beyond ±3 %); a 44.1↔48 kHz mismatch (8.8 %) is not supported.
- Replay protection is a ring of 16 + the restore floor; an entry evicted after 16 newer check-ins inside
  90 s could be re-accepted (not reachable at demo rates). Power cut between acceptance and the backend
  logging it: at most one re-acceptance within 90 s (§12.2 accepted residual risk).
- Sound can be relayed live; 20-bit codes × 3 windows ≈ 3·10⁻⁶ guess odds per attempt, plus the 5/min limit.
