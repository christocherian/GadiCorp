/* sk_decoder.c - streaming Sound Key decoder. Portable C99, no malloc, no libm.
 * Mirror of soundkey/py/codec.py Decoder: keep the constants and the decision rules identical. */
#include "sk_decoder.h"

#include <string.h>

#include "sk_crc8.h"

#define SK_PI 3.14159265358979323846
#define SYNC_MIN 6.0f      /* preamble correlation threshold (max 12) */
#define SYM_MIN 1.0f       /* each preamble tone >= this over its 4 hops (max 4) */
#define CONF_VALID 0.35f   /* mean decided-tone energy to emit a valid frame */
#define CONF_GARBLED 0.50f /* ... and to report a garbled one */
#define GUARD 0.15f        /* hop overlap slack when picking the hops of a symbol */
#define DECODE_LAG 58u     /* decode candidate c once hop c+58 is complete */
#define EPS 1e-4f          /* soft noise gate in the normalisation (~ -70 dBFS) */
#define OVERLAP ((int64_t)SK_FRAME_SAMPLES - 2 * (int64_t)SK_HOP)
#define DEDUP ((int64_t)25600) /* 1.6 s */
#define PENDING_TIMEOUT (DEDUP + (int64_t)SK_FRAME_SAMPLES + 3 * (int64_t)SK_HOP)

static const uint8_t k_pre[SK_N_PREAMBLE] = {0, 4, 8};
static const float k_hyps[SK_N_HYPS] = {1.00f, 0.99f, 1.01f, 0.98f, 1.02f};

/* cos() without libm (only used in init): reduce to [-pi, pi], then a Taylor series in double. */
static double sk_cos(double x)
{
    const double two_pi = 2.0 * SK_PI;
    double q = x / two_pi, x2, term = 1.0, sum = 1.0;
    long long qi = (long long)(q + (q >= 0 ? 0.5 : -0.5));
    int n;
    x -= (double)qi * two_pi;
    x2 = x * x;
    for (n = 1; n < 30; n++) {
        term *= -x2 / ((2.0 * n - 1.0) * (2.0 * n));
        sum += term;
    }
    return sum;
}

static int32_t floor_i(float x)
{
    int32_t i = (int32_t)x;
    return (x < (float)i) ? i - 1 : i;
}

static int32_t ceil_i(float x)
{
    int32_t i = (int32_t)x;
    return (x > (float)i) ? i + 1 : i;
}

int sk_decoder_init(sk_decoder_t *d, uint32_t sample_rate, sk_payload_cb cb, void *user)
{
    unsigned n, k;
    if (!d || sample_rate != SK_SAMPLE_RATE) {
        return -1;
    }
    memset(d, 0, sizeof *d);
    for (n = 0; n < SK_HOP; n++) {
        d->win[n] = (float)(0.5 - 0.5 * sk_cos(2.0 * SK_PI * ((double)n + 0.5) / (double)SK_HOP));
    }
    for (k = 0; k < SK_NUM_TONES; k++) {
        unsigned bin = (1000u + 200u * k) * SK_HOP / SK_SAMPLE_RATE; /* 20, 24, ..., 52 */
        d->coef[k] = (float)(2.0 * sk_cos(2.0 * SK_PI * (double)bin / (double)SK_HOP));
    }
    d->cb = cb;
    d->user = user;
    d->last_sigma = 1.0f;
    return 0;
}

void sk_decoder_set_garbled_cb(sk_decoder_t *d, sk_garbled_cb gcb)
{
    d->gcb = gcb;
}

void sk_decoder_reset(sk_decoder_t *d)
{
    sk_payload_cb cb = d->cb;
    sk_garbled_cb gcb = d->gcb;
    void *user = d->user;
    sk_decoder_init(d, SK_SAMPLE_RATE, cb, user);
    d->gcb = gcb;
}

void sk_decoder_mute_ms(sk_decoder_t *d, uint32_t ms)
{
    uint64_t until = d->fed + (uint64_t)ms * (SK_SAMPLE_RATE / 1000u);
    if (until > d->mute_until) {
        d->mute_until = until;
    }
}

void sk_payload_tones(uint32_t payload, uint8_t pad_bit, uint8_t tones[SK_N_SYMBOLS])
{
    unsigned i, prev = k_pre[SK_N_PREAMBLE - 1];
    uint64_t bits = ((uint64_t)payload << 1) | (uint64_t)(pad_bit & 1u); /* 33 bits, MSB first */
    for (i = 0; i < SK_N_PREAMBLE; i++) {
        tones[i] = k_pre[i];
    }
    for (i = 0; i < SK_N_DATA; i++) {
        unsigned v = (unsigned)((bits >> (30u - 3u * i)) & 7u);
        prev = (prev + 1u + v) % SK_NUM_TONES;
        tones[SK_N_PREAMBLE + i] = (uint8_t)prev;
    }
}

