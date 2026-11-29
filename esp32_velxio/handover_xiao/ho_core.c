/* ho_core.c - HANDOVER policy + protocol, CONTRACTS v1.2. Port of sim/policy.py (the reference
 * implementation; sim/POLICY_SPEC.md v1.2 is its state x event table). Function names follow the
 * Python methods (_evaluate_once -> evaluate_once, _a_borrow -> a_borrow, ...) so the two can be
 * diffed side by side. [I#] marks an interpretation listed in POLICY_SPEC.md §11.
 * Policy time is kept in integer policy milliseconds (exact for every clock_scale 1..100).
 * C99, no heap, no stdio, no libm. */
#include "ho_core.h"
#include "ho_json.h"
#include "sk_crc8.h"

#include <string.h>

/* ------------------------------------------------------------------ constants (policy.py) */
#define HEARTBEAT_MS 1000
#define INJECT_PERIOD_MS 200
#define CLOCK_SCALE_MAX 100
#define INJECT_TTL_MAX_MS 600000
#define RESTORE_WINDOW_MS 60000
#define SYNC_STALE_MS 300000
#define HOLD_ABSENCE_CLEAR_MS 3600000
#define DIAL_MIN 10
#define DIAL_MAX 30

enum { HOLD_NONE = 0, HOLD_ID = 1, HOLD_UNKNOWN = 2 };
enum { CAUSE_NONE = 0, CAUSE_LOAN = 1, CAUSE_NOTICE = 2 };
enum { R_BORROWER = 0, R_OWNER, R_STAFF, R_DIRECTOR, R_INVALID };
#define RB(r) (1u << (r))
#define R_ALL (RB(R_BORROWER) | RB(R_OWNER) | RB(R_STAFF) | RB(R_DIRECTOR))

enum { E_BOOT, E_BOUND, E_OFFER_OPEN, E_OFFER_CLOSED, E_LENT, E_REFUSED, E_RETURN_NOTICE,
       E_HANDOVER_CHECK, E_DESK_CHANGED, E_DESK_RESOLVED, E_OWNER_READY, E_FREE, E_ECO_ON, E_ECO_OFF,
       E_BTN1, E_BTN2, E_DIAL, E_AUDIO, E_SENSOR_UNKNOWN, E_MANUAL_RESOLUTION, E_KEY_OK, E_KEY_BAD,
       E_CLAIMED, E_NO_SHOW, E_EARLY_LEAVE, E_RESTORED, E_SCENARIO_RESET, E_HOLD_CLEARED,
       E_GRACE_EXTENDED, E_BASELINE_LOST };
static const char *const EVT_N[] = {
    "boot", "bound", "offer_open", "offer_closed", "lent", "refused", "return_notice",
    "handover_check", "desk_changed", "desk_resolved", "owner_ready", "free", "eco_on", "eco_off",
    "btn1", "btn2", "dial", "audio", "sensor_unknown", "manual_resolution", "key_ok", "key_bad",
    "claimed", "no_show_suspected", "early_leave_suspected", "restored", "scenario_reset",
    "hold_cleared", "grace_extended", "baseline_lost"};

static const char *const STATE_N[] = {"CHECKING", "FREE", "BOOKED_HELD", "OFFERED", "LENT",
    "RETURN_NOTICE", "HANDOVER_CHECK", "DESK_CHECK", "OWNER_READY", "IN_USE", "ECO"};
static const char *const COLOR_N[] = {"green", "yellow", "red", "purple", "grey", "amber", "coral"};
static const char *const SOURCE_N[] = {"camera_live_optical", "recorded_input_on_board",
                                       "injected_observation", "simulator"};
static const char *const SCENE_N[] = {"live_webcam", "recorded_scene", "na"};
static const char *const ZONE_N[] = {"none", "window", "center", "door"};
static const char *const DESK_N[] = {"no_baseline", "clear", "changed", "resolved"};
static const char *const CLAIM_N[] = {"none", "presence", "sound_key", "owner_tap", "restore"};
static const char *const CLIP_N[] = {"lent", "refused", "return_notice", "check_desk_window",
    "check_desk_center", "desk_clear", "owner_ready", "status_free", "status_in_use", "status_lent",
    "chime", "key_welcome", "key_handback", "key_rejected", "take_belongings"};
static const char *const ROLE_N[] = {"borrower", "owner", "staff", "director"};

const char *ho_state_name(ho_state s) { return (unsigned)s <= HO_ECO ? STATE_N[s] : "CHECKING"; }
const char *ho_presence_name(ho_presence p) { return p == HO_NONE ? "none" : p == HO_PERSON ? "person" : "unknown"; }
const char *ho_color_name(ho_color c) { return (unsigned)c <= HO_CORAL ? COLOR_N[c] : "grey"; }
const char *ho_source_name(ho_source s) { return (unsigned)s <= HO_SRC_SIMULATOR ? SOURCE_N[s] : "simulator"; }
const char *ho_scene_name(ho_scene s) { return (unsigned)s <= HO_SCENE_NA ? SCENE_N[s] : "na"; }
const char *ho_zone_name(ho_zone z) { return (unsigned)z <= HO_ZONE_DOOR ? ZONE_N[z] : "none"; }
const char *ho_desk_status_name(ho_desk_status s) { return (unsigned)s <= HO_DESK_RESOLVED ? DESK_N[s] : "no_baseline"; }
const char *ho_clip_name(ho_clip c) { return (unsigned)c < HO_CLIP_COUNT ? CLIP_N[c] : "chime"; }
const char *ho_claim_name(ho_claim c) { return (unsigned)c <= HO_CLAIM_RESTORE ? CLAIM_N[c] : "none"; }
const char *ho_key_name(int32_t k) { return k < 0 ? "none" : sk_result_str((sk_result_t)k); }
static bool strong(ho_claim c) { return c == HO_CLAIM_SOUND_KEY || c == HO_CLAIM_OWNER_TAP || c == HO_CLAIM_RESTORE; }

/* ------------------------------------------------------------------ small helpers */
static int64_t floordiv(int64_t a, int64_t b) {
    int64_t q = a / b;
    if ((a % b) != 0 && ((a < 0) != (b < 0))) --q;
    return q;
}
static int64_t ceil_s(int64_t ms) { return ms <= 0 ? 0 : (ms + 999) / 1000; }
static int64_t max64(int64_t a, int64_t b) { return a > b ? a : b; }
static int64_t min64(int64_t a, int64_t b) { return a < b ? a : b; }
static double floor_d(double x) {
    double t = (double)(int64_t)x;
    return t > x ? t - 1.0 : t;
}
void ho_fmt_hhmm(int64_t policy_ms, char out[6]) {
    int64_t t = floordiv(policy_ms, 1000) % 86400;
    if (t < 0) t += 86400;
    out[0] = (char)('0' + (t / 3600) / 10);
    out[1] = (char)('0' + (t / 3600) % 10);
    out[2] = ':';
    out[3] = (char)('0' + ((t % 3600) / 60) / 10);
    out[4] = (char)('0' + ((t % 3600) / 60) % 10);
    out[5] = 0;
}
/* Python round(x, 1) -> tenths (half to even on exact ties). */
static int32_t round_tenths(double x) {
    double t = x * 10.0, f = floor_d(t), r = t - f;
    int64_t v = (int64_t)f;
    if (r > 0.5 || (r == 0.5 && (v & 1))) ++v;
    return (int32_t)v;
}
/* "HH:MM" or "HH:MM:SS" -> seconds since midnight, -1 if invalid. */
static int32_t parse_hhmm_s(const char *s) {
    size_t n = strlen(s);
    int hh, mm, ss = 0;
    if ((n != 5 && n != 8) || s[2] != ':') return -1;
    if (s[0] < '0' || s[0] > '2' || s[1] < '0' || s[1] > '9' || s[3] < '0' || s[3] > '5' || s[4] < '0' || s[4] > '9') return -1;
    hh = (s[0] - '0') * 10 + (s[1] - '0');
    mm = (s[3] - '0') * 10 + (s[4] - '0');
    if (hh > 23) return -1;
    if (n == 8) {
        if (s[5] != ':' || s[6] < '0' || s[6] > '5' || s[7] < '0' || s[7] > '9') return -1;
        ss = (s[6] - '0') * 10 + (s[7] - '0');
    }
    return (int32_t)(hh * 3600 + mm * 60 + ss);
}
static int32_t tok_hhmm(const hj_doc *d, int tok) {
    char b[12];
    if (!hj_text(d, tok, b, sizeof b)) return -1;
    return parse_hhmm_s(b);
}
static bool valid_session(const char *s) {
    size_t i, n = strlen(s);
    if (n < 1 || n > HO_SESSION_MAX) return false;
    for (i = 0; i < n; ++i) {
        char c = s[i];
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '.' || c == '-')) return false;
    }
    return true;
}
static bool tok_session(const hj_doc *d, int tok, char out[HO_SESSION_MAX + 1]) {
    return hj_text(d, tok, out, HO_SESSION_MAX + 1) && valid_session(out);
}
/* JSON value == 1 (Python `v != 1` is False for 1, 1.0 and true) */
static bool tok_is_one(const hj_doc *d, int tok) {
    double v;
    return hj_is_true(d, tok) || (hj_num(d, tok, &v) && v == 1.0);
}
static bool tok_num(const hj_doc *d, int tok, double *v) { return hj_num(d, tok, v); }

/* ------------------------------------------------------------------ output writer */
typedef struct { char *b; size_t cap, n; bool over; } wr;
static void w_init(wr *w, char *b, size_t cap) { w->b = b; w->cap = cap; w->n = 0; w->over = false; if (cap) b[0] = 0; }
static void w_raw(wr *w, const char *s) {
    size_t l = strlen(s);
    if (w->over || w->n + l >= w->cap) { w->over = true; return; }
    memcpy(w->b + w->n, s, l);
    w->n += l;
    w->b[w->n] = 0;
}
static void w_i64(wr *w, int64_t v) {
    char t[24];
    int n = 0, i = 0;
    char o[24];
    uint64_t u = v < 0 ? (uint64_t)0 - (uint64_t)v : (uint64_t)v;
    do { t[n++] = (char)('0' + (int)(u % 10u)); u /= 10u; } while (u);
    if (v < 0) o[i++] = '-';
    while (n) o[i++] = t[--n];
    o[i] = 0;
    w_raw(w, o);
}
static void w_str(wr *w, const char *s) { /* identifiers only (validated on input): no escaping needed */
    w_raw(w, "\"");
    w_raw(w, s);
    w_raw(w, "\"");
}
static void w_kstr(wr *w, const char *k, const char *v) { w_raw(w, ",\""); w_raw(w, k); w_raw(w, "\":"); w_str(w, v); }
static void w_kint(wr *w, const char *k, int64_t v) { w_raw(w, ",\""); w_raw(w, k); w_raw(w, "\":"); w_i64(w, v); }
static void w_kbool(wr *w, const char *k, bool v) { w_raw(w, ",\""); w_raw(w, k); w_raw(w, "\":"); w_raw(w, v ? "true" : "false"); }
static void w_knull(wr *w, const char *k) { w_raw(w, ",\""); w_raw(w, k); w_raw(w, "\":null"); }
static void w_tenths(wr *w, int32_t t) {
    char b[4];
    if (t < 0) { w_raw(w, "-"); t = -t; }
    w_i64(w, t / 10);
    b[0] = '.'; b[1] = (char)('0' + t % 10); b[2] = 0;
    w_raw(w, b);
}

static void out_line(ho_core *h, const char *s) { if (h->emit) h->emit(h->emit_ctx, s); }
static void diag(ho_core *h, const char *s) { out_line(h, s); }

/* ------------------------------------------------------------------ clocks + predicates */
int64_t ho_policy_ms(const ho_core *h) { return h->p0 + (h->now - h->r0) * (int64_t)h->scale; }
static bool is_bound(const ho_core *h) { return strcmp(h->boot, "unbound") != 0; }

