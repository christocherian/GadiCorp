/* ho_core.h - HANDOVER board policy + protocol endpoint, CONTRACTS v1.2 (§1-§10 v1.0.2, §11 v1.1,
 * §12 v1.2 normative). A line-by-line port of the reference implementation sim/policy.py as
 * specified in sim/POLICY_SPEC.md v1.2 (interpretations I1-I28 included).
 *
 * Portable C99: no RTOS, HAL, heap, stdio, libm, wall clock or network. The caller owns all time:
 * ho_set_now() gives the real monotonic ms (never scaled); the policy clock (booking, grace, loans,
 * notices, eco, vacancy, early leave) is derived from it with clock_scale.
 *
 * Inputs (each is one "step": rev +1 at most once, then ack, queued evts, state frame on change):
 *   ho_line()        one host NDJSON line (UART RX), framing rules of §1
 *   ho_observe()     one completed camera inference (presence adapter)
 *   ho_btn1/btn2()   local buttons;  ho_pot() the dial;  ho_key_event() a decoded Sound Key payload
 *   ho_tick()        policy timers + automatic transitions + 1 Hz heartbeat
 * §12.5 precedence inside one policy tick: ho_batch_begin(); observations; buttons; keys; host
 * lines in id order (ho_line_id() helps sorting); ho_batch_end() (= the timers, ho_tick).
 * Output: every frame/diagnostic line goes to the emit callback (one line, no '\n').
 */
#ifndef HO_CORE_H
#define HO_CORE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "soundkey/sk_verify.h"

