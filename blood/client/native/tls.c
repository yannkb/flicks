#include "client.h"
#include <limits.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <openssl/bytestring.h>
#include <openssl/err.h>
#include <openssl/ec_key.h>
#include <openssl/evp.h>
#include <openssl/rand.h>
#include <openssl/ssl.h>
#include <openssl/x509.h>
#include <openssl/x509v3.h>

/// Mozilla's list as of webpki-root-certs 1.0.11, without TUBITAK's root, which is only good for `.tr`.
static const uint8_t public_roots[] = {
#embed "../roots.der"
};

typedef struct {
    SSL *ssl;
    BIO *in, *out;
    uint8_t point[CL_POINT];
    /// Without the dot at its end. Empty for an IP address.
    char name[256];
    uint8_t *extra;
    size_t extra_len;
    char why[256];
} Tls;

static pthread_once_t once = PTHREAD_ONCE_INIT;
static SSL_CTX *context;
/// Reading `public_roots` for each connection would cost more than the rest of it.
static pthread_once_t roots_once = PTHREAD_ONCE_INIT;
static STACK_OF(X509) *roots;

/// The server's choice: HTTP/1.1, whatever else the client offers.
static int choose(SSL *ssl, const uint8_t **out, uint8_t *out_len, const uint8_t *in, unsigned in_len, void *arg) {
    (void)ssl;
    (void)arg;
    uint8_t *found;
    if (SSL_select_next_proto(&found, out_len, (const uint8_t *)"\x08http/1.1", 9, in, in_len) != OPENSSL_NPN_NEGOTIATED) return SSL_TLSEXT_ERR_ALERT_FATAL;
    *out = found;
    return SSL_TLSEXT_ERR_OK;
}

/// What a server may sign with, as in Rust.
static const uint16_t signatures[] = {SSL_SIGN_ECDSA_SECP384R1_SHA384, SSL_SIGN_ECDSA_SECP256R1_SHA256, SSL_SIGN_ED25519, SSL_SIGN_RSA_PSS_RSAE_SHA512, SSL_SIGN_RSA_PSS_RSAE_SHA384, SSL_SIGN_RSA_PSS_RSAE_SHA256};

static void make_context(void) {
    SSL_CTX *made = SSL_CTX_new(TLS_method());
    if (!made) return;
    SSL_CTX_set_alpn_select_cb(made, choose, NULL);
    SSL_CTX_set_session_cache_mode(made, SSL_SESS_CACHE_OFF);
    if (SSL_CTX_set_verify_algorithm_prefs(made, signatures, sizeof signatures / sizeof *signatures) && SSL_CTX_set_min_proto_version(made, TLS1_3_VERSION) && SSL_CTX_set_max_proto_version(made, TLS1_3_VERSION)
        && SSL_CTX_set_alpn_protos(made, (const uint8_t *)"\x08http/1.1", 9) == 0) {
        context = made;
    } else {
        SSL_CTX_free(made);
    }
}

static void say(Tls *t, const char *why) { snprintf(t->why, sizeof t->why, "%s", why); }

/// Whether the certificate holds the P-256 key that the client asked for.
static int is_pinned(const Tls *t, X509 *leaf) {
    EVP_PKEY *key = X509_get0_pubkey(leaf);
    const EC_KEY *ec = key ? EVP_PKEY_get0_EC_KEY(key) : NULL;
    const EC_GROUP *group = ec ? EC_KEY_get0_group(ec) : NULL;
    uint8_t point[CL_POINT];
    return group && EC_GROUP_get_curve_name(group) == NID_X9_62_prime256v1
        && EC_POINT_point2oct(group, EC_KEY_get0_public_key(ec), POINT_CONVERSION_COMPRESSED, point, sizeof point, NULL) == CL_POINT
        && memcmp(point, t->point, CL_POINT) == 0;
}

static void read_roots(void) {
    STACK_OF(X509) *list = sk_X509_new_null();
    const uint8_t *at = public_roots, *end = public_roots + sizeof public_roots;
    while (list && at < end) {
        X509 *root = d2i_X509(NULL, &at, end - at);
        if (!root || !sk_X509_push(list, root)) {
            X509_free(root);
            sk_X509_pop_free(list, X509_free);
            list = NULL;
        }
    }
    roots = list;
}

/// The public authorities and those of `t`, or `NULL`.
static X509_STORE *trusted(const Tls *t) {
    pthread_once(&roots_once, read_roots);
    X509_STORE *store = roots ? X509_STORE_new() : NULL;
    if (!store) return NULL;
    int ok = 1;
    for (size_t i = 0; ok && i < sk_X509_num(roots); i++) ok = X509_STORE_add_cert(store, sk_X509_value(roots, i));
    const uint8_t *at = t->extra, *end = t->extra + t->extra_len;
    while (ok && at < end) {
        X509 *root = d2i_X509(NULL, &at, end - at);
        ok = root && X509_STORE_add_cert(store, root);
        X509_free(root);
    }
    if (ok) return store;
    X509_STORE_free(store);
    return NULL;
}

