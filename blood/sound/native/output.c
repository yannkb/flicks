// The half of the sound output that the Mac calls on a thread of its own, which may not wait: a queue of samples as the
// device takes them, and when what was handed over is heard. Ported from `crates/audio/src/output.rs` and from what it
// used of cpal. `output.blood` does all the rest.
//
// A handle is a pointer as `uint64_t`, 0 for none. What can fail says in `SdFail` where and how.
#include <AudioToolbox/AudioToolbox.h>
#include <CoreAudio/CoreAudio.h>
#include <mach/mach_time.h>
#include <os/lock.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

// Where it failed, as `STEPS` in `output.blood` counts them, and the number the Mac gave.
typedef struct { int32_t step, status; } SdFail;

typedef struct {
    uint64_t queued;       // samples not handed over yet
    uint64_t played;       // frames handed over
    uint64_t clock_frame;  // this one is heard at `clock_at`
    double clock_at, paused_at, latency;
    int32_t has_clock, paused;
} SdState;

typedef struct {
    AudioUnit unit;  // NULL for a queue that a test empties
    uint32_t rate, channels;
    os_unfair_lock lock;  // for all below
    float *data;  // a ring
    size_t room, head;
    uint32_t depth, beyond;  // the frames of the device's buffer, 0 if not known, and what comes after it
    double last;  // when the last buffer was heard
    SdState s;
    double measured;  // when `measure` last asked; only for the one who pushes
} Output;

static double seconds(uint64_t host) {
    static mach_timebase_info_data_t base;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ mach_timebase_info(&base); });
    return (double)((unsigned __int128)host * base.numer / base.denom) / 1e9;
}

double sd_now(void) { return seconds(mach_absolute_time()); }

static void fill(Output *o, float *out, size_t len, double playback, double latency) {
    size_t n = len < o->s.queued ? len : o->s.queued;
    n = o->s.paused ? 0 : n / o->channels * o->channels;
    size_t first = o->room - o->head < n ? o->room - o->head : n;
    if (n) {
        memcpy(out, o->data + o->head, first * sizeof *out);
        memcpy(out + first, o->data, (n - first) * sizeof *out);
        o->head = (o->head + n) % o->room;
        o->s.queued -= n;
        // Silence takes no time of the film: the clock goes on from the last frames played and stops at their end.
        o->s.has_clock = 1;
        o->s.clock_frame = o->s.played;
        o->s.clock_at = playback;
        o->s.played += n / o->channels;
    }
    memset(out + n, 0, (len - n) * sizeof *out);
    if (!o->s.paused) o->s.latency = latency;
}

static OSStatus on_render(void *context, AudioUnitRenderActionFlags *flags, const AudioTimeStamp *at, UInt32 bus, UInt32 frames, AudioBufferList *list) {
    (void)flags, (void)bus;
    Output *o = context;
    AudioBuffer *b = &list->mBuffers[0];
    os_unfair_lock_lock(&o->lock);
    double latency = (double)((o->depth ? o->depth : frames) + o->beyond) / o->rate;
    double playback = seconds(at->mHostTime) + latency;
    // Another device can have a shorter buffer, and what is heard never goes back.
    if (playback < o->last) playback = o->last;
    o->last = playback;
    fill(o, b->mData, b->mDataByteSize / sizeof(float), playback, latency);
    os_unfair_lock_unlock(&o->lock);
    return 0;
}

static OSStatus read_u32(AudioUnit unit, AudioUnitPropertyID what, AudioUnitScope scope, uint32_t *out) {
    UInt32 size = sizeof *out;
    return AudioUnitGetProperty(unit, what, scope, 0, out, &size);
}

