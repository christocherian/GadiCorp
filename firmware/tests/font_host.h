/* Replaces only the CMSIS pixel primitive for native renderer tests. */
#ifndef HO_FONT_HOST_H
#define HO_FONT_HOST_H
#include <stdint.h>
void draw_image_pixel(uint16_t *,uint16_t,uint16_t,uint16_t,uint16_t,uint16_t,uint16_t,uint16_t);
#endif