ho_presence ho_presence_now(const ho_core *h) {
    if (!h->last_valid_set) return HO_UNKNOWN;
    if (h->now - h->last_valid_t > h->pol.sensor_ttl_ms) return HO_UNKNOWN;
    return h->deb;
}
bool ho_win(const ho_core *h) {
    if (ho_presence_now(h) != HO_NONE) return false;
    return h->run_count >= (uint32_t)h->pol.obs_frames &&
           h->run_last_t - h->run_start_t >= (int64_t)h->pol.obs_window_s * 1000;
}
bool ho_booking_active(const ho_core *h) {
    int64_t now;
    if (!h->booking.set || h->released) return false;
    now = ho_policy_ms(h);
    return (int64_t)h->booking.start_s * 1000 <= now && now < (int64_t)h->booking.end_s * 1000;
}
bool ho_sync_stale(const ho_core *h) {
    return h->synced && h->last_sync_set && h->now - h->last_sync_ms > SYNC_STALE_MS;
}
static int64_t board_epoch_ms(const ho_core *h) { return h->epoch_ms + (h->now - h->epoch_at); }
static bool starts_soon(const ho_core *h) {
    int64_t now = ho_policy_ms(h), best = 0;
    bool any = false;
    if (h->booking.set && !h->released && (int64_t)h->booking.start_s * 1000 > now) { best = (int64_t)h->booking.start_s * 1000; any = true; }
    if (h->next_booking.set && (int64_t)h->next_booking.start_s * 1000 > now) {
        int64_t s = (int64_t)h->next_booking.start_s * 1000;
        if (!any || s < best) best = s;
        any = true;
    }
    return any && best - now <= (int64_t)h->pol.soon_s * 1000;
}
ho_color ho_color_now(const ho_core *h) {
    switch (h->state) {
    case HO_DESK_CHECK: return HO_CORAL;
    case HO_CHECKING: return HO_GREY;
    case HO_HANDOVER_CHECK: return HO_AMBER;
    case HO_OFFERED: return HO_PURPLE;
    case HO_IN_USE: case HO_LENT: case HO_RETURN_NOTICE: return HO_RED;
    case HO_BOOKED_HELD: case HO_OWNER_READY: {
        /* "claimed" = the frame's claimed field (a claim on the VISIBLE booking, CONTRACTS 11.2), as in sim/policy.py */
        bool vis = h->booking.set && !h->released && ho_policy_ms(h) < (int64_t)h->booking.end_s * 1000;
        bool claimed = h->claimed_by != HO_CLAIM_NONE && vis;
        return (claimed || ho_presence_now(h) == HO_PERSON || h->local_hold) ? HO_RED : HO_YELLOW;
    }
    default: return starts_soon(h) ? HO_YELLOW : HO_GREEN; /* FREE / ECO */
    }
}
bool ho_grace_end_ms(const ho_core *h, int64_t *out) {
    if (!h->booking.set) return false;
    *out = ((int64_t)h->booking.start_s + h->pol.grace_s + (h->on_way_used ? h->pol.on_way_s : 0)) * 1000;
    return true;
}
bool ho_key_clock_stale(const ho_core *h) {
    return !h->epoch_set || !h->guard.synced || (uint32_t)((uint32_t)h->now - h->guard.last_sync_ms) > SK_CLOCK_STALE_MS;
}
int32_t ho_key_cooldown_s(const ho_core *h) {
    int32_t left;
    if (!h->guard.cooling) return 0;
    left = (int32_t)(h->guard.cooldown_until_ms - (uint32_t)h->now);
    return left > 0 ? (int32_t)ceil_s(left) : 0;
}

/* ------------------------------------------------------------------ step machinery */
static void bk_copy(ho_booking *d, const ho_booking *s) {
    d->set = s->set; d->id = s->id; d->start_s = s->start_s; d->end_s = s->end_s; d->lend_ok = s->lend_ok;
}
static void pol_copy(ho_policy *d, const ho_policy *s) {
    d->grace_s = s->grace_s; d->max_loan_s = s->max_loan_s; d->notice_s = s->notice_s; d->eco_after_s = s->eco_after_s;
    d->soon_s = s->soon_s; d->on_way_s = s->on_way_s; d->early_leave_s = s->early_leave_s; d->vacancy_s = s->vacancy_s;
    d->obs_window_s = s->obs_window_s; d->sensor_ttl_ms = s->sensor_ttl_ms; d->obs_frames = s->obs_frames;
    d->on_k = s->on_k; d->on_n = s->on_n; d->p_on = s->p_on; d->p_off = s->p_off;
}
static void rev_fill(const ho_core *h, ho_revsnap *s) {
    memset(s, 0, sizeof *s);
    s->state = (int32_t)h->state; s->synced = h->synced; s->released = h->released;
    s->local_hold = h->local_hold; s->hold_kind = h->hold_kind; s->hold_booking = h->hold_kind == HOLD_ID ? h->hold_booking : 0;
    s->return_pending = h->return_pending; s->owner_arrived = h->owner_arrived;
    s->notice_set = h->notice_set; s->notice_until_ms = h->notice_set ? h->notice_until_ms : 0;
    s->handover_cause = h->handover_cause; s->claimed_by = (int32_t)h->claimed_by;
    s->on_way_used = h->on_way_used; s->no_show_sent = h->no_show_sent; s->early_leave_sent = h->early_leave_sent;
    s->early_leave_pending = h->early_leave_pending; s->reclaimed = h->reclaimed;
    s->baseline_ver = h->baseline_ver; s->desk_zone = (int32_t)h->desk_zone; s->desk_status = (int32_t)h->desk_status;
    s->desk_check_pending = h->desk_check_pending; s->desk_ctx = (int32_t)h->desk_ctx;
    s->source = (int32_t)h->source; s->scene = (int32_t)h->scene;
    s->p0 = h->p0; s->r0 = h->r0; s->scale = h->scale;
    s->key_last = h->key_last; s->key_at_set = h->key_at_set; s->key_at_ms = h->key_at_set ? h->key_at_ms : 0;
    bk_copy(&s->booking, &h->booking);
    bk_copy(&s->next_booking, &h->next_booking);
    pol_copy(&s->pol, &h->pol);
    s->lease_set = h->lease.set;
    if (h->lease.set) {
        memcpy(s->lease_id, h->lease.id, sizeof s->lease_id);
        memcpy(s->lease_session, h->lease.session, sizeof s->lease_session);
        s->lease_until_ms = h->lease.until_ms;
    }
    memcpy(s->hold_session, h->hold_session, sizeof s->hold_session);
}
static void ck_fill(const ho_core *h, ho_changekey *k) {
    memset(k, 0, sizeof *k);
    memcpy(k->boot, h->boot, sizeof k->boot);
    k->rev = h->rev; k->state = (int32_t)h->state; k->presence = (int32_t)ho_presence_now(h);
    k->local_hold = h->local_hold; k->color = (int32_t)ho_color_now(h); k->dial_min = h->dial_min;
    k->source = (int32_t)h->source; k->scene = (int32_t)h->scene; k->sync_stale = ho_sync_stale(h);
    k->cooldown = ho_key_cooldown_s(h) > 0; k->clock_stale = ho_key_clock_stale(h);
}
static void begin(ho_core *h) {
    rev_fill(h, &h->snap0);
    h->nevts = 0;
}
static wr evt_w(ho_core *h, int type) {
    wr w;
    if (h->nevts >= HO_EVT_MAX) {
        static char sink[HO_EVT_EXTRA];
        diag(h, "# evt queue overflow");
        w_init(&w, sink, sizeof sink);
        w.over = true;
        return w;
    }
    h->evts[h->nevts].type = (uint8_t)type;
    w_init(&w, h->evts[h->nevts].extra, HO_EVT_EXTRA);
    ++h->nevts;
    return w;
}
static void evt(ho_core *h, int type) { (void)evt_w(h, type); }
static void audio(ho_core *h, ho_clip clip) {
    wr w = evt_w(h, E_AUDIO);
    w_kstr(&w, "clip", ho_clip_name(clip));
    if (h->on_clip) h->on_clip(h->clip_ctx, clip);
}

size_t ho_state_frame(ho_core *h, char *buf, size_t cap, bool consume_seq) {
    wr w;
    char t[6];
    int64_t now_p = ho_policy_ms(h);
    bool vis = h->booking.set && !h->released && now_p < (int64_t)h->booking.end_s * 1000;
    w_init(&w, buf, cap);
    w_raw(&w, "{\"v\":1,\"kind\":\"state\"");
    w_kstr(&w, "room", HO_ROOM);
    w_kstr(&w, "boot", h->boot);
    w_kint(&w, "seq", consume_seq ? (int64_t)++h->seq : (int64_t)h->seq);
    w_kint(&w, "rev", h->rev);
    w_kstr(&w, "state", ho_state_name(h->state));
    w_kstr(&w, "color", ho_color_name(ho_color_now(h)));
    w_kstr(&w, "presence", ho_presence_name(ho_presence_now(h)));
    w_kstr(&w, "source", ho_source_name(h->source));
    w_kstr(&w, "scene", ho_scene_name(h->scene));
    if (h->last_valid_set) w_kint(&w, "sensor_age_ms", max64(0, h->now - h->last_valid_t)); else w_knull(&w, "sensor_age_ms");
    if (h->frame_set) w_kint(&w, "frame_id", h->frame_id); else w_knull(&w, "frame_id");
    if (h->mask_set) { w_raw(&w, ",\"mask_pct\":"); w_tenths(&w, h->mask_tenths); } else w_knull(&w, "mask_pct");
    w_kbool(&w, "local_hold", h->local_hold);
    w_kbool(&w, "claimed", h->claimed_by != HO_CLAIM_NONE && vis);
    if (vis) {
        w_raw(&w, ",\"booking\":{\"id\":"); w_i64(&w, h->booking.id);
        ho_fmt_hhmm((int64_t)h->booking.start_s * 1000, t); w_kstr(&w, "start", t);
        ho_fmt_hhmm((int64_t)h->booking.end_s * 1000, t); w_kstr(&w, "end", t);
        w_kbool(&w, "lend_ok", h->booking.lend_ok); w_raw(&w, "}");
    } else w_knull(&w, "booking");
    if (h->next_booking.set) {
        w_raw(&w, ",\"next_booking\":{\"id\":"); w_i64(&w, h->next_booking.id);
        ho_fmt_hhmm((int64_t)h->next_booking.start_s * 1000, t); w_kstr(&w, "start", t);
        ho_fmt_hhmm((int64_t)h->next_booking.end_s * 1000, t); w_kstr(&w, "end", t);
        w_raw(&w, "}");
    } else w_knull(&w, "next_booking");
    if (h->lease.set) {
        w_raw(&w, ",\"lease\":{\"id\":"); w_str(&w, h->lease.id);
        w_kstr(&w, "session", h->lease.session);
        ho_fmt_hhmm(h->lease.until_ms, t); w_kstr(&w, "until", t);
        w_kint(&w, "remaining_s", ceil_s(h->lease.until_ms - now_p)); w_raw(&w, "}");
    } else w_knull(&w, "lease");
    w_kint(&w, "notice_remaining_s", (h->state == HO_RETURN_NOTICE && h->notice_set) ? ceil_s(h->notice_until_ms - now_p) : 0);
    w_raw(&w, ",\"desk\":{\"zone\":"); w_str(&w, ho_zone_name(h->desk_zone));
    w_kstr(&w, "status", ho_desk_status_name(h->desk_status)); w_raw(&w, "}");
    w_raw(&w, ",\"key\":{\"last\":"); w_str(&w, ho_key_name(h->key_last));
    if (h->key_at_set) w_kint(&w, "at_ms", h->key_at_ms); else w_knull(&w, "at_ms");
    w_kint(&w, "cooldown_s", ho_key_cooldown_s(h));
    w_kbool(&w, "clock_stale", ho_key_clock_stale(h)); w_raw(&w, "}");
    w_kint(&w, "dial_min", h->dial_min);
    ho_fmt_hhmm(now_p, t); w_kstr(&w, "policy_time", t);
    w_kint(&w, "clock_scale", h->scale);
    w_kbool(&w, "eco", h->state == HO_ECO);
    w_kbool(&w, "sync_stale", ho_sync_stale(h));
    if (h->infer_set) w_kint(&w, "infer_ms", h->infer_ms); else w_knull(&w, "infer_ms");
    w_raw(&w, "}");
    return w.over ? 0 : w.n;
}
static void emit_state(ho_core *h) {
    char b[1024];
    size_t n = ho_state_frame(h, b, sizeof b, true);
    if (n == 0 || n > HO_LINE_MAX) diag(h, "# state frame exceeded 768 bytes");
    else out_line(h, b);
    h->last_state_set = true;
    h->last_state_ms = h->now;
    ck_fill(h, &h->last_ck);
    h->last_ck_set = true;
}
typedef struct {
    const char *id_raw; /* JSON text of the id */
    bool ok;
    const char *reason;
    const char *lease_id; /* NULL = no lease_id */
    bool has_rev;
    uint32_t rev;
} ack_t;
static void emit_ack(ho_core *h, const ack_t *a) {
    char b[HO_LINE_MAX + 1];
    wr w;
    w_init(&w, b, sizeof b);
    w_raw(&w, "{\"v\":1,\"kind\":\"ack\"");
    w_kstr(&w, "boot", h->boot);
    w_raw(&w, ",\"id\":"); w_raw(&w, a->id_raw);
    w_kbool(&w, "ok", a->ok);
    w_kstr(&w, "reason", a->reason);
    w_kint(&w, "seq", ++h->seq);
    w_kint(&w, "rev", a->has_rev ? a->rev : h->rev);
    if (a->lease_id) w_kstr(&w, "lease_id", a->lease_id);
    w_raw(&w, "}");
    if (w.over) diag(h, "# ack exceeded 768 bytes"); else out_line(h, b);
}
static void emit_evt(ho_core *h, const ho_evt *e) {
    char b[HO_LINE_MAX + 1];
    wr w;
    w_init(&w, b, sizeof b);
    w_raw(&w, "{\"v\":1,\"kind\":\"evt\"");
    w_kstr(&w, "boot", h->boot);
    w_kint(&w, "seq", ++h->seq);
    w_kstr(&w, "type", EVT_N[e->type]);
    w_raw(&w, e->extra);
    w_kint(&w, "rev", h->rev);
    w_raw(&w, "}");
    if (w.over) diag(h, "# evt exceeded 768 bytes"); else out_line(h, b);
}
static void finish(ho_core *h, const ack_t *ack, bool force_state) {
    ho_revsnap now;
    ho_changekey ck;
    unsigned i, n;
    rev_fill(h, &now);
    if (memcmp(&now, &h->snap0, sizeof now) != 0) ++h->rev;
    if (ack) emit_ack(h, ack);
    n = h->nevts;
    for (i = 0; i < n; ++i) emit_evt(h, &h->evts[i]);
    h->nevts = 0;
    ck_fill(h, &ck);
    if (force_state || !h->last_ck_set || memcmp(&ck, &h->last_ck, sizeof ck) != 0) emit_state(h);
}

