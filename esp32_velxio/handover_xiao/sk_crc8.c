/* sk_crc8.c - CRC-8/SMBUS (poly 0x07, init 0x00). C99, no malloc. */
#include "sk_crc8.h"

uint8_t sk_crc8(const uint8_t *data, size_t len)
{
    uint8_t crc = 0;
    size_t i;
    unsigned b;
    for (i = 0; i < len; i++) {
        crc ^= data[i];
        for (b = 0; b < 8; b++) {
            crc = (crc & 0x80u) ? (uint8_t)((crc << 1) ^ 0x07u) : (uint8_t)(crc << 1);
        }
    }
    return crc;
}

uint8_t sk_payload_crc(uint32_t first24)
{
    uint8_t b[3];
    b[0] = (uint8_t)(first24 >> 16);
    b[1] = (uint8_t)(first24 >> 8);
    b[2] = (uint8_t)first24;
    return sk_crc8(b, 3);
}

int sk_payload_crc_ok(uint32_t payload)
{
    return sk_payload_crc(payload >> 8) == (uint8_t)(payload & 0xFFu);
}
