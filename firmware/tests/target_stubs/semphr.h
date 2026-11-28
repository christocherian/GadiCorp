#ifndef STUB_SEMPHR_H
#define STUB_SEMPHR_H
#include "FreeRTOS.h"
SemaphoreHandle_t xSemaphoreCreateMutexStatic(StaticSemaphore_t *s); BaseType_t xSemaphoreTake(SemaphoreHandle_t s, TickType_t t); BaseType_t xSemaphoreGive(SemaphoreHandle_t s);
#endif
