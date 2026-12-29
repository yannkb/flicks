// Encodes H.264 with VideoToolbox, straight from the pictures of the decoder. Ported from
// `crates/platform/src/h264_encode_ffi.rs`.
#include "platform.h"
#include <VideoToolbox/VideoToolbox.h>
#include <stdlib.h>

// Blood never lets more than 8 pictures wait.
#define MOST_WAITING 64

typedef struct { CMSampleBufferRef sample; OSStatus status; bool dropped; } Packet;

typedef struct {
    VTCompressionSessionRef session;
    VTPixelTransferSessionRef transfer;
    CFDictionaryRef key; // asks for a picture that needs no other
    pthread_mutex_t lock;
    Packet ready[MOST_WAITING];
    size_t first, count;
    CMSampleBufferRef now; // since the last `pf_encoder_next`
} Encoder;

// On a thread of VideoToolbox. A packet there is no room for is missed when they are counted.
static void on_packet(void *context, void *frame, OSStatus status, VTEncodeInfoFlags flags, CMSampleBufferRef sample) {
    (void)frame;
    Encoder *e = context;
    pthread_mutex_lock(&e->lock);
    if (e->count < MOST_WAITING) {
        if (sample) CFRetain(sample);
        e->ready[(e->first + e->count++) % MOST_WAITING] = (Packet){ sample, status, (flags & kVTEncodeInfo_FrameDropped) != 0 };
    }
    pthread_mutex_unlock(&e->lock);
}

