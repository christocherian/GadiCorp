#ifndef STUB_CYBSP_H
#define STUB_CYBSP_H
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
typedef int IRQn_Type;
typedef struct { int dummy; } CySCB_Type; typedef struct { int dummy; } GPIO_PRT_Type; typedef struct { int dummy; } PDM_Type;
extern CySCB_Type *CYBSP_DEBUG_UART_HW;
extern GPIO_PRT_Type *CYBSP_USER_BTN1_PORT, *CYBSP_USER_BTN2_PORT;
#define CYBSP_USER_BTN1_PIN 3u
#define CYBSP_USER_BTN2_PIN 7u
#define CY_GPIO_DM_PULLUP 2u
#define HSIOM_SEL_GPIO 0u
#define CY_GPIO_INTR_DISABLE 0u
uint32_t Cy_SCB_UART_PutArray(CySCB_Type *b, void *d, uint32_t n);
uint32_t Cy_SCB_UART_GetNumInRxFifo(CySCB_Type *b);
uint32_t Cy_SCB_UART_Get(CySCB_Type *b);
void Cy_SCB_UART_ClearRxFifo(CySCB_Type *b);
int Cy_GPIO_Pin_FastInit(GPIO_PRT_Type *p, uint32_t pin, uint32_t dm, uint32_t v, uint32_t hs);
void Cy_GPIO_SetInterruptEdge(GPIO_PRT_Type *p, uint32_t pin, uint32_t e);
void Cy_GPIO_ClearInterrupt(GPIO_PRT_Type *p, uint32_t pin);
uint32_t Cy_GPIO_Read(GPIO_PRT_Type *p, uint32_t pin);
uint32_t __get_IPSR(void);
void __DMB(void);
void SCB_CleanInvalidateDCache_by_Addr(void *a, int32_t n);
void SCB_InvalidateDCache_by_Addr(void *a, int32_t n);
void NVIC_EnableIRQ(IRQn_Type i); void NVIC_DisableIRQ(IRQn_Type i); void NVIC_ClearPendingIRQ(IRQn_Type i);
#endif