// How long the device the sound goes to now takes. The unit follows the one chosen in the system's settings.
static void measure(Output *o) {
    // Asking takes 0.3 ms, so once a second has to do.
    double now = sd_now();
    if (!o->unit || now < o->measured + 1) return;
    o->measured = now;
    uint32_t depth = 0, device = 0, safety = 0;
    if (read_u32(o->unit, kAudioDevicePropertyBufferFrameSize, kAudioUnitScope_Global, &depth)) depth = 0;
    if (read_u32(o->unit, kAudioDevicePropertyLatency, kAudioUnitScope_Output, &device)) device = 0;
    if (read_u32(o->unit, kAudioDevicePropertySafetyOffset, kAudioUnitScope_Output, &safety)) safety = 0;
    os_unfair_lock_lock(&o->lock);
    o->depth = depth;
    o->beyond = device + safety;
    os_unfair_lock_unlock(&o->lock);
}

// Without a device: `sd_fill` takes its place.
uint64_t sd_queue(uint32_t rate, uint32_t channels) {
    Output *o = calloc(1, sizeof *o);
    if (!o) return 0;
    o->lock = OS_UNFAIR_LOCK_INIT;
    o->measured = -1;
    o->rate = rate;
    o->channels = channels;
    return (uint64_t)(uintptr_t)o;
}

void sd_fill(uint64_t output, float *out, size_t len, double playback, double latency) {
    Output *o = (Output *)(uintptr_t)output;
    os_unfair_lock_lock(&o->lock);
    fill(o, out, len, playback, latency);
    os_unfair_lock_unlock(&o->lock);
}

void sd_close(uint64_t output) {
    Output *o = (Output *)(uintptr_t)output;
    if (o->unit) {
        AudioOutputUnitStop(o->unit);
        AudioUnitUninitialize(o->unit);
        // No call comes after this.
        AudioComponentInstanceDispose(o->unit);
    }
    free(o->data);
    free(o);
}

uint64_t sd_open(uint32_t *rate, uint32_t *channels, SdFail *fail) {
    AudioObjectPropertyAddress at = { kAudioHardwarePropertyDefaultOutputDevice, kAudioObjectPropertyScopeGlobal, kAudioObjectPropertyElementMain };
    AudioDeviceID device = kAudioObjectUnknown;
    UInt32 size = sizeof device;
    OSStatus status = AudioObjectGetPropertyData(kAudioObjectSystemObject, &at, 0, NULL, &size, &device);
    *fail = (SdFail){ 0, status };
    if (status || device == kAudioObjectUnknown) return 0;
    AudioStreamBasicDescription f = { 0 };
    at = (AudioObjectPropertyAddress){ kAudioDevicePropertyStreamFormat, kAudioObjectPropertyScopeOutput, kAudioObjectPropertyElementMain };
    size = sizeof f;
    status = AudioObjectGetPropertyData(device, &at, 0, NULL, &size, &f);
    *fail = (SdFail){ 1, status };
    if (status || f.mSampleRate < 1 || f.mSampleRate > 1e7 || f.mChannelsPerFrame < 1 || f.mChannelsPerFrame > 1024) return 0;
    *rate = (uint32_t)f.mSampleRate;
    *channels = f.mChannelsPerFrame;

    AudioComponentDescription what = { kAudioUnitType_Output, kAudioUnitSubType_DefaultOutput, kAudioUnitManufacturer_Apple, 0, 0 };
    AudioComponent found = AudioComponentFindNext(NULL, &what);
    *fail = (SdFail){ 2, 0 };
    Output *o = found ? (Output *)(uintptr_t)sd_queue(*rate, *channels) : NULL;
    if (!o) return 0;
    status = AudioComponentInstanceNew(found, &o->unit);
    if (!status) {
        // The Mac turns this into what the device takes.
        uint32_t bytes = *channels * (uint32_t)sizeof(float);
        AudioStreamBasicDescription ours = {
            .mSampleRate = *rate, .mFormatID = kAudioFormatLinearPCM, .mFormatFlags = kAudioFormatFlagIsFloat | kAudioFormatFlagIsPacked,
            .mBytesPerPacket = bytes, .mFramesPerPacket = 1, .mBytesPerFrame = bytes, .mChannelsPerFrame = *channels, .mBitsPerChannel = 32
        };
        fail->step = 3;
        status = AudioUnitSetProperty(o->unit, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Input, 0, &ours, sizeof ours);
    }
    if (!status) {
        AURenderCallbackStruct call = { on_render, o };
        fail->step = 4;
        status = AudioUnitSetProperty(o->unit, kAudioUnitProperty_SetRenderCallback, kAudioUnitScope_Input, 0, &call, sizeof call);
    }
    if (!status) {
        fail->step = 5;
        status = AudioUnitInitialize(o->unit);
    }
    if (!status) {
        measure(o);
        fail->step = 6;
        status = AudioOutputUnitStart(o->unit);
    }
    if (status) {
        fail->status = status;
        sd_close((uint64_t)(uintptr_t)o);
        return 0;
    }
    return (uint64_t)(uintptr_t)o;
}

