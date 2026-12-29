/// TLS 1.3, P-256 and name lookup for `client`. Every call that takes a handle takes one that the matching `open` gave
/// and `close` hasn't ended. The TLS part never touches a socket: bytes go in with `feed` and come out with `drain`.
#pragma once
#include <stddef.h>
#include <stdint.h>

#define CL_KEY 32
#define CL_POINT 33
#define CL_SIGNATURE 64
#define CL_NONE (-1)
#define CL_FAILED (-2)
#define CL_ENDED (-3)

#include <openssl/base.h>

/// `NULL` when these aren't a key. The caller frees it.
EC_KEY *cl_secret_key(const uint8_t *secret, size_t len);
EC_KEY *cl_public_key(const uint8_t *point, size_t len);

/// The compressed public key of `secret`. 0 when `secret` isn't a P-256 key.
int32_t cl_key_public(const uint8_t *secret, size_t secret_len, uint8_t *out, size_t out_len);
/// Whether `point` is a compressed P-256 public key.
int32_t cl_point_ok(const uint8_t *point, size_t point_len);
/// Signs the SHA-256 of `message` as `r || s`.
int32_t cl_sign(const uint8_t *secret, size_t secret_len, const uint8_t *message, size_t message_len, uint8_t *out, size_t out_len);
int32_t cl_verify(const uint8_t *point, size_t point_len, const uint8_t *message, size_t message_len, const uint8_t *signature, size_t signature_len);

/// A certificate for `name` and the key `point`, signed with `issuer` in the name `issuer_name`, good from `from` to `to`
/// (Unix seconds). How many bytes, or 0.
size_t cl_certificate(const uint8_t *point, size_t point_len, const uint8_t *name, size_t name_len, const uint8_t *issuer, size_t issuer_len, const uint8_t *issuer_name, size_t issuer_name_len, int32_t authority, int64_t from, int64_t to, uint8_t *out, size_t out_len);
/// Whether `der` is one X.509 certificate.
int32_t cl_certificate_ok(const uint8_t *der, size_t der_len);

/// A client that takes a certificate for the key `point`, and else, when `name` isn't empty, one for `name` that leads
/// to a public root or one of `extra` (DER certificates in a row). 0 when it fails.
uint64_t cl_tls_open(const uint8_t *point, size_t point_len, const uint8_t *name, size_t name_len, const uint8_t *extra, size_t extra_len);
/// The server's side, which shows `chain` (DER certificates in a row, its own first) and signs with `secret`.
uint64_t cl_tls_serve(const uint8_t *secret, size_t secret_len, const uint8_t *chain, size_t chain_len);
int32_t cl_tls_feed(uint64_t tls, const uint8_t *data, size_t len);
/// How many bytes for the server it wrote into `out`.
int64_t cl_tls_drain(uint64_t tls, uint8_t *out, size_t len);
/// 1 when it is done, CL_NONE when it needs more from the server, CL_FAILED when the server is refused.
int32_t cl_tls_handshake(uint64_t tls);
int32_t cl_tls_write(uint64_t tls, const uint8_t *data, size_t len);
/// How many bytes it read, CL_NONE when it needs more, CL_ENDED when the server said that it ends, or CL_FAILED.
int64_t cl_tls_read(uint64_t tls, uint8_t *out, size_t len);
/// Says that this side ends.
void cl_tls_end(uint64_t tls);
/// Why it failed, as text without a NUL: how many bytes.
size_t cl_tls_why(uint64_t tls, uint8_t *out, size_t len);
void cl_tls_close(uint64_t tls);

/// Looks `name` up on a thread of its own. `fd`, which the caller closes, can be read once it is done. 0 when it fails.
uint64_t cl_lookup_open(const uint8_t *name, size_t name_len, int32_t *fd);
/// Fills `out` with addresses of 21 bytes each: 4 or 6, the address, its scope (big endian). How many, or minus the
/// number that `getaddrinfo` gave. Only once `fd` can be read.
int32_t cl_lookup_take(uint64_t lookup, uint8_t *out, size_t len);
/// Doesn't wait: the thread ends by itself.
void cl_lookup_close(uint64_t lookup);

/// Makes `path` readable by its owner only. 0, or the `errno`.
int32_t cl_make_private(const uint8_t *path, size_t path_len);
