/* Host test of the ACTUAL door-card renderer (ho_card.c) with the stock font (ifx_gui_render.c).
 * Renders every state + the v1.2 colour variants into an 832-stride buffer, checks that the padding
 * and the guard after the frame are never written, and saves PPM previews. Host only. */
#include "ho_board.h"
#include "font_host.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static uint16_t pixels[832 * 480 + 64];
void draw_image_pixel(uint16_t *p, uint16_t x, uint16_t y, uint16_t r, uint16_t g, uint16_t b, uint16_t w, uint16_t h) {
    assert(x < w && y < h);
    p[(unsigned)y * w + x] = (uint16_t)((r & 248) << 8 | (g & 252) << 3 | b >> 3);
}
static void save(const char *dir, const char *name) {
    char path[512];
    unsigned x, y;
    FILE *f;
    snprintf(path, sizeof path, "%s/%s.ppm", dir, name);
    f = fopen(path, "wb");
    assert(f);
    fprintf(f, "P6\n800 480\n255\n");
    for (y = 0; y < 480; ++y)
        for (x = 0; x < 800; ++x) {
            uint16_t c = pixels[y * 832 + x];
            fputc((c >> 11) * 255 / 31, f);
            fputc(((c >> 5) & 63) * 255 / 63, f);
            fputc((c & 31) * 255 / 31, f);
        }
    fclose(f);
}
static void render(const char *dir, const char *name, const ho_view *v) {
    unsigned i, x, y;
    memset(pixels, 0xAD, sizeof pixels);
    ho_card_render(pixels, 832, v);
    for (i = 832 * 480; i < 832 * 480 + 64; ++i) assert(pixels[i] == 0xADAD);
    for (y = 0; y < 480; ++y)
        for (x = 800; x < 832; ++x) assert(pixels[y * 832 + x] == 0xADAD);
    save(dir, name);
}
static const ho_color DEFAULT_COLOR[] = {HO_GREY, HO_GREEN, HO_YELLOW, HO_PURPLE, HO_RED, HO_RED, HO_AMBER,
                                         HO_CORAL, HO_RED, HO_RED, HO_GREEN};
int main(int argc, char **argv) {
    const char *dir = argc > 1 ? argv[1] : ".";
    ho_view v;
    unsigned s, n = 0;
    memset(&v, 0, sizeof v);
    v.policy_ms = 14 * 3600000LL + 25 * 60000LL;
    v.lease_set = true;
    v.lease_until_ms = v.policy_ms + 1200000;
    v.notice_set = true;
    v.notice_until_ms = v.policy_ms + 300000;
    v.clock_scale = 20;
    v.dial_min = 20;
    v.rev = 18;
    v.presence = HO_NONE;
    v.source = HO_SRC_INJECTED;
    v.scene = HO_SCENE_NA;
    v.desk_zone = HO_ZONE_WINDOW;
    v.desk_status = HO_DESK_CHANGED;
    v.booking_set = true;
    v.booking_start_s = 14 * 3600;
    v.key_last = HO_KEY_NONE;
    v.key_age_ms = -1;
    for (s = 0; s <= HO_ECO; ++s) {
        v.state = (ho_state)s;
        v.color = DEFAULT_COLOR[s];
        render(dir, ho_state_name(v.state), &v);
        ++n;
    }
    /* v1.2 colour variants */
    v.state = HO_BOOKED_HELD; v.color = HO_RED; v.claimed = true; render(dir, "BOOKED_HELD_claimed_red", &v); ++n;
    v.claimed = false; v.local_hold = true; render(dir, "BOOKED_HELD_hold_red", &v); ++n;
    v.local_hold = false;
    v.state = HO_FREE; v.color = HO_YELLOW; v.booking_set = false; v.next_set = true; v.next_start_s = 14 * 3600 + 40 * 60;
    render(dir, "FREE_soon_yellow", &v); ++n;
    v.state = HO_BOOKED_HELD; v.color = HO_RED; v.claimed = true; v.booking_set = true; v.next_set = false;
    v.key_last = SK_OK; v.key_age_ms = 800; render(dir, "KEY_ok_welcome", &v); ++n;
    v.key_last = SK_REPLAY; render(dir, "KEY_replay", &v); ++n;
    v.key_last = SK_COOLDOWN; v.cooldown_s = 55; render(dir, "KEY_cooldown", &v); ++n;
    v.key_last = HO_KEY_NONE; v.key_age_ms = -1;
    v.state = HO_DESK_CHECK; v.color = HO_CORAL; v.desk_status = HO_DESK_NO_BASELINE; v.desk_zone = HO_ZONE_NONE;
    render(dir, "DESK_CHECK_no_baseline", &v); ++n;
    v.state = HO_OFFERED; v.color = HO_PURPLE; v.sync_stale = true; v.source = HO_SRC_CAMERA; v.scene = HO_SCENE_LIVE;
    render(dir, "OFFERED_sync_stale_cam", &v); ++n;
    printf("PASS: %u cards (11 states + 8 v1.2 variants), actual renderer + stock font; no padding/guard overwrite; PPM previews in %s\n", n, dir);
    return 0;
}
