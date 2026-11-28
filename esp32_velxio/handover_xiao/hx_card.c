/* hx_card.c - door-card layout for 320x240 (see hx_card.h). C99, no stdio, no malloc. */
#include "hx_card.h"

#include <string.h>

#include "handover_card_palette.h"

#define B 8                 /* border thickness */
#define HDR_Y0 B
#define HDR_Y1 96
#define BODY_Y0 HDR_Y1
#define FOOT_Y0 212
#define FOOT_Y1 (HX_SCREEN_H - B)
#define INNER_X0 B
#define INNER_W (HX_SCREEN_W - 2 * B)
#define TEXT_X 16
#define TEXT_MAX_W (HX_SCREEN_W - 2 * TEXT_X)

static void rect(hx_ops *o, int x, int y, int w, int h, uint16_t c)
{
    hx_op *p;
    if (w <= 0 || h <= 0) return;
    if (o->n >= HX_OPS_MAX) { ++o->dropped; return; }
    p = &o->op[o->n++];
    memset(p, 0, sizeof *p);
    p->kind = HX_OP_RECT;
    p->x = (int16_t)x; p->y = (int16_t)y; p->w = (int16_t)w; p->h = (int16_t)h;
    p->fg = c; p->bg = c;
}

/* Text at size s, cut to max_w pixels (and to the op buffer). Returns the width used. */
static int text(hx_ops *o, int x, int y, int s, const char *t, uint16_t fg, uint16_t bg, int max_w)
{
    hx_op *p;
    size_t n = t ? strlen(t) : 0, fit = (size_t)(max_w / (6 * s));
    if (!n) return 0;
    if (n > fit) n = fit;
    if (n > HX_OP_TEXT_MAX - 1) n = HX_OP_TEXT_MAX - 1;
    if (!n) return 0;
    if (o->n >= HX_OPS_MAX) { ++o->dropped; return 0; }
    p = &o->op[o->n++];
    memset(p, 0, sizeof *p);
    p->kind = HX_OP_TEXT;
    p->size = (uint8_t)s;
    p->x = (int16_t)x; p->y = (int16_t)y;
    p->w = (int16_t)(6 * s * (int)n); p->h = (int16_t)(8 * s);
    p->fg = fg; p->bg = bg;
    memcpy(p->text, t, n);
    p->text[n] = 0;
    return p->w;
}

/* The largest size in [lo, hi] at which t fits max_w. */
static int fit_size(const char *t, int lo, int hi, int max_w)
{
    int s, n = (int)strlen(t);
    for (s = hi; s > lo; --s)
        if (6 * s * n <= max_w) return s;
    return lo;
}

/* --- tiny formatting without stdio --- */
static void cat(char *d, size_t cap, const char *s)
{
    size_t n = strlen(d);
    while (s && *s && n + 1 < cap) d[n++] = *s++;
    d[n] = 0;
}
static void cat_mmss(char *d, size_t cap, int32_t s)
{
    char b[8];
    int32_t m;
    if (s < 0) s = 0;
    m = s / 60; s %= 60;
    if (m > 99) m = 99;
    b[0] = (char)('0' + m / 10); b[1] = (char)('0' + m % 10); b[2] = ':';
    b[3] = (char)('0' + s / 10); b[4] = (char)('0' + s % 10); b[5] = 0;
    cat(d, cap, b);
}
static void cat_int(char *d, size_t cap, long v)
{
    char b[16];
    int i = 15;
    int neg = v < 0;
    unsigned long u = neg ? (unsigned long)(-v) : (unsigned long)v;
    b[i] = 0;
    do { b[--i] = (char)('0' + u % 10); u /= 10; } while (u && i > 1);
    if (neg) b[--i] = '-';
    cat(d, cap, b + i);
}
/* "...%s..." with one HH:MM */
static void fmt1(char *d, size_t cap, const char *f, const char *arg)
{
    const char *p = strstr(f, "%s");
    d[0] = 0;
    if (!p) { cat(d, cap, f); return; }
    {
        size_t n = (size_t)(p - f);
        if (n >= cap) n = cap - 1;
        memcpy(d, f, n);
        d[n] = 0;
    }
    cat(d, cap, arg ? arg : "--:--");
    cat(d, cap, p + 2);
}