static CFDictionaryRef dictionary(const void **keys, const void **values, CFIndex n) {
    return CFDictionaryCreate(NULL, keys, values, n, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
}

static OSStatus open_encoder(Encoder *e, uint32_t width, uint32_t height) {
    const void *key = kVTVideoEncoderSpecification_RequireHardwareAcceleratedVideoEncoder;
    const void *yes = kCFBooleanTrue;
    CFDictionaryRef wish = dictionary(&key, &yes, 1);
    CFDictionaryRef empty = dictionary(NULL, NULL, 0);
    int32_t kind = kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange;
    CFNumberRef number = CFNumberCreate(NULL, kCFNumberSInt32Type, &kind);
    const void *keys[] = { kCVPixelBufferPixelFormatTypeKey, kCVPixelBufferIOSurfacePropertiesKey };
    const void *values[] = { number, empty };
    CFDictionaryRef pixels = dictionary(keys, values, 2);
    OSStatus status = VTCompressionSessionCreate(NULL, (int32_t)width, (int32_t)height, kCMVideoCodecType_H264, wish, pixels, NULL, on_packet, e, &e->session);
    CFRelease(pixels);
    CFRelease(number);
    CFRelease(empty);
    CFRelease(wish);
    return status;
}

static OSStatus set_up(Encoder *e, uint32_t bitrate, uint32_t most_bytes, double rate) {
    int32_t numbers[] = { (int32_t)bitrate, (int32_t)most_bytes, 1 };
    CFNumberRef average = CFNumberCreate(NULL, kCFNumberSInt32Type, &numbers[0]);
    CFNumberRef most = CFNumberCreate(NULL, kCFNumberSInt32Type, &numbers[1]);
    CFNumberRef second = CFNumberCreate(NULL, kCFNumberSInt32Type, &numbers[2]);
    CFNumberRef fps = CFNumberCreate(NULL, kCFNumberDoubleType, &rate);
    const void *pair[] = { most, second };
    CFArrayRef limit = CFArrayCreate(NULL, pair, 2, &kCFTypeArrayCallBacks);
    const void *keys[] = {
        kVTCompressionPropertyKey_ProfileLevel, kVTCompressionPropertyKey_AllowFrameReordering, kVTCompressionPropertyKey_AverageBitRate, kVTCompressionPropertyKey_DataRateLimits,
        kVTCompressionPropertyKey_ExpectedFrameRate, kVTCompressionPropertyKey_ColorPrimaries, kVTCompressionPropertyKey_TransferFunction, kVTCompressionPropertyKey_YCbCrMatrix
    };
    const void *values[] = {
        kVTProfileLevel_H264_High_4_2, kCFBooleanFalse, average, limit,
        fps, kCVImageBufferColorPrimaries_ITU_R_709_2, kCVImageBufferTransferFunction_ITU_R_709_2, kCVImageBufferYCbCrMatrix_ITU_R_709_2
    };
    CFDictionaryRef all = dictionary(keys, values, 8);
    OSStatus status = VTSessionSetProperties(e->session, all);
    CFRelease(all);
    CFRelease(limit);
    CFRelease(fps);
    CFRelease(second);
    CFRelease(most);
    CFRelease(average);
    return status;
}

static OSStatus set_up_transfer(Encoder *e) {
    const void *keys[] = {
        kVTPixelTransferPropertyKey_ScalingMode, kVTPixelTransferPropertyKey_DownsamplingMode, kVTPixelTransferPropertyKey_DestinationColorPrimaries,
        kVTPixelTransferPropertyKey_DestinationTransferFunction, kVTPixelTransferPropertyKey_DestinationYCbCrMatrix
    };
    const void *values[] = {
        kVTScalingMode_CropSourceToCleanAperture, kVTDownsamplingMode_Average, kCVImageBufferColorPrimaries_ITU_R_709_2,
        kCVImageBufferTransferFunction_ITU_R_709_2, kCVImageBufferYCbCrMatrix_ITU_R_709_2
    };
    CFDictionaryRef all = dictionary(keys, values, 5);
    OSStatus status = VTSessionSetProperties(e->transfer, all);
    CFRelease(all);
    return status;
}

uint64_t pf_encoder_open(uint32_t width, uint32_t height, uint32_t bitrate, uint32_t most_bytes, double rate, PfFail *fail) {
    Encoder *e = calloc(1, sizeof *e);
    if (!e) return pf_fail(fail, 11, 0);
    pthread_mutex_init(&e->lock, NULL);
    const void *force = kVTEncodeFrameOptionKey_ForceKeyFrame, *yes = kCFBooleanTrue;
    e->key = dictionary(&force, &yes, 1);
    int32_t step = 10;
    OSStatus status = VTPixelTransferSessionCreate(NULL, &e->transfer);
    if (!status) step = 11, status = open_encoder(e, width, height);
    if (!status) step = 12, status = set_up(e, bitrate, most_bytes, rate);
    if (!status) step = 13, status = set_up_transfer(e);
    if (!status) step = 14, status = VTCompressionSessionPrepareToEncodeFrames(e->session);
    if (status) {
        pf_encoder_close((uint64_t)(uintptr_t)e);
        return pf_fail(fail, step, status);
    }
    return (uint64_t)(uintptr_t)e;
}

int32_t pf_encoder_submit(uint64_t encoder, uint64_t image, int64_t pts, int64_t duration, int32_t key, PfFail *fail) {
    Encoder *e = (Encoder *)(uintptr_t)encoder;
    CVPixelBufferPoolRef pool = VTCompressionSessionGetPixelBufferPool(e->session);
    if (!pool) return pf_fail(fail, 15, 0);
    CVPixelBufferRef scaled = NULL;
    OSStatus status = CVPixelBufferPoolCreatePixelBuffer(NULL, pool, &scaled);
    if (status || !scaled) return pf_fail(fail, 15, status);
    int32_t step = 16;
    status = VTPixelTransferSessionTransferImage(e->transfer, (CVPixelBufferRef)(uintptr_t)image, scaled);
    if (!status) {
        step = 17;
        status = VTCompressionSessionEncodeFrame(e->session, scaled, CMTimeMake(pts, 1000000), CMTimeMake(duration, 1000000), key ? e->key : NULL, NULL, NULL);
    }
    CVPixelBufferRelease(scaled);
    return status ? pf_fail(fail, step, status) : 1;
}

int32_t pf_encoder_wait(uint64_t encoder, PfFail *fail) {
    OSStatus status = VTCompressionSessionCompleteFrames(((Encoder *)(uintptr_t)encoder)->session, kCMTimeInvalid);
    return status ? pf_fail(fail, 18, status) : 1;
}

// The `avcC` of a packet, which belongs to it.
static CFDataRef config_of(CMSampleBufferRef sample) {
    CMFormatDescriptionRef format = CMSampleBufferGetFormatDescription(sample);
    CFTypeRef atoms = format ? CMFormatDescriptionGetExtension(format, kCMFormatDescriptionExtension_SampleDescriptionExtensionAtoms) : NULL;
    if (!atoms || CFGetTypeID(atoms) != CFDictionaryGetTypeID()) return NULL;
    CFTypeRef data = CFDictionaryGetValue(atoms, CFSTR("avcC"));
    return data && CFGetTypeID(data) == CFDataGetTypeID() ? data : NULL;
}

int32_t pf_encoder_next(uint64_t encoder, PfPacket *out) {
    Encoder *e = (Encoder *)(uintptr_t)encoder;
    if (e->now) CFRelease(e->now);
    e->now = NULL;
    pthread_mutex_lock(&e->lock);
    bool any = e->count > 0;
    Packet p = e->ready[e->first];
    if (any) {
        e->first = (e->first + 1) % MOST_WAITING;
        e->count--;
    }
    pthread_mutex_unlock(&e->lock);
    if (!any) return 0;
    *out = (PfPacket){ .status = p.status, .dropped = p.dropped };
    e->now = p.sample;
    if (!p.sample) return 1;
    CMTime pts = CMSampleBufferGetPresentationTimeStamp(p.sample);
    CMBlockBufferRef block = CMSampleBufferGetDataBuffer(p.sample);
    CFDataRef config = config_of(p.sample);
    out->pts = pts.value;
    out->scale = pts.timescale;
    out->valid = (pts.flags & kCMTimeFlags_Valid) != 0;
    out->size = block ? CMBlockBufferGetDataLength(block) : 0;
    out->config = config ? (uint64_t)CFDataGetLength(config) : 0;
    return 1;
}

int32_t pf_encoder_read(uint64_t encoder, uint8_t *data, size_t len, uint8_t *config, size_t config_len, PfFail *fail) {
    Encoder *e = (Encoder *)(uintptr_t)encoder;
    CMBlockBufferRef block = e->now ? CMSampleBufferGetDataBuffer(e->now) : NULL;
    if (!block) return pf_fail(fail, 19, 0);
    OSStatus status = CMBlockBufferCopyDataBytes(block, 0, len, data);
    if (status) return pf_fail(fail, 19, status);
    CFDataRef d = config_len ? config_of(e->now) : NULL;
    if (d && (size_t)CFDataGetLength(d) == config_len) CFDataGetBytes(d, CFRangeMake(0, (CFIndex)config_len), config);
    return 1;
}

void pf_encoder_close(uint64_t encoder) {
    Encoder *e = (Encoder *)(uintptr_t)encoder;
    if (!e) return;
    if (e->session) {
        // After this no thread calls `on_packet` any more.
        VTCompressionSessionCompleteFrames(e->session, kCMTimeInvalid);
        VTCompressionSessionInvalidate(e->session);
        CFRelease(e->session);
    }
    if (e->transfer) {
        VTPixelTransferSessionInvalidate(e->transfer);
        CFRelease(e->transfer);
    }
    PfPacket p;
    while (pf_encoder_next(encoder, &p)) {}
    if (e->key) CFRelease(e->key);
    pthread_mutex_destroy(&e->lock);
    free(e);
}
