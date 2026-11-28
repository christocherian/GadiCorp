/* hx_host_main.c - the XIAO board role on the host (virtual clock), for tests.
 *
 * Runs the SAME portable code as the sketch (hx_app + hx_vision + hx_audio + hx_card + the copied
 * ho_core + soundkey/c). stdin, one command per line:
 *   {...}            a <prefix>/down line (bind_session, sync_policy, borrow, ...)
 *   @start [keyhex]  hx_app_init (default: the public test key); emits evt boot + state
 *   @img <file.pgm>  the camera now shows this image (P5 PGM, any size >= 40x30); @noimg = no frames
 *   @noise <n>       add uniform noise +-n to every camera frame (deterministic)
 *   @fps <n>         camera frame rate (default 5)
 *   @pcm <file.wav>  queue a 16 kHz mono 16-bit WAV for the microphone (played during @run)
 *   @run <ms>        advance the virtual clock: 10 ms steps, tick every 50 ms, frames at fps
 *   @btn <1|2> <ms>  press a button for ms (the clock runs meanwhile)
 *   @pot <minutes>   the dial
 *   @view            print "@view {...}" (state, colour, card checks)
 *   @svg <file>      write the current door card as SVG
 *   @diag            print the diagnostics line
 *   @echo <text>     print the line back (a sync marker for drivers)
 *   @quit
 * stdout: every line the board would publish on <prefix>/up, plus "@..." harness lines.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "hx_app.h"
#include "hx_audio.h"
#include "hx_card.h"

static hx_app app;
static hx_audio aud;
static int started;
static int64_t now_ms = 1000;
static uint8_t *img;
static unsigned img_w, img_h;
static int noise_amp;
static unsigned fps = 5;
static int64_t next_frame;
static uint32_t rng = 12345u;
static int16_t *pcm;
static size_t pcm_n, pcm_pos;
static uint8_t frame_buf[640 * 480];

static void out(void *ctx, const char *line)
{
    (void)ctx;
    fputs(line, stdout);
    fputc('\n', stdout);
    fflush(stdout);
}

static void on_key(void *user, bool has, uint32_t payload, int pad)
{
    (void)user;
    /* on the board this goes through a queue to loop(); here we are already in "loop" */
    printf("@decoded payload=0x%08lx pad=%d\n", (unsigned long)payload, pad);
    hx_app_key(&app, has, payload, pad);
}

static int read_pgm(const char *path)
{
    FILE *f = fopen(path, "rb");
    char magic[3] = {0};
    unsigned w, h, maxv;
    if (!f) return -1;
    if (fscanf(f, "%2s %u %u %u", magic, &w, &h, &maxv) != 4 || strcmp(magic, "P5") || maxv != 255 ||
        w < 40 || h < 30 || w * h > sizeof frame_buf) { fclose(f); return -2; }
    fgetc(f);
    free(img);
    img = (uint8_t *)malloc((size_t)w * h);
    if (!img || fread(img, 1, (size_t)w * h, f) != (size_t)w * h) { fclose(f); return -3; }
    fclose(f);
    img_w = w; img_h = h;
    return 0;
}

static uint32_t rd32(const uint8_t *p) { return p[0] | p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24; }

static int read_wav(const char *path)
{
    FILE *f = fopen(path, "rb");
    long size;
    uint8_t *d;
    size_t pos = 12;
    unsigned ch = 0, bits = 0, rate = 0;
    if (!f) return -1;
    fseek(f, 0, SEEK_END); size = ftell(f); fseek(f, 0, SEEK_SET);
    d = (uint8_t *)malloc((size_t)size);
    if (!d || fread(d, 1, (size_t)size, f) != (size_t)size) { fclose(f); free(d); return -2; }
    fclose(f);
    if (size < 44 || memcmp(d, "RIFF", 4) || memcmp(d + 8, "WAVE", 4)) { free(d); return -3; }
    while (pos + 8 <= (size_t)size) {
        uint32_t len = rd32(d + pos + 4);
        if (!memcmp(d + pos, "fmt ", 4)) {
            ch = d[pos + 10] | d[pos + 11] << 8;
            rate = rd32(d + pos + 12);
            bits = d[pos + 22] | d[pos + 23] << 8;
        } else if (!memcmp(d + pos, "data", 4)) {
            size_t n = len / 2, i;
            if (ch != 1 || bits != 16 || rate != 16000) { free(d); return -4; }
            if (pos + 8 + len > (size_t)size) n = ((size_t)size - pos - 8) / 2;
            pcm = (int16_t *)realloc(pcm, (pcm_n - pcm_pos + n) * sizeof *pcm + 2);
            /* keep the unplayed rest, append the new samples */
            if (pcm_pos) { memmove(pcm, pcm + pcm_pos, (pcm_n - pcm_pos) * sizeof *pcm); pcm_n -= pcm_pos; pcm_pos = 0; }
            for (i = 0; i < n; ++i) pcm[pcm_n + i] = (int16_t)(d[pos + 8 + 2 * i] | d[pos + 9 + 2 * i] << 8);
            pcm_n += n;
            free(d);
            return 0;
        }
        pos += 8 + len + (len & 1);
    }
    free(d);
    return -5;
}

