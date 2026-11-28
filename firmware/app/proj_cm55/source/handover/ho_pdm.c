/* ho_pdm.c - PDM mic 1 capture for the Sound Key. See ho_pdm.h for the contract and the lab TODOs.
 * HO_AUDIO_PDM=1 code is NOT VERIFIED ON HARDWARE (written against mtb-example-psoc-edge-pdm-pcm v2.2.0). */
#include "ho_pdm.h"
#include "ho_board.h"

#if HO_AUDIO_PDM
#include "cy_pdl.h"
#include "cybsp.h"
#include <string.h>

/* As in the official example: both BSP-configured channels run (2 = left, 3 = right), the RX-trigger
 * interrupt is registered on channel 3, the ISR drains both FIFOs symmetrically. We keep only mic 1. */
#define LEFT_CH_INDEX (2u)
#define RIGHT_CH_INDEX (3u)
#define HW_FIFO_SIZE (64u)
#define RX_FIFO_TRIG_LEVEL (HW_FIFO_SIZE / 2u)
#ifndef HO_PDM_IRQ
#define HO_PDM_IRQ CYBSP_PDM_CHANNEL_3_IRQ
#endif
#ifndef HO_PDM_ISR_PRIORITY
#define HO_PDM_ISR_PRIORITY (2u) /* the example's value; the ISR makes no RTOS call */
#endif
#ifndef HO_PDM_GAIN
#define HO_PDM_GAIN CY_PDM_PCM_SEL_GAIN_23DB /* the example's 20 dB setting maps to this step */
#endif

static int16_t ring[HO_PDM_BLOCKS][HO_PDM_BLOCK];
static volatile uint32_t wr_block, rd_block; /* free-running block counters (SPSC: ISR writes, task reads) */
static uint32_t fill;                         /* samples in ring[wr_block % N] (ISR only) */
static volatile uint32_t overruns;
static volatile uint64_t sq_l, sq_r;
static volatile uint32_t n_sq;

static void pdm_isr(void) {
    uint32_t status = Cy_PDM_PCM_Channel_GetInterruptStatusMasked(PDM0, RIGHT_CH_INDEX);
    if (CY_PDM_PCM_INTR_RX_TRIGGER & status) {
        uint32_t i;
        /* Exactly what the official ISR reads per interrupt: RX_FIFO_TRIG_LEVEL/2 left+right pairs (its
           loop advances its index twice per iteration). The trigger re-fires while the FIFO stays above
           the level, so nothing is lost. TODO(lab): if the probe shows overruns, read
           RX_FIFO_TRIG_LEVEL pairs instead (check channel_3_config's FIFO trigger level first). */
        for (i = 0; i < RX_FIFO_TRIG_LEVEL / 2u; ++i) {
            int16_t l = (int16_t)Cy_PDM_PCM_Channel_ReadFifo(PDM0, LEFT_CH_INDEX);
            int16_t r = (int16_t)Cy_PDM_PCM_Channel_ReadFifo(PDM0, RIGHT_CH_INDEX);
            sq_l += (uint64_t)((int32_t)l * l);
            sq_r += (uint64_t)((int32_t)r * r);
            ++n_sq;
            if (wr_block - rd_block >= HO_PDM_BLOCKS) { ++overruns; continue; } /* task too slow: drop */
            ring[wr_block % HO_PDM_BLOCKS][fill++] = HO_PDM_MIC ? r : l;
            if (fill == HO_PDM_BLOCK) {
                fill = 0;
                __DMB();
                wr_block = wr_block + 1u;
            }
        }
        Cy_PDM_PCM_Channel_ClearInterrupt(PDM0, RIGHT_CH_INDEX, CY_PDM_PCM_INTR_RX_TRIGGER);
    }
    if ((CY_PDM_PCM_INTR_RX_FIR_OVERFLOW | CY_PDM_PCM_INTR_RX_OVERFLOW | CY_PDM_PCM_INTR_RX_IF_OVERFLOW |
         CY_PDM_PCM_INTR_RX_UNDERFLOW) & status) {
        ++overruns;
        Cy_PDM_PCM_Channel_ClearInterrupt(PDM0, RIGHT_CH_INDEX, CY_PDM_PCM_INTR_MASK);
    }
}

