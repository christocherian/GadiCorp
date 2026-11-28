/* sk_hmac.h - HMAC-SHA256 (RFC 2104 / RFC 4231). C99, no malloc.
 * The context can be copied by value after init/update to reuse a key (or key + prefix) midstate. */
#ifndef SK_HMAC_H
#define SK_HMAC_H

#include <stddef.h>
#include <stdint.h>

#include "sk_sha256.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    sk_sha256_ctx inner;
    sk_sha256_ctx outer;
} sk_hmac_ctx;

void sk_hmac_sha256_init(sk_hmac_ctx *ctx, const uint8_t *key, size_t keylen);
void sk_hmac_sha256_update(sk_hmac_ctx *ctx, const void *data, size_t len);
void sk_hmac_sha256_final(sk_hmac_ctx *ctx, uint8_t out[SK_SHA256_DIGEST]);
void sk_hmac_sha256(const uint8_t *key, size_t keylen, const void *msg, size_t msglen,
                    uint8_t out[SK_SHA256_DIGEST]);

#ifdef __cplusplus
}
#endif
#endif /* SK_HMAC_H */
