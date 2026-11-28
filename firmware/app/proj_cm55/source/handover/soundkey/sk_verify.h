/* sk_verify.h - Sound Key code derivation + board-side verification (CONTRACTS 11.4 + 12.2).
 *
 *   payload (32 bit) = [tag:4 = booking_id & 0xF][code:20][crc8:8]
 *   code   = first 20 bits (big-endian) of HMAC-SHA256(room_key, "{room}|{booking_id}|{window}")
 *   window = floor(epoch_s / 30), real seconds
 *
 * Result precedence (12.2): CRC > INVALID > REPLAY > EXPIRED > OK.
 *   ok       matches window w-1, w or w+1 (and is not in the replay ring) -> (booking, window) recorded
 *   expired  matches only w-2 / w-3
 *   replay   a matching window is in the ring of the last 16 accepted (booking, window), or is
 *            <= the restore floor (sync_policy.restore.last_key_window) for that booking
 *   invalid  wrong tag, or no match in w-3 .. w+1
 *   crc      CRC-8 mismatch (the decoder also drops frames whose pad bit != 0)
 * The 5 candidate codes are always all computed; the comparison is constant time.
 * C99, no malloc, no libm. The key is never copied outside the HMAC context (wiped after use).
 */
#ifndef SK_VERIFY_H
#define SK_VERIFY_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define SK_WINDOW_S 30
#define SK_REPLAY_SLOTS 16u

/* Attempt limit + clock rules (12.2), real milliseconds. */
#define SK_MAX_FAILS 5u
#define SK_FAIL_WINDOW_MS 60000u
#define SK_COOLDOWN_MS 60000u
#define SK_CLOCK_STALE_MS 300000u

typedef enum {
    SK_OK = 0,
    SK_EXPIRED = 1,
    SK_INVALID = 2,
    SK_REPLAY = 3,
    SK_CRC = 4,
    SK_CLOCK_STALE = 5, /* from sk_guard_check: no time sync for > 5 real min */
    SK_COOLDOWN = 6     /* from sk_guard_check: 5 non-ok results in 60 s -> 60 s cooldown */
} sk_result_t;

const char *sk_result_str(sk_result_t r); /* "ok" "expired" "invalid" "replay" "crc" "clock_stale" "cooldown" */

typedef struct {
    uint32_t booking_id;
    int64_t window;
} sk_replay_entry_t;

typedef struct {
    sk_replay_entry_t e[SK_REPLAY_SLOTS];
    uint8_t count;
    uint8_t next;
    uint8_t has_floor;
    uint32_t floor_booking;
    int64_t floor_window;
} sk_replay_t;

void sk_replay_init(sk_replay_t *r);
void sk_replay_set_floor(sk_replay_t *r, uint32_t booking_id, int64_t last_key_window);
int sk_replay_contains(const sk_replay_t *r, uint32_t booking_id, int64_t window);
void sk_replay_add(sk_replay_t *r, uint32_t booking_id, int64_t window);

int64_t sk_window_of_epoch(int64_t epoch_s);
uint32_t sk_code20(const uint8_t *room_key, size_t keylen, const char *room, uint32_t booking_id,
                   int64_t window);
uint32_t sk_make_payload_for_window(const uint8_t *room_key, size_t keylen, const char *room,
                                    uint32_t booking_id, int64_t window);
uint32_t sk_make_payload(const uint8_t *room_key, size_t keylen, const char *room, uint32_t booking_id,
                         int64_t epoch_s);

/* replay_ctx may be NULL (no replay tracking). */
sk_result_t sk_verify(const uint8_t *room_key, size_t keylen, const char *room, uint32_t booking_id,
                      uint32_t payload, int64_t epoch_s, sk_replay_t *replay_ctx);
/* Same, and reports the matched window (for evt key_ok / the backend's last_key_window); may be NULL. */
sk_result_t sk_verify_ex(const uint8_t *room_key, size_t keylen, const char *room, uint32_t booking_id,
                         uint32_t payload, int64_t epoch_s, sk_replay_t *replay_ctx,
                         int64_t *matched_window);

/* Attempt limiter + clock staleness. Usage per decoded payload:
 *   r = sk_guard_check(&g, now_ms); if (r == SK_OK) r = sk_verify(...); sk_guard_record(&g, r, now_ms);
 * Call sk_guard_time_synced() on every sync_policy / time_sync. now_ms = monotonic real ms (wraps ok). */
typedef struct {
    uint32_t fail_ms[SK_MAX_FAILS];
    uint8_t nfail;
    uint8_t cooling;
    uint32_t cooldown_until_ms;
    uint8_t synced;
    uint32_t last_sync_ms;
} sk_guard_t;

void sk_guard_init(sk_guard_t *g);
void sk_guard_time_synced(sk_guard_t *g, uint32_t now_ms);
sk_result_t sk_guard_check(sk_guard_t *g, uint32_t now_ms);
void sk_guard_record(sk_guard_t *g, sk_result_t r, uint32_t now_ms);

#ifdef __cplusplus
}
#endif
#endif /* SK_VERIFY_H */
