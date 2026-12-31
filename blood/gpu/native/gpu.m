// The calls into Metal, which `native.blood` declares. Blood checks all that goes in. Ported from
// `crates/gpu/src/{lib,macos}.rs`.
#import <CoreVideo/CoreVideo.h>
#import <Foundation/Foundation.h>
#import <IOSurface/IOSurfaceRef.h>
#import <Metal/Metal.h>

static const char SHADER[] = {
#embed "video.metal"
    , 0
};

// Where it failed, as `STEPS` in `native.blood` counts them, and the number the Mac gave.
typedef struct { int32_t step, status; } GdFail;

static int32_t failed(GdFail *f, int32_t step, int32_t status) {
    *f = (GdFail){ step, status };
    return 0;
}

@interface GdRenderer : NSObject {
@public
    id<MTLDevice> device;
    id<MTLCommandQueue> queue;
    id<MTLRenderPipelineState> pipeline;
    // Of pictures to draw into, all of one size. It gives one again when nothing shows it any more.
    CVPixelBufferPoolRef pool;
    uint32_t width, height;
}
@end
@implementation GdRenderer
- (void)dealloc { CVPixelBufferPoolRelease(pool); }
@end

// Both planes of a picture. Those of the decoder keep its buffer, which would be written again otherwise.
@interface GdFrame : NSObject {
@public
    id<MTLTexture> planes[2];
    CVPixelBufferRef image;
}
@end
@implementation GdFrame
- (void)dealloc { CVPixelBufferRelease(image); }
@end

uint64_t gd_open(GdFail *fail) {
    @autoreleasepool {
        GdRenderer *r = [GdRenderer new];
        r->device = MTLCreateSystemDefaultDevice();
        r->queue = [r->device newCommandQueue];
        if (!r->queue) return failed(fail, 1, 0);
        NSError *error = nil;
        id<MTLLibrary> library = [r->device newLibraryWithSource:@(SHADER) options:nil error:&error];
        if (!library) return failed(fail, 2, (int32_t)error.code);
        MTLRenderPipelineDescriptor *d = [MTLRenderPipelineDescriptor new];
        d.vertexFunction = [library newFunctionWithName:@"corner"];
        d.fragmentFunction = [library newFunctionWithName:@"color"];
        d.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm_sRGB;
        r->pipeline = [r->device newRenderPipelineStateWithDescriptor:d error:&error];
        if (!r->pipeline) return failed(fail, 3, (int32_t)error.code);
        return (uint64_t)(uintptr_t)CFBridgingRetain(r);
    }
}

void gd_close(uint64_t renderer) { CFRelease((CFTypeRef)(uintptr_t)renderer); }

// `bytes` is how many a sample has: 1 or 2.
static MTLTextureDescriptor *plane(int i, uint32_t bytes, uint32_t width, uint32_t height) {
    static const MTLPixelFormat formats[2][2] = { { MTLPixelFormatR8Unorm, MTLPixelFormatRG8Unorm }, { MTLPixelFormatR16Unorm, MTLPixelFormatRG16Unorm } };
    MTLTextureDescriptor *t = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:formats[bytes == 2][i] width:width >> i height:height >> i mipmapped:NO];
    t.usage = MTLTextureUsageShaderRead;
    return t;
}

// Copies a picture into the memory of the chip. Blood has checked that the planes are long enough.
uint64_t gd_upload(uint64_t renderer, uint32_t bytes, uint32_t width, uint32_t height, const uint8_t *y, size_t y_len, const uint8_t *uv, size_t uv_len, uint32_t y_stride, uint32_t uv_stride, GdFail *fail) {
    (void)y_len, (void)uv_len;
    @autoreleasepool {
        GdRenderer *r = (__bridge GdRenderer *)(void *)(uintptr_t)renderer;
        GdFrame *f = [GdFrame new];
        const uint8_t *from[2] = { y, uv };
        uint32_t stride[2] = { y_stride, uv_stride };
        for (int i = 0; i < 2; i++) {
            f->planes[i] = [r->device newTextureWithDescriptor:plane(i, bytes, width, height)];
            if (!f->planes[i]) return failed(fail, 4, 0);
            [f->planes[i] replaceRegion:MTLRegionMake2D(0, 0, width >> i, height >> i) mipmapLevel:0 withBytes:from[i] bytesPerRow:stride[i]];
        }
        return (uint64_t)(uintptr_t)CFBridgingRetain(f);
    }
}

