/* hx_app.h - the HANDOVER board role on the XIAO ESP32-S3 Sense, minus the hardware.
 *
 * Portable C99 glue between the shared policy core (ho_core, CONTRACTS v1.2, copied from
 * firmware/), the camera adapter (hx_vision), the Sound Key (soundkey/c, via the core's
 * ho_key_event), the buttons/pot and the door card (hx_card). The Arduino sketch only moves
 * bytes: camera frames in, PCM in, MQTT lines in/out, ops to the display. The host tests run
 * exactly this file with recorded frames and PCM.
 *
 * Threading: every hx_app_* call must come from ONE task (the sketch's loop()). The audio task
 * only runs hx_audio and queues key events.
 */
#ifndef HX_APP_H
#define HX_APP_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "ho_core.h"
#include "hx_card.h"
#include "hx_vision.h"

#ifdef __cplusplus
extern "C" {
#endif

#define HX_BUILD_ID "handover-xiao-velxio-20261128-01"
#define HX_KEY_BANNER_MS 5000
#define HX_SPOKEN_MS 4000
#define HX_BTN2_LONG_MS 3000
#define HX_DIAG_PERIOD_MS 10000

typedef struct {
    ho_core core;
    hx_vision vision;
    hx_vision_result last;
    uint8_t room_key[64];
    size_t room_key_len;
    bool test_key;               /* the PUBLIC test key is in use (demo only) */
    ho_emit_fn out;              /* transport: one line, no '\n' */
    void *out_ctx;
    int64_t now;
    int64_t frame_id;
    uint32_t frames, frames_window, fps_x10;
    int64_t fps_window_start;
    uint32_t baseline_ver_seen;
    int last_clip;               /* -1 none */
    int64_t clip_at;
    bool btn2_down;
    int64_t btn2_since;
    int64_t last_diag;
    int32_t mic_dbfs10;          /* last reported mic peak (set by the sketch) */
    uint32_t key_events;
    char t_now[6], t_bs[6], t_be[6], t_ns[6], t_lu[6]; /* view strings */
    int person_score;            /* optional TFLM person score 0..100 for the next frame, -1 = none */
} hx_app;

/* room_key NULL -> the PUBLIC test key (sha256 of a public string, same as codec.TEST_KEY_HEX;
 * the backend uses it when SOUNDKEY_ROOM_KEY_HEX is unset). Emits evt boot + the unbound
 * state frame: call it only once the transport is subscribed to <prefix>/down. */
void hx_app_init(hx_app *a, int64_t now_ms, const uint8_t *room_key, size_t keylen,
                 ho_emit_fn out, void *out_ctx);
void hx_public_test_key(uint8_t out[32]);

void hx_app_line(hx_app *a, const char *line, size_t len);          /* one <prefix>/down message line */
void hx_app_frame(hx_app *a, const uint8_t *gray, unsigned w, unsigned h, unsigned stride,
                  int64_t t_ms, int32_t infer_ms);                   /* one camera frame (luma) */
void hx_app_key(hx_app *a, bool has_payload, uint32_t payload, int pad); /* from hx_audio */
/* Optional (HX_USE_TFLM): a person-detection score 0..100 for the NEXT frame replaces the
 * heuristic's person decision (>= 60 person, < 40 none, between = held); desk diff unchanged. */
void hx_app_set_person_score(hx_app *a, int score_pct);
void hx_app_button(hx_app *a, int button, bool down);               /* debounced edges, 1 or 2 */
void hx_app_pot(hx_app *a, double minutes);
void hx_app_tick(hx_app *a, int64_t now_ms);                        /* call every ~20-50 ms */
void hx_app_recalibrate(hx_app *a);                                 /* new empty-room reference */

/* The door-card view at a.now; link_up = transport connected; notice = setup line or NULL. */
void hx_app_view(hx_app *a, hx_view *v, bool link_up, const char *notice);
/* One '#' diagnostics line (vision + audio), e.g. for the MQTT up topic and Serial. */
size_t hx_app_diag(hx_app *a, char *buf, size_t cap);
const char *hx_clip_words(int clip);

#ifdef __cplusplus
}
#endif
#endif /* HX_APP_H */
