/* ho_host_api.c - HOST ONLY. A thin C API around the SAME portable policy core that runs on the CM55
 * (ho_core.c + ho_json.c + ho_audio.c + the vendored soundkey/ library), built as a DLL so Python
 * can drive it (firmware/tests/cpolicy.py) through the reference simulator's own test-suite
 * (sim/tests) and through sim/server.py (bridge + backend end-to-end). Nothing here is on the board.
 */
#include "ho_audio.h"
#include "ho_core.h"
#include "ho_probe.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define API __declspec(dllexport)
#define strtoll _strtoi64 /* msvcrt */
long long _strtoi64(const char *, char **, int);
#else
#define API
#endif

typedef struct {
    ho_core core;
    uint8_t key[64];
    size_t keylen;
    char *out;
    size_t n, cap;
    char *taken;
    size_t taken_cap;
    ho_audio audio;
    int audio_ok;
    int audio_deliver; /* 1: decoded payloads go straight to ho_key_event (a local hardware event) */
    int mute_on_clip;  /* 1: every clip evt mutes the decoder for nominal_clip_ms + 300 */
    uint32_t nominal_clip_ms;
    uint32_t got[64];
    int got_pad[64];
    int ngot;
    int probe_lines;   /* 1: the sink also emits "#P key" lines (as ho_board.c does with HO_PROBE=1) */
    uint32_t probe_hops;
    char info[4096];
} hh;

static void emit(void *ctx, const char *line) {
    hh *h = (hh *)ctx;
    size_t l = strlen(line);
    if (h->n + l + 2 > h->cap) {
        size_t nc = (h->cap ? h->cap * 2 : 8192) + l + 2;
        char *p = (char *)realloc(h->out, nc);
        if (!p) return;
        h->out = p;
        h->cap = nc;
    }
    memcpy(h->out + h->n, line, l);
    h->n += l;
    h->out[h->n++] = '\n';
    h->out[h->n] = 0;
}
static void sink(void *ctx, bool has, uint32_t payload, int pad) {
    hh *h = (hh *)ctx;
    if (h->probe_lines) {
        char b[HO_PROBE_LINE];
        if (ho_probe_key(b, sizeof b, payload, pad)) emit(h, b);
    }
    if (h->ngot < 64) { h->got[h->ngot] = payload; h->got_pad[h->ngot] = pad; ++h->ngot; }
    if (h->audio_deliver) ho_key_event(&h->core, has, payload, pad, -1);
}
static void on_clip(void *ctx, ho_clip clip) {
    hh *h = (hh *)ctx;
    (void)clip;
    if (h->mute_on_clip && h->audio_ok) ho_audio_mute_for_clip(&h->audio, h->nominal_clip_ms);
}

