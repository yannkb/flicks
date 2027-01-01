// The files of `assets/brand` that the app shows and plays.
#include <stdint.h>
#include <string.h>

static const uint8_t LOCKUP[] = {
#embed "../../../assets/brand/lockup.png"
};
static const uint8_t BACK[] = {
#embed "../../../assets/brand/intro-back.png"
};
static const uint8_t MIDDLE[] = {
#embed "../../../assets/brand/intro-middle.png"
};
static const uint8_t FRONT[] = {
#embed "../../../assets/brand/intro-front.png"
};
static const uint8_t WORDMARK[] = {
#embed "../../../assets/brand/intro-wordmark.png"
};
static const uint8_t ICON[] = {
#embed "../../../assets/brand/app-icon.png"
};
static const uint8_t SOUND[] = {
#embed "../../../assets/brand/intro.wav"
};

#define ASSET(x) {x, sizeof x}
static const struct { const uint8_t *at; uint64_t size; } ASSETS[] = {
    ASSET(LOCKUP), ASSET(BACK), ASSET(MIDDLE), ASSET(FRONT), ASSET(WORDMARK), ASSET(ICON), ASSET(SOUND),
};

uint64_t fd_asset_size(uint32_t n) { return n < sizeof ASSETS / sizeof *ASSETS ? ASSETS[n].size : 0; }

// `out` has the size above.
void fd_asset(uint32_t n, uint8_t *out, uint64_t len) {
    if (len == fd_asset_size(n)) memcpy(out, ASSETS[n].at, len);
}
