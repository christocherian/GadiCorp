/* ho_probe.h - Slot-1 probe line formatting (portable; used by ho_board.c when HO_PROBE=1 and by the
 * host test that replays the labtest WAV through the same decoder + formatter).
 * Lines are protocol diagnostics: "#P " + one JSON object (the bridge never forwards '#' lines). */
#ifndef HO_PROBE_H
#define HO_PROBE_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "ho_audio.h"

#define HO_PROBE_LINE 192u
#define HO_PROBE_TONE_EVERY_HOPS 50u /* a tone line at least once per second (50 x 20 ms) */

/* {"p":"frame",...}: one completed camera inference as the adapters measured it */
size_t ho_probe_frame(char *b, size_t cap, uint32_t frame_id, uint32_t infer_ms, bool mask_ok, uint32_t mask_tenths,
                      bool person, const int32_t desk[3], int32_t luma, bool global_change, bool validated);
/* {"p":"tone",...}: last hop's 9 normalised tone energies (x100), top tone, PCM level, both PDM channels */
size_t ho_probe_tone(char *b, size_t cap, uint32_t hop, const float e[9], unsigned top, uint32_t rms, uint32_t peak,
                     uint32_t rms_l, uint32_t rms_r, uint32_t overruns);
/* {"p":"key",...}: a decoded (or garbled) payload as handed to the policy */
size_t ho_probe_key(char *b, size_t cap, uint32_t payload, int pad);
/* print a tone line now? (while a tone is present, else once per HO_PROBE_TONE_EVERY_HOPS) */
bool ho_probe_tone_due(const ho_audio *a, uint32_t hops);
#endif
