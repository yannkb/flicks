// Decodes H.264 and H.265 with VideoToolbox. Ported from `crates/platform/src/ffi.rs`, adapted from FilmCraft
// (MIT OR Apache-2.0).
#include "platform.h"
#include <IOSurface/IOSurfaceRef.h>
#include <VideoToolbox/VideoToolbox.h>
#include <stdlib.h>
#include <string.h>

// Blood never lets more than 8 pictures wait.
#define MOST_WAITING 64

typedef struct {
    VTDecompressionSessionRef session;
    CMFormatDescriptionRef format;
    pthread_mutex_t lock;
    PfPicture ready[MOST_WAITING];
    size_t first, count;
} Decoder;

// On a thread of VideoToolbox. A picture there is no room for is missed at the end, by its time.
static void on_picture(void *context, void *frame, OSStatus status, VTDecodeInfoFlags flags, CVImageBufferRef image, CMTime pts, CMTime duration) {
    (void)frame, (void)flags, (void)duration;
    Decoder *d = context;
    PfPicture p = { .status = status, .pts = pts.value, .scale = pts.timescale, .valid = (pts.flags & kCMTimeFlags_Valid) != 0 };
    if (image) {
        p.image = (uint64_t)(uintptr_t)CVPixelBufferRetain(image);
        p.width = (uint32_t)CVPixelBufferGetWidth(image);
        p.height = (uint32_t)CVPixelBufferGetHeight(image);
        p.format = CVPixelBufferGetPixelFormatType(image);
        p.planes = (uint32_t)CVPixelBufferGetPlaneCount(image);
        p.surface = CVPixelBufferGetIOSurface(image) != NULL;
    }
    pthread_mutex_lock(&d->lock);
    bool room = d->count < MOST_WAITING;
    if (room) d->ready[(d->first + d->count++) % MOST_WAITING] = p;
    pthread_mutex_unlock(&d->lock);
    if (!room && image) CVPixelBufferRelease(image);
}