// 0 if there is no memory for it.
int32_t sd_push(uint64_t output, const float *samples, size_t len) {
    Output *o = (Output *)(uintptr_t)output;
    measure(o);
    os_unfair_lock_lock(&o->lock);
    size_t need = o->s.queued + len, room = o->room;
    os_unfair_lock_unlock(&o->lock);
    // Only this function makes the ring larger, and the queue only gets shorter meanwhile. The memory comes from outside
    // the lock, or the Mac's thread would wait for it.
    float *more = NULL, *old = NULL;
    if (need > room) {
        // A second at first, which is more than the player keeps here.
        room = need > (size_t)o->rate * o->channels ? need * 2 : (size_t)o->rate * o->channels;
        more = malloc(room * sizeof *more);
        if (!more) return 0;
    }
    os_unfair_lock_lock(&o->lock);
    if (more) {
        size_t n = o->s.queued, first = o->room - o->head < n ? o->room - o->head : n;
        if (n) {
            memcpy(more, o->data + o->head, first * sizeof *more);
            memcpy(more + first, o->data, (n - first) * sizeof *more);
        }
        old = o->data;
        o->data = more;
        o->room = room;
        o->head = 0;
    }
    if (len) {
        size_t at = (o->head + o->s.queued) % o->room, first = o->room - at < len ? o->room - at : len;
        memcpy(o->data + at, samples, first * sizeof *samples);
        memcpy(o->data, samples + first, (len - first) * sizeof *samples);
        o->s.queued += len;
    }
    os_unfair_lock_unlock(&o->lock);
    free(old);
    return 1;
}

void sd_state(uint64_t output, SdState *out) {
    Output *o = (Output *)(uintptr_t)output;
    os_unfair_lock_lock(&o->lock);
    *out = o->s;
    os_unfair_lock_unlock(&o->lock);
}

void sd_clear(uint64_t output) {
    Output *o = (Output *)(uintptr_t)output;
    os_unfair_lock_lock(&o->lock);
    o->head = 0;
    o->s.queued = o->s.played = 0;
    o->s.has_clock = 0;
    os_unfair_lock_unlock(&o->lock);
}

// Stops or starts the device. The number the Mac gave, 0 if all went well.
int32_t sd_run(uint64_t output, int32_t on) {
    Output *o = (Output *)(uintptr_t)output;
    if (!o->unit) return 0;
    return on ? AudioOutputUnitStart(o->unit) : AudioOutputUnitStop(o->unit);
}

// The clock stands still from `now` on, though the Mac's goes on, until `sd_play`.
void sd_pause(uint64_t output, double now) {
    Output *o = (Output *)(uintptr_t)output;
    os_unfair_lock_lock(&o->lock);
    if (!o->s.paused) o->s.paused_at = now;
    o->s.paused = 1;
    os_unfair_lock_unlock(&o->lock);
}

void sd_play(uint64_t output, double now) {
    Output *o = (Output *)(uintptr_t)output;
    os_unfair_lock_lock(&o->lock);
    if (o->s.paused && o->s.has_clock) o->s.clock_at += now - o->s.paused_at;
    o->s.paused = 0;
    os_unfair_lock_unlock(&o->lock);
}
