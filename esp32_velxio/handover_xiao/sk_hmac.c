/* sk_hmac.c - HMAC-SHA256. C99, no malloc. */
#include "sk_hmac.h"

#include <string.h>

void sk_hmac_sha256_init(sk_hmac_ctx *ctx, const uint8_t *key, size_t keylen)
{
    uint8_t k[SK_SHA256_BLOCK];
    uint8_t pad[SK_SHA256_BLOCK];
    unsigned i;
    memset(k, 0, sizeof k);
    if (keylen > SK_SHA256_BLOCK) {
        sk_sha256(key, keylen, k);
    } else if (keylen) {
        memcpy(k, key, keylen);
    }
    for (i = 0; i < SK_SHA256_BLOCK; i++) {
        pad[i] = (uint8_t)(k[i] ^ 0x36u);
    }
    sk_sha256_init(&ctx->inner);
    sk_sha256_update(&ctx->inner, pad, sizeof pad);
    for (i = 0; i < SK_SHA256_BLOCK; i++) {
        pad[i] = (uint8_t)(k[i] ^ 0x5cu);
    }
    sk_sha256_init(&ctx->outer);
    sk_sha256_update(&ctx->outer, pad, sizeof pad);
    sk_secure_zero(k, sizeof k);
    sk_secure_zero(pad, sizeof pad);
}

void sk_hmac_sha256_update(sk_hmac_ctx *ctx, const void *data, size_t len)
{
    sk_sha256_update(&ctx->inner, data, len);
}

void sk_hmac_sha256_final(sk_hmac_ctx *ctx, uint8_t out[SK_SHA256_DIGEST])
{
    uint8_t ih[SK_SHA256_DIGEST];
    sk_sha256_final(&ctx->inner, ih);
    sk_sha256_update(&ctx->outer, ih, sizeof ih);
    sk_sha256_final(&ctx->outer, out);
    sk_secure_zero(ih, sizeof ih);
}

void sk_hmac_sha256(const uint8_t *key, size_t keylen, const void *msg, size_t msglen,
                    uint8_t out[SK_SHA256_DIGEST])
{
    sk_hmac_ctx ctx;
    sk_hmac_sha256_init(&ctx, key, keylen);
    sk_hmac_sha256_update(&ctx, msg, msglen);
    sk_hmac_sha256_final(&ctx, out);
    sk_secure_zero(&ctx, sizeof ctx);
}
