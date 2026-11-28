/* sk_sha256.h - portable SHA-256 (FIPS 180-4). C99, no malloc, no libc beyond string.h. */
#ifndef SK_SHA256_H
#define SK_SHA256_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define SK_SHA256_BLOCK 64u
#define SK_SHA256_DIGEST 32u

typedef struct {
    uint32_t h[8];
    uint64_t total;               /* bytes hashed so far */
    uint8_t buf[SK_SHA256_BLOCK];
    uint32_t nbuf;
} sk_sha256_ctx;

void sk_sha256_init(sk_sha256_ctx *ctx);
void sk_sha256_update(sk_sha256_ctx *ctx, const void *data, size_t len);
void sk_sha256_final(sk_sha256_ctx *ctx, uint8_t out[SK_SHA256_DIGEST]);
void sk_sha256(const void *data, size_t len, uint8_t out[SK_SHA256_DIGEST]);

/* Overwrite memory in a way the optimiser does not remove (key material). */
void sk_secure_zero(void *p, size_t n);

#ifdef __cplusplus
}
#endif
#endif /* SK_SHA256_H */
