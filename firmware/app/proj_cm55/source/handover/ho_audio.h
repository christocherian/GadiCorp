/* ho_audio.h - Sound Key audio adapter (portable, host-testable).
 *
 *   PDM mic 1 -> 16 kHz int16 PCM -> ho_audio_feed() -> sk_decoder (Goertzel bank, preamble sync)
 *   -> sink(payload) -> the policy task queues it -> ho_key_event() at §12.5 precedence 3
 *   (after sensor freshness + buttons, before host commands) -> guard -> crc -> sk_verify_ex.
 *
 * Threading: one task owns the ho_audio object (the decoder is not thread-safe). The sink runs in
 * that task; on the board it posts to a FreeRTOS queue read by the policy task (see ho_board.c).
 * ho_audio_mute_ms() must be called from the same task (post a message from the clip hook).
 * Garbled frames (pad bit != 0 or CRC fail, and no copy of the playback decoded) are delivered with
 * their raw 32 bits + pad bit; the policy maps them to key_bad{crc} through the same guard.
 * Diagnostics for the Slot-1 probe: per-hop normalised tone energies + the PCM level.
 */
#ifndef HO_AUDIO_H
#define HO_AUDIO_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "soundkey/sk_decoder.h"

#ifdef __cplusplus
extern "C" {
#endif

#define HO_AUDIO_RATE 16000u
#define HO_AUDIO_BLOCK 320u     /* 20 ms = one decoder hop */
#define HO_AUDIO_MUTE_EXTRA_MS 300u

typedef void (*ho_audio_sink)(void *ctx, bool has_payload, uint32_t payload, int pad);

typedef struct {
    sk_decoder_t dec;
    ho_audio_sink sink;
    void *ctx;
    uint32_t decoded, garbled;     /* payload / garbled callbacks so far */
    uint64_t samples;              /* fed so far */
    uint32_t peak;                 /* |sample| peak since the last ho_audio_level() */
    uint64_t sumsq;                /* sum of squares since the last ho_audio_level() */
    uint32_t nsq;
} ho_audio;

/* Returns false if the decoder refused the configuration. */
bool ho_audio_init(ho_audio *a, ho_audio_sink sink, void *ctx);
void ho_audio_feed(ho_audio *a, const int16_t *pcm, size_t n);
/* Own clip playback: mute for clip_ms + 300 ms (CONTRACTS §11.4). */
void ho_audio_mute_for_clip(ho_audio *a, uint32_t clip_ms);
/* End of an offline stream (host tests): pushes silence so a trailing frame completes. */
void ho_audio_flush(ho_audio *a);
/* Last completed hop's normalised energies (sum ~1), the strongest tone (0..8) and the hop index. */
uint32_t ho_audio_tones(const ho_audio *a, float e[SK_NUM_TONES], unsigned *top);
/* RMS and peak of the PCM since the previous call (int16 units), then resets the window. */
void ho_audio_level(ho_audio *a, uint32_t *rms, uint32_t *peak);

#ifdef __cplusplus
}
#endif
#endif /* HO_AUDIO_H */