/// The keys that ring, which Rust uses, can check signatures with.
static int is_known_key(X509 *cert) {
    EVP_PKEY *key = X509_get0_pubkey(cert);
    if (!key) return 0;
    int bits = EVP_PKEY_bits(key);
    switch (EVP_PKEY_id(key)) {
    case EVP_PKEY_ED25519: return 1;
    case EVP_PKEY_RSA: return bits >= 2048 && bits <= 8192;
    case EVP_PKEY_EC: {
        int curve = EC_GROUP_get_curve_name(EC_KEY_get0_group(EVP_PKEY_get0_EC_KEY(key)));
        return curve == NID_X9_62_prime256v1 || curve == NID_secp384r1;
    }
    default: return 0;
    }
}

/// And its signatures.
static int is_known_signature(X509 *cert) {
    switch (X509_get_signature_nid(cert)) {
    case NID_sha256WithRSAEncryption:
    case NID_sha384WithRSAEncryption:
    case NID_sha512WithRSAEncryption:
    case NID_rsassaPss:
    case NID_ecdsa_with_SHA256:
    case NID_ecdsa_with_SHA384:
    case NID_ED25519: return 1;
    default: return 0;
    }
}

/// Whether all that a certificate calls critical is something that webpki knows. AWS-LC knows more.
static int is_understood(X509 *cert) {
    for (int i = 0; i < X509_get_ext_count(cert); i++) {
        X509_EXTENSION *extension = X509_get_ext(cert, i);
        if (!X509_EXTENSION_get_critical(extension)) continue;
        switch (OBJ_obj2nid(X509_EXTENSION_get_object(extension))) {
        case NID_key_usage:
        case NID_subject_alt_name:
        case NID_basic_constraints:
        case NID_name_constraints:
        case NID_crl_distribution_points:
        case NID_ext_key_usage: break;
        default: return 0;
        }
    }
    return 1;
}

/// The rules that Rust has on top of those of AWS-LC, for a chain from the server to an authority.
static int is_allowed(STACK_OF(X509) *chain) {
    size_t n = sk_X509_num(chain);
    X509 *last = sk_X509_value(chain, n - 1);
    // One that is trusted itself has to be signed by itself.
    if (n == 1) return is_known_key(last) && is_known_signature(last) && is_understood(last) && X509_verify(last, X509_get0_pubkey(last));
    for (size_t i = 0; i + 1 < n; i++) {
        X509 *cert = sk_X509_value(chain, i);
        if (!is_known_key(cert) || !is_known_signature(cert) || !is_understood(cert)) return 0;
    }
    // Of the authority only the key counts.
    return is_known_key(last);
}

static enum ssl_verify_result_t refuse(Tls *t, const char *why) {
    say(t, why);
    return ssl_verify_invalid;
}

static enum ssl_verify_result_t check_server(SSL *ssl, uint8_t *alert) {
    Tls *t = SSL_get_app_data(ssl);
    *alert = SSL_AD_CERTIFICATE_UNKNOWN;
    STACK_OF(X509) *sent = SSL_get_peer_full_cert_chain(ssl);
    X509 *leaf = sent && sk_X509_num(sent) > 0 ? sk_X509_value(sent, 0) : NULL;
    if (!leaf) return refuse(t, "no certificate");
    if (is_pinned(t, leaf)) return ssl_verify_ok;
    if (!t->name[0]) return refuse(t, "the certificate is for another key");
    if (X509_check_ca(leaf)) return refuse(t, "the certificate is an authority's");

    enum ssl_verify_result_t result = ssl_verify_invalid;
    X509_STORE *store = trusted(t);
    X509_STORE_CTX *check = X509_STORE_CTX_new();
    if (!store || !check || !X509_STORE_CTX_init(check, store, leaf, sent) || !X509_STORE_CTX_set_default(check, "ssl_server")) {
        say(t, "out of memory");
        goto done;
    }
    X509_VERIFY_PARAM *rules = X509_STORE_CTX_get0_param(check);
    X509_VERIFY_PARAM_set_flags(rules, X509_V_FLAG_PARTIAL_CHAIN | X509_V_FLAG_TRUSTED_FIRST);
    X509_VERIFY_PARAM_set_hostflags(rules, X509_CHECK_FLAG_NEVER_CHECK_SUBJECT | X509_CHECK_FLAG_NO_PARTIAL_WILDCARDS);
    X509_VERIFY_PARAM_set_depth(rules, 6);
    if (!X509_VERIFY_PARAM_set1_host(rules, t->name, strlen(t->name))) {
        say(t, "not a name for a certificate");
        goto done;
    }
    if (X509_verify_cert(check) != 1) {
        say(t, X509_verify_cert_error_string(X509_STORE_CTX_get_error(check)));
        goto done;
    }
    if (!is_allowed(X509_STORE_CTX_get0_chain(check))) {
        say(t, "a certificate with an old or unknown signature, key or extension");
        goto done;
    }
    result = ssl_verify_ok;
done:
    X509_STORE_CTX_free(check);
    X509_STORE_free(store);
    ERR_clear_error();
    return result;
}