bool ho_pdm_start(void) {
    static const cy_stc_sysint_t irq = {.intrSrc = (IRQn_Type)HO_PDM_IRQ, .intrPriority = HO_PDM_ISR_PRIORITY};
    if (CY_PDM_PCM_SUCCESS != Cy_PDM_PCM_Init(PDM0, &CYBSP_PDM_config)) return false;
    Cy_PDM_PCM_Channel_Enable(PDM0, LEFT_CH_INDEX);
    Cy_PDM_PCM_Channel_Enable(PDM0, RIGHT_CH_INDEX);
    Cy_PDM_PCM_Channel_Init(PDM0, &channel_2_config, (uint8_t)LEFT_CH_INDEX);
    Cy_PDM_PCM_Channel_Init(PDM0, &channel_3_config, (uint8_t)RIGHT_CH_INDEX);
    Cy_PDM_PCM_SetGain(PDM0, RIGHT_CH_INDEX, HO_PDM_GAIN);
    Cy_PDM_PCM_SetGain(PDM0, LEFT_CH_INDEX, HO_PDM_GAIN);
    Cy_PDM_PCM_Channel_ClearInterrupt(PDM0, RIGHT_CH_INDEX, CY_PDM_PCM_INTR_MASK);
    Cy_PDM_PCM_Channel_SetInterruptMask(PDM0, RIGHT_CH_INDEX, CY_PDM_PCM_INTR_MASK);
    if (CY_SYSINT_SUCCESS != Cy_SysInt_Init(&irq, &pdm_isr)) return false;
    NVIC_ClearPendingIRQ(irq.intrSrc);
    NVIC_EnableIRQ(irq.intrSrc);
    Cy_PDM_PCM_Activate_Channel(PDM0, LEFT_CH_INDEX);
    Cy_PDM_PCM_Activate_Channel(PDM0, RIGHT_CH_INDEX);
    return true;
}
bool ho_pdm_read_block(int16_t out[HO_PDM_BLOCK]) {
    if (rd_block == wr_block) return false;
    __DMB();
    memcpy(out, ring[rd_block % HO_PDM_BLOCKS], sizeof ring[0]);
    __DMB();
    rd_block = rd_block + 1u;
    return true;
}
static uint32_t isqrt(uint64_t x) {
    uint64_t r = 0, bit = (uint64_t)1 << 62;
    while (bit > x) bit >>= 2;
    while (bit) {
        if (x >= r + bit) { x -= r + bit; r = (r >> 1) + bit; }
        else r >>= 1;
        bit >>= 2;
    }
    return (uint32_t)r;
}
void ho_pdm_levels(uint32_t *rms_left, uint32_t *rms_right, uint32_t *ovr) {
    uint64_t l, r;
    uint32_t n;
    NVIC_DisableIRQ((IRQn_Type)HO_PDM_IRQ);
    l = sq_l; r = sq_r; n = n_sq;
    sq_l = 0; sq_r = 0; n_sq = 0;
    NVIC_EnableIRQ((IRQn_Type)HO_PDM_IRQ);
    *rms_left = n ? isqrt(l / n) : 0;
    *rms_right = n ? isqrt(r / n) : 0;
    *ovr = overruns;
}
#else /* HO_AUDIO_PDM == 0: the stub (no mic on this image) */
/* TODO(lab): build with HO_AUDIO_PDM=1 after Slot 1 confirms the PDM block runs on CM55 (see ho_pdm.h). */
bool ho_pdm_start(void) { return false; }
bool ho_pdm_read_block(int16_t out[HO_PDM_BLOCK]) { (void)out; return false; }
void ho_pdm_levels(uint32_t *rms_left, uint32_t *rms_right, uint32_t *ovr) {
    *rms_left = 0;
    *rms_right = 0;
    *ovr = 0;
}
#endif