static void camera_frame(void)
{
    size_t i, n = (size_t)img_w * img_h;
    for (i = 0; i < n; ++i) {
        int v = img[i];
        if (noise_amp) {
            rng = rng * 1103515245u + 12345u;
            v += (int)((rng >> 16) % (unsigned)(2 * noise_amp + 1)) - noise_amp;
            if (v < 0) v = 0;
            if (v > 255) v = 255;
        }
        frame_buf[i] = (uint8_t)v;
    }
    hx_app_frame(&app, frame_buf, img_w, img_h, img_w, now_ms, 12);
}

static void run(int64_t ms)
{
    int64_t end = now_ms + ms;
    while (now_ms < end) {
        now_ms += 10;
        if (pcm_pos < pcm_n) {
            size_t k = pcm_n - pcm_pos < 160 ? pcm_n - pcm_pos : 160;
            hx_audio_feed(&aud, pcm + pcm_pos, k);
            pcm_pos += k;
        } else {
            static const int16_t silence[160];
            hx_audio_feed(&aud, silence, 160);
        }
        if (now_ms % 50 == 0) hx_app_tick(&app, now_ms);
        if (img && now_ms >= next_frame) {
            hx_app_tick(&app, now_ms);
            camera_frame();
            next_frame = now_ms + 1000 / (fps ? fps : 1);
        }
    }
    hx_app_tick(&app, now_ms);
}

static void json_str(const char *k, const char *v, int comma)
{
    printf("%s\"%s\":", comma ? "," : "", k);
    if (v) printf("\"%s\"", v); else printf("null");
}

static int card_check(const hx_ops *o)
{
    unsigned i;
    if (o->dropped) return 0;
    for (i = 0; i < o->n; ++i) {
        const hx_op *p = &o->op[i];
        if (p->x < 0 || p->y < 0 || p->x + p->w > HX_SCREEN_W || p->y + p->h > HX_SCREEN_H) return 0;
    }
    return 1;
}

static void view(void)
{
    hx_view v;
    hx_ops ops;
    hx_app_view(&app, &v, true, NULL);
    hx_card_layout(&v, &ops);
    printf("@view {");
    json_str("state", v.state, 0);
    printf(",\"color\":%d", v.color);
    json_str("subline", hx_card_subline_key(&v), 1);
    json_str("key_banner", v.key_banner, 1);
    json_str("spoken", v.spoken, 1);
    json_str("presence", ho_presence_name(ho_presence_now(&app.core)), 1);
    printf(",\"claimed\":%s,\"hold\":%s,\"desk_zone\":%d,\"desk_status\":%d,\"notice_s\":%ld,\"lease_s\":%ld",
           v.claimed ? "true" : "false", v.local_hold ? "true" : "false", v.desk_zone, v.desk_status,
           (long)v.notice_remaining_s, (long)v.lease_remaining_s);
    printf(",\"ops\":%u,\"dropped\":%u,\"card_ok\":%s", ops.n, ops.dropped, card_check(&ops) ? "true" : "false");
    printf(",\"vision\":{\"calibrated\":%s,\"valid\":%s,\"person\":%s,\"mask_pct\":%.1f,\"global\":%s,\"has_desk\":%s,\"desk\":[%ld,%ld,%ld]}}\n",
           app.vision.ref_valid ? "true" : "false", app.last.valid ? "true" : "false", app.last.person ? "true" : "false",
           app.last.mask_pct, app.last.global_change ? "true" : "false", app.last.has_desk ? "true" : "false",
           (long)app.last.desk[0], (long)app.last.desk[1], (long)app.last.desk[2]);
    fflush(stdout);
}

