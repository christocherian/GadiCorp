/* ho_pdm.h - PDM mic capture for the Sound Key (board only).
 *
 * Contract (CONTRACTS §11.4/§12.2): ONE active mic channel, PDM mic 1, 16 kHz mono int16, an ISR that
 * only copies FIFO samples into a ring buffer, a LOW-PRIORITY task that hands 320-sample (20 ms)
 * blocks to ho_audio_feed(), and the decoder muted while the board's own clip plays (+300 ms).
 *
 * HO_AUDIO_PDM=0 (default): stub. ho_pdm_start() returns false, the audio task is not created and
 *   the policy never hears a key (inject_key and the phone tap still work, labelled).
 * HO_AUDIO_PDM=1: implementation modelled line by line on Infineon's mtb-example-psoc-edge-pdm-pcm
 *   v2.2.0 (BSP symbols CYBSP_PDM_config, channel_2_config/channel_3_config, CYBSP_PDM_CHANNEL_3_IRQ,
 *   Cy_PDM_PCM_* PDL calls), moved from CM33_NS to CM55. NOT COMPILED OR RUN ON HARDWARE YET.
 *   TODO(lab, Slot 1): compile it; confirm which channel is mic 1 (the probe prints both levels:
 *   rms_l = channel 2, rms_r = channel 3); set HO_PDM_MIC; confirm 16 kHz (tone index steady in the
 *   probe lines while one chime tone plays); if the IRQ number differs on CM55, set HO_PDM_IRQ.
 */
#ifndef HO_PDM_H
#define HO_PDM_H
#include <stdbool.h>
#include <stdint.h>

#ifndef HO_PDM_MIC
#define HO_PDM_MIC 0 /* 0 = left / channel 2 (likely mic 1), 1 = right / channel 3. Confirm in Slot 1. */
#endif
#define HO_PDM_BLOCK 320u   /* samples per decoder hop (20 ms at 16 kHz) */
#define HO_PDM_BLOCKS 8u    /* ring: 160 ms of slack for the low-priority task */

bool ho_pdm_start(void);                 /* init + activate; false = stub / failure */
/* Copies the next complete 20 ms block of the selected mic; false if none is ready. */
bool ho_pdm_read_block(int16_t out[HO_PDM_BLOCK]);
/* Per-channel RMS over the blocks since the last call (probe diagnostics), and overruns so far. */
void ho_pdm_levels(uint32_t *rms_left, uint32_t *rms_right, uint32_t *overruns);
#endif