static const card_text_t *subline(const char *key)
{
    unsigned i;
    for (i = 0; i < sizeof CARD_SUBLINES / sizeof CARD_SUBLINES[0]; ++i)
        if (!strcmp(CARD_SUBLINES[i].key, key)) return &CARD_SUBLINES[i];
    return &CARD_SUBLINES[0];
}

static const card_key_banner_t *banner(const char *result)
{
    unsigned i;
    if (!result) return NULL;
    for (i = 0; i < sizeof CARD_KEY_BANNERS / sizeof CARD_KEY_BANNERS[0]; ++i)
        if (!strcmp(CARD_KEY_BANNERS[i].result, result)) return &CARD_KEY_BANNERS[i];
    return NULL;
}

static int is(const hx_view *v, const char *s) { return v->state && !strcmp(v->state, s); }

const char *hx_card_subline_key(const hx_view *v)
{
    switch (v->color) {
    case CARD_COLOR_CORAL:
        if (v->desk_status == 0) return "coral_no_baseline";
        return v->desk_zone == 2 ? "coral_desk_center" : v->desk_zone == 3 ? "coral_desk_door" : "coral_desk_window";
    case CARD_COLOR_GREY: return "grey_checking";
    case CARD_COLOR_AMBER: return "amber_handover";
    case CARD_COLOR_PURPLE: return "purple_offered";
    case CARD_COLOR_GREEN: return is(v, "ECO") ? "green_eco" : "green_free";
    case CARD_COLOR_YELLOW: return (is(v, "FREE") || is(v, "ECO")) ? "yellow_soon" : "yellow_grace";
    default:
        if (is(v, "LENT")) return "red_lent";
        if (is(v, "RETURN_NOTICE")) return "red_return";
        if (is(v, "OWNER_READY")) return v->local_hold ? "red_hold" : "red_owner_ready";
        if (is(v, "IN_USE")) return v->local_hold ? "red_hold" : "red_in_use";
        if (v->local_hold) return "red_hold";
        return v->claimed ? "red_claimed" : "red_person";
    }
}

static void border(hx_ops *o, const card_color_style_t *cs, uint32_t now_ms)
{
    const int W = HX_SCREEN_W, H = HX_SCREEN_H;
    uint16_t c = cs->border_565, alt = cs->border_alt_565, dark = CARD_COL_BG_DARK;
    int i;
    switch (cs->pattern) {
    case BORDER_PULSING:
        c = ((now_ms / 500u) & 1u) ? alt : c;
        /* fall through */
    case BORDER_SOLID:
    default:
        rect(o, 0, 0, W, B, c); rect(o, 0, H - B, W, B, c);
        rect(o, 0, B, B, H - 2 * B, c); rect(o, W - B, B, B, H - 2 * B, c);
        break;
    case BORDER_DOUBLE:
        rect(o, 0, 0, W, B, dark); rect(o, 0, H - B, W, B, dark);
        rect(o, 0, B, B, H - 2 * B, dark); rect(o, W - B, B, B, H - 2 * B, dark);
        rect(o, 0, 0, W, 3, c); rect(o, 0, H - 3, W, 3, c);
        rect(o, 0, 3, 3, H - 6, c); rect(o, W - 3, 3, 3, H - 6, c);
        rect(o, 5, 5, W - 10, 3, c); rect(o, 5, H - 8, W - 10, 3, c);
        rect(o, 5, 8, 3, H - 16, c); rect(o, W - 8, 8, 3, H - 16, c);
        break;
    case BORDER_DASHED: /* 18 on / 10 off */
        rect(o, 0, 0, W, B, alt); rect(o, 0, H - B, W, B, alt);
        rect(o, 0, B, B, H - 2 * B, alt); rect(o, W - B, B, B, H - 2 * B, alt);
        for (i = 0; i < W; i += 28) { rect(o, i, 0, (i + 18 > W ? W - i : 18), B, c); rect(o, i, H - B, (i + 18 > W ? W - i : 18), B, c); }
        for (i = 28; i < H - B; i += 28) { int h = i + 18 > H - B ? H - B - i : 18; rect(o, 0, i, B, h, c); rect(o, W - B, i, B, h, c); }
        break;
    case BORDER_DOTTED: /* 8 px squares, 8 px gaps */
        rect(o, 0, 0, W, B, alt); rect(o, 0, H - B, W, B, alt);
        rect(o, 0, B, B, H - 2 * B, alt); rect(o, W - B, B, B, H - 2 * B, alt);
        for (i = 0; i < W; i += 16) { rect(o, i, 0, 8, B, c); rect(o, i, H - B, 8, B, c); }
        for (i = 16; i < H - B; i += 16) { rect(o, 0, i, B, 8, c); rect(o, W - B, i, B, 8, c); }
        break;
    case BORDER_STRIPED: /* hazard stripes, simplified: two staggered rows of 8 px blocks */
        rect(o, 0, 0, W, B, alt); rect(o, 0, H - B, W, B, alt);
        rect(o, 0, B, B, H - 2 * B, alt); rect(o, W - B, B, B, H - 2 * B, alt);
        for (i = 0; i < W; i += 16) {
            rect(o, i, 0, 8, 4, c); rect(o, i + 4, 4, 8 > W - i - 4 ? W - i - 4 : 8, 4, c);
            rect(o, i, H - B, 8, 4, c); rect(o, i + 4, H - 4, 8 > W - i - 4 ? W - i - 4 : 8, 4, c);
        }
        for (i = 16; i < H - B; i += 16) {
            rect(o, 0, i, 4, 8, c); rect(o, 4, i + 4, 4, 8, c);
            rect(o, W - B, i, 4, 8, c); rect(o, W - 4, i + 4, 4, 8, c);
        }
        break;
    case BORDER_CORNERS: /* 2 px line + corner brackets */
        rect(o, 0, 0, W, B, dark); rect(o, 0, H - B, W, B, dark);
        rect(o, 0, B, B, H - 2 * B, dark); rect(o, W - B, B, B, H - 2 * B, dark);
        rect(o, 3, 3, W - 6, 2, c); rect(o, 3, H - 5, W - 6, 2, c);
        rect(o, 3, 5, 2, H - 10, c); rect(o, W - 5, 5, 2, H - 10, c);
        rect(o, 0, 0, 48, B, c); rect(o, 0, 0, B, 48, c);
        rect(o, W - 48, 0, 48, B, c); rect(o, W - B, 0, B, 48, c);
        rect(o, 0, H - B, 48, B, c); rect(o, 0, H - 48, B, 48, c);
        rect(o, W - 48, H - B, 48, B, c); rect(o, W - B, H - 48, B, 48, c);
        break;
    }
}