// Takes a picture of the decoder as it lies in memory, without a copy.
uint64_t gd_import(uint64_t renderer, uint32_t bytes, uint32_t width, uint32_t height, uint64_t image, GdFail *fail) {
    @autoreleasepool {
        GdRenderer *r = (__bridge GdRenderer *)(void *)(uintptr_t)renderer;
        GdFrame *f = [GdFrame new];
        f->image = CVPixelBufferRetain((CVPixelBufferRef)(uintptr_t)image);
        for (int i = 0; i < 2; i++) {
            f->planes[i] = [r->device newTextureWithDescriptor:plane(i, bytes, width, height) iosurface:CVPixelBufferGetIOSurface(f->image) plane:(NSUInteger)i];
            if (!f->planes[i]) return failed(fail, 5, 0);
        }
        return (uint64_t)(uintptr_t)CFBridgingRetain(f);
    }
}

void gd_release(uint64_t object) { CFRelease((CFTypeRef)(uintptr_t)object); }

static CVReturn set_size(GdRenderer *r, uint32_t width, uint32_t height) {
    if (r->pool && r->width == width && r->height == height) return kCVReturnSuccess;
    CVPixelBufferPoolRelease(r->pool);
    r->pool = NULL;
    r->width = width;
    r->height = height;
    NSDictionary *like = @{
        (id)kCVPixelBufferPixelFormatTypeKey: @(kCVPixelFormatType_32BGRA), (id)kCVPixelBufferWidthKey: @(width), (id)kCVPixelBufferHeightKey: @(height),
        (id)kCVPixelBufferIOSurfacePropertiesKey: @{}, (id)kCVPixelBufferMetalCompatibilityKey: @YES
    };
    return CVPixelBufferPoolCreate(NULL, NULL, (__bridge CFDictionaryRef)like, &r->pool);
}

// Draws a frame over a whole new CVPixelBuffer, in sRGB, and waits until it is there.
uint64_t gd_draw(uint64_t renderer, uint64_t frame, const float *numbers, size_t count, uint32_t width, uint32_t height, GdFail *fail) {
    @autoreleasepool {
        GdRenderer *r = (__bridge GdRenderer *)(void *)(uintptr_t)renderer;
        GdFrame *f = (__bridge GdFrame *)(void *)(uintptr_t)frame;
        CVPixelBufferRef out = NULL;
        CVReturn status;
        // The only thing of a renderer that changes, for when two threads draw with it.
        @synchronized(r) {
            status = set_size(r, width, height);
            if (!status) status = CVPixelBufferPoolCreatePixelBuffer(NULL, r->pool, &out);
        }
        if (status || !out) return failed(fail, 6, status);
        MTLTextureDescriptor *t = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm_sRGB width:width height:height mipmapped:NO];
        t.usage = MTLTextureUsageRenderTarget;
        MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor new];
        pass.colorAttachments[0].texture = [r->device newTextureWithDescriptor:t iosurface:CVPixelBufferGetIOSurface(out) plane:0];
        pass.colorAttachments[0].loadAction = MTLLoadActionDontCare;
        pass.colorAttachments[0].storeAction = MTLStoreActionStore;
        id<MTLCommandBuffer> commands = [r->queue commandBuffer];
        id<MTLRenderCommandEncoder> e = pass.colorAttachments[0].texture ? [commands renderCommandEncoderWithDescriptor:pass] : nil;
        if (!e) {
            CVPixelBufferRelease(out);
            return failed(fail, 6, 0);
        }
        [e setRenderPipelineState:r->pipeline];
        [e setFragmentBytes:numbers length:count * sizeof(float) atIndex:0];
        [e setFragmentTexture:f->planes[0] atIndex:0];
        [e setFragmentTexture:f->planes[1] atIndex:1];
        [e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:6];
        [e endEncoding];
        [commands commit];
        [commands waitUntilCompleted];
        if (commands.status != MTLCommandBufferStatusCompleted) {
            CVPixelBufferRelease(out);
            return failed(fail, 7, (int32_t)commands.error.code);
        }
        return (uint64_t)(uintptr_t)out;
    }
}

// Copies the pixels of a drawn picture, 4 bytes each: blue, green, red and 255.
int32_t gd_read(uint64_t image, uint8_t *out, size_t len, GdFail *fail) {
    CVPixelBufferRef b = (CVPixelBufferRef)(uintptr_t)image;
    CVReturn status = CVPixelBufferLockBaseAddress(b, kCVPixelBufferLock_ReadOnly);
    if (status) return failed(fail, 8, status);
    const uint8_t *from = CVPixelBufferGetBaseAddress(b);
    size_t stride = CVPixelBufferGetBytesPerRow(b), row = CVPixelBufferGetWidth(b) * 4, rows = CVPixelBufferGetHeight(b);
    bool fits = from && row <= stride && len == row * rows;
    if (fits) for (size_t y = 0; y < rows; y++) memcpy(out + y * row, from + y * stride, row);
    CVPixelBufferUnlockBaseAddress(b, kCVPixelBufferLock_ReadOnly);
    return fits ? 1 : failed(fail, 8, 0);
}
