/* hx_vision.c - presence heuristic + desk-zone signatures (see hx_vision.h). C99, no malloc. */
#include "hx_vision.h"

#include <string.h>

static int in_rect(const hx_cellrect *r, unsigned x, unsigned y)
{
    return x >= r->x0 && x < r->x1 && y >= r->y0 && y < r->y1;
}

static int in_desk(const hx_vision *v, unsigned x, unsigned y)
{
    unsigned z;
    for (z = 0; z < HX_ZONES_N; ++z) {
        if (in_rect(&v->zone[z], x, y)) return 1;
    }
    return 0;
}

void hx_vision_init(hx_vision *v)
{
    memset(v, 0, sizeof *v);
    /* Desks along the bottom quarter of the view (rows 22..29 of 30), left to right:
     * window, center, door. The rest of the view is the person zone. */
    v->zone[0].x0 = 1;  v->zone[0].x1 = 13; v->zone[0].y0 = 22; v->zone[0].y1 = 30;
    v->zone[1].x0 = 14; v->zone[1].x1 = 26; v->zone[1].y0 = 22; v->zone[1].y1 = 30;
    v->zone[2].x0 = 27; v->zone[2].x1 = 39; v->zone[2].y0 = 22; v->zone[2].y1 = 30;
    v->cell_thr = HX_CELL_THR;
    v->min_blob = HX_MIN_BLOB;
    v->desk_jump = HX_DESK_JUMP;
    v->global_pct = HX_GLOBAL_PCT;
    v->calib_frames = HX_CALIB_FRAMES;
}

void hx_vision_recalibrate(hx_vision *v)
{
    v->ref_valid = false;
    v->calib_n = 0;
    memset(v->calib_acc, 0, sizeof v->calib_acc);
    memset(v->nanchor, 0, sizeof v->nanchor);
    memset(v->next_anchor, 0, sizeof v->next_anchor);
    memset(v->pinned, 0, sizeof v->pinned);
    v->sig_set = false;
}

void hx_vision_set_reference_from_last(hx_vision *v)
{
    memcpy(v->ref, v->cur, sizeof v->ref);
    v->ref_valid = true;
    v->calib_n = 0;
    ++v->calibrations;
}

static void cells_from_gray(hx_vision *v, const uint8_t *g, unsigned w, unsigned h, unsigned stride)
{
    unsigned cx, cy, x, y;
    for (cy = 0; cy < HX_GRID_H; ++cy) {
        unsigned y0 = cy * h / HX_GRID_H, y1 = (cy + 1) * h / HX_GRID_H;
        if (y1 <= y0) y1 = y0 + 1;
        for (cx = 0; cx < HX_GRID_W; ++cx) {
            unsigned x0 = cx * w / HX_GRID_W, x1 = (cx + 1) * w / HX_GRID_W;
            uint32_t sum = 0, n = 0;
            if (x1 <= x0) x1 = x0 + 1;
            for (y = y0; y < y1; ++y) {
                const uint8_t *row = g + (size_t)y * stride;
                for (x = x0; x < x1; ++x) { sum += row[x]; ++n; }
            }
            v->cur[cy * HX_GRID_W + cx] = (uint8_t)(n ? (sum + n / 2) / n : 0);
        }
    }
}

/* gain*64 = median over cells of ref*64/cur (cells with cur == 0 use cur = 1). */
static uint16_t median_gain_q6(const hx_vision *v)
{
    uint16_t hist[256];
    unsigned i, acc = 0;
    memset(hist, 0, sizeof hist);
    for (i = 0; i < HX_CELLS; ++i) {
        unsigned c = v->cur[i] ? v->cur[i] : 1u;
        unsigned q = ((unsigned)v->ref[i] * 64u + c / 2) / c;
        if (q > 255u) q = 255u;
        ++hist[q];
    }
    for (i = 0; i < 256u; ++i) {
        acc += hist[i];
        if (acc * 2u >= HX_CELLS) return (uint16_t)(i ? i : 1u);
    }
    return 64u;
}

static int32_t scaled(uint8_t c, uint16_t gain_q6)
{
    int32_t s = ((int32_t)c * gain_q6 + 32) / 64;
    return s > 255 ? 255 : s;
}

/* Mean |gain*cur - ref| per cell with cur shifted by (dx, dy) cells, x16 (overlap only). */
static uint32_t shifted_sad16(const hx_vision *v, int dx, int dy, uint16_t gain_q6)
{
    int x, y;
    uint32_t sum = 0, n = 0;
    for (y = 0; y < (int)HX_GRID_H; ++y) {
        int ry = y + dy;
        if (ry < 0 || ry >= (int)HX_GRID_H) continue;
        for (x = 0; x < (int)HX_GRID_W; ++x) {
            int rx = x + dx, d;
            if (rx < 0 || rx >= (int)HX_GRID_W) continue;
            d = (int)scaled(v->cur[y * HX_GRID_W + x], gain_q6) - (int)v->ref[ry * HX_GRID_W + rx];
            sum += (uint32_t)(d < 0 ? -d : d);
            ++n;
        }
    }
    return n ? sum * 16u / n : 0xFFFFFFFFu;
}