static CFDictionaryRef dictionary(const void **keys, const void **values, CFIndex n) {
    return CFDictionaryCreate(NULL, keys, values, n, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
}

uint64_t pf_decoder_open(int32_t hevc, const uint8_t *sets, size_t len, const uint32_t *sizes, size_t count, uint32_t prefix, uint32_t format, int32_t soft, PfFail *fail) {
    const uint8_t *at[64];
    size_t size[64], from = 0;
    if (count > 64) return pf_fail(fail, 1, 0);
    for (size_t i = 0; i < count; i++) {
        if (sizes[i] > len - from) return pf_fail(fail, 1, 0);
        at[i] = sets + from;
        size[i] = sizes[i];
        from += sizes[i];
    }
    Decoder *d = calloc(1, sizeof *d);
    if (!d) return pf_fail(fail, 2, 0);
    pthread_mutex_init(&d->lock, NULL);
    OSStatus status = hevc
        ? CMVideoFormatDescriptionCreateFromHEVCParameterSets(NULL, count, at, size, (int)prefix, NULL, &d->format)
        : CMVideoFormatDescriptionCreateFromH264ParameterSets(NULL, count, at, size, (int)prefix, &d->format);
    if (status || !d->format) {
        pf_decoder_close((uint64_t)(uintptr_t)d);
        return pf_fail(fail, 1, status);
    }
    const void *hardware = soft ? kVTVideoDecoderSpecification_EnableHardwareAcceleratedVideoDecoder : kVTVideoDecoderSpecification_RequireHardwareAcceleratedVideoDecoder;
    const void *yes = kCFBooleanTrue;
    CFDictionaryRef wish = dictionary(&hardware, &yes, 1);
    CFDictionaryRef empty = dictionary(NULL, NULL, 0);
    int32_t kind = (int32_t)format;
    CFNumberRef number = CFNumberCreate(NULL, kCFNumberSInt32Type, &kind);
    const void *keys[] = { kCVPixelBufferPixelFormatTypeKey, kCVPixelBufferIOSurfacePropertiesKey };
    const void *values[] = { number, empty };
    CFDictionaryRef pixels = dictionary(keys, values, 2);
    VTDecompressionOutputCallbackRecord record = { on_picture, d };
    status = VTDecompressionSessionCreate(NULL, d->format, wish, pixels, &record, &d->session);
    CFRelease(pixels);
    CFRelease(number);
    CFRelease(empty);
    CFRelease(wish);
    if (status || !d->session) {
        pf_decoder_close((uint64_t)(uintptr_t)d);
        return pf_fail(fail, 2, status);
    }
    return (uint64_t)(uintptr_t)d;
}

int32_t pf_decoder_submit(uint64_t decoder, const uint8_t *data, size_t len, int64_t pts, uint32_t *dropped, PfFail *fail) {
    Decoder *d = (Decoder *)(uintptr_t)decoder;
    CMBlockBufferRef block = NULL;
    CMSampleBufferRef sample = NULL;
    // The block has memory of its own: VideoToolbox still reads it after this call.
    int32_t step = 3;
    OSStatus status = CMBlockBufferCreateWithMemoryBlock(NULL, NULL, len, NULL, NULL, 0, len, kCMBlockBufferAssureMemoryNowFlag, &block);
    if (!status) {
        step = 4;
        status = CMBlockBufferReplaceDataBytes(data, block, 0, len);
    }
    if (!status) {
        step = 5;
        CMSampleTimingInfo time = { .duration = { 0 }, .presentationTimeStamp = CMTimeMake(pts, 1), .decodeTimeStamp = { 0 } };
        status = CMSampleBufferCreateReady(NULL, block, d->format, 1, 1, &time, 1, &len, &sample);
    }
    if (!status) {
        step = 6;
        VTDecodeInfoFlags flags = 0;
        status = VTDecompressionSessionDecodeFrame(d->session, sample, kVTDecodeFrame_EnableAsynchronousDecompression, NULL, &flags);
        *dropped = (flags & kVTDecodeInfo_FrameDropped) != 0;
    }
    if (sample) CFRelease(sample);
    if (block) CFRelease(block);
    return status ? pf_fail(fail, step, status) : 1;
}

int32_t pf_decoder_wait(uint64_t decoder, int32_t last, PfFail *fail) {
    Decoder *d = (Decoder *)(uintptr_t)decoder;
    OSStatus status = last ? VTDecompressionSessionFinishDelayedFrames(d->session) : 0;
    if (status) return pf_fail(fail, 7, status);
    status = VTDecompressionSessionWaitForAsynchronousFrames(d->session);
    return status ? pf_fail(fail, 8, status) : 1;
}

int32_t pf_decoder_next(uint64_t decoder, PfPicture *out) {
    Decoder *d = (Decoder *)(uintptr_t)decoder;
    pthread_mutex_lock(&d->lock);
    bool any = d->count > 0;
    if (any) {
        *out = d->ready[d->first];
        d->first = (d->first + 1) % MOST_WAITING;
        d->count--;
    }
    pthread_mutex_unlock(&d->lock);
    return any;
}

void pf_decoder_close(uint64_t decoder) {
    Decoder *d = (Decoder *)(uintptr_t)decoder;
    if (!d) return;
    if (d->session) {
        // After this no thread calls `on_picture` any more.
        VTDecompressionSessionWaitForAsynchronousFrames(d->session);
        VTDecompressionSessionInvalidate(d->session);
        CFRelease(d->session);
    }
    PfPicture p;
    while (pf_decoder_next(decoder, &p)) pf_picture_release(p.image);
    if (d->format) CFRelease(d->format);
    pthread_mutex_destroy(&d->lock);
    free(d);
}

void pf_picture_tag(uint64_t image, int32_t primaries, int32_t transfer, int32_t matrix) {
    CVPixelBufferRef b = (CVPixelBufferRef)(uintptr_t)image;
    CFStringRef names[] = {
        CVColorPrimariesGetStringForIntegerCodePoint(primaries), CVTransferFunctionGetStringForIntegerCodePoint(transfer), CVYCbCrMatrixGetStringForIntegerCodePoint(matrix)
    };
    CFStringRef keys[] = { kCVImageBufferColorPrimariesKey, kCVImageBufferTransferFunctionKey, kCVImageBufferYCbCrMatrixKey };
    for (int i = 0; i < 3; i++) if (names[i]) CVBufferSetAttachment(b, keys[i], names[i], kCVAttachmentMode_ShouldPropagate);
}

int32_t pf_picture_read(uint64_t image, uint32_t plane, size_t row, size_t rows, uint8_t *out, size_t len, PfFail *fail) {
    CVPixelBufferRef b = (CVPixelBufferRef)(uintptr_t)image;
    CVReturn status = CVPixelBufferLockBaseAddress(b, kCVPixelBufferLock_ReadOnly);
    if (status) return pf_fail(fail, 9, status);
    const uint8_t *from = plane < CVPixelBufferGetPlaneCount(b) ? CVPixelBufferGetBaseAddressOfPlane(b, plane) : NULL;
    size_t stride = CVPixelBufferGetBytesPerRowOfPlane(b, plane);
    bool fits = from && row <= stride && rows == CVPixelBufferGetHeightOfPlane(b, plane) && row > 0 && len / row >= rows;
    if (fits) for (size_t y = 0; y < rows; y++) memcpy(out + y * row, from + y * stride, row);
    CVPixelBufferUnlockBaseAddress(b, kCVPixelBufferLock_ReadOnly);
    return fits ? 1 : pf_fail(fail, 0, 0);
}

void pf_picture_release(uint64_t image) { CVPixelBufferRelease((CVPixelBufferRef)(uintptr_t)image); }