/* ------------------------------------------------------------------ sensing (§12.7) */
static void recent_push(ho_core *h, uint8_t cls) {
    if (h->recent_max == 0) return;
    if (h->nrecent >= h->recent_max) {
        memmove(h->recent, h->recent + 1, h->recent_max - 1);
        h->nrecent = h->recent_max - 1;
    }
    h->recent[h->nrecent++] = cls;
}
static void recent_resize(ho_core *h, unsigned maxlen) {
    if (h->nrecent > maxlen) {
        memmove(h->recent, h->recent + (h->nrecent - maxlen), maxlen);
        h->nrecent = maxlen;
    }
    h->recent_max = maxlen;
}
static void record_valid(ho_core *h, int64_t t, double area) {
    unsigned i, on = 0;
    uint8_t cls;
    if (h->last_valid_set && t - h->last_valid_t > h->pol.sensor_ttl_ms) {
        h->nrecent = 0; /* evidence older than the TTL never carries over */
        h->run_count = 0;
        h->deb = HO_UNKNOWN;
    }
    cls = area >= h->pol.p_on ? 2 : area < h->pol.p_off ? 0 : 1; /* 1 = hysteresis band */
    recent_push(h, cls);
    if (cls == 0) {
        if (h->run_count > 0) { ++h->run_count; h->run_last_t = t; }
        else { h->run_count = 1; h->run_start_t = t; h->run_last_t = t; }
    } else h->run_count = 0;
    h->last_valid_set = true;
    h->last_valid_t = t;
    for (i = 0; i < h->nrecent; ++i) on += h->recent[i] == 2;
    if ((int32_t)on >= h->pol.on_k) h->deb = HO_PERSON;
    else if (h->run_count >= (uint32_t)h->pol.obs_frames &&
             h->run_last_t - h->run_start_t >= (int64_t)h->pol.obs_window_s * 1000) h->deb = HO_NONE;
    /* otherwise the previous value is held */
}
static void reset_sensor(ho_core *h) {
    h->last_valid_set = false;
    h->deb = HO_UNKNOWN;
    h->nrecent = 0;
    h->run_count = 0;
    h->inj_presence = HO_UNKNOWN;
}
static void synthesize(ho_core *h) {
    double area;
    if (h->source != HO_SRC_INJECTED || h->inj_presence == HO_UNKNOWN) return;
    area = h->inj_presence == HO_PERSON ? 100.0 : 0.0;
    while (h->inj_due <= h->now && h->inj_due < h->inj_until) {
        record_valid(h, h->inj_due, area);
        h->inj_due += INJECT_PERIOD_MS;
    }
    if (h->now >= h->inj_until) h->inj_presence = HO_UNKNOWN;
}
static bool zone_differs(const ho_desk_sig *s, const ho_desk_sig *b, unsigned z) {
    bool sp = (s->mask >> z) & 1u, bp = (b->mask >> z) & 1u;
    int64_t d;
    if (sp != bp) return true;
    if (!sp) return false;
    d = (int64_t)s->v[z] - (int64_t)b->v[z];
    if (d < 0) d = -d;
    return d > HO_DESK_THRESHOLD;
}
/* 0 = na (not checkable), 1 = clear, 2 = changed (zone in *zone). Debounced over 2 frames. */
static int desk_result(const ho_core *h, ho_zone *zone) {
    unsigned z;
    if (!h->baseline.present || h->nsigs < 2 || !h->sigs[0].present || !h->sigs[1].present) return 0;
    for (z = 0; z < HO_ZONES; ++z) {
        if (zone_differs(&h->sigs[0], &h->baseline, z) && zone_differs(&h->sigs[1], &h->baseline, z)) {
            *zone = (ho_zone)(z + 1);
            return 2;
        }
    }
    return 1;
}
static bool desk_all_clear(const ho_core *h) {
    unsigned z, i;
    if (!h->baseline.present || h->nsigs < 2 || !h->sigs[0].present || !h->sigs[1].present) return false;
    for (i = 0; i < 2; ++i)
        for (z = 0; z < HO_ZONES; ++z)
            if (zone_differs(&h->sigs[i], &h->baseline, z)) return false;
    return true;
}

/* ------------------------------------------------------------------ state helpers */
static void set_state(ho_core *h, ho_state next, bool quiet) {
    ho_state old = h->state;
    int64_t now_p;
    if (next == old) return;
    now_p = ho_policy_ms(h);
    if (old == HO_OFFERED && next != HO_LENT) evt(h, E_OFFER_CLOSED);
    if (old == HO_ECO) evt(h, E_ECO_OFF);
    h->state = next;
    if (next == HO_OFFERED) evt(h, E_OFFER_OPEN);
    else if (next == HO_FREE) { h->free_since_set = true; h->free_since_ms = now_p; evt(h, E_FREE); }
    else if (next == HO_ECO) evt(h, E_ECO_ON);
    else if (next == HO_OWNER_READY && !quiet) { evt(h, E_OWNER_READY); audio(h, HO_CLIP_OWNER_READY); }
    else if (next == HO_HANDOVER_CHECK) audio(h, HO_CLIP_CHIME);
    if (next != HO_FREE && next != HO_ECO) h->free_since_set = false;
}
static void lose_baseline(ho_core *h) {
    h->baseline.present = false;
    ++h->baseline_ver;
    h->desk_status = HO_DESK_NO_BASELINE;
    if (h->state != HO_DESK_CHECK) h->desk_zone = HO_ZONE_NONE;
    evt(h, E_BASELINE_LOST);
}
/* Duration timers (vacancy, eco, early leave) keep their elapsed policy time [I15]. */
static void reanchor(ho_core *h, int64_t policy_ms, int32_t scale) {
    int64_t old = ho_policy_ms(h), d;
    h->p0 = policy_ms;
    h->r0 = h->now;
    h->scale = scale;
    d = ho_policy_ms(h) - old;
    if (h->free_since_set) h->free_since_ms += d;
    if (h->vacant_set) h->vacant_since_p += d;
    if (h->claimed_at_set) h->claimed_at_ms += d;
}
static void reset_booking_flags(ho_core *h) {
    h->claimed_by = HO_CLAIM_NONE;
    h->claimed_at_set = false;
    h->released = h->on_way_used = h->no_show_sent = h->early_leave_sent = false;
    h->early_leave_pending = h->reclaimed = h->empty_seen = false;
}
static void claim(ho_core *h, ho_claim by) {
    wr w;
    if (!h->booking.set) return;
    /* before the no-op test: a second booker proof after a newer early-leave email still marks
     * the booking re-claimed although claimed_by is already strong (R11) [I6] */
    if (strong(by) && (h->no_show_sent || h->early_leave_sent)) h->reclaimed = true;
    if (strong(h->claimed_by) || h->claimed_by == by) return;
    h->claimed_by = by;
    h->claimed_at_set = true;
    h->claimed_at_ms = ho_policy_ms(h);
    w = evt_w(h, E_CLAIMED);
    w_kint(&w, "booking", h->booking.id);
    w_kstr(&w, "by", ho_claim_name(by));
}
static void clear_hold(ho_core *h, const char *by) {
    wr w;
    if (!h->local_hold) return;
    h->local_hold = false;
    h->hold_session[0] = 0;
    h->hold_kind = HOLD_NONE;
    h->hold_booking = 0;
    w = evt_w(h, E_HOLD_CLEARED);
    w_kstr(&w, "by", by);
}
static void apply_hold(ho_core *h) {
    if (h->local_hold) return;
    h->local_hold = true;
    if (h->lease.set) memcpy(h->hold_session, h->lease.session, sizeof h->hold_session);
    else h->hold_session[0] = 0;
    if (!h->synced) { h->hold_kind = HOLD_UNKNOWN; h->hold_booking = 0; } /* [I25] */
    else if (h->booking.set && ho_booking_active(h)) { h->hold_kind = HOLD_ID; h->hold_booking = h->booking.id; }
    else { h->hold_kind = HOLD_NONE; h->hold_booking = 0; }
}
static bool hold_is_leased(const ho_core *h) {
    return h->local_hold && h->hold_session[0] && h->lease.set && !strcmp(h->lease.session, h->hold_session);
}
static ho_clip status_clip(const ho_core *h) {
    switch (h->state) {
    case HO_FREE: case HO_ECO: return HO_CLIP_STATUS_FREE;
    case HO_LENT: case HO_RETURN_NOTICE: return HO_CLIP_STATUS_LENT;
    case HO_OWNER_READY: return HO_CLIP_OWNER_READY;
    default: return HO_CLIP_STATUS_IN_USE;
    }
}

/* ------------------------------------------------------------------ automatic transitions */
static void desk_exit(ho_core *h, ho_ctx ctx);
static void complete_return(ho_core *h);