#ifdef __cplusplus
extern "C" {
#endif

#define HO_CONTRACT "v1.2"
#define HO_ROOM "Z.2.11b"
#define HO_LINE_MAX 768
#define HO_CACHE_SIZE 32
#define HO_SESSION_MAX 32 /* [A-Za-z0-9_.-]{1,32} */
#define HO_EVT_MAX 40
#define HO_EVT_EXTRA 176
#define HO_ON_N_MAX 16
#define HO_ZONES 3 /* window, center, door (priority order) */

/* Desk diff: a zone differs from the baseline when |value - baseline| > threshold. 0 = the exact
 * signature equality of the reference sim. Set from the Slot-1 measurements for the real camera. */
#ifndef HO_DESK_THRESHOLD
#define HO_DESK_THRESHOLD 0
#endif

typedef enum { HO_CHECKING, HO_FREE, HO_BOOKED_HELD, HO_OFFERED, HO_LENT, HO_RETURN_NOTICE,
               HO_HANDOVER_CHECK, HO_DESK_CHECK, HO_OWNER_READY, HO_IN_USE, HO_ECO } ho_state;
typedef enum { HO_UNKNOWN, HO_NONE, HO_PERSON } ho_presence;
typedef enum { HO_SRC_CAMERA, HO_SRC_RECORDED, HO_SRC_INJECTED, HO_SRC_SIMULATOR } ho_source;
typedef enum { HO_SCENE_LIVE, HO_SCENE_RECORDED, HO_SCENE_NA } ho_scene;
typedef enum { HO_ZONE_NONE, HO_ZONE_WINDOW, HO_ZONE_CENTER, HO_ZONE_DOOR } ho_zone;
typedef enum { HO_DESK_NO_BASELINE, HO_DESK_CLEAR, HO_DESK_CHANGED, HO_DESK_RESOLVED } ho_desk_status;
typedef enum { HO_GREEN, HO_YELLOW, HO_RED, HO_PURPLE, HO_GREY, HO_AMBER, HO_CORAL } ho_color;
typedef enum { HO_CLAIM_NONE, HO_CLAIM_PRESENCE, HO_CLAIM_SOUND_KEY, HO_CLAIM_OWNER_TAP,
               HO_CLAIM_RESTORE } ho_claim;
typedef enum { HO_CTX_NONE, HO_CTX_RETURN, HO_CTX_FREE, HO_CTX_LAST_OUT, HO_CTX_EARLY_LEAVE } ho_ctx;
/* key.last: "none" or an sk_result_t */
#define HO_KEY_NONE (-1)

/* Audio clip ids (CONTRACTS §9 + §11.3 + I23). ho_clip_name() gives the wire name. */
typedef enum { HO_CLIP_LENT, HO_CLIP_REFUSED, HO_CLIP_RETURN_NOTICE, HO_CLIP_CHECK_DESK_WINDOW,
               HO_CLIP_CHECK_DESK_CENTER, HO_CLIP_DESK_CLEAR, HO_CLIP_OWNER_READY, HO_CLIP_STATUS_FREE,
               HO_CLIP_STATUS_IN_USE, HO_CLIP_STATUS_LENT, HO_CLIP_CHIME, HO_CLIP_KEY_WELCOME,
               HO_CLIP_KEY_HANDBACK, HO_CLIP_KEY_REJECTED, HO_CLIP_TAKE_BELONGINGS, HO_CLIP_COUNT } ho_clip;

typedef void (*ho_emit_fn)(void *ctx, const char *line);
typedef void (*ho_clip_fn)(void *ctx, ho_clip clip); /* board: start playback + mute the decoder */

typedef struct {
    int32_t grace_s, max_loan_s, notice_s, eco_after_s, soon_s, on_way_s, early_leave_s, vacancy_s;
    int32_t obs_window_s, sensor_ttl_ms, obs_frames, on_k, on_n;
    double p_on, p_off;
} ho_policy;

typedef struct {
    bool set;
    int32_t id;
    int32_t start_s, end_s; /* seconds since midnight (policy clock) */
    bool lend_ok;
} ho_booking;

typedef struct {
    bool set;
    char id[12];        /* "L<n>" */
    char session[HO_SESSION_MAX + 1];
    int64_t until_ms;   /* policy ms */
    int64_t granted_ms;
    bool has_booking;
    int32_t booking_id;
} ho_lease;

/* One completed camera inference (what the presence + desk adapters hand the policy task). */
typedef struct {
    int64_t frame_id;
    int64_t t_ms;           /* real monotonic completion time */
    ho_presence presence;   /* HO_PERSON / HO_NONE, or HO_UNKNOWN = no valid inference this frame */
    bool has_mask;          /* false: label-only (counts as 100 % / 0 %) */
    double mask_pct;        /* person-mask area, % of the frame */
    int32_t infer_ms;
    bool has_desk;          /* false: desk diff unavailable this frame */
    uint8_t desk_mask;      /* bit z set = zone z value present (z: 0 window, 1 center, 2 door) */
    int32_t desk[HO_ZONES]; /* per-zone signature (luma/structure value) */
    bool global_change;     /* luma/structure change > g_max (light, camera moved) */
} ho_obs;

typedef struct {
    bool present;
    uint8_t mask;
    int32_t v[HO_ZONES];
} ho_desk_sig;

typedef struct {
    int64_t id;
    bool ok;
    char reason[16];
    char lease_id[12];
    uint32_t rev;
} ho_cached;

typedef struct {
    uint8_t type;
    char extra[HO_EVT_EXTRA];
} ho_evt;

/* Everything whose change bumps rev (POLICY_SPEC §1). Filled with memset first, compared bytewise. */
typedef struct {
    int32_t state, synced, released, local_hold, hold_kind, hold_booking, return_pending, owner_arrived;
    int32_t notice_set, handover_cause, claimed_by, on_way_used, no_show_sent, early_leave_sent;
    int32_t early_leave_pending, reclaimed, desk_zone, desk_status, desk_check_pending, desk_ctx;
    int32_t source, scene, scale, key_last, key_at_set, lease_set, lease_booking_set, lease_booking;
    uint32_t baseline_ver;
    int64_t notice_until_ms, p0, r0, key_at_ms, lease_until_ms;
    ho_booking booking, next_booking;
    ho_policy pol;
    char lease_id[12], lease_session[HO_SESSION_MAX + 1], hold_session[HO_SESSION_MAX + 1];
} ho_revsnap;

/* What decides whether a state frame is emitted after a step (POLICY_SPEC §1). */
typedef struct {
    char boot[33];
    uint32_t rev;
    int32_t state, presence, local_hold, color, dial_min, source, scene, sync_stale, cooldown, clock_stale;
} ho_changekey;

typedef struct ho_core {
    /* configuration */
    bool demo;
    ho_source native_source;
    const uint8_t *room_key; /* NULL: no room key on this image -> every key is "invalid" */
    size_t room_key_len;
    ho_emit_fn emit;
    void *emit_ctx;
    ho_clip_fn on_clip;
    void *clip_ctx;
    /* time */
    int64_t now;      /* real monotonic ms */
    int64_t p0, r0;   /* policy clock anchor: policy_ms = p0 + (now - r0) * scale */
    int32_t scale;
    /* protocol */
    char boot[33];
    uint32_t seq, rev;
    ho_cached cache[HO_CACHE_SIZE];
    unsigned cache_count, cache_head; /* FIFO: oldest at cache_head */
    int64_t hw;
    bool bound_set;
    int64_t bound_ms;
    /* policy */
    ho_state state;
    bool synced;
    ho_policy pol;
    ho_booking booking, next_booking;
    ho_lease lease;
    uint32_t lease_counter;
    bool local_hold;
    char hold_session[HO_SESSION_MAX + 1]; /* "" = unleased */
    int32_t hold_kind;                      /* 0 none, 1 booking id, 2 unknown ("?", before sync) */
    int32_t hold_booking;
    bool return_pending, owner_arrived;
    bool notice_set;
    int64_t notice_until_ms;
    int32_t handover_cause; /* 0 none, 1 loan_expired, 2 notice_expired */
    /* per-booking flags */
    ho_claim claimed_by;
    bool claimed_at_set;
    int64_t claimed_at_ms;
    bool released, on_way_used, no_show_sent, early_leave_sent, early_leave_pending, reclaimed, empty_seen;
    /* desk */
    ho_zone desk_zone;
    ho_desk_status desk_status;
    ho_desk_sig baseline;
    uint32_t baseline_ver;
    bool desk_check_pending;
    ho_ctx desk_ctx;
    bool desk_prev_set;
    ho_state desk_prev;
    ho_desk_sig sigs[2];
    unsigned nsigs;
    bool glob[2];
    unsigned nglob;
    ho_source source;
    ho_scene scene;
    int32_t dial_min;
    bool free_since_set;
    int64_t free_since_ms;
    /* sensing (real ms) */
    bool frame_set, mask_set, infer_set;
    int64_t frame_id;
    int32_t mask_tenths;
    int32_t infer_ms;
    bool last_valid_set;
    int64_t last_valid_t;
    uint8_t recent[HO_ON_N_MAX]; /* 0 off, 1 mid, 2 on; oldest first */
    unsigned nrecent, recent_max;
    ho_presence deb;             /* HO_UNKNOWN = not yet decided */
    uint32_t run_count;
    int64_t run_start_t, run_last_t;
    ho_presence last_pres;
    bool had_person;
    bool absent_set, vacant_set, vacancy_checked;
    int64_t absent_since_ms, vacant_since_p;
    ho_presence inj_presence;    /* HO_UNKNOWN = no live injection */
    int64_t inj_until, inj_due;
    /* Sound Key (real ms) */
    int32_t key_last;
    bool key_at_set;
    int64_t key_at_ms;
    bool epoch_set;
    int64_t epoch_ms, epoch_at;
    sk_replay_t replay;
    sk_guard_t guard;
    bool last_sync_set;
    int64_t last_sync_ms;
    /* step machinery */
    bool defer;
    ho_revsnap snap0;
    ho_evt evts[HO_EVT_MAX];
    unsigned nevts;
    bool last_state_set;
    int64_t last_state_ms;
    bool last_ck_set;
    ho_changekey last_ck;
} ho_core;

void ho_init(ho_core *h, bool demo, ho_source native_source, const uint8_t *room_key, size_t keylen,
             int32_t dial_min, int64_t now_ms, ho_emit_fn emit, void *ctx);
void ho_set_clip_hook(ho_core *h, ho_clip_fn fn, void *ctx);
void ho_set_now(ho_core *h, int64_t now_ms); /* monotonic: smaller values are ignored */

/* inputs */
void ho_line(ho_core *h, const char *line, size_t len); /* raw bytes, '\n' optional */
void ho_json(ho_core *h, const char *text);              /* one parsed frame, no length rule (host) */
void ho_observe(ho_core *h, const ho_obs *o);
void ho_btn1(ho_core *h);
void ho_btn2(ho_core *h);
void ho_pot(ho_core *h, double minutes);
void ho_key_event(ho_core *h, bool has_payload, uint32_t payload, int pad, int source /* -1 native */);
void ho_tick(ho_core *h);
void ho_batch_begin(ho_core *h);
void ho_batch_end(ho_core *h); /* = the tick's timer phase */
bool ho_line_id(const char *line, size_t len, int64_t *id);

/* read-only views */
ho_presence ho_presence_now(const ho_core *h);
bool ho_win(const ho_core *h);
bool ho_booking_active(const ho_core *h);
bool ho_sync_stale(const ho_core *h);
ho_color ho_color_now(const ho_core *h);
int64_t ho_policy_ms(const ho_core *h);
bool ho_grace_end_ms(const ho_core *h, int64_t *out);
bool ho_key_clock_stale(const ho_core *h);
int32_t ho_key_cooldown_s(const ho_core *h);
/* the state frame body; consume_seq=false = snapshot (seq = the current seq). Returns length. */
size_t ho_state_frame(ho_core *h, char *buf, size_t cap, bool consume_seq);

const char *ho_state_name(ho_state s);
const char *ho_presence_name(ho_presence p);
const char *ho_color_name(ho_color c);
const char *ho_source_name(ho_source s);
const char *ho_scene_name(ho_scene s);
const char *ho_zone_name(ho_zone z);
const char *ho_desk_status_name(ho_desk_status s);
const char *ho_clip_name(ho_clip c);
const char *ho_claim_name(ho_claim c);
const char *ho_key_name(int32_t k);
void ho_fmt_hhmm(int64_t policy_ms, char out[6]);

#ifdef __cplusplus
}
#endif
#endif /* HO_CORE_H */
