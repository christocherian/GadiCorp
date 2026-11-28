#ifndef STUB_FREERTOS_H
#define STUB_FREERTOS_H
#include <stdint.h>
typedef uint32_t TickType_t; typedef uint32_t StackType_t; typedef long BaseType_t; typedef unsigned long UBaseType_t;
typedef struct { int dummy[32]; } StaticTask_t; typedef struct { int dummy[32]; } StaticQueue_t; typedef StaticQueue_t StaticSemaphore_t;
typedef void *TaskHandle_t; typedef void *QueueHandle_t; typedef void *SemaphoreHandle_t;
#define configTICK_RATE_HZ ((TickType_t)1000)
#define configMAX_PRIORITIES 7
#define tskIDLE_PRIORITY 0u
#define pdMS_TO_TICKS(x) ((TickType_t)(x))
#define pdPASS 1
#define portMAX_DELAY 0xffffffffu
#endif
