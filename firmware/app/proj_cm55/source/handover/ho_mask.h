#ifndef HO_MASK_H
#define HO_MASK_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
bool ho_mask_measure(const uint8_t *data,size_t bytes,unsigned width,unsigned height,
                     unsigned stride,unsigned minimum_pixels,bool *person,float *pct);
#endif
