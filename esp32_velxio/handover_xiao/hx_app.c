/* hx_app.c - see hx_app.h. C99, no malloc, no stdio. */
#include "hx_app.h"

#include <string.h>

#include "sk_sha256.h"
#include "sk_verify.h"

/* ------------------------------------------------------------------ tiny string builder */
typedef struct { char *b; size_t cap, n; } sb;
static void sb_init(sb *s, char *b, size_t cap) { s->b = b; s->cap = cap; s->n = 0; if (cap) b[0] = 0; }
static void sb_str(sb *s, const char *t)
{
    while (t && *t && s->n + 1 < s->cap) s->b[s->n++] = *t++;
    if (s->cap) s->b[s->n] = 0;
}
static void sb_int(sb *s, long long v)
{
    char t[24];
    int i = 23;
    unsigned long long u = v < 0 ? (unsigned long long)(-v) : (unsigned long long)v;
    t[i] = 0;
    do { t[--i] = (char)('0' + (int)(u % 10)); u /= 10; } while (u && i > 1);
    if (v < 0) t[--i] = '-';
    sb_str(s, t + i);
}
/* value/10 with one decimal */
static void sb_tenths(sb *s, long long v10)
{
    if (v10 < 0) { sb_str(s, "-"); v10 = -v10; }
    sb_int(s, v10 / 10);
    sb_str(s, ".");
    sb_int(s, v10 % 10);
}

/* ------------------------------------------------------------------ clips (no speaker here) */
const char *hx_clip_words(int clip)
{
    switch (clip) {
    case HO_CLIP_LENT: return "Room lent. It returns to the booking holder.";
    case HO_CLIP_REFUSED: return "Sorry, the room cannot be lent right now.";
    case HO_CLIP_RETURN_NOTICE: return "The booking holder has arrived. Please wrap up within 5 minutes.";
    case HO_CLIP_CHECK_DESK_WINDOW: return "Moment! Please check the window desk.";
    case HO_CLIP_CHECK_DESK_CENTER: return "Moment! Please check the centre desk.";
    case HO_CLIP_DESK_CLEAR: return "No change detected in checked zones.";
    case HO_CLIP_OWNER_READY: return "The room is ready for the booking holder.";
    case HO_CLIP_STATUS_FREE: return "This room is free.";
    case HO_CLIP_STATUS_IN_USE: return "This room is in use.";
    case HO_CLIP_STATUS_LENT: return "This room is lent until the booking holder returns.";
    case HO_CLIP_CHIME: return "(chime) Please check the door screen.";
    case HO_CLIP_KEY_WELCOME: return "Welcome! You are checked in.";
    case HO_CLIP_KEY_HANDBACK: return "The booking holder has arrived. Please wrap up within 5 minutes. Thank you!";
    case HO_CLIP_KEY_REJECTED: return "Sorry, this code was not accepted. Please use the app.";
    case HO_CLIP_TAKE_BELONGINGS: return "Please take your belongings.";
    default: return NULL;
    }
}

static void on_clip(void *ctx, ho_clip clip)
{
    hx_app *a = (hx_app *)ctx;
    a->last_clip = (int)clip;
    a->clip_at = a->now;
}

void hx_public_test_key(uint8_t out[32])
{
    static const char k[] = "HANDOVER-SOUNDKEY-PUBLIC-TEST-KEY-NOT-SECRET";
    sk_sha256(k, sizeof k - 1, out);
}

static void diag(hx_app *a, const char *line)
{
    if (a->out) a->out(a->out_ctx, line);
}

void hx_app_init(hx_app *a, int64_t now_ms, const uint8_t *room_key, size_t keylen,
                 ho_emit_fn out, void *out_ctx)
{
    memset(a, 0, sizeof *a);
    a->now = now_ms;
    a->out = out;
    a->out_ctx = out_ctx;
    a->last_clip = -1;
    a->last_diag = now_ms;
    a->fps_window_start = now_ms;
    a->mic_dbfs10 = -999;
    a->person_score = -1;
    if (room_key && keylen > 0 && keylen <= sizeof a->room_key) {
        memcpy(a->room_key, room_key, keylen);
        a->room_key_len = keylen;
    } else {
        hx_public_test_key(a->room_key);
        a->room_key_len = 32;
        a->test_key = true;
    }
    hx_vision_init(&a->vision);
    /* demo image: set_source_mode / inject_observation / set_clock / reset_scenario allowed */
    ho_init(&a->core, true, HO_SRC_CAMERA, a->room_key, a->room_key_len, 20, now_ms, out, out_ctx);
    ho_set_clip_hook(&a->core, on_clip, a);
    a->baseline_ver_seen = a->core.baseline_ver;
}

/* The director's capture_baseline (human-confirmed empty + clean, CONTRACTS §4) succeeded:
 * the current desk signatures become protected anchors and the empty-room reference of the
 * presence heuristic is refreshed from the same frame. */
static void watch_baseline(hx_app *a)
{
    if (a->core.baseline_ver == a->baseline_ver_seen) return;
    a->baseline_ver_seen = a->core.baseline_ver;
    if (a->core.baseline.present) {
        hx_vision_pin_desk(&a->vision);
        hx_vision_set_reference_from_last(&a->vision);
        diag(a, "# vision: desk baseline captured; empty-room reference refreshed from the same frame");
    }
}

