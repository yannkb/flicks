// meter.dylib: loaded into the trial (DYLD_INSERT_LIBRARIES), it keeps the window off every screen, beats HZ times a second
// in place of the display, scrolls and points like a hand, and says what each frame cost.
// FREE=1: without waiting for the real screen, which may be slower. METER=FOLDER: a picture of the window after each part.
// clang -dynamiclib -fobjc-arc -O2 -framework Cocoa -framework Metal -framework QuartzCore -o meter.dylib meter.m
#import <Cocoa/Cocoa.h>
#import <Metal/Metal.h>
#import <QuartzCore/QuartzCore.h>
#import <dlfcn.h>
#import <stdatomic.h>
#import <mach/mach.h>
#import <objc/runtime.h>
#import <sys/resource.h>

static double hz = 120, beat_at, sent[8192];
static unsigned long beats, frames;
static struct { double cpu, wait; _Atomic double gpu; } cost[8192];
static double waited; // in nextDrawable since the last frame
static _Atomic double film_gpu; static _Atomic unsigned long film_frames;
static NSPoint pointer = { -9000, -9000 };
static NSMutableArray<void (^)(void)> *phases;

static void put(id target, SEL s, id block) { method_setImplementation(class_getInstanceMethod(target, s), imp_implementationWithBlock(block)); }

@interface Beat : NSObject
@property (nonatomic) BOOL paused;
@property (nonatomic) CAFrameRateRange preferredFrameRateRange;
@end
static Beat *the_beat; static void (^each)(void);
@implementation Beat { __weak id target; SEL call; dispatch_source_t timer; }
- (instancetype)initFor:(id)t calling:(SEL)s { if ((self = [super init])) { target = t; call = s; the_beat = self; } return self; }
- (CFTimeInterval)duration { return 1 / hz; }
- (CFTimeInterval)timestamp { return CACurrentMediaTime(); }
- (CFTimeInterval)targetTimestamp { return CACurrentMediaTime() + self.duration; }
- (void)addToRunLoop:(NSRunLoop *)l forMode:(NSRunLoopMode)m {
    timer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, DISPATCH_TIMER_STRICT, dispatch_get_main_queue());
    dispatch_source_set_timer(timer, DISPATCH_TIME_NOW, (uint64_t)(1e9 / hz), 0);
    dispatch_source_set_event_handler(timer, ^{
        beat_at = CACurrentMediaTime(); void (^step)(void) = each; if (step) step(); // kept, for it may end itself
        if (self.paused || !self->target) return;
        beats++;
        ((void (*)(id, SEL, id))[self->target methodForSelector:self->call])(self->target, self->call, self);
    });
    dispatch_resume(timer);
}
- (void)removeFromRunLoop:(NSRunLoop *)l forMode:(NSRunLoopMode)m {}
- (void)invalidate { if (timer) dispatch_source_cancel(timer); }
@end

static NSWindow *window(void) { for (NSWindow *w in NSApp.windows) if (w.frame.size.width > 300) return w; return nil; }

static void shot(const char *name) {
    CGImageRef (*f)(CGRect, uint32_t, uint32_t, uint32_t) = dlsym(RTLD_DEFAULT, "CGWindowListCreateImage"); CGImageRef i = NULL;
    for (int k = 0; k < 3; k++) { if (i) CGImageRelease(i); i = f(CGRectNull, 1 << 3, (uint32_t)window().windowNumber, 1 | 1 << 3); usleep(50000); }
    if (!i) { printf("no picture of the window\n"); return; }
    [[[[NSBitmapImageRep alloc] initWithCGImage:i] representationUsingType:NSBitmapImageFileTypePNG properties:@{}] writeToFile:[NSString stringWithFormat:@"%s/%s.png", getenv("METER"), name] atomically:YES]; CGImageRelease(i);
}

