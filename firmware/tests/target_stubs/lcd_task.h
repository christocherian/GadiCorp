#ifndef STUB_LCD_TASK_H
#define STUB_LCD_TASK_H
#include <stdint.h>
typedef struct { int32_t width, height, stride, format; void *memory; uint32_t address; } vg_lite_buffer_t;
extern vg_lite_buffer_t mask_buffer;
int vg_lite_finish(void);
#endif
