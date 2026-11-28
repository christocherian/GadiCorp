/* hx_audio.c - see hx_audio.h. */
#include "hx_audio.h"

#include <string.h>

static void on_payload(uint32_t payload, void *user)
{
    hx_audio *a = (hx_audio *)user;
    ++a->payloads;
    if (a->cb) a->cb(a->user, true, payload, 0);
}

static void on_garbled(uint32_t raw32, uint8_t pad_bit, void *user)
{
    hx_audio *a = (hx_audio *)user;
    ++a->garbled;
    if (a->cb) a->cb(a->user, true, raw32, pad_bit ? 1 : 0);
}

int hx_audio_init(hx_audio *a, hx_key_cb cb, void *user)
{
    memset(a, 0, sizeof *a);
    a->cb = cb;
    a->user = user;
    if (sk_decoder_init(&a->dec, SK_SAMPLE_RATE, on_payload, a) != 0) return -1;
    sk_decoder_set_garbled_cb(&a->dec, on_garbled);
    return 0;
}

void hx_audio_feed(hx_audio *a, const int16_t *pcm, size_t n)
{
    size_t i;
    for (i = 0; i < n; ++i) {
        int32_t s = pcm[i];
        if (s < 0) s = -s;
        if (s > a->peak_window) a->peak_window = s;
        if (++a->window_n >= SK_SAMPLE_RATE) {
            a->peak_last = a->peak_window;
            a->peak_window = 0;
            a->window_n = 0;
        }
    }
    a->samples += n;
    sk_decoder_feed(&a->dec, pcm, n);
}

int32_t hx_audio_peak_dbfs10(const hx_audio *a)
{
    /* 20*log10(peak/32768) without libm: count halvings (-6.02 dB each) + linear interpolation */
    int32_t p = a->peak_last, db10 = 0;
    if (p <= 0) return -999;
    while (p < 16384) { p *= 2; db10 -= 60; }
    /* p in [16384, 32767]: -6.0 .. 0 dB, roughly linear */
    db10 += (int32_t)(((int64_t)(p - 32768) * 60) / 16384);
    return db10 < -999 ? -999 : db10;
}
