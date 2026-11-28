/* ho_audio.c - Sound Key audio adapter. C99, no heap, no libm (integer square root). */
#include "ho_audio.h"

#include <string.h>

static void on_payload(uint32_t payload, void *user) {
    ho_audio *a = (ho_audio *)user;
    ++a->decoded;
    if (a->sink) a->sink(a->ctx, true, payload, 0);
}
static void on_garbled(uint32_t raw32, uint8_t pad_bit, void *user) {
    ho_audio *a = (ho_audio *)user;
    ++a->garbled;
    /* pad 0 + bad CRC, or pad 1: the policy reports crc either way. Keep pad as decoded. */
    if (a->sink) a->sink(a->ctx, true, raw32, pad_bit ? 1 : (int)0);
}
bool ho_audio_init(ho_audio *a, ho_audio_sink sink, void *ctx) {
    memset(a, 0, sizeof *a);
    a->sink = sink;
    a->ctx = ctx;
    if (sk_decoder_init(&a->dec, HO_AUDIO_RATE, on_payload, a) != 0) return false;
    sk_decoder_set_garbled_cb(&a->dec, on_garbled);
    return true;
}
void ho_audio_feed(ho_audio *a, const int16_t *pcm, size_t n) {
    size_t i;
    for (i = 0; i < n; ++i) {
        int32_t v = pcm[i];
        uint32_t m = (uint32_t)(v < 0 ? -v : v);
        if (m > a->peak) a->peak = m;
        a->sumsq += (uint64_t)((int64_t)v * v);
        ++a->nsq;
    }
    a->samples += n;
    sk_decoder_feed(&a->dec, pcm, n);
}
void ho_audio_mute_for_clip(ho_audio *a, uint32_t clip_ms) {
    sk_decoder_mute_ms(&a->dec, clip_ms + HO_AUDIO_MUTE_EXTRA_MS);
}
void ho_audio_flush(ho_audio *a) { sk_decoder_flush(&a->dec); }
uint32_t ho_audio_tones(const ho_audio *a, float e[SK_NUM_TONES], unsigned *top) {
    unsigned k, best = 0;
    const float *row;
    if (a->dec.hop == 0) {
        memset(e, 0, sizeof(float) * SK_NUM_TONES);
        if (top) *top = 0;
        return 0;
    }
    row = a->dec.hist[(a->dec.hop - 1u) % SK_HIST];
    for (k = 0; k < SK_NUM_TONES; ++k) {
        e[k] = row[k];
        if (row[k] > row[best]) best = k;
    }
    if (top) *top = best;
    return a->dec.hop - 1u;
}
static uint32_t isqrt64(uint64_t x) {
    uint64_t r = 0, bit = (uint64_t)1 << 62;
    while (bit > x) bit >>= 2;
    while (bit) {
        if (x >= r + bit) { x -= r + bit; r = (r >> 1) + bit; }
        else r >>= 1;
        bit >>= 2;
    }
    return (uint32_t)r;
}
void ho_audio_level(ho_audio *a, uint32_t *rms, uint32_t *peak) {
    *rms = a->nsq ? isqrt64(a->sumsq / a->nsq) : 0;
    *peak = a->peak;
    a->sumsq = 0;
    a->nsq = 0;
    a->peak = 0;
}