/* Camera moved/turned: the frame matches the reference clearly better at some shift than in
 * place. A person walking in never makes a shifted match better. */
static int camera_moved(const hx_vision *v, uint16_t gain_q6)
{
    static const int8_t sh[][2] = {{-6,0},{-5,0},{-4,0},{-3,0},{-2,0},{2,0},{3,0},{4,0},{5,0},{6,0},
                                   {0,-4},{0,-3},{0,-2},{0,2},{0,3},{0,4}};
    uint32_t s0 = shifted_sad16(v, 0, 0, gain_q6), best = 0xFFFFFFFFu;
    unsigned i;
    if (s0 < 6u * 16u) return 0; /* nearly identical in place */
    for (i = 0; i < sizeof sh / sizeof sh[0]; ++i) {
        uint32_t s = shifted_sad16(v, sh[i][0], sh[i][1], gain_q6);
        if (s < best) best = s;
    }
    return best * 100u < s0 * 55u;
}

static unsigned largest_blob(hx_vision *v)
{
    /* mark: 1 = changed person-zone cell not yet visited, 0 = otherwise. */
    unsigned best = 0, i;
    for (i = 0; i < HX_CELLS; ++i) {
        unsigned n = 0, sp = 0;
        if (v->mark[i] != 1) continue;
        v->mark[i] = 2;
        v->stack[sp++] = (uint16_t)i;
        while (sp) {
            unsigned c = v->stack[--sp], x = c % HX_GRID_W, y = c / HX_GRID_W;
            ++n;
            if (x > 0 && v->mark[c - 1] == 1) { v->mark[c - 1] = 2; v->stack[sp++] = (uint16_t)(c - 1); }
            if (x + 1 < HX_GRID_W && v->mark[c + 1] == 1) { v->mark[c + 1] = 2; v->stack[sp++] = (uint16_t)(c + 1); }
            if (y > 0 && v->mark[c - HX_GRID_W] == 1) { v->mark[c - HX_GRID_W] = 2; v->stack[sp++] = (uint16_t)(c - HX_GRID_W); }
            if (y + 1 < HX_GRID_H && v->mark[c + HX_GRID_W] == 1) { v->mark[c + HX_GRID_W] = 2; v->stack[sp++] = (uint16_t)(c + HX_GRID_W); }
        }
        if (n > best) best = n;
    }
    return best;
}

static int32_t zone_raw(const hx_vision *v, unsigned z, uint16_t gain_q6)
{
    const hx_cellrect *r = &v->zone[z];
    int32_t sum = 0, grad = 0, n = 0, ng = 0;
    unsigned x, y;
    for (y = r->y0; y < r->y1; ++y) {
        for (x = r->x0; x < r->x1; ++x) {
            int32_t c = scaled(v->cur[y * HX_GRID_W + x], gain_q6);
            sum += c; ++n;
            if (x + 1 < r->x1) {
                int32_t d = c - scaled(v->cur[y * HX_GRID_W + x + 1], gain_q6);
                grad += d < 0 ? -d : d; ++ng;
            }
        }
    }
    if (!n) return 0;
    return (4 * sum + n / 2) / n + (ng ? (2 * grad + ng / 2) / ng : 0);
}

static int32_t anchored(hx_vision *v, unsigned z, int32_t raw)
{
    unsigned i, best = HX_ANCHORS;
    int32_t bestd = 0;
    for (i = 0; i < v->nanchor[z]; ++i) {
        int32_t d = raw - v->anchor[z][i];
        if (d < 0) d = -d;
        if (d <= v->desk_jump && (best == HX_ANCHORS || d < bestd)) { best = i; bestd = d; }
    }
    if (best != HX_ANCHORS) return v->anchor[z][best];
    /* a new scene: remember it (anchor 0 stays while pinned) */
    if (v->nanchor[z] < HX_ANCHORS) {
        v->anchor[z][v->nanchor[z]++] = raw;
    } else {
        unsigned first = v->pinned[z] ? 1u : 0u, slot = v->next_anchor[z];
        if (slot < first || slot >= HX_ANCHORS) slot = first;
        v->anchor[z][slot] = raw;
        v->next_anchor[z] = (uint8_t)(slot + 1 >= HX_ANCHORS ? first : slot + 1);
    }
    return raw;
}

void hx_vision_pin_desk(hx_vision *v)
{
    unsigned z;
    if (!v->sig_set) return;
    for (z = 0; z < HX_ZONES_N; ++z) {
        v->anchor[z][0] = v->sig[z];
        v->nanchor[z] = 1;
        v->next_anchor[z] = 1;
        v->pinned[z] = true;
    }
}

