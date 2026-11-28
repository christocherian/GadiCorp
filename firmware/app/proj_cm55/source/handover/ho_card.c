/* ho_card.c - door card renderer, v1.2 (design/door_card_spec.md, CONTRACTS §11.2 colours + §12
 * wording). Header, border pattern and 5 m word come from the board's live colour
 * (CARD_COLOR_STYLES), the sub-line from the state; a Sound Key banner shows for 5 s after a result.
 * CPU-only drawing into an 800x480 RGB565 (red high bits = VG_LITE_BGR565) buffer with stride. */
#include "ho_board.h"
#include "handover_card_palette.h"
#include "handover_assets_rgb565.h"
#include <stdio.h>
#include <string.h>
/* Include libc before the vendor image header's CMSIS memcpy macros. */
#include "ifx_gui_render.h"

void ho_view_from_core(const ho_core *h, ho_view *v) {
    memset(v, 0, sizeof *v);
    v->state = h->state;
    v->presence = ho_presence_now(h);
    v->color = ho_color_now(h);
    v->source = h->source;
    v->scene = h->scene;
    v->desk_zone = h->desk_zone;
    v->desk_status = h->desk_status;
    v->rev = h->rev;
    v->clock_scale = h->scale;
    v->dial_min = h->dial_min;
    v->policy_ms = ho_policy_ms(h);
    v->real_ms = h->now;
    v->lease_set = h->lease.set;
    v->lease_until_ms = h->lease.until_ms;
    v->notice_set = h->notice_set;
    v->notice_until_ms = h->notice_until_ms;
    v->local_hold = h->local_hold;
    v->claimed = h->claimed_by != HO_CLAIM_NONE && h->booking.set;
    v->sync_stale = ho_sync_stale(h);
    v->booking_set = h->booking.set && !h->released;
    v->booking_start_s = h->booking.start_s;
    v->next_set = h->next_booking.set;
    v->next_start_s = h->next_booking.start_s;
    v->key_last = h->key_last;
    v->key_age_ms = h->key_at_set ? h->now - h->key_at_ms : -1;
    v->key_handback = h->key_last == SK_OK && h->state == HO_RETURN_NOTICE;
    v->cooldown_s = ho_key_cooldown_s(h);
    v->clock_stale = ho_key_clock_stale(h);
}

static void rect(uint16_t *p, unsigned stride, int x, int y, int w, int h, uint16_t c) {
    int row, col;
    if (x < 0) { w += x; x = 0; }
    if (y < 0) { h += y; y = 0; }
    if (x + w > 800) w = 800 - x;
    if (y + h > 480) h = 480 - y;
    for (row = y; row < y + h; ++row)
        for (col = x; col < x + w; ++col) p[(unsigned)row * stride + (unsigned)col] = c;
}
static void blit(uint16_t *p, unsigned stride, int x, int y, const uint16_t *src, unsigned w, unsigned h) {
    unsigned row, col;
    for (row = 0; row < h; ++row)
        for (col = 0; col < w; ++col)
            if (x + (int)col >= 0 && x + (int)col < 800 && y + (int)row >= 0 && y + (int)row < 480)
                p[(unsigned)(y + (int)row) * stride + (unsigned)(x + (int)col)] = src[row * w + col];
}
static int rgb(uint16_t c) { return (int)(((c >> 11) * 255 / 31) << 16 | (((c >> 5) & 63) * 255 / 63) << 8 | ((c & 31) * 255 / 31)); }
static void text(uint16_t *p, int x, int y, const char *s, unsigned limit, uint16_t fg, uint16_t bg) {
    char b[40];
    unsigned i, n = 0;
    /* The stock font_16x36 has no glyph for '/' or quotes (they render as boxes): '/' -> '-', quotes dropped. */
    for (i = 0; s[i] && n < limit && n < 39; ++i) {
        char ch = s[i];
        if (ch == 0x27 || ch == 0x22 || ch == 0x60) continue; /* ' " ` */
        b[n++] = ch == '/' ? '-' : ch;
    }
    b[n] = 0;
    ifx_set_fg_color(rgb(fg));
    ifx_set_bg_color(rgb(bg));
    /* Stock font draws each glyph to the left of its origin; shift 15px. */
    ifx_print_to_buffer(x + 15, y, "%s", b);
    ifx_draw_buffer(p);
}
static void hhmm(int64_t ms, char out[6]) { ho_fmt_hhmm(ms, out); }