void hx_app_line(hx_app *a, const char *line, size_t len)
{
    ho_set_now(&a->core, a->now);
    ho_line(&a->core, line, len);
    watch_baseline(a);
}

void hx_app_frame(hx_app *a, const uint8_t *gray, unsigned w, unsigned h, unsigned stride,
                  int64_t t_ms, int32_t infer_ms)
{
    ho_obs o;
    hx_vision_result r;
    hx_vision_process(&a->vision, gray, w, h, stride, &r);
    a->last = r;
    ++a->frames;
    ++a->frames_window;
    if (a->now - a->fps_window_start >= 5000) {
        a->fps_x10 = (uint32_t)((int64_t)a->frames_window * 10000 / (a->now - a->fps_window_start));
        a->frames_window = 0;
        a->fps_window_start = a->now;
    }
    if (r.calibrating) { a->person_score = -1; return; } /* reference being captured: no inference yet */
    if (a->person_score >= 0 && r.valid) {
        /* TFLM person detector instead of the blob heuristic (desk zones still need a person-free view) */
        r.person = a->person_score >= 60;
        r.mask_pct = a->person_score >= 60 ? (double)a->person_score : a->person_score < 40 ? 0.0 : 1.0;
        if (r.person) r.has_desk = false;
        a->person_score = -1;
        a->last = r;
    }
    memset(&o, 0, sizeof o);
    o.frame_id = ++a->frame_id;
    o.t_ms = t_ms;
    o.infer_ms = infer_ms;
    o.global_change = r.global_change;
    if (!r.valid) {
        o.presence = HO_UNKNOWN; /* no valid inference this frame */
    } else {
        o.presence = r.person ? HO_PERSON : HO_NONE;
        o.has_mask = true;
        o.mask_pct = r.mask_pct;
    }
    if (r.has_desk) {
        unsigned z;
        o.has_desk = true;
        o.desk_mask = 7;
        for (z = 0; z < HO_ZONES && z < HX_ZONES_N; ++z) o.desk[z] = r.desk[z];
    }
    ho_set_now(&a->core, a->now);
    ho_observe(&a->core, &o);
    watch_baseline(a);
}

void hx_app_key(hx_app *a, bool has_payload, uint32_t payload, int pad)
{
    ++a->key_events;
    ho_set_now(&a->core, a->now);
    ho_key_event(&a->core, has_payload, payload, pad, -1);
}

void hx_app_set_person_score(hx_app *a, int score_pct)
{
    a->person_score = score_pct < 0 ? -1 : score_pct > 100 ? 100 : score_pct;
}

void hx_app_recalibrate(hx_app *a)
{
    hx_vision_recalibrate(&a->vision);
    diag(a, "# vision: capturing a new empty-room reference (show the EMPTY room now)");
}

void hx_app_button(hx_app *a, int button, bool down)
{
    ho_set_now(&a->core, a->now);
    if (button == 1) {
        if (down) ho_btn1(&a->core);
    } else if (button == 2) {
        if (down) {
            a->btn2_down = true;
            a->btn2_since = a->now;
        } else if (a->btn2_down) {
            a->btn2_down = false;
            if (a->now - a->btn2_since >= HX_BTN2_LONG_MS) hx_app_recalibrate(a); /* local, not a policy input */
            else ho_btn2(&a->core);
        }
    }
}

void hx_app_pot(hx_app *a, double minutes)
{
    ho_set_now(&a->core, a->now);
    ho_pot(&a->core, minutes);
}

void hx_app_tick(hx_app *a, int64_t now_ms)
{
    if (now_ms > a->now) a->now = now_ms;
    ho_set_now(&a->core, a->now);
    ho_tick(&a->core);
    watch_baseline(a);
    if (a->now - a->last_diag >= HX_DIAG_PERIOD_MS) {
        char b[512];
        a->last_diag = a->now;
        hx_app_diag(a, b, sizeof b);
        diag(a, b);
    }
}