/* The desk check (§12.7) [I14]. Returns true if DESK_CHECK was entered. */
static bool desk_check(ho_core *h, ho_ctx ctx, ho_state prev) {
    bool had;
    ho_zone zone = HO_ZONE_NONE;
    int r;
    h->desk_check_pending = false;
    h->vacancy_checked = true;
    had = h->had_person || ctx == HO_CTX_RETURN;
    h->had_person = false;
    r = desk_result(h, &zone);
    if (r == 2) {
        wr w;
        h->desk_zone = zone;
        h->desk_status = HO_DESK_CHANGED;
        h->desk_ctx = ctx;
        h->desk_prev_set = true;
        h->desk_prev = prev;
        w = evt_w(h, E_DESK_CHANGED);
        w_kstr(&w, "zone", ho_zone_name(zone));
        audio(h, zone == HO_ZONE_WINDOW ? HO_CLIP_CHECK_DESK_WINDOW : zone == HO_ZONE_CENTER ? HO_CLIP_CHECK_DESK_CENTER : HO_CLIP_CHIME);
        set_state(h, HO_DESK_CHECK, false);
        return true;
    }
    if (r == 1) { h->desk_zone = HO_ZONE_NONE; h->desk_status = HO_DESK_CLEAR; }
    else if (had) audio(h, HO_CLIP_TAKE_BELONGINGS); /* [I23] generic line, no call-back */
    return false;
}
static void emit_early_leave(ho_core *h) {
    wr w;
    h->early_leave_pending = false;
    if (!h->booking.set || h->early_leave_sent) return;
    h->early_leave_sent = true;
    h->reclaimed = false; /* this email is newer than the last claim (R11) */
    w = evt_w(h, E_EARLY_LEAVE);
    w_kint(&w, "booking", h->booking.id);
    w_kstr(&w, "desk", ho_desk_status_name(h->desk_status));
}
static void resolve_desk(ho_core *h, bool by_diff) {
    wr w;
    ho_ctx ctx;
    h->desk_status = h->baseline.present ? HO_DESK_RESOLVED : HO_DESK_NO_BASELINE;
    w = evt_w(h, E_DESK_RESOLVED);
    w_kstr(&w, "zone", ho_zone_name(h->desk_zone));
    w_kstr(&w, "by", by_diff ? "diff" : "manual");
    audio(h, by_diff ? HO_CLIP_DESK_CLEAR : HO_CLIP_CHIME); /* only a clear diff says "no change" */
    ctx = h->desk_ctx != HO_CTX_NONE ? h->desk_ctx : HO_CTX_RETURN;
    h->desk_ctx = HO_CTX_NONE;
    h->had_person = false;
    h->vacancy_checked = true;
    desk_exit(h, ctx);
}
static void desk_exit(ho_core *h, ho_ctx ctx) {
    bool prev_set = h->desk_prev_set;
    ho_state prev = h->desk_prev;
    ho_presence pres;
    h->desk_prev_set = false;
    if (ho_booking_active(h)) {
        if (ctx == HO_CTX_RETURN) set_state(h, HO_OWNER_READY, false);
        else if ((ctx == HO_CTX_LAST_OUT || ctx == HO_CTX_EARLY_LEAVE) && prev_set && prev == HO_OWNER_READY)
            set_state(h, HO_OWNER_READY, true);
        else set_state(h, HO_BOOKED_HELD, false);
        if (h->early_leave_pending) emit_early_leave(h);
        return;
    }
    h->early_leave_pending = false;
    pres = ho_presence_now(h);
    if (h->local_hold || pres == HO_PERSON) set_state(h, HO_IN_USE, false);
    else if (pres == HO_NONE && ho_win(h)) set_state(h, HO_FREE, false);
    else set_state(h, HO_CHECKING, false);
}
static void complete_return(ho_core *h) {
    h->lease.set = false;
    h->return_pending = false;
    h->owner_arrived = false;
    h->notice_set = false;
    h->handover_cause = CAUSE_NONE;
    if (h->local_hold && h->hold_session[0]) h->hold_session[0] = 0; /* outlives the lease, unleased */
    if (!desk_check(h, HO_CTX_RETURN, h->state)) desk_exit(h, HO_CTX_RETURN);
}
static void end_of_period(ho_core *h, int cause, ho_presence pres, bool clean) {
    wr w;
    if (clean) { complete_return(h); return; } /* [I20] */
    h->handover_cause = cause;
    w = evt_w(h, E_HANDOVER_CHECK);
    w_kstr(&w, "cause", cause == CAUSE_LOAN ? "loan_expired" : "notice_expired");
    w_kstr(&w, "evidence", h->local_hold ? "hold" : ho_presence_name(pres));
    set_state(h, HO_HANDOVER_CHECK, false);
}
static void eval_loan(ho_core *h, ho_state s, ho_presence pres, bool win, int64_t now_p) {
    bool occupants = !h->lease.set; /* a booker's notice to occupants (no loan) [I8] */
    bool clean = !h->local_hold && win;
    if (s == HO_HANDOVER_CHECK) {
        if (clean && (occupants || h->return_pending)) complete_return(h);
        return;
    }
    if (clean && (h->return_pending || (occupants && s == HO_RETURN_NOTICE))) { complete_return(h); return; }
    if (s == HO_LENT && h->lease.set && now_p >= h->lease.until_ms) end_of_period(h, CAUSE_LOAN, pres, clean);
    else if (s == HO_RETURN_NOTICE && h->notice_set && now_p >= h->notice_until_ms) end_of_period(h, CAUSE_NOTICE, pres, clean);
    /* R7: unknown during a hand-back -> the timers simply continue [I22] */
}
static bool offer_ok(const ho_core *h, ho_presence pres, bool win, int64_t now_p, int64_t grace_end) {
    if (!h->booking.set || !h->booking.lend_ok || h->claimed_by != HO_CLAIM_NONE || h->local_hold ||
        pres != HO_NONE || !win || now_p < grace_end || ho_sync_stale(h) || !h->vacant_set) return false;
    return now_p - max64(h->vacant_since_p, grace_end) >= (int64_t)h->pol.vacancy_s * 1000;
}
static void eval_booked(ho_core *h, ho_state s, ho_presence pres, bool win, int64_t now_p) {
    bool hold = h->local_hold;
    int64_t grace_end = 0;
    if (!ho_grace_end_ms(h, &grace_end) || grace_end == 0) grace_end = (int64_t)h->booking.start_s * 1000;
    if ((s == HO_BOOKED_HELD || s == HO_OWNER_READY) && h->had_person && win && !hold) {
        if (desk_check(h, HO_CTX_LAST_OUT, s)) return;
    }
    if (s == HO_BOOKED_HELD && !h->no_show_sent && h->claimed_by == HO_CLAIM_NONE && !hold && win && now_p < grace_end) {
        wr w;
        h->no_show_sent = true; /* [I18] once per booking (R12) */
        w = evt_w(h, E_NO_SHOW);
        w_kint(&w, "booking", h->booking.id);
    }
    if (h->claimed_by != HO_CLAIM_NONE && (s == HO_BOOKED_HELD || s == HO_OWNER_READY) && !h->early_leave_sent &&
        !hold && win && h->vacant_set) {
        int64_t c = (h->claimed_at_set && h->claimed_at_ms != 0) ? h->claimed_at_ms : h->vacant_since_p;
        int64_t since = max64(h->vacant_since_p, c);
        if (now_p - since >= (int64_t)h->pol.early_leave_s * 1000) {
            h->early_leave_pending = true;
            if (!h->vacancy_checked && desk_check(h, HO_CTX_EARLY_LEAVE, s)) return; /* evt follows its exit */
            emit_early_leave(h);
        }
    }
    if (s == HO_OWNER_READY) return; /* protected until the booking end */
    set_state(h, offer_ok(h, pres, win, now_p, grace_end) ? HO_OFFERED : HO_BOOKED_HELD, false);
}
static void enter_free(ho_core *h) {
    if (!desk_check(h, HO_CTX_FREE, h->state)) set_state(h, HO_FREE, false);
}
static void settle_unbooked(ho_core *h, ho_presence pres, bool win) {
    ho_state s = h->state;
    if (h->local_hold || pres == HO_PERSON) { set_state(h, HO_IN_USE, false); return; }
    if (pres == HO_NONE && win) {
        if (s == HO_ECO) return;
        if (s == HO_FREE) {
            if (h->free_since_set && ho_policy_ms(h) - h->free_since_ms >= (int64_t)h->pol.eco_after_s * 1000)
                set_state(h, HO_ECO, false);
            return;
        }
        enter_free(h); /* R10 green guard: the desk check first */
        return;
    }
    if ((s == HO_FREE || s == HO_ECO || s == HO_IN_USE) && pres == HO_NONE) return; /* window re-forming */
    set_state(h, HO_CHECKING, false); /* [I12] never green without evidence */
}
static void advance_booking(ho_core *h, int64_t now_p) {
    ho_booking nb;
    if (!h->booking.set || now_p < (int64_t)h->booking.end_s * 1000) return;
    nb = h->next_booking;
    h->booking.set = false;
    h->next_booking.set = false;
    if (nb.set && (int64_t)nb.end_s * 1000 > now_p) {
        bk_copy(&h->booking, &nb);
        h->booking.lend_ok = false; /* [I16] until the next sync */
    }
    reset_booking_flags(h);
}
static void hold_rules(ho_core *h, bool ba, ho_presence pres, int64_t now_r) {
    int32_t kind;
    if (!h->local_hold || hold_is_leased(h)) return;
    kind = (ba && h->booking.set) ? HOLD_ID : HOLD_NONE;
    if (h->hold_kind == HOLD_UNKNOWN) { /* pressed before the first sync [I25] */
        h->hold_kind = kind;
        h->hold_booking = kind == HOLD_ID ? h->booking.id : 0;
        return;
    }
    if (kind != h->hold_kind || (kind == HOLD_ID && h->booking.id != h->hold_booking)) { clear_hold(h, "period_end"); return; }
    if (!ba && pres == HO_NONE && h->absent_set && now_r - h->absent_since_ms >= HOLD_ABSENCE_CLEAR_MS)
        clear_hold(h, "absence_60min");
}
static void evaluate_once(ho_core *h) {
    int64_t now_r = h->now, now_p = ho_policy_ms(h), ge = 0;
    ho_presence pres = ho_presence_now(h);
    bool w = ho_win(h), ba;
    ho_state s;
    if (pres != h->last_pres) {
        if (pres == HO_UNKNOWN) evt(h, E_SENSOR_UNKNOWN);
        h->last_pres = pres;
    }
    if (pres == HO_NONE) {
        if (!h->absent_set) { h->absent_set = true; h->absent_since_ms = now_r; }
        if (!h->vacant_set) { h->vacant_set = true; h->vacant_since_p = now_p; }
    } else {
        h->absent_set = false;
        h->vacant_set = false;
        h->vacancy_checked = false;
    }
    if (pres == HO_PERSON) h->had_person = true;
    if (!is_bound(h) || !h->synced) return; /* CHECKING until bound + synced */
    advance_booking(h, now_p);
    ba = ho_booking_active(h);
    hold_rules(h, ba, pres, now_r);
    s = h->state;
    if (ba && pres == HO_NONE) h->empty_seen = true;
    (void)ho_grace_end_ms(h, &ge);
    if (ba && h->claimed_by == HO_CLAIM_NONE && s == HO_BOOKED_HELD && pres == HO_PERSON && h->empty_seen && now_p < ge)
        claim(h, HO_CLAIM_PRESENCE); /* weak claim [I5] */
    if (s == HO_LENT || s == HO_RETURN_NOTICE || s == HO_HANDOVER_CHECK) { eval_loan(h, s, pres, w, now_p); return; }
    if (s == HO_DESK_CHECK) {
        if (!h->local_hold && w && desk_all_clear(h)) resolve_desk(h, true); /* v1.0.2 auto-resolve */
        return;
    }
    if (ba) { eval_booked(h, s, pres, w, now_p); return; }
    settle_unbooked(h, pres, w);
}
static void evaluate(ho_core *h) {
    int i;
    if (h->defer) return;
    for (i = 0; i < 8; ++i) { /* settle chained transitions in one step */
        ho_state before = h->state;
        evaluate_once(h);
        if (h->state == before) return;
    }
}

