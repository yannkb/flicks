// What Blood calls of the Mac's own decoders and encoders (`native.blood`). Only what needs C is here: Blood checks
// all that goes in and all that comes out.
//
// Handles are pointers as `uint64_t`, 0 for none. What can fail gives 0 and says in `PfFail` where and how.
#pragma once
#include <CoreVideo/CoreVideo.h>
#include <pthread.h>
#include <stddef.h>
#include <stdint.h>

// Where it failed, as `STEPS` in `native.blood` counts them, and the number the Mac gave.
typedef struct { int32_t step, status; } PfFail;

static inline int32_t pf_fail(PfFail *f, int32_t step, int32_t status) {
    *f = (PfFail){ step, status };
    return 0;
}

// --- Pictures (video.c). Each handle is one reference to a CVPixelBuffer.

typedef struct {
    uint64_t image;     // a reference that the caller now has, or 0
    int64_t pts;
    int32_t status, scale;
    uint32_t valid;     // whether there is a time
    uint32_t width, height, format, planes, surface;
} PfPicture;

// `sets` holds the `count` NAL units with the settings one after the other, each as long as `sizes` says. `format` is
// what CoreVideo calls the kind of pixels. With `soft`, the Mac may decode without its hardware.
uint64_t pf_decoder_open(int32_t hevc, const uint8_t *sets, size_t len, const uint32_t *sizes, size_t count, uint32_t prefix, uint32_t format, int32_t soft, PfFail *fail);
int32_t pf_decoder_submit(uint64_t decoder, const uint8_t *data, size_t len, int64_t pts, uint32_t *dropped, PfFail *fail);
// Waits for all that was submitted; with `last`, also for pictures the Mac holds back.
int32_t pf_decoder_wait(uint64_t decoder, int32_t last, PfFail *fail);
// The next finished picture; 0 when there is none.
int32_t pf_decoder_next(uint64_t decoder, PfPicture *out);
void pf_decoder_close(uint64_t decoder);

// Writes on a picture which colours it has, as numbers of ITU-T H.273.
void pf_picture_tag(uint64_t image, int32_t primaries, int32_t transfer, int32_t matrix);
// Copies a plane without the gaps between its lines. 0 when it hasn't `rows` lines of `row` bytes.
int32_t pf_picture_read(uint64_t image, uint32_t plane, size_t row, size_t rows, uint8_t *out, size_t len, PfFail *fail);
void pf_picture_release(uint64_t image);

// --- H.264 (encode.c)

typedef struct {
    int64_t pts;
    uint64_t size, config; // bytes of data and of `avcC`
    int32_t status, scale;
    uint32_t valid, dropped;
} PfPacket;

uint64_t pf_encoder_open(uint32_t width, uint32_t height, uint32_t bitrate, uint32_t most_bytes, double rate, PfFail *fail);
// Scales the picture, turns its colours into those of BT.709 and encodes it. Times are in microseconds.
int32_t pf_encoder_submit(uint64_t encoder, uint64_t image, int64_t pts, int64_t duration, int32_t key, PfFail *fail);
int32_t pf_encoder_wait(uint64_t encoder, PfFail *fail);
// The next finished packet, which stays until the next call; 0 when there is none.
int32_t pf_encoder_next(uint64_t encoder, PfPacket *out);
int32_t pf_encoder_read(uint64_t encoder, uint8_t *data, size_t len, uint8_t *config, size_t config_len, PfFail *fail);
void pf_encoder_close(uint64_t encoder);

// --- AAC (sound.c)

typedef struct { uint32_t priming, trailing, most_bytes; } PfSound;
typedef struct { int64_t from; uint32_t count, frames, size; } PfSoundPacket;

uint64_t pf_sound_open(uint32_t rate, uint32_t bitrate, PfSound *out, PfFail *fail);
// Encodes one packet from `pcm`, which is stereo, starting at sample `at` and moving it on.
int32_t pf_sound_next(uint64_t sound, const float *pcm, size_t len, uint64_t *at, uint8_t *out, size_t out_len, PfSoundPacket *packet, PfFail *fail);
void pf_sound_close(uint64_t sound);
