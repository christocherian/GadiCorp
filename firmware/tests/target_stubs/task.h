#ifndef STUB_TASK_H
#define STUB_TASK_H
#include "FreeRTOS.h"
#define taskSCHEDULER_RUNNING 2
TickType_t xTaskGetTickCount(void); void vTaskDelay(TickType_t t); BaseType_t xTaskGetSchedulerState(void);
TaskHandle_t xTaskCreateStatic(void (*f)(void *), const char *n, uint32_t depth, void *arg, UBaseType_t prio, StackType_t *stack, StaticTask_t *tcb);
#endif
