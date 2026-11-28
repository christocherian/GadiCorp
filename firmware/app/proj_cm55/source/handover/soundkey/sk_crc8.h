/* sk_crc8.h - CRC-8 poly 0x07, init 0x00, no reflection, no xorout (CRC-8/SMBUS, check = 0xF4).
 * Sound Key payload = [tag:4][code:20][crc8:8]; the CRC covers the first 24 bits (big-endian). */
#ifndef SK_CRC8_H
#define SK_CRC8_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

uint8_t sk_crc8(const uint8_t *data, size_t len);
uint8_t sk_payload_crc(uint32_t first24);   /* CRC of the 24-bit value as 3 big-endian bytes */
int sk_payload_crc_ok(uint32_t payload);    /* 1 if payload[7:0] == crc(payload[31:8]) */

#ifdef __cplusplus
}
#endif
#endif /* SK_CRC8_H */