static void scroll(double dx, double dy) {
    CGEventRef e = CGEventCreateScrollWheelEvent(NULL, kCGScrollEventUnitPixel, 2, 0, 0);
    CGEventSetIntegerValueField(e, kCGScrollWheelEventIsContinuous, 1); // like a trackpad
    CGEventSetDoubleValueField(e, kCGScrollWheelEventPointDeltaAxis1, dy); CGEventSetDoubleValueField(e, kCGScrollWheelEventPointDeltaAxis2, dx);
    CGEventSetDoubleValueField(e, kCGScrollWheelEventFixedPtDeltaAxis1, dy / 10); CGEventSetDoubleValueField(e, kCGScrollWheelEventFixedPtDeltaAxis2, dx / 10);
    NSRect f = window().frame; CGEventSetLocation(e, CGPointMake(f.origin.x + pointer.x, NSMaxY(NSScreen.screens[0].frame) - f.origin.y - pointer.y));
    CGEventSetIntegerValueField(e, 51, window().windowNumber); CGEventSetIntegerValueField(e, 91, window().windowNumber);
    static void (*inside)(CGEventRef, CGPoint); if (!inside) inside = dlsym(RTLD_DEFAULT, "CGEventSetWindowLocation");
    inside(e, CGPointMake(pointer.x, window().contentView.bounds.size.height - pointer.y));
    [NSApp postEvent:[NSEvent eventWithCGEvent:e] atStart:NO]; CFRelease(e);
}
static void point(double x, double y, NSEventType t) {
    pointer = NSMakePoint(x, window().contentView.bounds.size.height - y);
    NSEvent *e = [NSEvent mouseEventWithType:t location:pointer modifierFlags:0 timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:window().windowNumber context:nil eventNumber:0 clickCount:1 pressure:t == NSEventTypeLeftMouseDown];
    [NSApp postEvent:e atStart:NO];
}

static double used(void) { struct rusage u; getrusage(RUSAGE_SELF, &u); return u.ru_utime.tv_sec + u.ru_stime.tv_sec + (u.ru_utime.tv_usec + u.ru_stime.tv_usec) / 1e6; }
static int by(const void *a, const void *b) { double x = *(double *)a, y = *(double *)b; return (x > y) - (x < y); }
static void say(const char *what, unsigned long n, double (^of)(unsigned long)) {
    double *v = malloc(sizeof(double) * (n + 1)); for (unsigned long i = 0; i < n; i++) v[i] = of(i) * 1000; qsort(v, n, sizeof(double), by);
    if (n) printf("  %-22s p50 %6.2f  p95 %6.2f  p99 %6.2f  max %6.2f ms\n", what, v[n / 2], v[n * 95 / 100], v[n * 99 / 100], v[n - 1]); free(v);
}

// Runs `step` before each beat for some seconds and says what it cost.
static void phase(const char *name, double seconds, void (^step)(double, unsigned long)) {
    [phases addObject:^{
        double from = CACurrentMediaTime(), cpu = used(); unsigned long b = beats, film = atomic_load(&film_frames), all = 0; frames = 0; atomic_store(&film_gpu, 0); __block unsigned long n = all;
        each = ^{
            double t = CACurrentMediaTime() - from;
            if (t < seconds) { step(t, n++); return; }
            each = nil; unsigned long f = MIN(frames, 8192ul), told = beats - b, played = atomic_load(&film_frames) - film;
            task_vm_info_data_t v; mach_msg_type_number_t c = TASK_VM_INFO_COUNT; task_info(mach_task_self(), TASK_VM_INFO, (task_info_t)&v, &c);
            printf("%s: %.0f beats in %.1f s, %lu told, %lu frames, %.0f%% of a core, %.0f MB, film %lu pictures\n", name, t * hz, t, told, f, (used() - cpu) / t * 100, v.phys_footprint / 1048576.0, played);
            say("beat to commit", f, ^(unsigned long i) { return cost[i].cpu; }); say("  without the wait", f, ^(unsigned long i) { return cost[i].cpu - cost[i].wait; }); say("  waiting for a place", f, ^(unsigned long i) { return cost[i].wait; });
            say("graphics chip", f, ^(unsigned long i) { return (double)atomic_load(&cost[i].gpu); });
            say("between commits", f ? f - 1 : 0, ^(unsigned long i) { return sent[i + 1] - sent[i]; });
            unsigned long late = 0; for (unsigned long i = 0; i + 1 < f; i++) if (sent[i + 1] - sent[i] > 1.5 / hz) late++;
            printf("  gaps longer than 1.5 beats: %lu; film on the chip %.2f ms a picture\n", late, played ? atomic_load(&film_gpu) * 1000 / played : 0); fflush(stdout);
            if (getenv("METER")) shot(name);
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 700 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^{ [phases removeObjectAtIndex:0]; if (phases.count) phases[0](); else exit(0); });
        };
    }];
}

