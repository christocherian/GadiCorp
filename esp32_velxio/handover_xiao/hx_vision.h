/* hx_vision.h - camera presence + desk-zone adapter for the XIAO ESP32-S3 Sense target.
 *
 * THIS IS A HEURISTIC, NOT THE NPU. The E84 board runs a person-segmentation network on its
 * Ethos-U55; this target has no NPU, so presence here is a simple change detector against an
 * EMPTY-ROOM REFERENCE. Every diagnostic line says "algorithm":"heuristic".
 *
 * Algorithm (portable C99, no malloc, no libm, ~10 KB RAM):
 *  1. The grayscale frame (any size >= 40x30, e.g. QQVGA 160x120) is reduced to a 40x30 grid of
 *     cell means.
 *  2. Reference: the mean of the first HX_CALIB_FRAMES valid frames after boot (the camera must
 *     see the empty room then), re-captured by hx_vision_recalibrate() (BTN2 long press) and
 *     refreshed when the director's capture_baseline (human-confirmed clean + empty) succeeds.
 *  3. Exposure compensation: gain = median over cells of reference/current (robust to a person
 *     covering < 50 % of the view).
 *  4. A cell is "changed" when |gain*current - reference| > cell_thr luma levels.
 *  5. Global change (camera moved / lights): > global_pct % of all cells changed, the gain is
 *     outside 0.5..2.0, or the frame matches the reference clearly better (SAD < 55 %) when
 *     shifted by 2..6 cells than in place (the camera was turned). Such a frame is reported as "no valid inference" (presence unknown for
 *     that frame) and flags global_change for the desk check (baseline loss in the core).
 *  6. Presence: the largest 4-connected blob of changed cells OUTSIDE the desk zones. mask_pct =
 *     blob cells / all 1200 cells * 100 (the analogue of the NPU mask area); a blob smaller than
 *     min_blob cells counts as 0 (noise). The policy core applies p_on/p_off and the 3-of-5 /
 *     5-frames-over-3-s rules to mask_pct (CONTRACTS §12.7).
 *  7. Desk zones (window, center, door): per-zone signature = 4*mean luma + 2*mean horizontal
 *     gradient, gain compensated, computed only on frames without a person blob (person pixels
 *     excluded = the desk diff is suspended while someone is in view). The signature is anchored:
 *     a new raw value within desk_jump of a known anchor snaps to that anchor exactly, so camera
 *     noise never changes it and returning to an earlier scene returns the identical value. The
 *     core compares the signature with its human-confirmed baseline (2-frame debounce).
 */
#ifndef HX_VISION_H
#define HX_VISION_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define HX_GRID_W 40u
#define HX_GRID_H 30u
#define HX_CELLS (HX_GRID_W * HX_GRID_H)
#define HX_ZONES_N 3u
#define HX_ANCHORS 6u

#ifndef HX_CALIB_FRAMES
#define HX_CALIB_FRAMES 6u
#endif
#ifndef HX_CELL_THR
#define HX_CELL_THR 28u      /* luma levels (0..255) */
#endif
#ifndef HX_MIN_BLOB
#define HX_MIN_BLOB 12u      /* cells (1 % of the frame) */
#endif
#ifndef HX_DESK_JUMP
#define HX_DESK_JUMP 40      /* signature units (4 per luma level) */
#endif
#ifndef HX_GLOBAL_PCT
#define HX_GLOBAL_PCT 60u
#endif

/* A rectangle in grid cells: x0 <= x < x1, y0 <= y < y1. */
typedef struct { uint8_t x0, y0, x1, y1; } hx_cellrect;

typedef struct {
    bool valid;            /* a usable inference (false while calibrating / no frame / global change) */
    bool calibrating;
    bool person;           /* largest blob >= min_blob */
    double mask_pct;       /* largest blob, % of the whole frame (0 when below min_blob) */
    bool global_change;
    bool has_desk;         /* desk signatures computed on this frame */
    int32_t desk[HX_ZONES_N];
    uint16_t changed_cells, blob_cells;
    uint16_t gain_q6;      /* gain * 64 */
} hx_vision_result;

typedef struct {
    /* configuration (hx_vision_init fills the defaults; adjust before the first frame) */
    hx_cellrect zone[HX_ZONES_N];   /* window, center, door */
    uint8_t cell_thr;
    uint16_t min_blob;
    int32_t desk_jump;
    uint8_t global_pct;
    uint8_t calib_frames;
    /* state */
    uint8_t ref[HX_CELLS];
    bool ref_valid;
    uint16_t calib_acc[HX_CELLS];
    uint8_t calib_n;
    uint32_t calibrations;          /* how many references were captured (diagnostics) */
    int32_t anchor[HX_ZONES_N][HX_ANCHORS];
    uint8_t nanchor[HX_ZONES_N];
    uint8_t next_anchor[HX_ZONES_N];
    bool pinned[HX_ZONES_N];        /* anchor[z][0] is the value at the last baseline capture */
    int32_t sig[HX_ZONES_N];
    bool sig_set;
    /* scratch */
    uint8_t cur[HX_CELLS];
    uint8_t mark[HX_CELLS];
    uint16_t stack[HX_CELLS];
    hx_vision_result last;
} hx_vision;

void hx_vision_init(hx_vision *v);
void hx_vision_recalibrate(hx_vision *v);            /* capture a new empty-room reference */
void hx_vision_set_reference_from_last(hx_vision *v); /* the last processed frame becomes the reference */
void hx_vision_pin_desk(hx_vision *v);                /* the current desk signatures = protected anchors */
/* Process one grayscale frame (8-bit luma, row stride in bytes). */
void hx_vision_process(hx_vision *v, const uint8_t *gray, unsigned w, unsigned h, unsigned stride,
                       hx_vision_result *out);
/* Reduce an RGB565 frame (big- or little-endian pixels) to 8-bit luma in place-free output. */
void hx_rgb565_to_gray(const uint8_t *rgb565, unsigned w, unsigned h, int big_endian, uint8_t *gray);
/* 1 if the RGB565 buffer looks big-endian (byte-swapped data makes the luma image much noisier). */
int hx_rgb565_guess_big_endian(const uint8_t *rgb565, unsigned w, unsigned h);

#ifdef __cplusplus
}
#endif
#endif /* HX_VISION_H */
