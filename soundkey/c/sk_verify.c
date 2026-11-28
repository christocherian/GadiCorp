/* sk_verify.c - Sound Key code derivation + verification + attempt guard. C99, no malloc, no libm. */
#include "sk_verify.h"

#include <string.h>

#include "sk_crc8.h"
#include "sk_hmac.h"

/* Window offsets in evaluation order: accepted (preference w, w-1, w+1), then expired (w-2, w-3). */
static const int8_t k_offsets[5] = {0, -1, 1, -2, -3};
#define N_ACCEPT 3

const char *sk_result_str(sk_result_t r)
{
    switch (r) {
    case SK_OK: return "ok";
    case SK_EXPIRED: return "expired";
    case SK_INVALID: return "invalid";
    case SK_REPLAY: return "replay";
    case SK_CRC: return "crc";
    case SK_CLOCK_STALE: return "clock_stale";
    case SK_COOLDOWN: return "cooldown";
    default: return "?";
    }
}

/* ---- replay ring ------------------------------------------------------------------------ */
void sk_replay_init(sk_replay_t *r)
{
    memset(r, 0, sizeof *r);
}

void sk_replay_set_floor(sk_replay_t *r, uint32_t booking_id, int64_t last_key_window)
{
    r->has_floor = 1;
    r->floor_booking = booking_id;
    r->floor_window = last_key_window;
}

int sk_replay_contains(const sk_replay_t *r, uint32_t booking_id, int64_t window)
{
    unsigned i;
    if (r->has_floor && r->floor_booking == booking_id && window <= r->floor_window) {
        return 1;
    }
    for (i = 0; i < r->count; i++) {
        if (r->e[i].booking_id == booking_id && r->e[i].window == window) {
            return 1;
        }
    }
    return 0;
}

void sk_replay_add(sk_replay_t *r, uint32_t booking_id, int64_t window)
{
    unsigned i;
    for (i = 0; i < r->count; i++) {
        if (r->e[i].booking_id == booking_id && r->e[i].window == window) {
            return;
        }
    }
    r->e[r->next].booking_id = booking_id;
    r->e[r->next].window = window;
    r->next = (uint8_t)((r->next + 1u) % SK_REPLAY_SLOTS);
    if (r->count < SK_REPLAY_SLOTS) {
        r->count++;
    }
}

/* ---- code derivation -------------------------------------------------------------------- */
int64_t sk_window_of_epoch(int64_t epoch_s)
{
    int64_t q = epoch_s / SK_WINDOW_S;
    if ((epoch_s % SK_WINDOW_S) != 0 && epoch_s < 0) {
        q -= 1; /* floor, not truncation */
    }
    return q;
}

/* Decimal ASCII of v into buf (no terminator), returns length. */
static size_t fmt_i64(char *buf, int64_t v)
{
    char tmp[24];
    size_t n = 0, i;
    uint64_t u;
    int neg = v < 0;
    u = neg ? (uint64_t)0 - (uint64_t)v : (uint64_t)v;
    do {
        tmp[n++] = (char)('0' + (int)(u % 10u));
        u /= 10u;
    } while (u);
    i = 0;
    if (neg) {
        buf[i++] = '-';
    }
    while (n) {
        buf[i++] = tmp[--n];
    }
    return i;
}

/* HMAC context with key + "{room}|{booking}|" already absorbed. */
static void prefix_ctx(sk_hmac_ctx *ctx, const uint8_t *key, size_t keylen, const char *room,
                       uint32_t booking_id)
{
    char num[24];
    size_t n;
    sk_hmac_sha256_init(ctx, key, keylen);
    if (room) {
        sk_hmac_sha256_update(ctx, room, strlen(room));
    }
    sk_hmac_sha256_update(ctx, "|", 1);
    n = fmt_i64(num, (int64_t)booking_id);
    sk_hmac_sha256_update(ctx, num, n);
    sk_hmac_sha256_update(ctx, "|", 1);
}

static uint32_t code_from_prefix(const sk_hmac_ctx *prefix, int64_t window)
{
    sk_hmac_ctx ctx = *prefix;
    uint8_t mac[SK_SHA256_DIGEST];
    char num[24];
    size_t n = fmt_i64(num, window);
    uint32_t c;
    sk_hmac_sha256_update(&ctx, num, n);
    sk_hmac_sha256_final(&ctx, mac);
    c = ((uint32_t)mac[0] << 12) | ((uint32_t)mac[1] << 4) | ((uint32_t)mac[2] >> 4);
    sk_secure_zero(mac, sizeof mac);
    sk_secure_zero(&ctx, sizeof ctx);
    return c;
}

uint32_t sk_code20(const uint8_t *room_key, size_t keylen, const char *room, uint32_t booking_id,
                   int64_t window)
{
    sk_hmac_ctx p;
    uint32_t c;
    prefix_ctx(&p, room_key, keylen, room, booking_id);
    c = code_from_prefix(&p, window);
    sk_secure_zero(&p, sizeof p);
    return c;
}