/* 12 px frame in the colour's pattern (door_card_spec.md §4). */
static void border(uint16_t *p, unsigned stride, const card_color_style_t *c, int64_t real_ms) {
    const unsigned B = CARD_BORDER_PX;
    uint16_t on = c->border_565, off = c->border_alt_565;
    int x, y;
    if (c->pattern == BORDER_PULSING && ((real_ms / 500) & 1)) on = CARD_COL_WHITE;
    for (y = 0; y < 480; ++y) {
        for (x = 0; x < 800; ++x) {
            bool edge = x < (int)B || x >= 800 - (int)B || y < (int)B || y >= 480 - (int)B;
            bool lit = true;
            unsigned along;
            if (!edge) continue;
            along = (y < (int)B || y >= 480 - (int)B) ? (unsigned)x : (unsigned)y;
            switch (c->pattern) {
            case BORDER_DASHED: lit = along % 44u < 28u; break;
            case BORDER_STRIPED: lit = (unsigned)(x + y) % 40u < 20u; break;
            case BORDER_DOTTED: lit = along % 24u < 12u; break;
            case BORDER_DOUBLE: {
                unsigned d = (unsigned)(x < y ? x : y);
                unsigned d2 = (unsigned)((799 - x) < (479 - y) ? (799 - x) : (479 - y));
                if (d2 < d) d = d2;
                lit = d < 5u || d >= 8u;
                break;
            }
            case BORDER_CORNERS: {
                unsigned dx = (unsigned)(x < 400 ? x : 799 - x), dy = (unsigned)(y < 240 ? y : 479 - y);
                unsigned d = dx < dy ? dx : dy;
                lit = d < 2u || (dx < 72u && dy < B) || (dy < 72u && dx < B);
                break;
            }
            default: lit = true; break;
            }
            p[(unsigned)y * stride + (unsigned)x] = lit ? on : (c->pattern == BORDER_DOUBLE || c->pattern == BORDER_CORNERS ? CARD_COL_BG_DARK : off);
        }
    }
}
static const char *subline_key(const ho_view *v) {
    bool someone = v->presence == HO_PERSON;
    switch (v->state) {
    case HO_FREE: return v->color == HO_YELLOW ? "yellow_soon" : "green_free";
    case HO_ECO: return v->color == HO_YELLOW ? "yellow_soon" : "green_eco";
    case HO_BOOKED_HELD:
        if (v->color == HO_YELLOW) return "yellow_grace";
        return v->claimed ? "red_claimed" : v->local_hold ? "red_hold" : someone ? "red_person" : "red_claimed";
    case HO_OWNER_READY: return v->local_hold ? "red_hold" : "red_owner_ready";
    case HO_IN_USE: return v->local_hold ? "red_hold" : "red_in_use";
    case HO_LENT: return "red_lent";
    case HO_RETURN_NOTICE: return "red_return";
    case HO_OFFERED: return "purple_offered";
    case HO_HANDOVER_CHECK: return "amber_handover";
    case HO_DESK_CHECK:
        if (v->desk_status == HO_DESK_NO_BASELINE) return "coral_no_baseline";
        return v->desk_zone == HO_ZONE_CENTER ? "coral_desk_center" : v->desk_zone == HO_ZONE_DOOR ? "coral_desk_door" : "coral_desk_window";
    default: return "grey_checking";
    }
}
static const card_text_t *subline(const char *key) {
    unsigned i;
    for (i = 0; i < sizeof CARD_SUBLINES / sizeof CARD_SUBLINES[0]; ++i)
        if (!strcmp(CARD_SUBLINES[i].key, key)) return &CARD_SUBLINES[i];
    return &CARD_SUBLINES[0];
}
static const card_key_banner_t *key_banner(const ho_view *v) {
    const char *k;
    unsigned i;
    if (v->key_last < 0 || v->key_age_ms < 0 || v->key_age_ms >= 5000) return NULL;
    k = v->key_last == SK_OK ? (v->key_handback ? "ok_handback" : "ok") : ho_key_name(v->key_last);
    for (i = 0; i < sizeof CARD_KEY_BANNERS / sizeof CARD_KEY_BANNERS[0]; ++i)
        if (!strcmp(CARD_KEY_BANNERS[i].result, k)) return &CARD_KEY_BANNERS[i];
    return NULL;
}
static const uint16_t *color_icon(ho_color c) {
    switch (c) {
    case HO_GREEN: return asset_icon_c_green_rgb565;
    case HO_YELLOW: return asset_icon_c_yellow_rgb565;
    case HO_RED: return asset_icon_c_red_rgb565;
    case HO_PURPLE: return asset_icon_c_purple_rgb565;
    case HO_AMBER: return asset_icon_c_amber_rgb565;
    case HO_CORAL: return asset_icon_c_coral_rgb565;
    default: return asset_icon_c_grey_rgb565;
    }
}