static int64_t abs64(int64_t v)
{
    return v < 0 ? -v : v;
}

static void decode_candidate(sk_decoder_t *d, uint32_t c, float delta)
{
    int64_t F = (int64_t)c * SK_HOP + floor_i(delta * (float)SK_HOP + 0.5f);
    float best_conf = -1.0f, best_sigma = 1.0f, mean_conf;
    uint8_t best[SK_N_DATA];
    unsigned hyp, j, k, i;
    uint32_t raw = 0;
    uint8_t pad;
    int prev, valid;

    if (d->have_valid && abs64(F - d->last_F) < OVERLAP) {
        d->stats.overlap++;
        return;
    }
    memset(best, 0, sizeof best);
    for (hyp = 0; hyp < SK_N_HYPS; hyp++) {
        float L = 4.0f / k_hyps[hyp];
        float conf = 0.0f;
        uint8_t tones[SK_N_DATA];
        prev = k_pre[SK_N_PREAMBLE - 1];
        for (j = SK_N_PREAMBLE; j < SK_N_SYMBOLS; j++) {
            float start = delta + (float)j * L;
            int32_t lo = ceil_i(start - GUARD);
            int32_t hi = floor_i(start + L + GUARD) - 1;
            int32_t r;
            uint8_t votes[SK_NUM_TONES];
            float acc[SK_NUM_TONES];
            int dk = -1, dv = -1;
            float da = -1.0f, s = 0.0f;
            memset(votes, 0, sizeof votes);
            memset(acc, 0, sizeof acc);
            for (r = lo; r <= hi; r++) {
                const float *row = d->hist[(c + (uint32_t)r) % SK_HIST];
                int bk = -1;
                float bv = -1.0f;
                for (k = 0; k < SK_NUM_TONES; k++) {
                    if ((int)k != prev && row[k] > bv) {
                        bk = (int)k;
                        bv = row[k];
                    }
                }
                votes[bk]++;
                acc[bk] += bv;
            }
            for (k = 0; k < SK_NUM_TONES; k++) {
                if ((int)k == prev) {
                    continue;
                }
                if ((int)votes[k] > dv || ((int)votes[k] == dv && acc[k] > da)) {
                    dk = (int)k;
                    dv = votes[k];
                    da = acc[k];
                }
            }
            for (r = lo; r <= hi; r++) {
                s += d->hist[(c + (uint32_t)r) % SK_HIST][dk];
            }
            conf += s / (float)(hi - lo + 1);
            tones[j - SK_N_PREAMBLE] = (uint8_t)dk;
            prev = dk;
        }
        if (conf > best_conf + 1e-6f) {
            best_conf = conf;
            best_sigma = k_hyps[hyp];
            memcpy(best, tones, sizeof best);
        }
    }
    mean_conf = best_conf / (float)SK_N_DATA;
    d->last_conf = mean_conf;
    d->last_sigma = best_sigma;

    /* differential -> 33 bits */
    {
        uint64_t bits = 0;
        prev = k_pre[SK_N_PREAMBLE - 1];
        for (i = 0; i < SK_N_DATA; i++) {
            int v = (((int)best[i] - prev - 1) % (int)SK_NUM_TONES + (int)SK_NUM_TONES) % (int)SK_NUM_TONES;
            bits = (bits << 3) | (uint64_t)(v & 7);
            prev = best[i];
        }
        raw = (uint32_t)(bits >> 1);
        pad = (uint8_t)(bits & 1u);
    }
    valid = (pad == 0) && sk_payload_crc_ok(raw);

    if (valid) {
        if (mean_conf < CONF_VALID) {
            d->stats.weak++;
            return;
        }
        if (d->have_pending && abs64(F - d->pend_F) <= DEDUP) {
            d->have_pending = 0;
        }
        if (d->have_valid && raw == d->last_payload && F - d->last_F >= 0 && F - d->last_F <= DEDUP) {
            d->stats.dup++;
            return;
        }
        d->have_valid = 1;
        d->last_payload = raw;
        d->last_F = F;
        d->stats.valid++;
        if (d->cb) {
            d->cb(raw, d->user);
        }
    } else {
        if (mean_conf < CONF_GARBLED) {
            d->stats.weak++;
            return;
        }
        if (d->have_valid && F - d->last_F >= 0 && F - d->last_F <= DEDUP) {
            return;
        }
        if (!d->have_pending) {
            d->have_pending = 1;
            d->pend_F = F;
            d->pend_raw = raw;
            d->pend_pad = pad;
        }
    }
}

