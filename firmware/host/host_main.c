/* HOST ONLY: the SAME C policy core as the CM55, as a stdin/stdout NDJSON process (serve.py puts it on
 * TCP). Lines starting '{' or anything else = host -> board UART lines (ho_line, framing rules apply).
 * '@' lines are host-only simulator controls; NONE of them exists on the board UART:
 *   @t <ms>                 real monotonic time (also runs one policy tick)
 *   @obs none|person|invalid [mask_pct]   one completed camera inference at the current time
 *   @desk clear|window|center|door        what the desk zones show from now on (signature per zone)
 *   @btn1  @btn2  @pot <minutes>  @key <0xPAYLOAD> [pad]
 * The source label is "simulator". With env SOUNDKEY_ROOM_KEY_HEX unset there is no room key
 * (every Sound Key = invalid), exactly like an image built without sk_room_key.h. */
#include "ho_core.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void emit(void *ctx, const char *s) {
    (void)ctx;
    fputs(s, stdout);
    fputc('\n', stdout);
    fflush(stdout);
}
static long long num(const char *s) {
    long long n = 0;
    while (*s == ' ') ++s;
    while (*s >= '0' && *s <= '9') n = n * 10 + (*s++ - '0');
    return n;
}
static int hexval(char c) {
    return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
}
int main(void) {
    static ho_core h;
    static char s[4096];
    uint8_t key[64];
    size_t keylen = 0;
    long long frame = 10000;
    int32_t desk[3] = {0, 0, 0};
    int serial = 0;
    const char *env = getenv("SOUNDKEY_ROOM_KEY_HEX");
    if (env) {
        size_t i, n = strlen(env);
        for (i = 0; i + 1 < n && keylen < sizeof key; i += 2) {
            int a = hexval(env[i]), b = hexval(env[i + 1]);
            if (a < 0 || b < 0) { keylen = 0; break; }
            key[keylen++] = (uint8_t)(a * 16 + b);
        }
        if (keylen < 16) keylen = 0;
    }
    ho_init(&h, true, HO_SRC_SIMULATOR, keylen ? key : NULL, keylen, 20, 0, emit, NULL);
    if (!keylen) puts("# host: no SOUNDKEY_ROOM_KEY_HEX -> no room key on this simulated image (keys = invalid)");
    fflush(stdout);
    while (fgets(s, sizeof s, stdin)) {
        size_t n = strlen(s);
        if (s[0] != '@') { ho_line(&h, s, n); continue; }
        s[strcspn(s, "\r\n")] = 0;
        if (!strncmp(s, "@t ", 3)) {
            ho_set_now(&h, num(s + 3));
            ho_tick(&h);
        } else if (!strncmp(s, "@obs ", 5)) {
            ho_obs o;
            const char *m = strchr(s + 5, ' ');
            memset(&o, 0, sizeof o);
            o.frame_id = ++frame;
            o.t_ms = h.now;
            o.presence = !strncmp(s + 5, "person", 6) ? HO_PERSON : !strncmp(s + 5, "none", 4) ? HO_NONE : HO_UNKNOWN;
            o.has_mask = o.presence != HO_UNKNOWN;
            o.mask_pct = m ? atof(m + 1) : (o.presence == HO_PERSON ? 18.0 : 0.0);
            o.infer_ms = 68;
            o.has_desk = true;
            o.desk_mask = 7;
            memcpy(o.desk, desk, sizeof desk);
            ho_observe(&h, &o);
        } else if (!strncmp(s, "@desk ", 6)) {
            const char *z = s + 6;
            if (!strcmp(z, "clear")) memset(desk, 0, sizeof desk);
            else if (!strcmp(z, "window")) desk[0] = ++serial;
            else if (!strcmp(z, "center")) desk[1] = ++serial;
            else if (!strcmp(z, "door")) desk[2] = ++serial;
        } else if (!strcmp(s, "@btn1")) ho_btn1(&h);
        else if (!strcmp(s, "@btn2")) ho_btn2(&h);
        else if (!strncmp(s, "@pot ", 5)) ho_pot(&h, atof(s + 5));
        else if (!strncmp(s, "@key ", 5)) {
            char *end = NULL;
            unsigned long p = strtoul(s + 5, &end, 16);
            int pad = end && *end ? (int)num(end) : 0;
            ho_key_event(&h, true, (uint32_t)p, pad, -1);
        }
    }
    return 0;
}