static void svg(const char *path)
{
    hx_view v;
    hx_ops o;
    unsigned i;
    FILE *f = fopen(path, "w");
    if (!f) { printf("@error cannot write %s\n", path); return; }
    hx_app_view(&app, &v, true, NULL);
    hx_card_layout(&v, &o);
    fprintf(f, "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"640\" height=\"480\" viewBox=\"0 0 320 240\">\n");
    for (i = 0; i < o.n; ++i) {
        const hx_op *p = &o.op[i];
        unsigned c = p->kind == HX_OP_RECT ? p->fg : p->bg;
        unsigned r = ((c >> 11) & 31) * 255 / 31, g = ((c >> 5) & 63) * 255 / 63, b = (c & 31) * 255 / 31;
        fprintf(f, "<rect x=\"%d\" y=\"%d\" width=\"%d\" height=\"%d\" fill=\"#%02x%02x%02x\"/>\n", p->x, p->y, p->w, p->h, r, g, b);
        if (p->kind == HX_OP_TEXT) {
            const char *s;
            c = p->fg;
            r = ((c >> 11) & 31) * 255 / 31; g = ((c >> 5) & 63) * 255 / 63; b = (c & 31) * 255 / 31;
            fprintf(f, "<text x=\"%d\" y=\"%d\" font-family=\"monospace\" font-size=\"%d\" textLength=\"%d\" fill=\"#%02x%02x%02x\">",
                    p->x, p->y + 7 * p->size, 8 * p->size, p->w - p->size, r, g, b);
            for (s = p->text; *s; ++s) {
                if (*s == '<') fputs("&lt;", f); else if (*s == '&') fputs("&amp;", f); else if (*s == '>') fputs("&gt;", f); else fputc(*s, f);
            }
            fputs("</text>\n", f);
        }
    }
    fputs("</svg>\n", f);
    fclose(f);
    printf("@svg %s ops=%u\n", path, o.n);
    fflush(stdout);
}

int main(void)
{
    static char line[4096];
    if (hx_audio_init(&aud, on_key, NULL) != 0) { puts("@error audio init"); return 1; }
    while (fgets(line, sizeof line, stdin)) {
        size_t n = strlen(line);
        while (n && (line[n - 1] == '\n' || line[n - 1] == '\r')) line[--n] = 0;
        if (!n) continue;
        if (line[0] != '@') {
            if (started) hx_app_line(&app, line, n);
            continue;
        }
        if (!strncmp(line, "@start", 6)) {
            uint8_t key[64];
            size_t kl = 0;
            const char *hex = line + 6;
            while (*hex == ' ') ++hex;
            while (hex[0] && hex[1] && kl < sizeof key) {
                unsigned b;
                if (sscanf(hex, "%2x", &b) != 1) break;
                key[kl++] = (uint8_t)b;
                hex += 2;
            }
            hx_app_init(&app, now_ms, kl ? key : NULL, kl, out, NULL);
            started = 1;
            next_frame = now_ms;
        } else if (!strncmp(line, "@img ", 5)) {
            int r = read_pgm(line + 5);
            if (r) printf("@error pgm %d %s\n", r, line + 5);
        } else if (!strcmp(line, "@noimg")) {
            free(img); img = NULL;
        } else if (!strncmp(line, "@noise ", 7)) {
            noise_amp = atoi(line + 7);
        } else if (!strncmp(line, "@fps ", 5)) {
            fps = (unsigned)atoi(line + 5);
        } else if (!strncmp(line, "@pcm ", 5)) {
            int r = read_wav(line + 5);
            if (r) printf("@error wav %d %s\n", r, line + 5);
        } else if (!strncmp(line, "@run ", 5)) {
            run(atol(line + 5));
        } else if (!strncmp(line, "@btn ", 5)) {
            int b = atoi(line + 5);
            const char *sp = strchr(line + 5, ' ');
            hx_app_button(&app, b, true);
            run(sp ? atol(sp + 1) : 100);
            hx_app_button(&app, b, false);
        } else if (!strncmp(line, "@pot ", 5)) {
            hx_app_pot(&app, atof(line + 5));
        } else if (!strcmp(line, "@view")) {
            view();
        } else if (!strncmp(line, "@svg ", 5)) {
            svg(line + 5);
        } else if (!strcmp(line, "@diag")) {
            char b[512];
            hx_app_diag(&app, b, sizeof b);
            printf("@%s\n", b);
        } else if (!strncmp(line, "@echo", 5)) {
            printf("%s
", line);
        } else if (!strcmp(line, "@quit")) {
            break;
        } else {
            printf("@error unknown %s\n", line);
        }
        fflush(stdout);
    }
    free(img);
    free(pcm);
    return 0;
}