void ho_card_render(uint16_t *p, unsigned stride, const ho_view *v) {
    const card_color_style_t *c = &CARD_COLOR_STYLES[(unsigned)v->color < CARD_COLOR_COUNT ? (unsigned)v->color : CARD_COLOR_GREY];
    const card_text_t *sub = subline(subline_key(v));
    const card_key_banner_t *kb = key_banner(v);
    uint16_t dark = CARD_COL_BG_DARK, white = CARD_COL_WHITE;
    char b[48], t[6];
    unsigned title_width;
    int x, y;
    rect(p, stride, 0, 0, 800, 480, dark);
    border(p, stride, c, v->real_ms);
    /* zone 1 (5 m): colour + icon + word, DE big / EN small */
    rect(p, stride, 12, 12, 776, 120, c->bg_565);
    blit(p, stride, 28, 40, color_icon(v->color), 64, 64);
    text(p, 108, 20, c->de_word, 15, c->fg_565, c->bg_565);
    /* Scale the title in place, backwards, so the stock font needs no new bitmap. 15 chars fit. */
    title_width = (unsigned)strlen(c->de_word) * 16u;
    if (title_width > 240u) title_width = 240u;
    for (y = 71; y >= 0; --y)
        for (x = (int)title_width * 2 - 1; x >= 0; --x)
            p[(20U + (unsigned)y) * stride + 108U + (unsigned)x] = p[(20U + (unsigned)y / 2) * stride + 108U + (unsigned)x / 2];
    text(p, 108, 92, c->en_word, 29, c->fg_565, c->bg_565);
    rect(p, stride, 624, 38, 148, 68, dark);
    text(p, 632, 54, HO_ROOM, 8, white, dark);
    /* zone 2 (1 m) */
    if (kb) {
        const card_color_style_t *kc = &CARD_COLOR_STYLES[kb->color];
        rect(p, stride, 28, 146, 540, 92, kc->bg_565);
        text(p, 40, 156, kb->de, 26, kc->fg_565, kc->bg_565);
        text(p, 40, 196, v->key_last == SK_COOLDOWN && v->cooldown_s > 0 ? "PLEASE WAIT - use the app" : kb->en, 30, kc->fg_565, kc->bg_565);
    } else if (v->state == HO_DESK_CHECK) {
        const uint16_t *desk = v->desk_zone == HO_ZONE_WINDOW ? asset_desk_pictogram_window_rgb565 :
                               v->desk_zone == HO_ZONE_CENTER ? asset_desk_pictogram_center_rgb565 :
                               v->desk_zone == HO_ZONE_DOOR ? asset_desk_pictogram_door_rgb565 : asset_desk_pictogram_clear_rgb565;
        static const char *const ZDE[] = {"TISCH", "FENSTER", "MITTE", "TUER"};
        static const char *const ZEN[] = {"desk", "window desk", "centre desk", "door desk"};
        blit(p, stride, 28, 150, desk, 320, 180);
        if (v->desk_status == HO_DESK_NO_BASELINE) { /* §12.7: no call-back, only the generic line */
            text(p, 364, 156, "Bitte Sachen", 13, c->border_565, dark);
            text(p, 364, 196, "mitnehmen", 13, c->border_565, dark);
            text(p, 364, 240, "take items", 13, white, dark);
        } else {
            text(p, 364, 156, ZDE[(unsigned)v->desk_zone <= HO_ZONE_DOOR ? v->desk_zone : 0], 13, c->border_565, dark);
            text(p, 364, 196, "bitte pruefen", 13, white, dark);
            text(p, 364, 240, ZEN[(unsigned)v->desk_zone <= HO_ZONE_DOOR ? v->desk_zone : 0], 13, CARD_COL_TEXT_MUTED, dark);
            text(p, 364, 280, "please check", 13, CARD_COL_TEXT_MUTED, dark);
        }
    } else {
        if (strstr(sub->de, "%s")) {
            int64_t when = v->state == HO_LENT && v->lease_set ? v->lease_until_ms :
                           v->booking_set ? (int64_t)v->booking_start_s * 1000 : (int64_t)v->next_start_s * 1000;
            if ((v->state == HO_FREE || v->state == HO_ECO) && v->next_set &&
                (!v->booking_set || (int64_t)v->booking_start_s * 1000 <= v->policy_ms)) when = (int64_t)v->next_start_s * 1000;
            hhmm(when, t);
            snprintf(b, sizeof b, sub->de, t);
            text(p, 28, 148, b, 33, white, dark);
            snprintf(b, sizeof b, sub->en, t);
            text(p, 28, 190, b, 33, CARD_COL_TEXT_MUTED, dark);
        } else {
            text(p, 28, 148, sub->de, 33, white, dark);
            text(p, 28, 190, sub->en, 33, CARD_COL_TEXT_MUTED, dark);
        }
    }
    if (v->state == HO_OFFERED && !kb) {
        unsigned i;
        for (i = 0; i < 3; ++i) {
            uint16_t bg = v->dial_min == (int32_t)(i + 1) * 10 ? c->border_565 : CARD_COL_FOOTER_BG;
            rect(p, stride, 28 + (int)i * 180, 250, 168, 64, bg);
            snprintf(b, sizeof b, "%um", (i + 1) * 10);
            text(p, 60 + (int)i * 180, 262, b, 6, bg == c->border_565 ? dark : white, bg); /* dark ink on the light selected pill */
        }
    } else if (v->state != HO_DESK_CHECK) {
        int64_t until = v->state == HO_RETURN_NOTICE && v->notice_set ? v->notice_until_ms : v->lease_until_ms;
        unsigned remain = (v->state == HO_LENT || v->state == HO_RETURN_NOTICE) && until > v->policy_ms
                              ? (unsigned)((until - v->policy_ms + 999) / 1000) : 0;
        if (remain) snprintf(b, sizeof b, "%02u:%02u verbleibend - left", remain / 60, remain % 60);
        else { hhmm(v->policy_ms, t); snprintf(b, sizeof b, "%s", t); }
        text(p, 28, 256, b, 33, c->border_565, dark);
    }
    /* button hints (§12.6): BTN1 = still here everywhere, BTN2 = desk checked in DESK_CHECK */
    text(p, 28, 352, v->state == HO_DESK_CHECK ? "BTN1 Noch hier - BTN2 Geprueft" : "BTN1 Noch hier - BTN2 Status", 33, 0xCE79, dark);
    rect(p, stride, 588, 144, 184, 246, white);
    blit(p, stride, 600, 154, asset_qr_z211b_rgb565, 160, 160);
    text(p, 596, 322, HO_QR_VERIFIED ? "Z.2.11b QR" : "DEMO QR", 10, dark, white);
    text(p, 620, 354, HO_QR_VERIFIED ? "No App" : "Lokal", 8, dark, white);
    /* footer: fixture signpost (hidden when stale), provenance badge, clock + rev */
    rect(p, stride, 12, 404, 776, 64, CARD_COL_FOOTER_BG);
    if (v->sync_stale) {
        rect(p, stride, 20, 412, 300, 48, CARD_COL_STALE_BADGE);
        text(p, 28, 418, "SYNC VERALTET", 16, CARD_COL_STALE_TEXT, CARD_COL_STALE_BADGE);
    } else text(p, 28, 418, "Frei (Fix): Smart Box 1", 28, 0xE71C, CARD_COL_FOOTER_BG); /* = the web signpost pick */
    {
        const char *path = v->source == HO_SRC_INJECTED ? "INJ" : v->source == HO_SRC_SIMULATOR ? "SIM" :
                           v->source == HO_SRC_RECORDED ? "MEM" : "CAM";
        const char *scene = v->scene == HO_SCENE_RECORDED ? "REC" : v->scene == HO_SCENE_LIVE ? "LIVE" : "NA";
        uint16_t badge = v->scene == HO_SCENE_RECORDED ? CARD_COL_REC_BADGE : v->source == HO_SRC_CAMERA ? CARD_COL_LIVE_BADGE : CARD_COL_SIM_BADGE; /* REC wins */
        rect(p, stride, 480, 410, 176, 52, badge);
        snprintf(b, sizeof b, "%s %s%s", path, scene, v->presence == HO_UNKNOWN ? " ?" : "");
        text(p, 488, 418, b, 10, white, badge);
    }
    snprintf(b, sizeof b, "x%ldr%lu", (long)v->clock_scale, (unsigned long)v->rev);
    text(p, 664, 418, b, 7, white, CARD_COL_FOOTER_BG);
}