int32_t cl_certificate_ok(const uint8_t *der, size_t der_len) {
    const uint8_t *at = der;
    X509 *cert = der_len <= LONG_MAX ? d2i_X509(NULL, &at, der_len) : NULL;
    int ok = cert && at == der + der_len;
    X509_free(cert);
    ERR_clear_error();
    return ok;
}

static void set_name(X509_NAME *to, const char *name) { X509_NAME_add_entry_by_txt(to, "CN", MBSTRING_UTF8, (const uint8_t *)name, -1, -1, 0); }

static int add_extension(X509 *cert, int nid, const char *value) {
    X509V3_CTX about;
    X509V3_set_ctx(&about, cert, cert, NULL, NULL, 0);
    X509_EXTENSION *extension = X509V3_EXT_nconf_nid(NULL, &about, nid, value);
    int ok = extension && X509_add_ext(cert, extension, -1);
    X509_EXTENSION_free(extension);
    return ok;
}

/// Gives the key to the `EVP_PKEY`, or frees it.
static EVP_PKEY *wrap(EC_KEY *key) {
    EVP_PKEY *out = key ? EVP_PKEY_new() : NULL;
    if (out && EVP_PKEY_assign_EC_KEY(out, key)) return out;
    EVP_PKEY_free(out);
    EC_KEY_free(key);
    return NULL;
}

size_t cl_certificate(const uint8_t *point, size_t point_len, const uint8_t *name, size_t name_len, const uint8_t *issuer, size_t issuer_len, const uint8_t *issuer_name, size_t issuer_name_len, int32_t authority, int64_t from, int64_t to, uint8_t *out, size_t out_len) {
    char subject[256], by[256], alternative[300];
    if (name_len >= sizeof subject || issuer_name_len >= sizeof by) return 0;
    snprintf(subject, sizeof subject, "%.*s", (int)name_len, (const char *)name);
    snprintf(by, sizeof by, "%.*s", (int)issuer_name_len, (const char *)issuer_name);
    snprintf(alternative, sizeof alternative, "DNS:%s", subject);
    X509 *cert = X509_new();
    EVP_PKEY *key = wrap(cl_public_key(point, point_len)), *signer = wrap(cl_secret_key(issuer, issuer_len));
    uint8_t *der = NULL;
    uint64_t serial;
    RAND_bytes((uint8_t *)&serial, sizeof serial);
    int len = 0;
    if (cert && key && signer && X509_set_version(cert, X509_VERSION_3) && ASN1_INTEGER_set_uint64(X509_get_serialNumber(cert), serial >> 1)
        && ASN1_TIME_set_posix(X509_getm_notBefore(cert), from) && ASN1_TIME_set_posix(X509_getm_notAfter(cert), to) && X509_set_pubkey(cert, key)) {
        set_name(X509_get_subject_name(cert), subject);
        set_name(X509_get_issuer_name(cert), by);
        int ok = authority ? add_extension(cert, NID_basic_constraints, "critical,CA:TRUE") && add_extension(cert, NID_key_usage, "critical,keyCertSign,digitalSignature")
                           : add_extension(cert, NID_subject_alt_name, alternative);
        if (ok && X509_sign(cert, signer, EVP_sha256())) len = i2d_X509(cert, &der);
    }
    if (len < 0 || (size_t)len > out_len) len = 0;
    if (len) memcpy(out, der, len);
    OPENSSL_free(der);
    EVP_PKEY_free(key);
    EVP_PKEY_free(signer);
    X509_free(cert);
    ERR_clear_error();
    return len;
}

/// One that has its buffers but no side yet.
static Tls *open_either(void) {
    pthread_once(&once, make_context);
    Tls *t = context ? calloc(1, sizeof *t) : NULL;
    if (!t) return NULL;
    t->ssl = SSL_new(context);
    t->in = BIO_new(BIO_s_mem());
    t->out = BIO_new(BIO_s_mem());
    if (!t->ssl || !t->in || !t->out) {
        BIO_free(t->in);
        BIO_free(t->out);
        SSL_free(t->ssl);
        free(t);
        return NULL;
    }
    // An empty one means "not yet", not the end.
    BIO_set_mem_eof_return(t->in, -1);
    BIO_set_mem_eof_return(t->out, -1);
    SSL_set_bio(t->ssl, t->in, t->out);
    SSL_set_app_data(t->ssl, t);
    return t;
}