/* ------------------------------------------------------------------ arrival + Sound Key */
static void start_notice(ho_core *h, ho_claim by) {
    int64_t now = ho_policy_ms(h), until = now + (int64_t)h->pol.notice_s * 1000;
    bool loan = false;
    char t[6];
    wr w;
    if (h->lease.set) {
        until = min64(until, h->lease.until_ms); /* R5: the loan only gets shorter */
        h->lease.until_ms = until;
        loan = true;
    }
    h->notice_set = true;
    h->notice_until_ms = until;
    h->owner_arrived = true;
    set_state(h, HO_RETURN_NOTICE, false);
    w = evt_w(h, E_RETURN_NOTICE);
    ho_fmt_hhmm(until, t);
    w_kstr(&w, "until", t);
    w_kstr(&w, "notice_for", loan ? "loan" : "occupants");
    w_kstr(&w, "by", ho_claim_name(by));
    audio(h, by == HO_CLAIM_SOUND_KEY ? HO_CLIP_KEY_HANDBACK : HO_CLIP_RETURN_NOTICE);
}
/* The booker's arrival: key_ok or the phone tap (same table [I7]). Returns NULL or "busy". */
static const char *arrival(ho_core *h, ho_claim by) {
    ho_state s = h->state;
    bool st, someone;
    if (s == HO_LENT && h->lease.set) { claim(h, by); start_notice(h, by); return NULL; }
    if (!ho_booking_active(h)) return "busy";
    st = strong(h->claimed_by);
    someone = ho_presence_now(h) == HO_PERSON || h->local_hold; /* [I9] */
    if (s == HO_BOOKED_HELD || s == HO_OFFERED) {
        if (st) { claim(h, by); audio(h, HO_CLIP_KEY_WELCOME); } /* no claim change; re-claimed after a newer email (R11) */
        else if (s == HO_BOOKED_HELD && someone && h->claimed_by == HO_CLAIM_NONE) { claim(h, by); start_notice(h, by); } /* [I8] */
        else { /* unclaimed + nobody, or a weak presence claim: welcome + upgrade, no notice [I5] */
            claim(h, by);
            audio(h, HO_CLIP_KEY_WELCOME);
            if (s == HO_OFFERED) set_state(h, HO_BOOKED_HELD, false);
        }
        return NULL;
    }
    if (s == HO_OWNER_READY) { claim(h, by); audio(h, HO_CLIP_KEY_WELCOME); return NULL; }
    if ((s == HO_RETURN_NOTICE || s == HO_HANDOVER_CHECK || s == HO_DESK_CHECK) && by == HO_CLAIM_SOUND_KEY) {
        claim(h, by);
        audio(h, HO_CLIP_KEY_WELCOME);
        return NULL;
    }
    return "busy";
}
static void key_step(ho_core *h, bool has, uint32_t payload, int pad, ho_source source) {
    int64_t now = h->now, window = 0;
    sk_result_t r;
    wr w;
    if (!h->room_key) {
        r = SK_INVALID;
        diag(h, "# soundkey: no codec/room key on this image -> invalid");
    } else {
        sk_result_t pre = sk_guard_check(&h->guard, (uint32_t)now); /* clock_stale / cooldown [I10] */
        if (pre != SK_OK) r = pre;
        else if (!has || pad != 0 || !sk_payload_crc_ok(payload)) r = SK_CRC; /* garbled or pad bit != 0 */
        else if (!h->booking.set || !ho_booking_active(h)) r = SK_INVALID; /* [I11] */
        else r = sk_verify_ex(h->room_key, h->room_key_len, HO_ROOM, (uint32_t)h->booking.id, payload,
                              floordiv(board_epoch_ms(h), 1000), &h->replay, &window);
        sk_guard_record(&h->guard, r, (uint32_t)now);
    }
    h->key_last = (int32_t)r;
    h->key_at_set = true;
    h->key_at_ms = now;
    if (r == SK_OK) {
        w = evt_w(h, E_KEY_OK);
        if (h->booking.set) w_kint(&w, "booking", h->booking.id); else w_knull(&w, "booking");
        w_kstr(&w, "source", ho_source_name(source));
        w_kint(&w, "window", window);
        (void)arrival(h, HO_CLAIM_SOUND_KEY);
    } else {
        w = evt_w(h, E_KEY_BAD);
        w_kstr(&w, "reason", sk_result_str(r));
        w_kstr(&w, "source", ho_source_name(source));
        audio(h, HO_CLIP_KEY_REJECTED);
    }
}
static void time_synced(ho_core *h, double epoch_s) {
    double ms = epoch_s * 1000.0;
    h->epoch_set = true;
    h->epoch_ms = (int64_t)(ms + 0.5);
    h->epoch_at = h->now;
    sk_guard_time_synced(&h->guard, (uint32_t)h->now);
}

/* ------------------------------------------------------------------ commands (§4b + §11 + §12) */
typedef struct { bool ok; const char *reason; char lease_id[12]; bool has_lease; } result_t;
typedef const char *(*action_fn)(ho_core *h, const hj_doc *d, int role, result_t *res);
static const char *ok_(void) { return NULL; }