API hh *hh_new(int demo, int source, const uint8_t *key, int keylen, int dial_min, long long now_ms) {
    hh *h = (hh *)calloc(1, sizeof *h);
    if (!h) return NULL;
    if (key && keylen > 0 && keylen <= 64) {
        memcpy(h->key, key, (size_t)keylen);
        h->keylen = (size_t)keylen;
    }
    h->nominal_clip_ms = 1000;
    h->audio_ok = ho_audio_init(&h->audio, sink, h);
    ho_init(&h->core, demo != 0, (ho_source)source, h->keylen ? h->key : NULL, h->keylen, dial_min, now_ms, emit, h);
    ho_set_clip_hook(&h->core, on_clip, h);
    return h;
}
API void hh_free(hh *h) {
    if (!h) return;
    free(h->out);
    free(h->taken);
    free(h);
}
API void hh_set_now(hh *h, long long now_ms) { ho_set_now(&h->core, now_ms); }
API const char *hh_take(hh *h) {
    size_t need = h->n + 1;
    if (need > h->taken_cap) {
        char *p = (char *)realloc(h->taken, need);
        if (!p) return "";
        h->taken = p;
        h->taken_cap = need;
    }
    if (h->n) memcpy(h->taken, h->out, h->n);
    h->taken[h->n] = 0;
    h->n = 0;
    if (h->out) h->out[0] = 0;
    return h->taken;
}
API void hh_line(hh *h, const char *bytes, int len) { ho_line(&h->core, bytes, (size_t)len); }
API void hh_json(hh *h, const char *text) { ho_json(&h->core, text); }
API void hh_obs(hh *h, long long frame_id, long long t_ms, int presence, int has_mask, double mask,
                int infer_ms, int has_desk, int desk_mask, int w, int c, int d, int global) {
    ho_obs o;
    memset(&o, 0, sizeof o);
    o.frame_id = frame_id;
    o.t_ms = t_ms;
    o.presence = presence == 2 ? HO_PERSON : presence == 1 ? HO_NONE : HO_UNKNOWN;
    o.has_mask = has_mask != 0;
    o.mask_pct = mask;
    o.infer_ms = infer_ms;
    o.has_desk = has_desk != 0;
    o.desk_mask = (uint8_t)desk_mask;
    o.desk[0] = w;
    o.desk[1] = c;
    o.desk[2] = d;
    o.global_change = global != 0;
    ho_observe(&h->core, &o);
}
API void hh_btn(hh *h, int which) { if (which == 1) ho_btn1(&h->core); else ho_btn2(&h->core); }
API void hh_pot(hh *h, double minutes) { ho_pot(&h->core, minutes); }
API void hh_key(hh *h, int has, unsigned int payload, int pad, int source) { ho_key_event(&h->core, has != 0, payload, pad, source); }
API void hh_tick(hh *h) { ho_tick(&h->core); }
API void hh_batch_begin(hh *h) { ho_batch_begin(&h->core); }
API void hh_batch_end(hh *h) { ho_batch_end(&h->core); }
API int hh_line_id(const char *bytes, int len, long long *id) {
    int64_t v;
    if (!ho_line_id(bytes, (size_t)len, &v)) return 0;
    *id = v;
    return 1;
}
/* audio adapter */
API void hh_audio_config(hh *h, int deliver, int mute_on_clip, int nominal_clip_ms) {
    h->audio_deliver = deliver;
    h->mute_on_clip = mute_on_clip;
    h->nominal_clip_ms = (uint32_t)nominal_clip_ms;
}
API void hh_audio_feed(hh *h, const short *pcm, int n) { if (h->audio_ok) ho_audio_feed(&h->audio, (const int16_t *)pcm, (size_t)n); }
API void hh_audio_flush(hh *h) { if (h->audio_ok) ho_audio_flush(&h->audio); }
API void hh_audio_mute(hh *h, int clip_ms) { if (h->audio_ok) ho_audio_mute_for_clip(&h->audio, (uint32_t)clip_ms); }
API int hh_audio_take(hh *h, unsigned int *payloads, int *pads, int max) {
    int i, n = h->ngot < max ? h->ngot : max;
    for (i = 0; i < n; ++i) { payloads[i] = h->got[i]; pads[i] = h->got_pad[i]; }
    h->ngot = 0;
    return n;
}
/* The board's audio task loop with HO_PROBE=1 (ho_board.c audio_task + probe_tone_line), minus the
   PDM driver: 320-sample blocks -> decoder -> "#P tone" lines when due + "#P key" lines from the sink.
   One mono channel on the host, so rms_l = rms_r = the block RMS. */
