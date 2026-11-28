#ifndef STUB_QUEUE_H
#define STUB_QUEUE_H
#include "FreeRTOS.h"
QueueHandle_t xQueueCreateStatic(UBaseType_t n, UBaseType_t sz, uint8_t *buf, StaticQueue_t *q);
BaseType_t xQueueSend(QueueHandle_t q, const void *item, TickType_t t); BaseType_t xQueueReceive(QueueHandle_t q, void *item, TickType_t t);
#endif