static bool parse_booking(const hj_doc *d, int tok, bool need_lend, ho_booking *out) {
    int64_t id;
    int32_t st, en;
    bool lend = false;
    int lt;
    memset(out, 0, sizeof *out);
    if (tok < 0 || hj_null(d, tok)) return true; /* None */
    if (!hj_is_object(d, tok)) return false;
    if (!hj_int(d, hj_get(d, tok, "id"), &id) || id < 0 || id > 0x7FFFFFFF) return false;
    st = tok_hhmm(d, hj_get(d, tok, "start"));
    en = tok_hhmm(d, hj_get(d, tok, "end"));
    lt = hj_get(d, tok, "lend_ok");
    if (lt < 0) { if (need_lend) return false; lend = false; } /* missing: next_booking defaults false */
    else if (!hj_bool(d, lt, &lend)) return false;
    if (st < 0 || en < 0 || st >= en) return false;
    out->set = true;
    out->id = (int32_t)id;
    out->start_s = st;
    out->end_s = en;
    out->lend_ok = lend;
    return true;
}
static bool merge_policy(const hj_doc *d, int tok, const ho_policy *cur, ho_policy *out) {
    int i;
    *out = *cur;
    if (tok < 0) return true;
    if (!hj_is_object(d, tok)) return false;
    for (i = tok + 1; i < d->t[tok].next;) {
        int v = i + 1;
        char k[20];
        int64_t iv;
        double fv;
        int32_t *ip = NULL, lo = 0, hi = 0;
        if (!hj_text(d, i, k, sizeof k)) return false;
#define IK(name, l, h_) else if (!strcmp(k, #name)) { ip = &out->name; lo = l; hi = h_; }
        if (0) {}
        IK(grace_s, 0, 86400) IK(max_loan_s, 1, 86400) IK(notice_s, 1, 86400) IK(eco_after_s, 0, 86400)
        IK(soon_s, 0, 86400) IK(on_way_s, 0, 86400) IK(early_leave_s, 1, 86400) IK(vacancy_s, 0, 86400)
        IK(obs_window_s, 3, 600) IK(sensor_ttl_ms, 5000, 600000) IK(obs_frames, 5, 64) IK(on_k, 1, 16) IK(on_n, 1, 16)
#undef IK
        if (ip) {
            if (!hj_int(d, v, &iv) || iv < lo || iv > hi) return false;
            *ip = (int32_t)iv;
        } else if (!strcmp(k, "p_on") || !strcmp(k, "p_off")) {
            if (!tok_num(d, v, &fv) || !(fv > 0.0 && fv <= 100.0)) return false;
            if (k[2] == 'o' && k[3] == 'n') out->p_on = fv; else out->p_off = fv;
        } else return false;
        i = d->t[v].next;
    }
    return !(out->on_k > out->on_n || out->p_off > out->p_on);
}
typedef struct {
    ho_claim claimed_by;
    bool lease_set;
    char lid[12];
    uint32_t lnum;
    char sess[HO_SESSION_MAX + 1];
    int32_t until_s;
    bool hold;
    char hold_session[HO_SESSION_MAX + 1];
    bool nu_set;
    int32_t nu_s;
    bool lkw_set;
    int64_t lkw;
    bool on_way_used;
} restore_t;
static bool parse_lease_id(const char *s, uint32_t *num) {
    size_t n = strlen(s), i;
    uint32_t v = 0;
    if (n < 2 || n > 7 || s[0] != 'L') return false;
    for (i = 1; i < n; ++i) {
        if (s[i] < '0' || s[i] > '9') return false;
        v = v * 10 + (uint32_t)(s[i] - '0');
    }
    *num = v;
    return true;
}
static bool parse_restore(const hj_doc *d, int tok, restore_t *r) {
    static const char *const known[] = {"claimed", "claimed_by", "lease", "local_hold", "hold_session",
                                        "notice_until", "last_key_window", "on_way_used"};
    int i, t;
    bool claimed = false;
    memset(r, 0, sizeof *r);
    if (!hj_is_object(d, tok)) return false;
    for (i = tok + 1; i < d->t[tok].next;) {
        char k[20];
        unsigned j;
        bool found = false;
        if (hj_text(d, i, k, sizeof k))
            for (j = 0; j < sizeof known / sizeof known[0]; ++j) found = found || !strcmp(k, known[j]);
        if (!found) return false;
        i = d->t[i + 1].next;
    }
    t = hj_get(d, tok, "claimed");
    if (t >= 0 && !hj_bool(d, t, &claimed)) return false;
    t = hj_get(d, tok, "claimed_by");
    r->claimed_by = HO_CLAIM_NONE;
    if (t >= 0 && !hj_null(d, t)) {
        if (hj_is(d, t, "presence")) r->claimed_by = HO_CLAIM_PRESENCE;
        else if (hj_is(d, t, "sound_key")) r->claimed_by = HO_CLAIM_SOUND_KEY;
        else if (hj_is(d, t, "owner_tap")) r->claimed_by = HO_CLAIM_OWNER_TAP;
        else return false;
    }
    if (!claimed) r->claimed_by = HO_CLAIM_NONE;
    else if (r->claimed_by == HO_CLAIM_NONE) r->claimed_by = HO_CLAIM_RESTORE;
    t = hj_get(d, tok, "lease");
    if (t >= 0 && !hj_null(d, t)) {
        if (!hj_is_object(d, t)) return false;
        if (!hj_text(d, hj_get(d, t, "id"), r->lid, sizeof r->lid) || !parse_lease_id(r->lid, &r->lnum) ||
            !tok_session(d, hj_get(d, t, "session"), r->sess)) return false;
        r->until_s = tok_hhmm(d, hj_get(d, t, "until"));
        if (r->until_s < 0) return false;
        r->lease_set = true;
    }
    t = hj_get(d, tok, "local_hold");
    if (t >= 0 && !hj_bool(d, t, &r->hold)) return false;
    t = hj_get(d, tok, "hold_session");
    if (t >= 0 && !hj_null(d, t) && !tok_session(d, t, r->hold_session)) return false;
    t = hj_get(d, tok, "notice_until");
    if (t >= 0 && !hj_null(d, t)) {
        r->nu_s = tok_hhmm(d, t);
        if (r->nu_s < 0) return false;
        r->nu_set = true;
    }
    t = hj_get(d, tok, "last_key_window");
    if (t >= 0 && !hj_null(d, t)) {
        if (!hj_int(d, t, &r->lkw)) return false;
        r->lkw_set = true;
    }
    t = hj_get(d, tok, "on_way_used"); /* [I29] */
    if (t >= 0 && !hj_bool(d, t, &r->on_way_used)) return false;
    return true;
}
static void apply_restore(ho_core *h, const restore_t *r) {
    int64_t now = ho_policy_ms(h);
    wr w;
    if (r->claimed_by != HO_CLAIM_NONE && h->booking.set) {
        h->claimed_by = r->claimed_by;
        h->claimed_at_set = true;
        h->claimed_at_ms = now;
    }
    if (r->on_way_used && h->booking.set) h->on_way_used = true; /* the email's "+10 min" survives a reset [I29] */
    if (r->lease_set) {
        memset(&h->lease, 0, sizeof h->lease);
        h->lease.set = true;
        memcpy(h->lease.id, r->lid, sizeof h->lease.id);
        memcpy(h->lease.session, r->sess, sizeof h->lease.session);
        h->lease.until_ms = (int64_t)r->until_s * 1000;
        h->lease.granted_ms = now;
        h->lease.has_booking = h->booking.set;
        h->lease.booking_id = h->booking.set ? h->booking.id : 0;
        if (r->lnum > h->lease_counter) h->lease_counter = r->lnum;
        h->state = HO_LENT;
    }
    if (r->nu_set && (h->lease.set || ho_booking_active(h))) {
        h->notice_set = true;
        h->notice_until_ms = (int64_t)r->nu_s * 1000;
        if (h->lease.set) h->lease.until_ms = min64(h->lease.until_ms, h->notice_until_ms);
        h->owner_arrived = true;
        h->state = HO_RETURN_NOTICE;
    }
    if (r->hold) {
        h->local_hold = true;
        memcpy(h->hold_session, r->hold_session, sizeof h->hold_session);
        if (h->booking.set && ho_booking_active(h)) { h->hold_kind = HOLD_ID; h->hold_booking = h->booking.id; }
        else { h->hold_kind = HOLD_NONE; h->hold_booking = 0; }
    }
    if (r->lkw_set && h->booking.set) sk_replay_set_floor(&h->replay, (uint32_t)h->booking.id, r->lkw);
    w = evt_w(h, E_RESTORED);
    w_kbool(&w, "claimed", h->claimed_by != HO_CLAIM_NONE);
    if (h->lease.set) w_kstr(&w, "lease_id", h->lease.id); else w_knull(&w, "lease_id");
    w_kbool(&w, "notice", h->notice_set);
    w_kbool(&w, "hold", h->local_hold);
}
static bool valid_scale(const hj_doc *d, int tok, int32_t *out) {
    int64_t v;
    if (!hj_int(d, tok, &v) || v < 1 || v > CLOCK_SCALE_MAX) return false;
    *out = (int32_t)v;
    return true;
}
static const char *a_sync_policy(ho_core *h, const hj_doc *d, int role, result_t *res) {
    ho_booking bk, nb;
    ho_policy np;
    int32_t pt, cs = 1;
    int et;
    double epoch = 0.0;
    bool has_epoch = false;
    restore_t rs;
    bool has_restore = hj_has(d, 0, "restore");
    (void)role; (void)res;
    if (h->state == HO_LENT || h->state == HO_RETURN_NOTICE || h->state == HO_HANDOVER_CHECK ||
        h->state == HO_DESK_CHECK || h->state == HO_OWNER_READY) return "busy";
    if (!hj_has(d, 0, "booking")) return "bad_params";
    if (!parse_booking(d, hj_get(d, 0, "booking"), true, &bk) || !parse_booking(d, hj_get(d, 0, "next_booking"), false, &nb))
        return "bad_params";
    if (!merge_policy(d, hj_get(d, 0, "policy"), &h->pol, &np)) return "bad_params";
    pt = tok_hhmm(d, hj_get(d, 0, "policy_time"));
    et = hj_get(d, 0, "epoch_s");
    if (et >= 0 && !hj_null(d, et)) {
        if (!tok_num(d, et, &epoch) || epoch < 0) return "bad_params";
        has_epoch = true;
    }
    if (pt < 0 || !valid_scale(d, hj_get(d, 0, "clock_scale"), &cs)) return "bad_params";
    if (has_restore) {
        if (!parse_restore(d, hj_get(d, 0, "restore"), &rs)) return "bad_params";
        if (h->state != HO_CHECKING || !h->bound_set || h->now - h->bound_ms > RESTORE_WINDOW_MS) return "busy";
    }
    /* effects */
    if (!bk.set || !h->booking.set || bk.id != h->booking.id) reset_booking_flags(h); /* [I17] */
    bk_copy(&h->booking, &bk);
    bk_copy(&h->next_booking, &nb);
    if ((unsigned)np.on_n != h->recent_max) recent_resize(h, (unsigned)np.on_n);
    pol_copy(&h->pol, &np);
    reanchor(h, (int64_t)pt * 1000, cs);
    if (has_epoch) time_synced(h, epoch);
    h->synced = true;
    h->last_sync_set = true;
    h->last_sync_ms = h->now;
    if (has_restore) apply_restore(h, &rs);
    return ok_();
}
static const char *a_time_sync(ho_core *h, const hj_doc *d, int role, result_t *res) {
    double epoch;
    (void)role; (void)res;
    if (!tok_num(d, hj_get(d, 0, "epoch_s"), &epoch) || epoch < 0) return "bad_params";
    time_synced(h, epoch);
    h->last_sync_set = true; /* R14 freshness [I4] */
    h->last_sync_ms = h->now;
    return NULL;
}
static const char *borrow_refusal(ho_core *h) {
    ho_presence pres;
    if (h->lease.set) return "already_lent";
    if (h->local_hold) return "local_hold";
    pres = ho_presence_now(h);
    if (pres == HO_UNKNOWN) return "sensor_unknown";
    if (pres == HO_PERSON) return "not_offered";
    if (!ho_win(h)) return "not_fresh";
    if (h->state != HO_OFFERED || !h->booking.set || !h->booking.lend_ok || !ho_booking_active(h) ||
        ho_sync_stale(h) || h->claimed_by != HO_CLAIM_NONE) return "not_offered";
    return NULL;
}
static const char *a_borrow(ho_core *h, const hj_doc *d, int role, result_t *res) {
    char session[HO_SESSION_MAX + 1];
    int dt = hj_get(d, 0, "duration_s");
    int64_t dur = -1, now, until;
    const char *why;
    char t[6];
    wr w;
    (void)role;
    if (!tok_session(d, hj_get(d, 0, "session"), session)) return "bad_params";
    if (dt >= 0 && !hj_null(d, dt)) {
        if (!hj_int(d, dt, &dur) || dur < 1 || dur > h->pol.max_loan_s) return "bad_params";
    }
    why = borrow_refusal(h);
    if (why) {
        w = evt_w(h, E_REFUSED);
        w_kstr(&w, "reason", why);
        audio(h, HO_CLIP_REFUSED);
        return why;
    }
    now = ho_policy_ms(h);
    if (dur < 0) dur = min64((int64_t)h->dial_min * 60, h->pol.max_loan_s);
    until = min64(now + dur * 1000, (int64_t)h->booking.end_s * 1000); /* R4 */
    ++h->lease_counter;
    memset(&h->lease, 0, sizeof h->lease);
    h->lease.set = true;
    {
        wr iw;
        w_init(&iw, h->lease.id, sizeof h->lease.id);
        w_raw(&iw, "L");
        w_i64(&iw, h->lease_counter);
    }
    memcpy(h->lease.session, session, sizeof h->lease.session);
    h->lease.until_ms = until;
    h->lease.granted_ms = now;
    h->lease.has_booking = true;
    h->lease.booking_id = h->booking.id;
    h->return_pending = false;
    h->owner_arrived = false;
    h->notice_set = false;
    h->handover_cause = CAUSE_NONE;
    set_state(h, HO_LENT, false);
    w = evt_w(h, E_LENT);
    w_kstr(&w, "lease_id", h->lease.id);
    ho_fmt_hhmm(until, t);
    w_kstr(&w, "until", t);
    audio(h, HO_CLIP_LENT);
    memcpy(res->lease_id, h->lease.id, sizeof res->lease_id);
    res->has_lease = true;
    return NULL;
}
static const char *a_still_here(ho_core *h, const hj_doc *d, int role, result_t *res) {
    (void)d; (void)role; (void)res;
    apply_hold(h); /* every state, regardless of the sensor */
    return NULL;
}
static const char *a_checkout(ho_core *h, const hj_doc *d, int role, result_t *res) {
    (void)res;
    if (role == R_BORROWER) {
        char session[HO_SESSION_MAX + 1];
        if (!tok_session(d, hj_get(d, 0, "session"), session)) return "bad_params";
        if (!h->lease.set || strcmp(h->lease.session, session)) return "not_holder";
        if (h->local_hold && strcmp(h->hold_session, session)) return "not_holder";
        clear_hold(h, "holder");
    } else clear_hold(h, ROLE_N[role]); /* (a) staff / director */
    return NULL;
}
static const char *a_owner_arrived(ho_core *h, const hj_doc *d, int role, result_t *res) {
    (void)d; (void)role; (void)res;
    return arrival(h, HO_CLAIM_OWNER_TAP);
}
static const char *a_owner_on_way(ho_core *h, const hj_doc *d, int role, result_t *res) {
    int64_t ge = 0;
    char t[6];
    wr w;
    (void)d; (void)role; (void)res;
    if (h->lease.set || h->state == HO_LENT || h->state == HO_RETURN_NOTICE) return "already_lent"; /* R11 */
    if (!ho_booking_active(h) || (h->state != HO_BOOKED_HELD && h->state != HO_OFFERED)) return "busy";
    if (h->claimed_by != HO_CLAIM_NONE || h->on_way_used) return "busy"; /* [I26] */
    h->on_way_used = true;
    (void)ho_grace_end_ms(h, &ge);
    w = evt_w(h, E_GRACE_EXTENDED);
    w_kint(&w, "booking", h->booking.id);
    ho_fmt_hhmm(ge, t);
    w_kstr(&w, "until", t);
    return NULL;
}
static const char *a_borrower_left(ho_core *h, const hj_doc *d, int role, result_t *res) {
    char session[HO_SESSION_MAX + 1];
    (void)role; (void)res;
    if (!tok_session(d, hj_get(d, 0, "session"), session)) return "bad_params";
    if ((h->state != HO_LENT && h->state != HO_RETURN_NOTICE && h->state != HO_HANDOVER_CHECK) || !h->lease.set) return "busy";
    if (strcmp(h->lease.session, session)) return "not_borrower";
    h->return_pending = true;
    return NULL;
}
static const char *a_release(ho_core *h, const hj_doc *d, int role, result_t *res) {
    bool fresh = hj_is_true(d, hj_get(d, 0, "fresh"));
    (void)role; (void)res;
    if (h->lease.set || h->state == HO_LENT || h->state == HO_RETURN_NOTICE) return "already_lent"; /* R10 */
    /* R11 guards an OLD email link after the booker came back; a release the booker sends from the app
     * right now (params.fresh = true) is a new decision and is allowed. */
    if (!ho_booking_active(h) || (h->reclaimed && !fresh)) return "busy"; /* R11 [I6] */
    if (h->state != HO_BOOKED_HELD && h->state != HO_OFFERED && h->state != HO_OWNER_READY) return "busy";
    if (h->local_hold) return "local_hold";
    h->released = true;
    h->desk_check_pending = true; /* R10: FREE only with fresh absence + a clear desk */
    return NULL;
}
static const char *a_capture_baseline(ho_core *h, const hj_doc *d, int role, result_t *res) {
    const ho_desk_sig *latest;
    (void)role; (void)res;
    if (!hj_is_true(d, hj_get(d, 0, "confirmed_clean"))) return "bad_params";
    if (h->state == HO_LENT || h->state == HO_RETURN_NOTICE || h->state == HO_HANDOVER_CHECK || h->state == HO_DESK_CHECK) return "busy";
    if (h->local_hold) return "local_hold"; /* [I13] */
    if (ho_presence_now(h) == HO_UNKNOWN) return "sensor_unknown";
    if (!ho_win(h)) return "not_fresh";
    latest = h->nsigs ? &h->sigs[h->nsigs - 1] : NULL;
    if (!latest || !latest->present) return "sensor_unknown"; /* no desk diff data on this image */
    h->baseline = *latest;
    h->baseline.present = true;
    ++h->baseline_ver;
    h->desk_zone = HO_ZONE_NONE;
    h->desk_status = HO_DESK_CLEAR;
    return NULL;
}
static const char *a_resolve_desk(ho_core *h, const hj_doc *d, int role, result_t *res) {
    (void)d; (void)role; (void)res;
    if (h->state != HO_DESK_CHECK) return "busy";
    resolve_desk(h, false);
    return NULL;
}
static const char *a_resolve_handover(ho_core *h, const hj_doc *d, int role, result_t *res) {
    int t = hj_get(d, 0, "outcome");
    bool takes = hj_is(d, t, "owner_takes_over");
    wr w;
    if (!takes && !hj_is(d, t, "borrower_extends")) return "bad_params";
    if (h->state != HO_HANDOVER_CHECK) return "busy";
    if (takes) {
        h->lease.set = false;
        h->return_pending = false;
        h->owner_arrived = false;
        h->notice_set = false;
        h->handover_cause = CAUSE_NONE;
        if (h->local_hold && h->hold_session[0]) h->hold_session[0] = 0;
        w = evt_w(h, E_MANUAL_RESOLUTION);
        w_kstr(&w, "outcome", "owner_takes_over");
        w_kstr(&w, "role", ROLE_N[role]);
        if (ho_booking_active(h)) set_state(h, HO_OWNER_READY, false);
        else desk_exit(h, HO_CTX_RETURN);
        return NULL;
    }
    /* borrower_extends (v1.0.2): + max_loan_s, capped at the booking end; the pot is unused */
    if (!h->lease.set || !h->booking.set || !ho_booking_active(h) || !h->lease.has_booking ||
        h->lease.booking_id != h->booking.id) return "bad_params";
    h->lease.until_ms = min64(ho_policy_ms(h) + (int64_t)h->pol.max_loan_s * 1000, (int64_t)h->booking.end_s * 1000);
    h->return_pending = false;
    h->owner_arrived = false;
    h->notice_set = false;
    h->handover_cause = CAUSE_NONE;
    w = evt_w(h, E_MANUAL_RESOLUTION);
    w_kstr(&w, "outcome", "borrower_extends");
    w_kstr(&w, "role", ROLE_N[role]);
    set_state(h, HO_LENT, false);
    memcpy(res->lease_id, h->lease.id, sizeof res->lease_id);
    res->has_lease = true;
    return NULL;
}
static bool name_in(const hj_doc *d, int tok, const char *const *names, unsigned n, unsigned *idx) {
    unsigned i;
    for (i = 0; i < n; ++i) if (hj_is(d, tok, names[i])) { *idx = i; return true; }
    return false;
}
static const char *a_set_source_mode(ho_core *h, const hj_doc *d, int role, result_t *res) {
    int st = hj_get(d, 0, "source"), sc = hj_get(d, 0, "scene");
    unsigned si = (unsigned)h->source, ci = (unsigned)h->scene;
    (void)role; (void)res;
    if (hj_has(d, 0, "source") && (st < 0 || !name_in(d, st, SOURCE_N, 4, &si))) return "bad_params";
    if (hj_has(d, 0, "scene") && (sc < 0 || !name_in(d, sc, SCENE_N, 3, &ci))) return "bad_params";
    /* v1.0.2: only the image's native input path or injected_observation */
    if ((ho_source)si != HO_SRC_INJECTED && (ho_source)si != h->native_source) return "bad_params";
    if ((ho_source)si != h->source) reset_sensor(h); /* new input path: no evidence carried over */
    h->source = (ho_source)si;
    h->scene = (ho_scene)ci;
    return NULL;
}
static const char *a_reset_scenario(ho_core *h, const hj_doc *d, int role, result_t *res) {
    (void)d; (void)role; (void)res;
    h->booking.set = false;
    h->next_booking.set = false;
    reset_booking_flags(h);
    h->lease.set = false;
    h->local_hold = false;
    h->hold_session[0] = 0;
    h->hold_kind = HOLD_NONE;
    h->hold_booking = 0;
    h->return_pending = false;
    h->owner_arrived = false;
    h->notice_set = false;
    h->handover_cause = CAUSE_NONE;
    h->desk_check_pending = false;
    h->desk_ctx = HO_CTX_NONE;
    h->desk_prev_set = false;
    h->desk_zone = HO_ZONE_NONE;
    h->desk_status = h->baseline.present ? HO_DESK_CLEAR : HO_DESK_NO_BASELINE;
    h->synced = false;
    h->last_sync_set = false;
    set_state(h, HO_CHECKING, false);
    evt(h, E_SCENARIO_RESET);
    return NULL;
}
static const char *a_inject_observation(ho_core *h, const hj_doc *d, int role, result_t *res) {
    int pt = hj_get(d, 0, "presence");
    int64_t ttl;
    (void)role; (void)res;
    if (h->source != HO_SRC_INJECTED) return "bad_params";
    if ((!hj_is(d, pt, "none") && !hj_is(d, pt, "person") && !hj_is(d, pt, "unknown")) ||
        !hj_int(d, hj_get(d, 0, "ttl_ms"), &ttl) || ttl < 1 || ttl > INJECT_TTL_MAX_MS) return "bad_params";
    if (hj_is(d, pt, "unknown")) { reset_sensor(h); return NULL; } /* [I19] */
    h->inj_presence = hj_is(d, pt, "person") ? HO_PERSON : HO_NONE;
    h->inj_until = h->now + ttl;
    h->inj_due = h->now;
    synthesize(h);
    return NULL;
}
static bool parse_code32(const hj_doc *d, int tok, uint32_t *out) {
    int64_t v;
    char s[16];
    size_t i, n;
    uint32_t x = 0;
    if (hj_int(d, tok, &v)) {
        if (v < 0 || v > (int64_t)UINT32_MAX) return false;
        *out = (uint32_t)v;
        return true;
    }
    if (!hj_text(d, tok, s, sizeof s)) return false;
    n = strlen(s);
    if (n < 3 || n > 10 || s[0] != '0' || (s[1] != 'x' && s[1] != 'X')) return false;
    for (i = 2; i < n; ++i) {
        char c = s[i];
        unsigned dv;
        if (c >= '0' && c <= '9') dv = (unsigned)(c - '0');
        else if (c >= 'a' && c <= 'f') dv = (unsigned)(c - 'a' + 10);
        else if (c >= 'A' && c <= 'F') dv = (unsigned)(c - 'A' + 10);
        else return false;
        x = (x << 4) | dv;
    }
    *out = x;
    return true;
}
static const char *a_inject_key(ho_core *h, const hj_doc *d, int role, result_t *res) {
    uint32_t payload;
    int pt = hj_get(d, 0, "pad"), pad = 0;
    double pv;
    bool pb;
    (void)role; (void)res;
    if (!parse_code32(d, hj_get(d, 0, "code32"), &payload)) return "bad_params";
    if (hj_has(d, 0, "pad")) {
        if (hj_bool(d, pt, &pb)) pad = pb ? 1 : 0;
        else if (tok_num(d, pt, &pv) && (pv == 0.0 || pv == 1.0)) pad = pv == 1.0;
        else return "bad_params";
    }
    key_step(h, true, payload, pad, HO_SRC_INJECTED); /* exactly like a decoded chime */
    return NULL;
}
static const char *a_set_clock(ho_core *h, const hj_doc *d, int role, result_t *res) {
    int32_t pt = tok_hhmm(d, hj_get(d, 0, "policy_time")), cs;
    (void)role; (void)res;
    if (pt < 0 || !valid_scale(d, hj_get(d, 0, "clock_scale"), &cs)) return "bad_params";
    reanchor(h, (int64_t)pt * 1000, cs);
    return NULL;
}
static const char *a_say(ho_core *h, const hj_doc *d, int role, result_t *res) {
    unsigned c;
    (void)role; (void)res;
    if (!name_in(d, hj_get(d, 0, "clip"), CLIP_N, HO_CLIP_COUNT, &c)) return "bad_params";
    audio(h, (ho_clip)c);
    return NULL;
}
static const char *a_query_state(ho_core *h, const hj_doc *d, int role, result_t *res) {
    (void)h; (void)d; (void)role; (void)res;
    return NULL;
}

