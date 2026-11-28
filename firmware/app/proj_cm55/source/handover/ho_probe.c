/* ho_probe.c - Slot-1 probe line formatting. C99, snprintf with integers only (no %f: newlib-nano). */
#include "ho_probe.h"

#include <stdio.h>

static size_t fin(int n, size_t cap) { return (n < 0 || (size_t)n >= cap) ? 0 : (size_t)n; }

size_t ho_probe_frame(char *b, size_t cap, uint32_t frame_id, uint32_t infer_ms, bool mask_ok, uint32_t mask_tenths,
                      bool person, const int32_t desk[3], int32_t luma, bool global_change, bool validated) {
    return fin(snprintf(b, cap,
                        "#P {\"p\":\"frame\",\"frame_id\":%lu,\"infer_ms\":%lu,\"mask_ok\":%u,\"mask_pct\":%lu.%lu,"
                        "\"person\":%u,\"desk\":[%ld,%ld,%ld],\"luma\":%ld,\"global\":%u,\"validated\":%u}",
                        (unsigned long)frame_id, (unsigned long)infer_ms, (unsigned)mask_ok,
                        (unsigned long)(mask_tenths / 10u), (unsigned long)(mask_tenths % 10u), (unsigned)person,
                        (long)desk[0], (long)desk[1], (long)desk[2], (long)luma, (unsigned)global_change,
                        (unsigned)validated),
               cap);
}
size_t ho_probe_tone(char *b, size_t cap, uint32_t hop, const float e[9], unsigned top, uint32_t rms, uint32_t peak,
                     uint32_t rms_l, uint32_t rms_r, uint32_t overruns) {
    unsigned v[9], k;
    for (k = 0; k < 9; ++k) {
        float x = e[k] * 100.0f + 0.5f;
        v[k] = x < 0.0f ? 0u : x > 100.0f ? 100u : (unsigned)x;
    }
    return fin(snprintf(b, cap,
                        "#P {\"p\":\"tone\",\"hop\":%lu,\"top\":%u,\"e\":[%u,%u,%u,%u,%u,%u,%u,%u,%u],\"rms\":%lu,"
                        "\"peak\":%lu,\"rms_l\":%lu,\"rms_r\":%lu,\"ovr\":%lu}",
                        (unsigned long)hop, top, v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7], v[8],
                        (unsigned long)rms, (unsigned long)peak, (unsigned long)rms_l, (unsigned long)rms_r,
                        (unsigned long)overruns),
               cap);
}
size_t ho_probe_key(char *b, size_t cap, uint32_t payload, int pad) {
    return fin(snprintf(b, cap, "#P {\"p\":\"key\",\"payload\":\"0x%08lx\",\"pad\":%d}", (unsigned long)payload, pad), cap);
}
bool ho_probe_tone_due(const ho_audio *a, uint32_t hops) {
    float e[SK_NUM_TONES];
    unsigned top;
    (void)ho_audio_tones(a, e, &top);
    /* every 2nd hop (40 ms, 2 lines per 80 ms symbol) while a tone is present: ~25 lines/s, ~2.5 KB/s */
    return (e[top] >= 0.5f && (hops & 1u) == 0u) || hops % HO_PROBE_TONE_EVERY_HOPS == 0u;
}