uint64_t cl_tls_open(const uint8_t *point, size_t point_len, const uint8_t *name, size_t name_len, const uint8_t *extra, size_t extra_len) {
    if (point_len != CL_POINT || name_len >= sizeof((Tls *)0)->name) return 0;
    Tls *t = open_either();
    if (!t) return 0;
    memcpy(t->point, point, CL_POINT);
    if (name_len) memcpy(t->name, name, name_len);
    if (name_len && t->name[name_len - 1] == '.') t->name[name_len - 1] = 0;
    t->extra = malloc(extra_len ? extra_len : 1);
    t->extra_len = extra_len;
    if (!t->extra || (t->name[0] && !SSL_set_tlsext_host_name(t->ssl, t->name))) {
        cl_tls_close((uint64_t)(uintptr_t)t);
        return 0;
    }
    if (extra_len) memcpy(t->extra, extra, extra_len);
    SSL_set_custom_verify(t->ssl, SSL_VERIFY_PEER, check_server);
    SSL_set_connect_state(t->ssl);
    return (uint64_t)(uintptr_t)t;
}

uint64_t cl_tls_serve(const uint8_t *secret, size_t secret_len, const uint8_t *chain, size_t chain_len) {
    Tls *t = open_either();
    if (!t) return 0;
    const uint8_t *at = chain, *end = chain + chain_len;
    EVP_PKEY *key = wrap(cl_secret_key(secret, secret_len));
    X509 *own = d2i_X509(NULL, &at, end - at);
    int ok = key && own && SSL_use_certificate(t->ssl, own) && SSL_use_PrivateKey(t->ssl, key);
    while (ok && at < end) {
        X509 *next = d2i_X509(NULL, &at, end - at);
        ok = next && SSL_add1_chain_cert(t->ssl, next);
        X509_free(next);
    }
    X509_free(own);
    EVP_PKEY_free(key);
    ERR_clear_error();
    if (!ok) {
        cl_tls_close((uint64_t)(uintptr_t)t);
        return 0;
    }
    SSL_set_accept_state(t->ssl);
    return (uint64_t)(uintptr_t)t;
}

static Tls *of(uint64_t handle) { return (Tls *)(uintptr_t)handle; }

int32_t cl_tls_feed(uint64_t tls, const uint8_t *data, size_t len) {
    return len <= INT_MAX && (len == 0 || BIO_write(of(tls)->in, data, (int)len) == (int)len);
}

int64_t cl_tls_drain(uint64_t tls, uint8_t *out, size_t len) {
    int n = BIO_read(of(tls)->out, out, len > INT_MAX ? INT_MAX : (int)len);
    return n > 0 ? n : 0;
}

/// What a call that gave `got` means.
static int why(Tls *t, int got) {
    switch (SSL_get_error(t->ssl, got)) {
    case SSL_ERROR_WANT_READ:
    case SSL_ERROR_WANT_WRITE:
        ERR_clear_error();
        return CL_NONE;
    case SSL_ERROR_ZERO_RETURN:
        return CL_ENDED;
    default:
        if (!t->why[0]) {
            const char *reason = ERR_reason_error_string(ERR_peek_error());
            say(t, reason ? reason : "broken connection");
        }
        ERR_clear_error();
        return CL_FAILED;
    }
}

int32_t cl_tls_handshake(uint64_t tls) {
    ERR_clear_error();
    int got = SSL_do_handshake(of(tls)->ssl);
    return got == 1 ? 1 : why(of(tls), got);
}

int32_t cl_tls_write(uint64_t tls, const uint8_t *data, size_t len) {
    ERR_clear_error();
    return len <= INT_MAX && (len == 0 || SSL_write(of(tls)->ssl, data, (int)len) == (int)len);
}

int64_t cl_tls_read(uint64_t tls, uint8_t *out, size_t len) {
    ERR_clear_error();
    int got = SSL_read(of(tls)->ssl, out, len > INT_MAX ? INT_MAX : (int)len);
    return got > 0 ? got : why(of(tls), got);
}

void cl_tls_end(uint64_t tls) {
    SSL_shutdown(of(tls)->ssl);
    ERR_clear_error();
}

size_t cl_tls_why(uint64_t tls, uint8_t *out, size_t len) {
    size_t n = strlen(of(tls)->why);
    if (n > len) n = len;
    memcpy(out, of(tls)->why, n);
    return n;
}

void cl_tls_close(uint64_t tls) {
    Tls *t = of(tls);
    SSL_free(t->ssl);
    free(t->extra);
    free(t);
    ERR_clear_error();
}
