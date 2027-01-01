// Without a Mac there is nothing to decode or encode with: every handle is 0, and every call says "no".
#include <stddef.h>
#include <stdint.h>

typedef struct { int32_t step, status; } PfFail;

static int32_t no(PfFail *f) {
    *f = (PfFail){ 2, -1 };
    return 0;
}

uint64_t pf_decoder_open(int32_t hevc, const uint8_t *sets, size_t len, const uint32_t *sizes, size_t count, uint32_t prefix, uint32_t format, int32_t soft, PfFail *fail) {
    (void)hevc, (void)sets, (void)len, (void)sizes, (void)count, (void)prefix, (void)format, (void)soft;
    return (uint64_t)no(fail);
}
int32_t pf_decoder_submit(uint64_t d, const uint8_t *data, size_t len, int64_t pts, uint32_t *dropped, PfFail *fail) { (void)d, (void)data, (void)len, (void)pts, (void)dropped; return no(fail); }
int32_t pf_decoder_wait(uint64_t d, int32_t last, PfFail *fail) { (void)d, (void)last; return no(fail); }
int32_t pf_decoder_next(uint64_t d, void *out) { (void)d, (void)out; return 0; }
void pf_decoder_close(uint64_t d) { (void)d; }
void pf_picture_tag(uint64_t i, int32_t primaries, int32_t transfer, int32_t matrix) { (void)i, (void)primaries, (void)transfer, (void)matrix; }
int32_t pf_picture_read(uint64_t i, uint32_t plane, size_t row, size_t rows, uint8_t *out, size_t len, PfFail *fail) { (void)i, (void)plane, (void)row, (void)rows, (void)out, (void)len; return no(fail); }
void pf_picture_release(uint64_t i) { (void)i; }
uint64_t pf_encoder_open(uint32_t w, uint32_t h, uint32_t bitrate, uint32_t most, double rate, PfFail *fail) { (void)w, (void)h, (void)bitrate, (void)most, (void)rate; return (uint64_t)no(fail); }
int32_t pf_encoder_submit(uint64_t e, uint64_t image, int64_t pts, int64_t duration, int32_t key, PfFail *fail) { (void)e, (void)image, (void)pts, (void)duration, (void)key; return no(fail); }
int32_t pf_encoder_wait(uint64_t e, PfFail *fail) { (void)e; return no(fail); }
int32_t pf_encoder_next(uint64_t e, void *out) { (void)e, (void)out; return 0; }
int32_t pf_encoder_read(uint64_t e, uint8_t *data, size_t len, uint8_t *config, size_t config_len, PfFail *fail) { (void)e, (void)data, (void)len, (void)config, (void)config_len; return no(fail); }
void pf_encoder_close(uint64_t e) { (void)e; }
uint64_t pf_sound_open(uint32_t rate, uint32_t bitrate, void *out, PfFail *fail) { (void)rate, (void)bitrate, (void)out; return (uint64_t)no(fail); }
int32_t pf_sound_next(uint64_t s, const float *pcm, size_t len, uint64_t *at, uint8_t *out, size_t out_len, void *packet, PfFail *fail) { (void)s, (void)pcm, (void)len, (void)at, (void)out, (void)out_len, (void)packet; return no(fail); }
void pf_sound_close(uint64_t s) { (void)s; }
