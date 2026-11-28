#ifndef STUB_CY_PDL_H
#define STUB_CY_PDL_H
#include "cybsp.h"
typedef struct { int dummy; } cy_stc_pdm_pcm_config_v2_t; typedef struct { int dummy; } cy_stc_pdm_pcm_channel_config_t;
typedef struct { IRQn_Type intrSrc; uint32_t intrPriority; } cy_stc_sysint_t;
extern PDM_Type *PDM0;
extern const cy_stc_pdm_pcm_config_v2_t CYBSP_PDM_config;
extern const cy_stc_pdm_pcm_channel_config_t channel_2_config, channel_3_config;
#define CYBSP_PDM_CHANNEL_3_IRQ 99
#define CY_PDM_PCM_SUCCESS 0
#define CY_SYSINT_SUCCESS 0
#define CY_PDM_PCM_SEL_GAIN_23DB 23
#define CY_PDM_PCM_INTR_RX_TRIGGER 1u
#define CY_PDM_PCM_INTR_RX_FIR_OVERFLOW 2u
#define CY_PDM_PCM_INTR_RX_OVERFLOW 4u
#define CY_PDM_PCM_INTR_RX_IF_OVERFLOW 8u
#define CY_PDM_PCM_INTR_RX_UNDERFLOW 16u
#define CY_PDM_PCM_INTR_MASK 31u
int Cy_PDM_PCM_Init(PDM_Type *b, const cy_stc_pdm_pcm_config_v2_t *c);
void Cy_PDM_PCM_Channel_Enable(PDM_Type *b, uint8_t ch);
int Cy_PDM_PCM_Channel_Init(PDM_Type *b, const cy_stc_pdm_pcm_channel_config_t *c, uint8_t ch);
void Cy_PDM_PCM_SetGain(PDM_Type *b, uint8_t ch, int g);
void Cy_PDM_PCM_Channel_ClearInterrupt(PDM_Type *b, uint8_t ch, uint32_t m);
void Cy_PDM_PCM_Channel_SetInterruptMask(PDM_Type *b, uint8_t ch, uint32_t m);
uint32_t Cy_PDM_PCM_Channel_GetInterruptStatusMasked(PDM_Type *b, uint8_t ch);
int32_t Cy_PDM_PCM_Channel_ReadFifo(PDM_Type *b, uint8_t ch);
void Cy_PDM_PCM_Activate_Channel(PDM_Type *b, uint8_t ch);
int Cy_SysInt_Init(const cy_stc_sysint_t *c, void (*isr)(void));
#endif