static void desk_pictogram(hx_ops *o, int zone, uint16_t accent)
{
    static const char *const names[3] = {"FENSTER", "MITTE", "TUER"};
    int i, x0 = TEXT_X, w = 88, gap = 12, y = 140;
    for (i = 0; i < 3; ++i) {
        int x = x0 + i * (w + gap);
        uint16_t fill = (zone == i + 1) ? accent : CARD_COL_DIVIDER;
        rect(o, x, y, w, 26, fill);
        text(o, x + (w - 6 * (int)strlen(names[i])) / 2, y + 30, 1, names[i], CARD_COL_TEXT_MAIN, CARD_COL_BG_DARK, w);
    }
}

void hx_card_layout(const hx_view *v, hx_ops *o)
{
    const card_color_style_t *cs;
    const card_key_banner_t *kb = banner(v->key_banner);
    char b[64];
    int s, y;
    int color = v->color;
    if (color < 0 || color >= (int)CARD_COLOR_COUNT) color = CARD_COLOR_GREY;
    if (!v->bound) color = CARD_COLOR_GREY;
    cs = &CARD_COLOR_STYLES[color];
    o->n = 0;
    o->dropped = 0;

    /* background + border */
    rect(o, B, B, INNER_W, HX_SCREEN_H - 2 * B, CARD_COL_BG_DARK);
    border(o, cs, v->now_ms);

    /* zone 1 (5 m): colour + one word, DE big / EN small */
    rect(o, INNER_X0, HDR_Y0, INNER_W, HDR_Y1 - HDR_Y0, cs->bg_565);
    s = fit_size(cs->de_word, 2, 4, TEXT_MAX_W);
    text(o, TEXT_X, 16, s, cs->de_word, cs->fg_565, cs->bg_565, TEXT_MAX_W);
    text(o, TEXT_X, 16 + 8 * s + 8, 2, cs->en_word, cs->fg_565, cs->bg_565, TEXT_MAX_W);

    /* zone 2 (1 m): sub-lines, times, banners */
    y = BODY_Y0 + 8;
    if (v->notice) {
        text(o, TEXT_X, y, 2, "SETUP:", CARD_COL_STALE_TEXT, CARD_COL_BG_DARK, TEXT_MAX_W);
        text(o, TEXT_X, y + 22, 1, v->notice, CARD_COL_TEXT_MAIN, CARD_COL_BG_DARK, TEXT_MAX_W);
    } else if (kb) {
        const card_color_style_t *bs = &CARD_COLOR_STYLES[kb->color];
        rect(o, INNER_X0, BODY_Y0 + 4, INNER_W, 72, bs->bg_565);
        s = fit_size(kb->de, 2, 3, TEXT_MAX_W);
        text(o, TEXT_X, BODY_Y0 + 12, s, kb->de, bs->fg_565, bs->bg_565, TEXT_MAX_W);
        text(o, TEXT_X, BODY_Y0 + 12 + 8 * s + 8, (int)strlen(kb->en) * 12 <= TEXT_MAX_W ? 2 : 1, kb->en,
             bs->fg_565, bs->bg_565, TEXT_MAX_W);
    } else {
        const char *key = hx_card_subline_key(v);
        const card_text_t *t = subline(key);
        const char *arg = !strcmp(key, "red_lent") ? v->lease_until
                        : !strcmp(key, "yellow_soon") ? (v->has_next ? v->n_start : v->b_start) : NULL;
        fmt1(b, sizeof b, t->de, arg);
        s = (int)strlen(b) * 12 <= TEXT_MAX_W ? 2 : 1;
        text(o, TEXT_X, y, s, b, CARD_COL_TEXT_MAIN, CARD_COL_BG_DARK, TEXT_MAX_W);
        fmt1(b, sizeof b, t->en, arg);
        text(o, TEXT_X, y + 8 * s + 6, 1, b, CARD_COL_TEXT_MUTED, CARD_COL_BG_DARK, TEXT_MAX_W);

        if (color == CARD_COLOR_CORAL) {
            desk_pictogram(o, v->desk_status == 0 ? 0 : v->desk_zone, cs->border_565);
        } else if (is(v, "RETURN_NOTICE") && v->notice_remaining_s > 0) {
            b[0] = 0; cat_mmss(b, sizeof b, v->notice_remaining_s);
            text(o, TEXT_X, 142, 5, b, cs->border_565, CARD_COL_BG_DARK, TEXT_MAX_W);
            text(o, TEXT_X + 5 * 6 * 5 + 12, 160, 1, "bitte abschliessen", CARD_COL_TEXT_MUTED, CARD_COL_BG_DARK, 140);
        } else if (is(v, "LENT") && v->has_lease) {
            b[0] = 0; cat(b, sizeof b, "noch "); cat_mmss(b, sizeof b, v->lease_remaining_s);
            text(o, TEXT_X, 146, 3, b, cs->border_565, CARD_COL_BG_DARK, TEXT_MAX_W);
            text(o, TEXT_X, 176, 1, "Rueckgabe an den Bucher / returns to the booker", CARD_COL_TEXT_MUTED, CARD_COL_BG_DARK, TEXT_MAX_W);
        } else if (is(v, "OFFERED")) {
            int i;
            for (i = 0; i < 3; ++i) {
                int x = TEXT_X + i * 96, mins = (i + 1) * 10;
                uint16_t bg = v->dial_min == mins ? cs->border_565 : CARD_COL_FOOTER_BG;
                uint16_t fg = v->dial_min == mins ? CARD_COL_BG_DARK : CARD_COL_TEXT_MAIN;
                rect(o, x, 146, 84, 30, bg);
                b[0] = 0; cat_int(b, sizeof b, mins); cat(b, sizeof b, " min");
                text(o, x + 12, 154, 2, b, fg, bg, 72);
            }
        } else if (v->has_booking) {
            b[0] = 0; cat(b, sizeof b, v->b_start); cat(b, sizeof b, "-"); cat(b, sizeof b, v->b_end);
            text(o, TEXT_X, 148, 3, b, CARD_COL_TEXT_MAIN, CARD_COL_BG_DARK, TEXT_MAX_W);
            if (v->claimed) text(o, TEXT_X, 175, 1, "eingecheckt / checked in", CARD_COL_TEXT_MUTED, CARD_COL_BG_DARK, TEXT_MAX_W);
        } else if (v->has_next) {
            b[0] = 0; cat(b, sizeof b, "naechste "); cat(b, sizeof b, v->n_start);
            text(o, TEXT_X, 148, 2, b, CARD_COL_TEXT_MAIN, CARD_COL_BG_DARK, TEXT_MAX_W);
        }
    }
    if (v->spoken && !v->notice) {
        /* this target has no speaker: the spoken line is shown instead (2 lines, size 1) */
        size_t n = strlen(v->spoken), per = (size_t)(TEXT_MAX_W / 6);
        rect(o, INNER_X0, 184, INNER_W, 26, CARD_COL_FOOTER_BG);
        if (n <= per) {
            text(o, TEXT_X, 193, 1, v->spoken, CARD_COL_TEXT_MAIN, CARD_COL_FOOTER_BG, TEXT_MAX_W);
        } else {
            size_t cut = per;
            while (cut > per / 2 && v->spoken[cut] != ' ') --cut;
            memcpy(b, v->spoken, cut); b[cut] = 0;
            text(o, TEXT_X, 186, 1, b, CARD_COL_TEXT_MAIN, CARD_COL_FOOTER_BG, TEXT_MAX_W);
            text(o, TEXT_X, 198, 1, v->spoken + cut + (v->spoken[cut] == ' '), CARD_COL_TEXT_MAIN, CARD_COL_FOOTER_BG, TEXT_MAX_W);
        }
    } else {
        text(o, TEXT_X, 200, 1, color == CARD_COLOR_CORAL ? "BTN2 = Tisch geprueft / desk checked"
                                                         : "BTN1 = noch hier / still here",
             CARD_COL_TEXT_MUTED, CARD_COL_BG_DARK, TEXT_MAX_W);
    }

    /* footer: room, policy time, provenance, clock scale, rev */
    rect(o, INNER_X0, FOOT_Y0, INNER_W, FOOT_Y1 - FOOT_Y0, CARD_COL_FOOTER_BG);
    text(o, TEXT_X, FOOT_Y0 + 2, 2, "Z.2.11b", CARD_COL_TEXT_MAIN, CARD_COL_FOOTER_BG, 90);
    if (!v->link_up) {
        rect(o, 104, FOOT_Y0 + 1, 92, 18, CARD_COL_SIM_BADGE);
        text(o, 110, FOOT_Y0 + 6, 1, "OFFLINE", CARD_COL_WHITE, CARD_COL_SIM_BADGE, 84);
    } else if (!v->bound) {
        rect(o, 104, FOOT_Y0 + 1, 92, 18, CARD_COL_DIVIDER);
        text(o, 110, FOOT_Y0 + 6, 1, "UNBOUND", CARD_COL_WHITE, CARD_COL_DIVIDER, 84);
    } else if (v->sync_stale) {
        rect(o, 104, FOOT_Y0 + 1, 92, 18, CARD_COL_STALE_BADGE);
        text(o, 108, FOOT_Y0 + 6, 1, "SYNC VERALTET", CARD_COL_STALE_TEXT, CARD_COL_STALE_BADGE, 86);
    } else {
        text(o, 108, FOOT_Y0 + 2, 2, v->policy_time ? v->policy_time : "--:--", CARD_COL_TEXT_MAIN, CARD_COL_FOOTER_BG, 64);
        b[0] = 0; cat(b, sizeof b, "x"); cat_int(b, sizeof b, v->clock_scale);
        text(o, 172, FOOT_Y0 + 6, 1, b, CARD_COL_TEXT_MUTED, CARD_COL_FOOTER_BG, 24);
    }
    {
        uint16_t bb = v->source_live ? CARD_COL_LIVE_BADGE : CARD_COL_SIM_BADGE;
        rect(o, 200, FOOT_Y0 + 1, 62, 18, bb);
        b[0] = 0; cat(b, sizeof b, v->source_badge ? v->source_badge : "?");
        if (v->presence_unknown) cat(b, sizeof b, " ?");
        text(o, 204, FOOT_Y0 + 6, 1, b, CARD_COL_WHITE, bb, 56);
    }
    b[0] = 0; cat(b, sizeof b, "r"); cat_int(b, sizeof b, (long)v->rev);
    text(o, 268, FOOT_Y0 + 6, 1, b, CARD_COL_TEXT_MUTED, CARD_COL_FOOTER_BG, 36);
}