uint32_t sk_make_payload_for_window(const uint8_t *room_key, size_t keylen, const char *room,
                                    uint32_t booking_id, int64_t window)
{
    uint32_t first24 = ((booking_id & 0xFu) << 20) | sk_code20(room_key, keylen, room, booking_id, window);
    return (first24 << 8) | sk_payload_crc(first24);
}

uint32_t sk_make_payload(const uint8_t *room_key, size_t keylen, const char *room, uint32_t booking_id,
                         int64_t epoch_s)
{
    return sk_make_payload_for_window(room_key, keylen, room, booking_id, sk_window_of_epoch(epoch_s));
}

/* 1 if the low 20 bits are equal, without data-dependent branches. */
static uint32_t ct_eq20(uint32_t a, uint32_t b)
{
    uint32_t d = (a ^ b) & 0xFFFFFu; /* d < 2^20 */
    return (d - 1u) >> 31;           /* d == 0 -> 0xFFFFFFFF >> 31 = 1, else 0 */
}

/* ---- verification ----------------------------------------------------------------------- */
sk_result_t sk_verify_ex(const uint8_t *room_key, size_t keylen, const char *room, uint32_t booking_id,
                         uint32_t payload, int64_t epoch_s, sk_replay_t *replay_ctx,
                         int64_t *matched_window)
{
    sk_hmac_ctx prefix;
    uint32_t code, tag, match = 0;
    int64_t w;
    unsigned i;

    if (matched_window) {
        *matched_window = 0;
    }
    if (!sk_payload_crc_ok(payload)) {
        return SK_CRC;
    }
    tag = payload >> 28;
    code = (payload >> 8) & 0xFFFFFu;
    w = sk_window_of_epoch(epoch_s);

    prefix_ctx(&prefix, room_key, keylen, room, booking_id);
    for (i = 0; i < 5; i++) {
        match |= ct_eq20(code_from_prefix(&prefix, w + k_offsets[i]), code) << i;
    }
    sk_secure_zero(&prefix, sizeof prefix);

    if (tag != (booking_id & 0xFu) || match == 0) {
        return SK_INVALID;
    }
    if (replay_ctx) {
        for (i = 0; i < 5; i++) {
            if ((match >> i) & 1u) {
                if (sk_replay_contains(replay_ctx, booking_id, w + k_offsets[i])) {
                    if (matched_window) {
                        *matched_window = w + k_offsets[i];
                    }
                    return SK_REPLAY;
                }
            }
        }
    }
    for (i = 0; i < N_ACCEPT; i++) {
        if ((match >> i) & 1u) {
            int64_t m = w + k_offsets[i];
            if (replay_ctx) {
                sk_replay_add(replay_ctx, booking_id, m);
            }
            if (matched_window) {
                *matched_window = m;
            }
            return SK_OK;
        }
    }
    for (i = N_ACCEPT; i < 5; i++) {
        if ((match >> i) & 1u) {
            if (matched_window) {
                *matched_window = w + k_offsets[i];
            }
            break;
        }
    }
    return SK_EXPIRED;
}

sk_result_t sk_verify(const uint8_t *room_key, size_t keylen, const char *room, uint32_t booking_id,
                      uint32_t payload, int64_t epoch_s, sk_replay_t *replay_ctx)
{
    return sk_verify_ex(room_key, keylen, room, booking_id, payload, epoch_s, replay_ctx, NULL);
}

/* ---- attempt guard ---------------------------------------------------------------------- */
void sk_guard_init(sk_guard_t *g)
{
    memset(g, 0, sizeof *g);
}

void sk_guard_time_synced(sk_guard_t *g, uint32_t now_ms)
{
    g->synced = 1;
    g->last_sync_ms = now_ms;
}

sk_result_t sk_guard_check(sk_guard_t *g, uint32_t now_ms)
{
    if (!g->synced || (uint32_t)(now_ms - g->last_sync_ms) > SK_CLOCK_STALE_MS) {
        return SK_CLOCK_STALE;
    }
    if (g->cooling) {
        if ((int32_t)(now_ms - g->cooldown_until_ms) < 0) {
            return SK_COOLDOWN;
        }
        g->cooling = 0;
    }
    return SK_OK;
}

void sk_guard_record(sk_guard_t *g, sk_result_t r, uint32_t now_ms)
{
    unsigned i, k = 0;
    if (r == SK_OK || r == SK_CLOCK_STALE || r == SK_COOLDOWN) {
        return;
    }
    for (i = 0; i < g->nfail; i++) { /* keep failures younger than 60 s */
        if ((uint32_t)(now_ms - g->fail_ms[i]) < SK_FAIL_WINDOW_MS) {
            g->fail_ms[k++] = g->fail_ms[i];
        }
    }
    g->nfail = (uint8_t)k;
    if (g->nfail < SK_MAX_FAILS) {
        g->fail_ms[g->nfail++] = now_ms;
    }
    if (g->nfail >= SK_MAX_FAILS) {
        g->cooling = 1;
        g->cooldown_until_ms = now_ms + SK_COOLDOWN_MS;
        g->nfail = 0;
    }
}