void hx_vision_process(hx_vision *v, const uint8_t *gray, unsigned w, unsigned h, unsigned stride,
                       hx_vision_result *out)
{
    unsigned i, x, y, changed = 0, blob;
    uint16_t gain;
    hx_vision_result r;
    memset(&r, 0, sizeof r);
    if (!gray || w < HX_GRID_W || h < HX_GRID_H || stride < w) {
        v->last = r;
        if (out) *out = r;
        return;
    }
    cells_from_gray(v, gray, w, h, stride);

    if (!v->ref_valid) {
        /* calibration: average the first frames (the empty room) */
        for (i = 0; i < HX_CELLS; ++i) v->calib_acc[i] = (uint16_t)(v->calib_acc[i] + v->cur[i]);
        if (++v->calib_n >= v->calib_frames) {
            for (i = 0; i < HX_CELLS; ++i)
                v->ref[i] = (uint8_t)((v->calib_acc[i] + v->calib_n / 2u) / v->calib_n);
            v->ref_valid = true;
            ++v->calibrations;
            v->calib_n = 0;
            memset(v->calib_acc, 0, sizeof v->calib_acc);
        }
        r.calibrating = true;
        v->last = r;
        if (out) *out = r;
        return;
    }

    gain = median_gain_q6(v);
    r.gain_q6 = gain;
    for (y = 0; y < HX_GRID_H; ++y) {
        for (x = 0; x < HX_GRID_W; ++x) {
            unsigned c = y * HX_GRID_W + x;
            int32_t d = scaled(v->cur[c], gain) - v->ref[c];
            int ch = (d < 0 ? -d : d) > (int32_t)v->cell_thr;
            changed += (unsigned)ch;
            v->mark[c] = (uint8_t)(ch && !in_desk(v, x, y) ? 1 : 0);
        }
    }
    r.changed_cells = (uint16_t)changed;
    r.global_change = changed * 100u > (unsigned)v->global_pct * HX_CELLS || gain < 32u || gain > 128u ||
                      camera_moved(v, gain);
    blob = largest_blob(v);
    r.blob_cells = (uint16_t)blob;
    if (r.global_change) {
        /* camera moved / lights: no valid presence inference from this frame */
        r.valid = false;
        v->last = r;
        if (out) *out = r;
        return;
    }
    r.valid = true;
    r.person = blob >= v->min_blob;
    r.mask_pct = r.person ? 100.0 * (double)blob / (double)HX_CELLS : 0.0;
    if (!r.person) {
        unsigned z;
        for (z = 0; z < HX_ZONES_N; ++z) v->sig[z] = anchored(v, z, zone_raw(v, z, gain));
        v->sig_set = true;
        r.has_desk = true;
        for (z = 0; z < HX_ZONES_N; ++z) r.desk[z] = v->sig[z];
    }
    v->last = r;
    if (out) *out = r;
}

void hx_rgb565_to_gray(const uint8_t *p, unsigned w, unsigned h, int big_endian, uint8_t *gray)
{
    size_t i, n = (size_t)w * h;
    for (i = 0; i < n; ++i) {
        unsigned v = big_endian ? ((unsigned)p[2 * i] << 8 | p[2 * i + 1]) : ((unsigned)p[2 * i + 1] << 8 | p[2 * i]);
        unsigned r = (v >> 11) & 31u, g = (v >> 5) & 63u, b = v & 31u;
        /* 8-bit channels, then BT.601 luma in fixed point */
        unsigned r8 = (r * 527u + 23u) >> 6, g8 = (g * 259u + 33u) >> 6, b8 = (b * 527u + 23u) >> 6;
        gray[i] = (uint8_t)((r8 * 77u + g8 * 150u + b8 * 29u + 128u) >> 8);
    }
}

static unsigned luma565(const uint8_t *p, int big_endian)
{
    unsigned v = big_endian ? ((unsigned)p[0] << 8 | p[1]) : ((unsigned)p[1] << 8 | p[0]);
    return ((v >> 11) & 31u) * 2u + ((v >> 5) & 63u) * 4u / 2u + (v & 31u);
}

int hx_rgb565_guess_big_endian(const uint8_t *p, unsigned w, unsigned h)
{
    uint32_t le = 0, be = 0;
    unsigned x, y;
    for (y = 0; y < h; y += 4) {
        for (x = 0; x + 1 < w; ++x) {
            const uint8_t *a = p + 2 * ((size_t)y * w + x);
            int d1 = (int)luma565(a, 0) - (int)luma565(a + 2, 0);
            int d2 = (int)luma565(a, 1) - (int)luma565(a + 2, 1);
            le += (uint32_t)(d1 < 0 ? -d1 : d1);
            be += (uint32_t)(d2 < 0 ? -d2 : d2);
        }
    }
    return be < le;
}