#define F_NONMUT 1u
#define F_DEMO 2u
static const struct {
    const char *name;
    uint8_t roles;
    const char *deny;
    uint8_t flags;
    action_fn fn;
} ACTIONS[] = {
    {"sync_policy", RB(R_DIRECTOR), "bad_params", 0, a_sync_policy},
    {"time_sync", RB(R_DIRECTOR), "bad_params", F_NONMUT, a_time_sync},
    {"borrow", RB(R_BORROWER), "not_borrower", 0, a_borrow},
    {"still_here", R_ALL, "bad_params", 0, a_still_here},
    {"checkout", RB(R_BORROWER) | RB(R_STAFF) | RB(R_DIRECTOR), "not_holder", 0, a_checkout},
    {"owner_arrived", RB(R_OWNER), "not_owner", 0, a_owner_arrived},
    {"owner_on_way", RB(R_OWNER), "not_owner", 0, a_owner_on_way},
    {"borrower_left", RB(R_BORROWER), "not_borrower", 0, a_borrower_left},
    {"release", RB(R_OWNER), "not_owner", 0, a_release},
    {"capture_baseline", RB(R_DIRECTOR) | RB(R_STAFF), "bad_params", 0, a_capture_baseline},
    {"resolve_desk", R_ALL, "bad_params", 0, a_resolve_desk},
    {"resolve_handover", RB(R_OWNER) | RB(R_DIRECTOR), "not_owner", 0, a_resolve_handover},
    {"set_source_mode", RB(R_DIRECTOR), "bad_params", F_DEMO, a_set_source_mode},
    {"reset_scenario", RB(R_DIRECTOR), "bad_params", F_DEMO, a_reset_scenario},
    {"inject_observation", RB(R_DIRECTOR), "bad_params", F_DEMO, a_inject_observation},
    {"inject_key", RB(R_DIRECTOR), "bad_params", F_DEMO, a_inject_key},
    {"set_clock", RB(R_DIRECTOR), "bad_params", F_DEMO, a_set_clock},
    {"say", RB(R_DIRECTOR), "bad_params", F_NONMUT, a_say},
    {"query_state", R_ALL, "bad_params", F_NONMUT, a_query_state},
};
#define N_ACTIONS (sizeof ACTIONS / sizeof ACTIONS[0])