API void hh_probe_replay(hh *h, const short *pcm, int n) {
    int i;
    h->probe_lines = 1;
    for (i = 0; i + (int)HO_AUDIO_BLOCK <= n; i += (int)HO_AUDIO_BLOCK) {
        ho_audio_feed(&h->audio, (const int16_t *)pcm + i, HO_AUDIO_BLOCK);
        ++h->probe_hops;
        if (ho_probe_tone_due(&h->audio, h->probe_hops)) {
            float e[SK_NUM_TONES];
            unsigned top;
            uint32_t rms, peak, hop = ho_audio_tones(&h->audio, e, &top);
            char b[HO_PROBE_LINE];
            ho_audio_level(&h->audio, &rms, &peak);
            if (ho_probe_tone(b, sizeof b, hop, e, top, rms, peak, rms, rms, 0)) emit(h, b);
        }
    }
    h->probe_lines = 0;
}
API int hh_sizeof_core(void) { return (int)sizeof(ho_core); }
API int hh_sizeof_audio(void) { return (int)sizeof(ho_audio); }

/* ---- introspection (tests only) */
static void i64s(char *b, long long v) {
    char t[24];
    int n = 0, i = 0;
    unsigned long long u = v < 0 ? 0ULL - (unsigned long long)v : (unsigned long long)v;
    do { t[n++] = (char)('0' + (int)(u % 10ULL)); u /= 10ULL; } while (u);
    if (v < 0) b[i++] = '-';
    while (n) b[i++] = t[--n];
    b[i] = 0;
}
static void cat(char *dst, size_t cap, const char *s) {
    size_t l = strlen(dst), m = strlen(s);
    if (l + m + 1 > cap) return;
    memcpy(dst + l, s, m + 1);
}
static void kv_i(char *b, size_t cap, const char *k, long long v) {
    char t[32];
    cat(b, cap, ",\""); cat(b, cap, k); cat(b, cap, "\":"); i64s(t, v); cat(b, cap, t);
}
static void kv_s(char *b, size_t cap, const char *k, const char *v) {
    cat(b, cap, ",\""); cat(b, cap, k); cat(b, cap, "\":");
    if (v) { cat(b, cap, "\""); cat(b, cap, v); cat(b, cap, "\""); } else cat(b, cap, "null");
}
static void kv_raw(char *b, size_t cap, const char *k, const char *v) {
    cat(b, cap, ",\""); cat(b, cap, k); cat(b, cap, "\":"); cat(b, cap, v);
}
API const char *hh_info(hh *h) {
    ho_core *c = &h->core;
    char *b = h->info, t[1024];
    size_t cap = sizeof h->info;
    int64_t ge;
    b[0] = 0;
    cat(b, cap, "{\"v\":1");
    kv_s(b, cap, "state", ho_state_name(c->state));
    kv_i(b, cap, "rev", c->rev);
    kv_i(b, cap, "seq", c->seq);
    kv_s(b, cap, "boot", c->boot);
    kv_raw(b, cap, "local_hold", c->local_hold ? "true" : "false");
    kv_i(b, cap, "policy_ms", ho_policy_ms(c));
    kv_i(b, cap, "real_ms", c->now);
    if (c->lease.set) {
        cat(b, cap, ",\"lease\":{\"v\":1");
        kv_s(b, cap, "id", c->lease.id);
        kv_s(b, cap, "session", c->lease.session);
        kv_i(b, cap, "until_ms", c->lease.until_ms);
        kv_i(b, cap, "granted_ms", c->lease.granted_ms);
        if (c->lease.has_booking) kv_i(b, cap, "booking_id", c->lease.booking_id); else kv_raw(b, cap, "booking_id", "null");
        cat(b, cap, "}");
    } else kv_raw(b, cap, "lease", "null");
    kv_s(b, cap, "claimed_by", c->claimed_by == HO_CLAIM_NONE ? NULL : ho_claim_name(c->claimed_by));
    kv_s(b, cap, "key_last", ho_key_name(c->key_last));
    if (c->key_at_set) kv_i(b, cap, "key_at_ms", c->key_at_ms); else kv_raw(b, cap, "key_at_ms", "null");
    if (c->notice_set) kv_i(b, cap, "notice_until_ms", c->notice_until_ms); else kv_raw(b, cap, "notice_until_ms", "null");
    kv_s(b, cap, "hold_session", c->hold_session[0] ? c->hold_session : NULL);
    if (c->booking.set) {
        char hm[6];
        cat(b, cap, ",\"booking\":{\"v\":1");
        kv_i(b, cap, "id", c->booking.id);
        ho_fmt_hhmm((int64_t)c->booking.start_s * 1000, hm); kv_s(b, cap, "start", hm);
        ho_fmt_hhmm((int64_t)c->booking.end_s * 1000, hm); kv_s(b, cap, "end", hm);
        kv_i(b, cap, "start_s", c->booking.start_s);
        kv_i(b, cap, "end_s", c->booking.end_s);
        kv_raw(b, cap, "lend_ok", c->booking.lend_ok ? "true" : "false");
        cat(b, cap, "}");
    } else kv_raw(b, cap, "booking", "null");
    kv_i(b, cap, "lease_counter", c->lease_counter);
    kv_s(b, cap, "presence", ho_presence_name(ho_presence_now(c)));
    kv_raw(b, cap, "win", ho_win(c) ? "true" : "false");
    if (c->mask_set) kv_i(b, cap, "mask_tenths", c->mask_tenths); else kv_raw(b, cap, "mask_tenths", "null");
    if (c->infer_set) kv_i(b, cap, "infer_ms", c->infer_ms); else kv_raw(b, cap, "infer_ms", "null");
    if (c->frame_set) kv_i(b, cap, "frame_id", c->frame_id); else kv_raw(b, cap, "frame_id", "null");
    if (ho_grace_end_ms(c, &ge)) kv_i(b, cap, "grace_end_ms", ge); else kv_raw(b, cap, "grace_end_ms", "null");
    kv_i(b, cap, "dial_min", c->dial_min);
    kv_s(b, cap, "color", ho_color_name(ho_color_now(c)));
    kv_i(b, cap, "clock_scale", c->scale);
    if (ho_state_frame(c, t, sizeof t, false)) kv_raw(b, cap, "snapshot", t); else kv_raw(b, cap, "snapshot", "null");
    cat(b, cap, "}");
    return b;
}
/* test hooks: set a field to a worst-case value (frame-size test) */
API int hh_poke(hh *h, const char *field, const char *value) {
    ho_core *c = &h->core;
    if (!strcmp(field, "lease_id")) {
        if (!c->lease.set || strlen(value) >= sizeof c->lease.id) return 0;
        strcpy(c->lease.id, value);
        return 1;
    }
    if (!strcmp(field, "key_last")) {
        static const char *const n[] = {"ok", "expired", "invalid", "replay", "crc", "clock_stale", "cooldown"};
        int i;
        if (!strcmp(value, "none")) { c->key_last = HO_KEY_NONE; return 1; }
        for (i = 0; i < 7; ++i) if (!strcmp(value, n[i])) { c->key_last = i; return 1; }
        return 0;
    }
    if (!strcmp(field, "key_at_ms")) {
        if (!strcmp(value, "null")) { c->key_at_set = false; return 1; }
        c->key_at_set = true; c->key_at_ms = strtoll(value, NULL, 10); return 1;
    }
    if (!strcmp(field, "frame_id")) {
        if (!strcmp(value, "null")) { c->frame_set = false; return 1; }
        c->frame_set = true; c->frame_id = strtoll(value, NULL, 10); return 1;
    }
    if (!strcmp(field, "infer_ms")) {
        if (!strcmp(value, "null")) { c->infer_set = false; return 1; }
        c->infer_set = true; c->infer_ms = (int32_t)strtol(value, NULL, 10); return 1;
    }
    if (!strcmp(field, "mask_pct")) {
        double v;
        if (!strcmp(value, "null")) { c->mask_set = false; return 1; }
        v = strtod(value, NULL);
        c->mask_set = true; c->mask_tenths = (int32_t)(v * 10.0 + (v >= 0 ? 0.5 : -0.5)); return 1;
    }
    return 0;
}