static void peak(sk_decoder_t *d, uint32_t c0)
{
    float sm1 = d->sc_s[0], s0 = d->sc_s[1], q0 = d->sc_q[1], sp1 = d->sc_s[2];
    if (s0 >= SYNC_MIN && q0 >= SYM_MIN && s0 >= sm1 && s0 > sp1) {
        float m = s0 - (sm1 < sp1 ? sm1 : sp1);
        float delta = (m > 1e-9f) ? (sp1 - sm1) / (2.0f * m) : 0.0f;
        if (delta < -0.5f) {
            delta = -0.5f;
        }
        if (delta > 0.5f) {
            delta = 0.5f;
        }
        d->stats.syncs++;
        if (d->ncand < SK_MAX_CAND) {
            d->cand[d->ncand].c = c0;
            d->cand[d->ncand].delta = delta;
            d->ncand++;
        } else {
            d->stats.cand_drop++;
        }
    }
}

static void end_hop(sk_decoder_t *d)
{
    uint32_t h = d->hop;
    float *row = d->hist[h % SK_HIST];
    int muted = ((uint64_t)h * SK_HOP) < d->mute_until;
    float p[SK_NUM_TONES], tot = 0.0f;
    unsigned k, i;

    for (k = 0; k < SK_NUM_TONES; k++) {
        float a = d->s1[k], b = d->s2[k];
        float e = a * a + b * b - d->coef[k] * a * b;
        p[k] = e > 0.0f ? e : 0.0f;
        tot += p[k];
        d->s1[k] = 0.0f;
        d->s2[k] = 0.0f;
    }
    tot += EPS;
    for (k = 0; k < SK_NUM_TONES; k++) {
        row[k] = muted ? 0.0f : p[k] / tot;
    }
    d->nin = 0;
    d->hop = h + 1u;

    if (h >= 11u) {
        uint32_t c = h - 11u;
        float q[SK_N_PREAMBLE], S = 0.0f, qmin;
        unsigned j;
        for (j = 0; j < SK_N_PREAMBLE; j++) {
            q[j] = 0.0f;
            for (i = 0; i < 4u; i++) {
                q[j] += d->hist[(c + 4u * j + i) % SK_HIST][k_pre[j]];
            }
            S += q[j];
        }
        qmin = q[0] < q[1] ? q[0] : q[1];
        qmin = qmin < q[2] ? qmin : q[2];
        if (d->nsc == 0) { /* virtual score for c - 1 */
            d->sc_s[0] = 0.0f;
            d->sc_q[0] = 0.0f;
            d->nsc = 1;
        }
        if (d->nsc < 3) {
            d->sc_s[d->nsc] = S;
            d->sc_q[d->nsc] = qmin;
            d->nsc++;
        } else {
            d->sc_s[0] = d->sc_s[1];
            d->sc_q[0] = d->sc_q[1];
            d->sc_s[1] = d->sc_s[2];
            d->sc_q[1] = d->sc_q[2];
            d->sc_s[2] = S;
            d->sc_q[2] = qmin;
        }
        if (d->nsc == 3) {
            peak(d, c - 1u);
        }
    }

    /* decode every candidate whose frame is complete (in arrival order) */
    i = 0;
    while (i < d->ncand) {
        if (h >= d->cand[i].c + DECODE_LAG) {
            sk_cand_t cd = d->cand[i];
            unsigned m;
            for (m = i + 1u; m < d->ncand; m++) {
                d->cand[m - 1u] = d->cand[m];
            }
            d->ncand--;
            decode_candidate(d, cd.c, cd.delta);
        } else {
            i++;
        }
    }

    if (d->have_pending && (int64_t)d->hop * SK_HOP - d->pend_F > PENDING_TIMEOUT) {
        d->have_pending = 0;
        d->stats.garbled++;
        if (d->gcb) {
            d->gcb(d->pend_raw, d->pend_pad, d->user);
        }
    }
}

static void push_sample(sk_decoder_t *d, float x)
{
    float xw = x * d->win[d->nin];
    unsigned k;
    for (k = 0; k < SK_NUM_TONES; k++) {
        float s0 = xw + d->coef[k] * d->s1[k] - d->s2[k];
        d->s2[k] = d->s1[k];
        d->s1[k] = s0;
    }
    d->fed++;
    if (++d->nin == SK_HOP) {
        end_hop(d);
    }
}

void sk_decoder_feed(sk_decoder_t *d, const int16_t *pcm, size_t n)
{
    size_t i;
    for (i = 0; i < n; i++) {
        push_sample(d, (float)pcm[i] * (1.0f / 32768.0f));
    }
}

void sk_decoder_feed_f32(sk_decoder_t *d, const float *x, size_t n)
{
    size_t i;
    for (i = 0; i < n; i++) {
        push_sample(d, x[i]);
    }
}

void sk_decoder_flush(sk_decoder_t *d)
{
    int64_t n = (int64_t)(DECODE_LAG + 2u) * SK_HOP + PENDING_TIMEOUT + SK_HOP - (int64_t)d->nin;
    while (n-- > 0) {
        push_sample(d, 0.0f);
    }
}