static int find_action(const hj_doc *d, int tok) {
    unsigned i;
    for (i = 0; i < N_ACTIONS; ++i) if (hj_is(d, tok, ACTIONS[i].name)) return (int)i;
    return -1;
}
static void dispatch(ho_core *h, const hj_doc *d, int ai, result_t *res) {
    int rt = hj_get(d, 0, "role"), role = R_INVALID, i;
    res->has_lease = false;
    if (ai < 0) { res->ok = false; res->reason = "bad_params"; return; }
    if (hj_has(d, 0, "room") && !hj_is(d, hj_get(d, 0, "room"), HO_ROOM)) { res->ok = false; res->reason = "bad_params"; return; }
    for (i = 0; i < 4; ++i) if (hj_is(d, rt, ROLE_N[i])) role = i;
    if (role == R_INVALID) { res->ok = false; res->reason = "bad_params"; return; }
    if (!(ACTIONS[ai].roles & RB(role))) { res->ok = false; res->reason = ACTIONS[ai].deny; return; }
    if ((ACTIONS[ai].flags & F_DEMO) && !h->demo) { res->ok = false; res->reason = "demo_only"; return; }
    res->reason = ACTIONS[ai].fn(h, d, role, res);
    res->ok = res->reason == NULL;
    if (res->ok) res->reason = "accepted"; else res->has_lease = false;
}
static void id_text(const hj_doc *d, int tok, char out[48]) {
    if (tok < 0 || !hj_raw(d, tok, out, 48)) strcpy(out, "null");
}
static void reject(ho_core *h, const char *id_raw, const char *reason) {
    ack_t a;
    memset(&a, 0, sizeof a);
    a.id_raw = id_raw;
    a.reason = reason;
    begin(h);
    finish(h, &a, false);
}
static void cache_put(ho_core *h, int64_t id, const result_t *r) {
    ho_cached *c;
    unsigned slot;
    if (h->cache_count < HO_CACHE_SIZE) slot = (h->cache_head + h->cache_count++) % HO_CACHE_SIZE;
    else { slot = h->cache_head; h->cache_head = (h->cache_head + 1) % HO_CACHE_SIZE; }
    c = &h->cache[slot];
    memset(c, 0, sizeof *c);
    c->id = id;
    c->ok = r->ok;
    strncpy(c->reason, r->reason, sizeof c->reason - 1);
    if (r->has_lease) memcpy(c->lease_id, r->lease_id, sizeof c->lease_id);
    c->rev = h->rev;
}
static const ho_cached *cache_get(const ho_core *h, int64_t id) {
    unsigned i;
    for (i = 0; i < h->cache_count; ++i) {
        const ho_cached *c = &h->cache[(h->cache_head + i) % HO_CACHE_SIZE];
        if (c->id == id) return c;
    }
    return NULL;
}
static bool lower_hex32(const char *s) {
    size_t i;
    if (strlen(s) != 32) return false;
    for (i = 0; i < 32; ++i) if (!((s[i] >= '0' && s[i] <= '9') || (s[i] >= 'a' && s[i] <= 'f'))) return false;
    return true;
}
static void bind_session(ho_core *h, const hj_doc *d) {
    int ct = hj_get(d, 0, "id");
    char idr[48], nonce[40];
    int64_t cid;
    ack_t a;
    memset(&a, 0, sizeof a);
    id_text(d, ct, idr);
    a.id_raw = idr;
    begin(h);
    if (is_bound(h)) { a.reason = "already_bound"; finish(h, &a, false); return; }
    if (!hj_is(d, hj_get(d, 0, "boot"), "unbound")) { a.reason = "wrong_boot"; finish(h, &a, false); return; }
    if (!tok_is_one(d, hj_get(d, 0, "v")) || !hj_int(d, ct, &cid) || cid != 1 ||
        !hj_text(d, hj_get(d, 0, "nonce"), nonce, sizeof nonce) || !lower_hex32(nonce)) {
        a.reason = "bad_params"; /* [I2] */
        finish(h, &a, false);
        return;
    }
    memcpy(h->boot, nonce, 33);
    h->bound_set = true;
    h->bound_ms = h->now;
    h->cache_count = 0; /* id 1 is outside the ordinary cache; ordinary ids start at 2 */
    h->cache_head = 0;
    h->hw = 1;
    evt(h, E_BOUND);
    a.ok = true;
    a.reason = "accepted";
    finish(h, &a, true);
}
static void handle_doc(ho_core *h, const hj_doc *d) {
    int at, ct, ai;
    char idr[48], boot[40];
    int64_t cid = 0, er;
    const ho_cached *cached;
    result_t res;
    ack_t a;
    bool cid_ok;
    if (!hj_is_object(d, 0) || !hj_is(d, hj_get(d, 0, "kind"), "cmd")) { diag(h, "# rx ignored: not a cmd frame"); return; }
    at = hj_get(d, 0, "action");
    ct = hj_get(d, 0, "id");
    id_text(d, ct, idr);
    if (hj_is(d, at, "bind_session")) { bind_session(h, d); return; }
    if (!is_bound(h)) { reject(h, idr, "unbound"); return; }
    if (!hj_text(d, hj_get(d, 0, "boot"), boot, sizeof boot) || strcmp(boot, h->boot)) { reject(h, idr, "wrong_boot"); return; }
    cid_ok = hj_int(d, ct, &cid) && cid > 0;
    if (!tok_is_one(d, hj_get(d, 0, "v")) || !cid_ok || at < 0 || d->t[at].type != '"') { reject(h, idr, "bad_params"); return; }
    cached = cache_get(h, cid);
    if (cached) { /* v1.0.2: the cached ack, even if the body differs */
        memset(&a, 0, sizeof a);
        a.id_raw = idr;
        a.ok = cached->ok;
        a.reason = cached->reason;
        a.lease_id = cached->lease_id[0] ? cached->lease_id : NULL;
        a.has_rev = true;
        a.rev = cached->rev;
        begin(h);
        finish(h, &a, false);
        return;
    }
    if (cid <= h->hw) { reject(h, idr, "stale_id"); return; }
    h->hw = cid;
    begin(h);
    ai = find_action(d, at);
    memset(&res, 0, sizeof res);
    if (ai >= 0 && !(ACTIONS[ai].flags & F_NONMUT) && !(hj_int(d, hj_get(d, 0, "expect_rev"), &er) && er == (int64_t)h->rev)) {
        res.ok = false;
        res.reason = "rev_mismatch"; /* no side effects */
    } else {
        dispatch(h, d, ai, &res);
        evaluate(h);
    }
    memset(&a, 0, sizeof a);
    a.id_raw = idr;
    a.ok = res.ok;
    a.reason = res.reason;
    a.lease_id = res.has_lease ? res.lease_id : NULL;
    finish(h, &a, ai >= 0 && ACTIONS[ai].fn == a_query_state);
    cache_put(h, cid, &res);
}

/* ------------------------------------------------------------------ public inputs */
void ho_json(ho_core *h, const char *text) {
    static hj_doc d; /* one policy task owns the core: static keeps 3 KB off the task stack */
    if (!hj_parse(&d, text)) { diag(h, "# rx ignored: bad JSON"); return; }
    handle_doc(h, &d);
}
static bool utf8_ok(const unsigned char *s, size_t n) {
    size_t i = 0;
    while (i < n) {
        unsigned c = s[i], k, need;
        uint32_t cp;
        if (c < 0x80) { ++i; continue; }
        if (c >= 0xC2 && c <= 0xDF) { need = 1; cp = c & 0x1F; }
        else if (c >= 0xE0 && c <= 0xEF) { need = 2; cp = c & 0x0F; }
        else if (c >= 0xF0 && c <= 0xF4) { need = 3; cp = c & 0x07; }
        else return false;
        for (k = 1; k <= need; ++k) {
            if (i + k >= n || (s[i + k] & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (s[i + k] & 0x3Fu);
        }
        if ((need == 2 && (cp < 0x800 || (cp >= 0xD800 && cp <= 0xDFFF))) || (need == 3 && (cp < 0x10000 || cp > 0x10FFFF))) return false;
        i += need + 1;
    }
    return true;
}
static bool is_ws(char c) { return c == ' ' || c == '\t' || c == '\r' || c == '\n' || c == '\f' || c == '\v'; }
void ho_line(ho_core *h, const char *line, size_t len) {
    char buf[HO_LINE_MAX + 1];
    size_t b = 0, e = len;
    while (e > 0 && (line[e - 1] == '\r' || line[e - 1] == '\n')) --e;
    if (e > HO_LINE_MAX) { diag(h, "# rx dropped: line > 768 bytes"); return; }
    if (!utf8_ok((const unsigned char *)line, e)) { diag(h, "# rx dropped: not UTF-8"); return; }
    while (b < e && is_ws(line[b])) ++b;
    while (e > b && is_ws(line[e - 1])) --e;
    if (b == e || line[b] == '#') return;
    if (line[b] != '{') { diag(h, "# rx ignored: not a frame"); return; }
    if (memchr(line + b, 0, e - b)) { diag(h, "# rx ignored: bad JSON"); return; }
    memcpy(buf, line + b, e - b);
    buf[e - b] = 0;
    ho_json(h, buf);
}
bool ho_line_id(const char *line, size_t len, int64_t *id) {
    static hj_doc d;
    char buf[HO_LINE_MAX + 1];
    size_t b = 0, e = len;
    while (e > b && is_ws(line[e - 1])) --e;
    while (b < e && is_ws(line[b])) ++b;
    if (b == e || line[b] != '{' || e - b > HO_LINE_MAX || memchr(line + b, 0, e - b)) return false;
    memcpy(buf, line + b, e - b);
    buf[e - b] = 0;
    return hj_parse(&d, buf) && hj_is_object(&d, 0) && hj_int(&d, hj_get(&d, 0, "id"), id);
}
void ho_observe(ho_core *h, const ho_obs *o) {
    ho_desk_sig s;
    begin(h);
    h->frame_set = true;
    h->frame_id = o->frame_id;
    h->mask_set = o->has_mask;
    if (o->has_mask) h->mask_tenths = round_tenths(o->mask_pct);
    h->infer_set = true;
    h->infer_ms = o->infer_ms;
    memset(&s, 0, sizeof s);
    if (o->has_desk) {
        s.present = true;
        s.mask = o->desk_mask;
        memcpy(s.v, o->desk, sizeof s.v);
    }
    if (h->nsigs == 2) { h->sigs[0] = h->sigs[1]; h->nsigs = 1; }
    h->sigs[h->nsigs++] = s;
    if (h->nglob == 2) { h->glob[0] = h->glob[1]; h->nglob = 1; }
    h->glob[h->nglob++] = o->global_change;
    if (h->baseline.present && h->nglob == 2 && h->glob[0] && h->glob[1]) lose_baseline(h);
    if (h->source != HO_SRC_INJECTED && (o->presence == HO_PERSON || o->presence == HO_NONE)) {
        double area = o->has_mask ? o->mask_pct : (o->presence == HO_PERSON ? 100.0 : 0.0);
        record_valid(h, min64(o->t_ms, h->now), area);
    }
    synthesize(h);
    evaluate(h);
    finish(h, NULL, false);
}
void ho_btn1(ho_core *h) {
    begin(h);
    evt(h, E_BTN1);
    apply_hold(h); /* BTN1 = "still here" in every state; never resolves DESK_CHECK (§12.6) */
    evaluate(h);
    finish(h, NULL, false);
}
void ho_btn2(ho_core *h) {
    begin(h);
    evt(h, E_BTN2);
    if (h->state == HO_DESK_CHECK) resolve_desk(h, false); /* "checked, all fine" */
    else audio(h, status_clip(h));
    evaluate(h);
    finish(h, NULL, false);
}
void ho_pot(ho_core *h, double minutes) {
    int32_t snapped = (int32_t)floor_d(minutes / 10.0 + 0.5) * 10;
    if (snapped < DIAL_MIN) snapped = DIAL_MIN;
    if (snapped > DIAL_MAX) snapped = DIAL_MAX;
    begin(h);
    if (snapped != h->dial_min) {
        wr w;
        h->dial_min = snapped;
        w = evt_w(h, E_DIAL);
        w_kint(&w, "dial_min", snapped);
    }
    finish(h, NULL, false);
}
void ho_key_event(ho_core *h, bool has_payload, uint32_t payload, int pad, int source) {
    begin(h);
    key_step(h, has_payload, payload, pad, source < 0 ? h->native_source : (ho_source)source);
    evaluate(h);
    finish(h, NULL, false);
}
void ho_tick(ho_core *h) {
    begin(h);
    synthesize(h);
    evaluate(h);
    finish(h, NULL, false);
    if (!h->last_state_set || h->now - h->last_state_ms >= HEARTBEAT_MS) emit_state(h);
}
void ho_batch_begin(ho_core *h) { h->defer = true; }
void ho_batch_end(ho_core *h) {
    h->defer = false;
    ho_tick(h);
}
void ho_set_now(ho_core *h, int64_t now_ms) {
    if (now_ms > h->now) h->now = now_ms;
}
void ho_set_clip_hook(ho_core *h, ho_clip_fn fn, void *ctx) {
    h->on_clip = fn;
    h->clip_ctx = ctx;
}
void ho_init(ho_core *h, bool demo, ho_source native_source, const uint8_t *room_key, size_t keylen,
             int32_t dial_min, int64_t now_ms, ho_emit_fn emit, void *ctx) {
    memset(h, 0, sizeof *h);
    h->demo = demo;
    h->native_source = native_source;
    h->room_key = room_key;
    h->room_key_len = room_key ? keylen : 0;
    h->emit = emit;
    h->emit_ctx = ctx;
    h->now = now_ms;
    h->p0 = 0; /* policy clock starts 00:00 x1 until sync/set_clock */
    h->r0 = now_ms;
    h->scale = 1;
    strcpy(h->boot, "unbound");
    h->state = HO_CHECKING;
    h->pol.grace_s = 600; h->pol.max_loan_s = 1800; h->pol.notice_s = 300; h->pol.eco_after_s = 300;
    h->pol.soon_s = 900; h->pol.on_way_s = 600; h->pol.early_leave_s = 600; h->pol.vacancy_s = 120;
    h->pol.obs_window_s = 3; h->pol.sensor_ttl_ms = 5000; h->pol.obs_frames = 5;
    h->pol.p_on = 1.5; h->pol.p_off = 0.5; h->pol.on_k = 3; h->pol.on_n = 5;
    h->recent_max = 5;
    h->deb = HO_UNKNOWN;
    h->last_pres = HO_UNKNOWN;
    h->inj_presence = HO_UNKNOWN;
    h->desk_zone = HO_ZONE_NONE;
    h->desk_status = HO_DESK_NO_BASELINE;
    h->source = native_source;
    h->scene = HO_SCENE_NA;
    {
        int32_t s = (int32_t)floor_d((double)dial_min / 10.0 + 0.5) * 10;
        h->dial_min = s < DIAL_MIN ? DIAL_MIN : s > DIAL_MAX ? DIAL_MAX : s;
    }
    h->key_last = HO_KEY_NONE;
    sk_replay_init(&h->replay);
    sk_guard_init(&h->guard);
    /* startup: RX is clear; announce unbound */
    begin(h);
    evt(h, E_BOOT);
    finish(h, NULL, true);
}
