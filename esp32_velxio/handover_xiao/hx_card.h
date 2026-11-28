/* hx_card.h - the door card for a 320x240 ILI9341, as a list of draw operations.
 *
 * Portable C (no display library): hx_card_layout() turns a view of the board state into filled
 * rectangles + text runs in the Adafruit-GFX classic font metrics (6 x 8 px per character at
 * size 1, size s = 6s x 8s, text drawn with its own background). The Arduino side replays the
 * ops on Adafruit_ILI9341; the host tests check that every op fits the screen and write SVG
 * previews. Colours, words and border patterns come from design/generated/handover_card_palette.h
 * (CONTRACTS §11.2, door_card_spec.md v1.2), simplified for 320x240. No names, no images.
 */
#ifndef HX_CARD_H
#define HX_CARD_H

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define HX_SCREEN_W 320
#define HX_SCREEN_H 240
#define HX_OPS_MAX 200
#define HX_OP_TEXT_MAX 52

enum { HX_OP_RECT = 1, HX_OP_TEXT = 2 };

typedef struct {
    uint8_t kind;
    uint8_t size;          /* text size (1..5) */
    int16_t x, y, w, h;    /* rect; for text: position + measured box */
    uint16_t fg, bg;       /* RGB565 (red in the high bits = Adafruit color565) */
    char text[HX_OP_TEXT_MAX];
} hx_op;

typedef struct {
    hx_op op[HX_OPS_MAX];
    unsigned n;
    unsigned dropped;      /* ops that did not fit (must stay 0; checked by the tests) */
} hx_ops;

/* Everything the card shows. Strings are ASCII; times are "HH:MM". */
typedef struct {
    const char *state;           /* "LENT" ... */
    int color;                   /* 0 green 1 yellow 2 red 3 purple 4 grey 5 amber 6 coral (= ho_color) */
    bool claimed, local_hold, sync_stale, presence_unknown;
    bool bound, link_up;
    const char *policy_time;     /* "14:25" */
    int32_t clock_scale;
    uint32_t rev;
    bool has_booking;
    const char *b_start, *b_end;
    bool has_next;
    const char *n_start;
    bool has_lease;
    const char *lease_until;
    int32_t lease_remaining_s;
    int32_t notice_remaining_s;
    int desk_zone;               /* 0 none 1 window 2 center 3 door */
    int desk_status;             /* 0 no_baseline 1 clear 2 changed 3 resolved */
    int dial_min;
    const char *key_banner;      /* CARD_KEY_BANNERS result ("ok", "ok_handback", "replay", ...) or NULL */
    const char *spoken;          /* the clip's words (this target has no speaker) or NULL */
    const char *source_badge;    /* "CAM HEUR", "INJ", ... */
    bool source_live;            /* badge colour: live camera path vs injected/simulated */
    uint32_t now_ms;             /* real ms, for the pulsing border */
    const char *notice;          /* a one-line setup notice (e.g. "set HX_TOPIC_PREFIX") or NULL */
} hx_view;

void hx_card_layout(const hx_view *v, hx_ops *out);
/* The sub-line keys chosen for this view (CARD_SUBLINES), for tests/diagnostics. */
const char *hx_card_subline_key(const hx_view *v);

#ifdef __cplusplus
}
#endif
#endif /* HX_CARD_H */
