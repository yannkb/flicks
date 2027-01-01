// The files of `assets/brand` that the app shows and plays, and what the window needs of the Mac.
#import <AppKit/AppKit.h>
#include <fcntl.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>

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

// The bell: a pipe whose end wakes the window's loop.
static int ends[2] = {-1, -1};

int32_t fd_bell(void) {
    if (ends[0] < 0 && pipe(ends) == 0) {
        for (int i = 0; i < 2; i++) {
            fcntl(ends[i], F_SETFL, O_NONBLOCK);
            fcntl(ends[i], F_SETFD, FD_CLOEXEC);
        }
    }
    return ends[0];
}

// A full pipe already wakes it.
void fd_ring(void) { (void)!write(ends[1], "", 1); }

void fd_heard(void) {
    char c[256];
    while (read(ends[0], c, sizeof c) > 0) {}
}

// Paths of files that were dropped. Only the main thread has them.
static NSMutableArray<NSString *> *dropped;

// Over the whole window. It lets every click through, and still takes what is dragged.
@interface FDDrop : NSView
@end

@implementation FDDrop
- (NSView *)hitTest:(NSPoint)p {
    (void)p;
    return nil;
}
- (NSDragOperation)draggingEntered:(id<NSDraggingInfo>)d {
    (void)d;
    return NSDragOperationCopy;
}
- (BOOL)performDragOperation:(id<NSDraggingInfo>)d {
    NSArray<NSURL *> *urls = [d.draggingPasteboard readObjectsForClasses:@[ NSURL.class ] options:@{NSPasteboardURLReadingFileURLsOnlyKey : @YES}];
    for (NSURL *u in urls) if (u.path) [dropped addObject:u.path];
    fd_ring();
    return urls.count > 0;
}
@end

// Once the window is there: the icon, and the place for files.
void fd_launched(const uint8_t *icon, uint64_t len) {
    @autoreleasepool {
        NSImage *i = [[NSImage alloc] initWithData:[NSData dataWithBytes:icon length:len]];
        if (i) NSApp.applicationIconImage = i;
        dropped = [NSMutableArray new];
        NSView *content = NSApp.windows.firstObject.contentView;
        FDDrop *over = [[FDDrop alloc] initWithFrame:content.bounds];
        over.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
        [over registerForDraggedTypes:@[ NSPasteboardTypeFileURL ]];
        [content addSubview:over];
    }
}

// Writes one path and returns its length, or 0. One that is too long is left out.
uint64_t fd_dropped(uint8_t *out, uint64_t cap) {
    @autoreleasepool {
        while (dropped.count > 0) {
            NSData *d = [dropped.firstObject dataUsingEncoding:NSUTF8StringEncoding];
            [dropped removeObjectAtIndex:0];
            if (d.length > 0 && d.length <= cap) {
                memcpy(out, d.bytes, d.length);
                return d.length;
            }
        }
        return 0;
    }
}

int32_t fd_reduced(void) { return NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion; }

// Until it moves.
void fd_hide_pointer(void) { [NSCursor setHiddenUntilMouseMoves:YES]; }

static NSInteger secret = -1;

// Takes the secret off the clipboard, unless something else was copied since.
void fd_forget(void) {
    if (secret >= 0 && NSPasteboard.generalPasteboard.changeCount == secret) [NSPasteboard.generalPasteboard clearContents];
    secret = -1;
}

// A secret: clipboard managers leave it out, it stays on this Mac, and it goes after a while unless something else was copied.
void fd_copy(const uint8_t *text, uint64_t len, double seconds) {
    @autoreleasepool {
        NSString *s = [[NSString alloc] initWithBytes:text length:len encoding:NSUTF8StringEncoding];
        if (!s) return;
        NSPasteboard *p = NSPasteboard.generalPasteboard;
        [p prepareForNewContentsWithOptions:NSPasteboardContentsCurrentHostOnly];
        [p setString:s forType:NSPasteboardTypeString];
        [p setString:@"" forType:@"org.nspasteboard.ConcealedType"];
        [p setString:@"" forType:@"org.nspasteboard.TransientType"];
        NSInteger mine = secret = p.changeCount;
        static dispatch_once_t once;
        dispatch_once(&once, ^{
            [NSNotificationCenter.defaultCenter addObserverForName:NSApplicationWillTerminateNotification object:nil queue:nil usingBlock:^(NSNotification *n) { (void)n; fd_forget(); }];
        });
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(seconds * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
            if (secret == mine) fd_forget();
        });
    }
}
