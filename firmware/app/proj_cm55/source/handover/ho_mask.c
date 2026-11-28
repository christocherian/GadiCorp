#include "ho_mask.h"
bool ho_mask_measure(const uint8_t *data,size_t bytes,unsigned width,unsigned height,
                     unsigned stride,unsigned minimum_pixels,bool *person,float *pct) {
    unsigned x,y,n=0;
    if(!data || !person || !pct || !width || !height || width>320 || height>240 ||
       stride<width*4 || stride>4096 || bytes<(size_t)stride*height || !minimum_pixels) return false;
    for(y=0;y<height;++y) for(x=0;x<width;++x) {
        const uint8_t *p=data+(size_t)y*stride+x*4;
        if(p[0] || p[1] || p[2] || p[3]) ++n;
    }
    *person=n>=minimum_pixels; *pct=100.0f*(float)n/(float)(width*height);
    return true;
}
