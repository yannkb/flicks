// Encodes AAC-LC in stereo with AudioConverter. Ported from `crates/platform/src/aac_encode_ffi.rs`.
#include "platform.h"
#include <AudioToolbox/AudioToolbox.h>

uint64_t pf_sound_open(uint32_t rate, uint32_t bitrate, PfSound *out, PfFail *fail) {
    AudioStreamBasicDescription from = {
        .mSampleRate = rate, .mFormatID = kAudioFormatLinearPCM, .mFormatFlags = kAudioFormatFlagIsFloat | kAudioFormatFlagIsPacked,
        .mBytesPerPacket = 8, .mFramesPerPacket = 1, .mBytesPerFrame = 8, .mChannelsPerFrame = 2, .mBitsPerChannel = 32
    };
    AudioStreamBasicDescription to = { .mSampleRate = rate, .mFormatID = kAudioFormatMPEG4AAC, .mFramesPerPacket = 1024, .mChannelsPerFrame = 2 };
    AudioConverterRef c = NULL;
    OSStatus status = AudioConverterNew(&from, &to, &c);
    if (status || !c) return pf_fail(fail, 20, status);
    int32_t step = 21;
    status = AudioConverterSetProperty(c, kAudioConverterEncodeBitRate, sizeof bitrate, &bitrate);
    if (!status) {
        step = 22;
        AudioConverterPrimeInfo prime = { 0, 0 };
        UInt32 size = sizeof prime;
        status = AudioConverterGetProperty(c, kAudioConverterPrimeInfo, &size, &prime);
        out->priming = prime.leadingFrames;
        out->trailing = prime.trailingFrames;
    }
    if (!status) {
        step = 23;
        UInt32 size = sizeof out->most_bytes;
        status = AudioConverterGetProperty(c, kAudioConverterPropertyMaximumOutputPacketSize, &size, &out->most_bytes);
    }
    if (status) {
        AudioConverterDispose(c);
        return pf_fail(fail, step, status);
    }
    return (uint64_t)(uintptr_t)c;
}

typedef struct { const float *pcm; uint64_t len, at; } Input;

// Called during `AudioConverterFillComplexBuffer` only, so `pcm` is still there.
static OSStatus on_input(AudioConverterRef c, UInt32 *packets, AudioBufferList *data, AudioStreamPacketDescription **descriptions, void *context) {
    (void)c;
    Input *in = context;
    uint64_t left = (in->len - in->at) / 2;
    uint32_t frames = *packets < left ? *packets : (uint32_t)left;
    *packets = frames;
    data->mNumberBuffers = 1;
    data->mBuffers[0] = (AudioBuffer){ 2, frames * 8, frames ? (void *)(in->pcm + in->at) : NULL };
    in->at += (uint64_t)frames * 2;
    if (descriptions) *descriptions = NULL;
    return 0;
}

int32_t pf_sound_next(uint64_t sound, const float *pcm, size_t len, uint64_t *at, uint8_t *out, size_t out_len, PfSoundPacket *packet, PfFail *fail) {
    if (*at > len) return pf_fail(fail, 24, 0);
    Input in = { pcm, len, *at };
    UInt32 count = 1;
    AudioStreamPacketDescription description = { 0, 0, 0 };
    AudioBufferList list = { 1, { { 2, (UInt32)out_len, out } } };
    OSStatus status = AudioConverterFillComplexBuffer((AudioConverterRef)(uintptr_t)sound, on_input, &in, &count, &list, &description);
    if (status) return pf_fail(fail, 24, status);
    *at = in.at;
    *packet = (PfSoundPacket){ description.mStartOffset, count, description.mVariableFramesInPacket, description.mDataByteSize };
    return 1;
}

void pf_sound_close(uint64_t sound) { AudioConverterDispose((AudioConverterRef)(uintptr_t)sound); }