__attribute__((constructor)) static void start(void) {
    if (getenv("HZ")) hz = atof(getenv("HZ"));
    phases = [NSMutableArray new];
    static id awake; awake = [NSProcessInfo.processInfo beginActivityWithOptions:NSActivityUserInitiatedAllowingIdleSystemSleep | NSActivityLatencyCritical reason:@"measuring"];
    put(NSApplication.class, @selector(activateIgnoringOtherApps:), ^(id s, BOOL y) {});
    Method p = class_getInstanceMethod(NSApplication.class, @selector(setActivationPolicy:)); BOOL (*policy)(id, SEL, NSInteger) = (void *)method_getImplementation(p);
    method_setImplementation(p, imp_implementationWithBlock(^BOOL(id s, NSInteger x) { return policy(s, @selector(setActivationPolicy:), NSApplicationActivationPolicyProhibited); }));
    put(NSWindow.class, @selector(constrainFrameRect:toScreen:), ^NSRect(id s, NSRect r, id x) { return r; });
    put(NSWindow.class, @selector(makeKeyAndOrderFront:), ^(NSWindow *w, id x) { [w setFrameOrigin:NSMakePoint(-30000, -30000)]; [w orderFrontRegardless]; });
    put(NSWindow.class, @selector(isKeyWindow), ^BOOL(id w) { return YES; });
    put(NSWindow.class, @selector(occlusionState), ^NSUInteger(id w) { return NSWindowOcclusionStateVisible; });
    put(NSWindow.class, @selector(isOnActiveSpace), ^BOOL(id w) { return YES; });
    put(NSWindow.class, @selector(mouseLocationOutsideOfEventStream), ^NSPoint(id w) { return pointer; });
    put(NSWindow.class, @selector(displayLinkWithTarget:selector:), ^id(id w, id t, SEL s) { return [[Beat alloc] initFor:t calling:s]; });
    Method d = class_getInstanceMethod(CAMetalLayer.class, @selector(nextDrawable)); id (*next)(id, SEL) = (void *)method_getImplementation(d);
    method_setImplementation(d, imp_implementationWithBlock(^id(id l) { double t = CACurrentMediaTime(); if (getenv("FREE")) ((CAMetalLayer *)l).displaySyncEnabled = NO; id x = next(l, @selector(nextDrawable)); if (NSThread.isMainThread) waited += CACurrentMediaTime() - t; return x; }));
    Class c = [[[MTLCreateSystemDefaultDevice() newCommandQueue] commandBuffer] class];
    Method m = class_getInstanceMethod(c, @selector(commit)); void (*commit)(id, SEL) = (void *)method_getImplementation(m);
    method_setImplementation(m, imp_implementationWithBlock(^(id<MTLCommandBuffer> b) {
        if (NSThread.isMainThread && waited > 0) {
            unsigned long i = frames++ % 8192; sent[i] = CACurrentMediaTime(); cost[i].cpu = sent[i] - beat_at; cost[i].wait = waited; waited = 0;
            [b addCompletedHandler:^(id<MTLCommandBuffer> x) { atomic_store(&cost[i].gpu, x.GPUEndTime - x.GPUStartTime); }];
        } else if (!NSThread.isMainThread) [b addCompletedHandler:^(id<MTLCommandBuffer> x) { double g = atomic_load(&film_gpu); while (!atomic_compare_exchange_weak(&film_gpu, &g, g + x.GPUEndTime - x.GPUStartTime)) {} atomic_fetch_add(&film_frames, 1); }];
        commit(b, @selector(commit));
    }));
    printf("this screen: %ld a second\n", (long)NSScreen.mainScreen.maximumFramesPerSecond);
    phase("1 rest", 3, ^(double t, unsigned long n) {});
    // Down and up the page at 1500 points a second.
    phase("2 page", 6, ^(double t, unsigned long n) { if (!n) point(640, 300, NSEventTypeMouseMoved); scroll(0, (fmod(t, 2) < 1 ? -1500 : 1500) / hz); });
    phase("3 down to a shelf", 1, ^(double t, unsigned long n) { if (t < 0.5) scroll(0, -1600 / hz); });
    phase("4 shelf", 6, ^(double t, unsigned long n) { if (!n) point(640, 420, NSEventTypeMouseMoved); scroll((fmod(t, 2) < 1 ? -1500 : 1500) / hz, 0); });
    // From one poster to the next, 5 a second.
    phase("5 pointer", 5, ^(double t, unsigned long n) { point(100 + fmod(t * 900, 1080), 420, NSEventTypeMouseMoved); });
    phase("6 film alone", 4, ^(double t, unsigned long n) { if (!n) { point(110, 420, NSEventTypeMouseMoved); } if (n == 2) scroll(0, 5000); });
    // A click on Resume: the film fills the window. Then back.
    phase("7 player", 4, ^(double t, unsigned long n) { if (!n) point(100, 584, NSEventTypeMouseMoved); if (n == 3) point(100, 584, NSEventTypeLeftMouseDown); if (n == 9) point(100, 584, NSEventTypeLeftMouseUp); });
    phase("8 back", 1, ^(double t, unsigned long n) { if (n == 3) point(100, 584, NSEventTypeLeftMouseDown); if (n == 9) point(100, 584, NSEventTypeLeftMouseUp); });
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 4 * NSEC_PER_SEC), dispatch_get_main_queue(), ^{ phases[0](); });
}
