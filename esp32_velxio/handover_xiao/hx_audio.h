/* hx_audio.h - PDM microphone PCM -> Sound Key decoder (soundkey/c sk_decoder) -> key events.
 *
 * The decoder runs wherever the samples arrive (on the ESP32: the audio task). Every decoded
 * frame is handed to the callback as (has_payload, payload32, pad_bit); the board side queues it
 * to the policy task, which calls ho_key_event() (the core does guard -> CRC -> booking ->
 * HMAC verify, CONTRACTS §12.2). Garbled frames (pad bit 1 or CRC mismatch, reported only when
 * no copy of the playback decoded) are passed on too, so the core can answer key_bad{crc}.
 * Also keeps a simple level meter for the diagnostics line. C99, no malloc, no libm.
 */
#ifndef HX_AUDIO_H
#define HX_AUDIO_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "sk_decoder.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef void (*hx_key_cb)(void *user, bool has_payload, uint32_t payload, int pad);

typedef struct {
    sk_decoder_t dec;
    hx_key_cb cb;
    void *user;
    uint64_t samples;
    int32_t peak_window;     /* peak |sample| of the current 1 s window */
    int32_t peak_last;       /* peak of the last complete 1 s window */
    uint32_t window_n;
    uint32_t payloads, garbled;
} hx_audio;

int hx_audio_init(hx_audio *a, hx_key_cb cb, void *user); /* 0 ok */
void hx_audio_feed(hx_audio *a, const int16_t *pcm, size_t n);
/* peak of the last second in dBFS * 10 (e.g. -120 = -12.0 dBFS); -999 when silent */
int32_t hx_audio_peak_dbfs10(const hx_audio *a);

#ifdef __cplusplus
}
#endif
#endif /* HX_AUDIO_H */
