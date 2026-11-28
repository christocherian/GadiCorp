/* sk_decoder.h - streaming Sound Key decoder (CONTRACTS 11.4 + 12.2). Portable C99, no malloc, no libm.
 *
 * Signal: 16 kHz mono, 9 tones f_k = 1000 + 200 k Hz, 80 ms symbols (10 ms raised-cosine ramps),
 * preamble tones 0,4,8, 11 differential data symbols t_i = (t_{i-1} + 1 + v_i) mod 9, 33 bits MSB
 * first = 32 payload bits + 1 pad bit that must be 0. Frame 1.12 s, sent twice with a 0.2 s gap.
 *
 * Algorithm (mirror of soundkey/py/codec.py Decoder; keep the constants in sync):
 *  - Hann-windowed Goertzel bank, 9 tones, on 20 ms hops (320 samples; tones sit on exact 50 Hz bins)
 *  - per-hop energies normalised over the 9 tones (level / AGC invariant), 64-hop history
 *  - preamble correlation over 12 hops, local-maximum peak + sub-hop interpolation = frame sync
 *  - symbol timing tried for 5 speed hypotheses (0.98 .. 1.02 = +-2 %), best mean tone energy wins
 *  - majority vote per symbol over the hops that lie inside it (previous tone excluded: no repeats)
 *  - pad bit != 0 or CRC-8 mismatch -> garbled; the first good copy is emitted, the identical second
 *    copy of the same playback is ignored; a garbled frame is reported only if no copy decoded
 *  - sk_decoder_mute_ms(): ignore the microphone while the board plays its own clip (+300 ms)
 * Latency: a payload is emitted ~1.16 s after the frame start (~40 ms after the frame ends).
 * RAM: sizeof(sk_decoder_t) ~ 3.9 KB (no heap). CPU: ~10 multiply-adds per sample + tiny per-hop work.
 */
#ifndef SK_DECODER_H
#define SK_DECODER_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define SK_SAMPLE_RATE 16000u
#define SK_HOP 320u                 /* 20 ms */
#define SK_SYMBOL 1280u             /* 80 ms */
#define SK_NUM_TONES 9u
#define SK_N_PREAMBLE 3u
#define SK_N_DATA 11u
#define SK_N_SYMBOLS 14u
#define SK_FRAME_SAMPLES 17920u     /* 1.12 s */
#define SK_GAP_SAMPLES 3200u        /* 0.2 s */
#define SK_TOTAL_SAMPLES 39040u     /* 2 copies + gap = 2.44 s */
#define SK_HIST 64u
#define SK_MAX_CAND 8u
#define SK_N_HYPS 5u

typedef void (*sk_payload_cb)(uint32_t payload, void *user);
typedef void (*sk_garbled_cb)(uint32_t raw32, uint8_t pad_bit, void *user);

typedef struct {
    uint32_t c;   /* hop index of the frame start */
    float delta;  /* sub-hop offset, -0.5 .. 0.5 hops */
} sk_cand_t;

typedef struct {
    uint32_t syncs, valid, garbled, dup, overlap, weak, cand_drop;
} sk_decoder_stats_t;

typedef struct {
    float win[SK_HOP];
    float coef[SK_NUM_TONES];
    float s1[SK_NUM_TONES];
    float s2[SK_NUM_TONES];
    uint32_t nin;                 /* samples in the current hop */
    uint32_t hop;                 /* completed hops */
    uint64_t fed;                 /* samples fed */
    uint64_t mute_until;          /* sample index */
    float hist[SK_HIST][SK_NUM_TONES];
    float sc_s[3], sc_q[3];
    uint8_t nsc;
    sk_cand_t cand[SK_MAX_CAND];
    uint8_t ncand;
    uint8_t have_valid;
    uint32_t last_payload;
    int64_t last_F;
    uint8_t have_pending;
    uint32_t pend_raw;
    uint8_t pend_pad;
    int64_t pend_F;
    sk_payload_cb cb;
    sk_garbled_cb gcb;
    void *user;
    sk_decoder_stats_t stats;
    float last_conf;              /* diagnostics of the last decoded candidate */
    float last_sigma;
} sk_decoder_t;

/* Returns 0 on success, -1 if sample_rate != 16000 (resample before feeding). */
int sk_decoder_init(sk_decoder_t *d, uint32_t sample_rate, sk_payload_cb cb, void *user);
void sk_decoder_set_garbled_cb(sk_decoder_t *d, sk_garbled_cb gcb);
void sk_decoder_reset(sk_decoder_t *d);                  /* keeps tables and callbacks */
void sk_decoder_feed(sk_decoder_t *d, const int16_t *pcm, size_t n);
void sk_decoder_feed_f32(sk_decoder_t *d, const float *x, size_t n);    /* floats in [-1, 1] */
void sk_decoder_mute_ms(sk_decoder_t *d, uint32_t ms);  /* mute from now for ms (clip length + 300) */
void sk_decoder_flush(sk_decoder_t *d);                  /* end of stream (offline use) */

/* The 14 absolute tone indices of one frame (3 preamble + 11 data), e.g. for a C chime generator. */
void sk_payload_tones(uint32_t payload, uint8_t pad_bit, uint8_t tones[SK_N_SYMBOLS]);

#ifdef __cplusplus
}
#endif
#endif /* SK_DECODER_H */
