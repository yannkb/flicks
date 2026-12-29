#include "client.h"
#include <openssl/bn.h>
#include <openssl/ec.h>
#include <openssl/ecdsa.h>
#include <openssl/err.h>
#include <openssl/nid.h>
#include <openssl/sha.h>

EC_KEY *cl_secret_key(const uint8_t *secret, size_t len) {
    if (len != CL_KEY) return NULL;
    EC_KEY *key = EC_KEY_new_by_curve_name(NID_X9_62_prime256v1);
    BIGNUM *number = BN_bin2bn(secret, len, NULL);
    EC_POINT *point = key ? EC_POINT_new(EC_KEY_get0_group(key)) : NULL;
    // `set_private_key` refuses 0 and what isn't below the order.
    int ok = key && number && point && EC_KEY_set_private_key(key, number)
        && EC_POINT_mul(EC_KEY_get0_group(key), point, number, NULL, NULL, NULL) && EC_KEY_set_public_key(key, point);
    BN_clear_free(number);
    EC_POINT_free(point);
    if (!ok) {
        EC_KEY_free(key);
        key = NULL;
    }
    ERR_clear_error();
    return key;
}

EC_KEY *cl_public_key(const uint8_t *in, size_t len) {
    if (len != CL_POINT || (in[0] != 2 && in[0] != 3)) return NULL;
    EC_KEY *key = EC_KEY_new_by_curve_name(NID_X9_62_prime256v1);
    EC_POINT *point = key ? EC_POINT_new(EC_KEY_get0_group(key)) : NULL;
    if (!point || !EC_POINT_oct2point(EC_KEY_get0_group(key), point, in, len, NULL) || !EC_KEY_set_public_key(key, point)) {
        EC_KEY_free(key);
        key = NULL;
    }
    EC_POINT_free(point);
    ERR_clear_error();
    return key;
}

int32_t cl_key_public(const uint8_t *secret, size_t secret_len, uint8_t *out, size_t out_len) {
    EC_KEY *key = cl_secret_key(secret, secret_len);
    int ok = key && out_len == CL_POINT
        && EC_POINT_point2oct(EC_KEY_get0_group(key), EC_KEY_get0_public_key(key), POINT_CONVERSION_COMPRESSED, out, out_len, NULL) == CL_POINT;
    EC_KEY_free(key);
    return ok;
}

int32_t cl_point_ok(const uint8_t *point, size_t point_len) {
    EC_KEY *key = cl_public_key(point, point_len);
    EC_KEY_free(key);
    return key != NULL;
}

int32_t cl_sign(const uint8_t *secret, size_t secret_len, const uint8_t *message, size_t message_len, uint8_t *out, size_t out_len) {
    EC_KEY *key = cl_secret_key(secret, secret_len);
    uint8_t hash[SHA256_DIGEST_LENGTH];
    SHA256(message, message_len, hash);
    ECDSA_SIG *signature = key && out_len == CL_SIGNATURE ? ECDSA_do_sign(hash, sizeof hash, key) : NULL;
    int ok = signature && BN_bn2bin_padded(out, 32, ECDSA_SIG_get0_r(signature)) && BN_bn2bin_padded(out + 32, 32, ECDSA_SIG_get0_s(signature));
    ECDSA_SIG_free(signature);
    EC_KEY_free(key);
    ERR_clear_error();
    return ok;
}

int32_t cl_verify(const uint8_t *point, size_t point_len, const uint8_t *message, size_t message_len, const uint8_t *signature, size_t signature_len) {
    if (signature_len != CL_SIGNATURE) return 0;
    EC_KEY *key = cl_public_key(point, point_len);
    uint8_t hash[SHA256_DIGEST_LENGTH];
    SHA256(message, message_len, hash);
    ECDSA_SIG *parsed = ECDSA_SIG_new();
    BIGNUM *r = BN_bin2bn(signature, 32, NULL), *s = BN_bin2bn(signature + 32, 32, NULL);
    int ok = 0;
    if (key && parsed && r && s && ECDSA_SIG_set0(parsed, r, s)) {
        r = s = NULL;
        ok = ECDSA_do_verify(hash, sizeof hash, parsed, key) == 1;
    }
    BN_free(r);
    BN_free(s);
    ECDSA_SIG_free(parsed);
    EC_KEY_free(key);
    ERR_clear_error();
    return ok;
}
