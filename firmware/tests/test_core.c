/* Pure-C smoke test of the v1.2 policy core (no Python). The full T1-T25 + R1-R14 parity is
 * firmware/tests/test_c_policy_parity.py (the reference sim's own tests against this C core). */
#include "ho_core.h"
#include <stdio.h>
#include <string.h>

static char out[65536];
static size_t n_out;
static int checks, fails;
static void emit(void *ctx, const char *s) {
    size_t l = strlen(s);
    (void)ctx;
    if (l > HO_LINE_MAX && s[0] == '{') { printf("FAIL frame > 768: %u\n", (unsigned)l); ++fails; }
    if (n_out + l + 2 < sizeof out) { memcpy(out + n_out, s, l); n_out += l; out[n_out++] = '\n'; out[n_out] = 0; }
}
#define CHECK(c, what) do { ++checks; if (!(c)) { ++fails; printf("FAIL %s\n", what); } } while (0)
static void clear(void) { n_out = 0; out[0] = 0; }
static bool has(const char *s) { return strstr(out, s) != NULL; }
static ho_core h;
static int64_t now = 1000000;
static long next_id = 2;
static const char *NONCE = "0123456789abcdef0123456789abcdef";
static void run(int64_t ms) { /* 50 ms ticks, one empty-room camera frame every 200 ms */
    int64_t end = now + ms;
    static long frame = 10000;
    while (now < end) {
        now += 50;
        ho_set_now(&h, now);
        if (now % 200 == 0) {
            ho_obs o;
            memset(&o, 0, sizeof o);
            o.frame_id = ++frame; o.t_ms = now; o.presence = HO_NONE; o.has_mask = true; o.infer_ms = 68;
            o.has_desk = true; o.desk_mask = 7;
            ho_observe(&h, &o);
        }
        ho_tick(&h);
    }
}
static void cmd(const char *action, const char *role, const char *extra) {
    char b[1024];
    snprintf(b, sizeof b, "{\"v\":1,\"kind\":\"cmd\",\"room\":\"Z.2.11b\",\"boot\":\"%s\",\"id\":%ld,\"expect_rev\":%lu,"
             "\"action\":\"%s\",\"role\":\"%s\"%s}", NONCE, next_id++, (unsigned long)h.rev, action, role, extra ? extra : "");
    clear();
    ho_line(&h, b, strlen(b));
}
int main(void) {
    char b[512];
    ho_init(&h, true, HO_SRC_SIMULATOR, NULL, 0, 20, now, emit, NULL);
    CHECK(has("\"type\":\"boot\"") && has("\"boot\":\"unbound\"") && has("\"state\":\"CHECKING\"") && has("\"color\":\"grey\""), "T1 boot unbound CHECKING grey");
    cmd("still_here", "borrower", NULL);
    CHECK(has("\"reason\":\"unbound\""), "T1 ordinary cmd -> unbound");
    snprintf(b, sizeof b, "{\"v\":1,\"kind\":\"cmd\",\"action\":\"bind_session\",\"boot\":\"unbound\",\"nonce\":\"%s\",\"id\":1}", NONCE);
    clear(); ho_line(&h, b, strlen(b));
    CHECK(has("\"type\":\"bound\"") && has("\"ok\":true") && !strcmp(h.boot, NONCE), "T1b bind");
    clear(); ho_line(&h, b, strlen(b));
    CHECK(has("already_bound"), "T1b second bind -> already_bound");
    run(4000);
    cmd("capture_baseline", "director", ",\"confirmed_clean\":true");
    CHECK(has("\"ok\":true"), "baseline on a clean desk");
    cmd("sync_policy", "director", ",\"booking\":{\"id\":7,\"start\":\"14:00\",\"end\":\"15:00\",\"lend_ok\":true},"
        "\"policy\":{\"grace_s\":600,\"max_loan_s\":1800,\"notice_s\":300,\"obs_window_s\":3,\"sensor_ttl_ms\":5000},"
        "\"policy_time\":\"14:13\",\"clock_scale\":20,\"epoch_s\":1800000000");
    CHECK(has("\"ok\":true") && h.state == HO_BOOKED_HELD, "sync -> BOOKED_HELD (grace)");
    CHECK(ho_color_now(&h) == HO_YELLOW, "T23 BOOKED_HELD unclaimed empty = yellow");
    run(10000);
    CHECK(h.state == HO_OFFERED && ho_color_now(&h) == HO_PURPLE, "T3 R3 grace + vacancy -> OFFERED purple");
    clear(); ho_set_now(&h, now); ho_btn1(&h);
    CHECK(h.local_hold && h.state == HO_BOOKED_HELD && has("offer_closed"), "T4 BTN1 hold withdraws the offer");
    cmd("checkout", "staff", NULL);
    CHECK(!h.local_hold && has("hold_cleared"), "staff clears the hold");
    run(200);
    CHECK(h.state == HO_OFFERED, "offer back after the hold");
    cmd("borrow", "borrower", ",\"session\":\"s-mira\",\"duration_s\":1200");
    CHECK(has("\"lease_id\":\"L1\"") && h.state == HO_LENT, "T5 borrow -> LENT L1");
    snprintf(b, sizeof b, "{\"v\":1,\"kind\":\"cmd\",\"room\":\"Z.2.11b\",\"boot\":\"%s\",\"id\":%ld,\"expect_rev\":0,"
             "\"action\":\"borrow\",\"role\":\"borrower\",\"session\":\"other\"}", NONCE, next_id - 1);
    clear(); ho_line(&h, b, strlen(b));
    CHECK(has("\"lease_id\":\"L1\"") && h.lease_counter == 1, "T6 duplicate id (different body) -> cached ack");
    cmd("borrow", "borrower", ",\"session\":\"s-rival\"");
    CHECK(has("already_lent"), "T7 second borrow -> already_lent");
    cmd("sync_policy", "director", ",\"booking\":null,\"policy_time\":\"14:20\",\"clock_scale\":20");
    CHECK(has("\"reason\":\"busy\""), "T14 sync during LENT -> busy");
    snprintf(b, sizeof b, "{\"v\":1,\"kind\":\"cmd\",\"room\":\"Z.2.11b\",\"boot\":\"ffffffffffffffffffffffffffffffff\",\"id\":%ld,"
             "\"expect_rev\":%lu,\"action\":\"checkout\",\"role\":\"staff\"}", next_id++, (unsigned long)h.rev);
    clear(); ho_line(&h, b, strlen(b));
    CHECK(has("wrong_boot"), "T8 old boot -> wrong_boot");
    snprintf(b, sizeof b, "{\"v\":1,\"kind\":\"cmd\",\"room\":\"Z.2.11b\",\"boot\":\"%s\",\"id\":%ld,\"expect_rev\":%lu,"
             "\"action\":\"owner_arrived\",\"role\":\"owner\"}", NONCE, next_id++, (unsigned long)(h.rev - 1));
    clear(); ho_line(&h, b, strlen(b));
    CHECK(has("rev_mismatch") && h.state == HO_LENT, "T8b stale expect_rev -> rev_mismatch, no effect");
    cmd("owner_arrived", "owner", NULL);
    CHECK(h.state == HO_RETURN_NOTICE && h.notice_set && h.lease.until_ms == h.notice_until_ms, "T9/R5 RETURN_NOTICE, loan shortened to the notice");
    cmd("inject_key", "director", ",\"code32\":\"0x12345678\"");
    CHECK(has("\"type\":\"key_bad\"") && has("\"reason\":\"invalid\""), "no room key on this image -> invalid");
    clear(); ho_line(&h, "{\"x\":\"", 6);
    CHECK(has("# rx ignored: bad JSON"), "framing: bad JSON diagnostic");
    {
        static char big[900];
        memset(big, 'a', sizeof big - 1);
        big[0] = '{';
        clear(); ho_line(&h, big, sizeof big - 1);
        CHECK(has("768"), "framing: > 768 bytes dropped");
    }
    printf("%s: %d/%d pure-C v1.2 core checks (sizeof(ho_core)=%u)\n", fails ? "FAIL" : "PASS", checks - fails, checks, (unsigned)sizeof(ho_core));
    return fails ? 1 : 0;
}