size_t hx_app_diag(hx_app *a, char *buf, size_t cap)
{
    sb s;
    const hx_vision_result *r = &a->last;
    sb_init(&s, buf, cap);
    sb_str(&s, "# {\"diag\":\"vision\",\"build\":\"" HX_BUILD_ID "\",\"algorithm\":\"heuristic\",\"npu\":false");
    sb_str(&s, ",\"source\":\""); sb_str(&s, ho_source_name(a->core.source)); sb_str(&s, "\"");
    sb_str(&s, ",\"calibrated\":"); sb_str(&s, a->vision.ref_valid ? "true" : "false");
    sb_str(&s, ",\"frames\":"); sb_int(&s, a->frames);
    sb_str(&s, ",\"fps\":"); sb_tenths(&s, a->fps_x10);
    sb_str(&s, ",\"valid\":"); sb_str(&s, r->valid ? "true" : "false");
    sb_str(&s, ",\"mask_pct\":"); sb_tenths(&s, (long long)(r->mask_pct * 10.0 + 0.5));
    sb_str(&s, ",\"changed\":"); sb_int(&s, r->changed_cells);
    sb_str(&s, ",\"blob\":"); sb_int(&s, r->blob_cells);
    sb_str(&s, ",\"gain_x64\":"); sb_int(&s, r->gain_q6);
    sb_str(&s, ",\"global\":"); sb_str(&s, r->global_change ? "true" : "false");
    sb_str(&s, ",\"desk\":");
    if (r->has_desk) {
        sb_str(&s, "["); sb_int(&s, r->desk[0]); sb_str(&s, ","); sb_int(&s, r->desk[1]);
        sb_str(&s, ","); sb_int(&s, r->desk[2]); sb_str(&s, "]");
    } else {
        sb_str(&s, "null");
    }
    sb_str(&s, ",\"mic_dbfs\":"); sb_tenths(&s, a->mic_dbfs10);
    sb_str(&s, ",\"key_events\":"); sb_int(&s, a->key_events);
    sb_str(&s, ",\"room_key\":\""); sb_str(&s, a->test_key ? "public_test_key" : "configured"); sb_str(&s, "\"}");
    return s.n;
}

/* ------------------------------------------------------------------ view */
static int32_t ceil_s(int64_t ms) { return ms > 0 ? (int32_t)((ms + 999) / 1000) : 0; }

void hx_app_view(hx_app *a, hx_view *v, bool link_up, const char *notice)
{
    ho_core *h = &a->core;
    int64_t now_p = ho_policy_ms(h);
    bool vis = h->booking.set && !h->released && now_p < (int64_t)h->booking.end_s * 1000;
    memset(v, 0, sizeof *v);
    v->state = ho_state_name(h->state);
    v->color = (int)ho_color_now(h);
    v->claimed = h->claimed_by != HO_CLAIM_NONE && vis;
    v->local_hold = h->local_hold;
    v->sync_stale = ho_sync_stale(h);
    v->presence_unknown = ho_presence_now(h) == HO_UNKNOWN;
    v->bound = h->bound_set;
    v->link_up = link_up;
    ho_fmt_hhmm(now_p, a->t_now);
    v->policy_time = a->t_now;
    v->clock_scale = h->scale;
    v->rev = h->rev;
    if (vis) {
        v->has_booking = true;
        ho_fmt_hhmm((int64_t)h->booking.start_s * 1000, a->t_bs);
        ho_fmt_hhmm((int64_t)h->booking.end_s * 1000, a->t_be);
        v->b_start = a->t_bs;
        v->b_end = a->t_be;
    } else if (h->booking.set && !h->released && now_p < (int64_t)h->booking.start_s * 1000) {
        ho_fmt_hhmm((int64_t)h->booking.start_s * 1000, a->t_bs);
        v->b_start = a->t_bs;
    }
    if (h->next_booking.set) {
        v->has_next = true;
        ho_fmt_hhmm((int64_t)h->next_booking.start_s * 1000, a->t_ns);
        v->n_start = a->t_ns;
    } else if (!vis && v->b_start) {
        v->has_next = true; /* a cached booking that has not started yet */
        v->n_start = v->b_start;
    }
    if (h->lease.set) {
        v->has_lease = true;
        ho_fmt_hhmm(h->lease.until_ms, a->t_lu);
        v->lease_until = a->t_lu;
        v->lease_remaining_s = ceil_s(h->lease.until_ms - now_p);
    }
    if (h->state == HO_RETURN_NOTICE && h->notice_set) v->notice_remaining_s = ceil_s(h->notice_until_ms - now_p);
    v->desk_zone = (int)h->desk_zone;
    v->desk_status = (int)h->desk_status;
    v->dial_min = h->dial_min;
    if (ho_key_cooldown_s(h) > 0) {
        v->key_banner = "cooldown";
    } else if (h->key_last != HO_KEY_NONE && h->key_at_set && a->now - h->key_at_ms < HX_KEY_BANNER_MS) {
        switch ((sk_result_t)h->key_last) {
        case SK_OK: v->key_banner = h->state == HO_RETURN_NOTICE ? "ok_handback" : "ok"; break;
        case SK_EXPIRED: v->key_banner = "expired"; break;
        case SK_INVALID: v->key_banner = "invalid"; break;
        case SK_REPLAY: v->key_banner = "replay"; break;
        case SK_CRC: v->key_banner = "crc"; break;
        case SK_CLOCK_STALE: v->key_banner = "clock_stale"; break;
        case SK_COOLDOWN: v->key_banner = "cooldown"; break;
        default: break;
        }
    }
    if (a->last_clip >= 0 && a->now - a->clip_at < HX_SPOKEN_MS) v->spoken = hx_clip_words(a->last_clip);
    if (h->source == HO_SRC_CAMERA) { v->source_badge = "CAM HEUR"; v->source_live = true; }
    else if (h->source == HO_SRC_INJECTED) { v->source_badge = "INJ"; v->source_live = false; }
    else { v->source_badge = "SIM"; v->source_live = false; }
    v->now_ms = (uint32_t)a->now;
    v->notice = notice;
}
