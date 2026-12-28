// Native gaps in Blood's UI toolkit: file drops and video frames. Main thread only.
#import <AVFoundation/AVFoundation.h>
#import <AppKit/AppKit.h>
#include <libproc.h>
#import <objc/runtime.h>

extern uint64_t blood_ui_post_event(uint64_t host, uint64_t kind, uint64_t mods, int64_t a, int64_t b);

static uint64_t g_host;
static NSView *g_view;
static NSMutableArray<NSString *> *g_drops;

static NSDragOperation drag_entered(id self, SEL _cmd, id<NSDraggingInfo> info) {
    (void)self; (void)_cmd;
    BOOL ok = [info.draggingPasteboard canReadObjectForClasses:@[ NSURL.class ]
                                                       options:@{NSPasteboardURLReadingFileURLsOnlyKey : @YES}];
    return ok ? NSDragOperationCopy : NSDragOperationNone;
}

static BOOL perform_drag(id self, SEL _cmd, id<NSDraggingInfo> info) {
    (void)self; (void)_cmd;
    NSArray<NSURL *> *urls = [info.draggingPasteboard readObjectsForClasses:@[ NSURL.class ]
                                                                   options:@{NSPasteboardURLReadingFileURLsOnlyKey : @YES}];
    for (NSURL *u in urls) if (u.path) [g_drops addObject:u.path];
    blood_ui_post_event(g_host, 0x4002, 0, 0, 0);
    return urls.count > 0;
}

static NSView *find_metal_view(NSView *v) {
    if ([NSStringFromClass(v.class) isEqualToString:@"UiMetalView"]) return v;
    for (NSView *s in v.subviews) {
        NSView *hit = find_metal_view(s);
        if (hit) return hit;
    }
    return nil;
}

// Adds drag-destination methods to the toolkit's view class. Returns 1 when installed.
int32_t hemo_drop_install(uint64_t host) {
    g_host = host;
    g_drops = [NSMutableArray array];
    for (NSWindow *w in NSApp.windows) {
        NSView *v = find_metal_view(w.contentView.superview ?: w.contentView);
        if (!v) continue;
        class_addMethod(v.class, @selector(draggingEntered:), (IMP)drag_entered, "Q@:@");
        class_addMethod(v.class, @selector(draggingUpdated:), (IMP)drag_entered, "Q@:@");
        class_addMethod(v.class, @selector(performDragOperation:), (IMP)perform_drag, "c@:@");
        [v registerForDraggedTypes:@[ NSPasteboardTypeFileURL ]];
        g_view = v;
        return 1;
    }
    return 0;
}

// Copies the oldest dropped path into out and returns its length, or 0.
uint64_t hemo_drop_take(uint8_t *out, size_t cap) {
    if (g_drops.count == 0) return 0;
    NSData *d = [g_drops[0] dataUsingEncoding:NSUTF8StringEncoding];
    [g_drops removeObjectAtIndex:0];
    if (d.length > cap) return 0;
    memcpy(out, d.bytes, d.length);
    return d.length;
}

@interface HemoFakeDrag : NSObject
@property NSPasteboard *draggingPasteboard;
@end
@implementation HemoFakeDrag
@end

// Runs the installed handlers with a private pasteboard. Does not cover AppKit's own drag routing.
int32_t hemo_drop_selftest(const uint8_t *path, size_t len) {
    NSString *p = [[NSString alloc] initWithBytes:path length:len encoding:NSUTF8StringEncoding];
    HemoFakeDrag *f = [HemoFakeDrag new];
    f.draggingPasteboard = [NSPasteboard pasteboardWithUniqueName];
    [f.draggingPasteboard writeObjects:@[ [NSURL fileURLWithPath:p].absoluteURL ]];
    id<NSDraggingInfo> info = (id)f;
    NSDragOperation op = [g_view draggingEntered:info];
    BOOL ok = op == NSDragOperationCopy && [g_view performDragOperation:info];
    [f.draggingPasteboard releaseGlobally];
    return ok;
}

static AVPlayer *g_player;
static AVPlayerItemVideoOutput *g_out;
static id g_loop;

// Opens a muted, looping video decoded at w by h BGRA pixels.
int32_t hemo_video_open(const uint8_t *path, size_t len, uint32_t w, uint32_t h) {
    NSString *p = [[NSString alloc] initWithBytes:path length:len encoding:NSUTF8StringEncoding];
    if (!p || ![NSFileManager.defaultManager fileExistsAtPath:p]) return 0;
    AVPlayerItem *item = [AVPlayerItem playerItemWithURL:[NSURL fileURLWithPath:p]];
    g_out = [[AVPlayerItemVideoOutput alloc] initWithPixelBufferAttributes:@{
        (id)kCVPixelBufferPixelFormatTypeKey : @(kCVPixelFormatType_32BGRA),
        (id)kCVPixelBufferWidthKey : @(w),
        (id)kCVPixelBufferHeightKey : @(h),
    }];
    [item addOutput:g_out];
    g_player = [AVPlayer playerWithPlayerItem:item];
    g_player.muted = YES;
    g_player.actionAtItemEnd = AVPlayerActionAtItemEndNone;
    __weak AVPlayer *weak = g_player;
    g_loop = [NSNotificationCenter.defaultCenter addObserverForName:AVPlayerItemDidPlayToEndTimeNotification
                                                             object:item queue:NSOperationQueue.mainQueue
                                                         usingBlock:^(NSNotification *n) { (void)n; [weak seekToTime:kCMTimeZero]; }];
    return 1;
}

void hemo_video_play(uint32_t on) { if (on) [g_player play]; else [g_player pause]; }

// Copies the current frame, tightly packed, when a new one is due. Returns 1 when it did.
uint32_t hemo_video_frame(uint8_t *out, size_t cap) {
    CMTime t = [g_out itemTimeForHostTime:CACurrentMediaTime()];
    if (!g_out || ![g_out hasNewPixelBufferForItemTime:t]) return 0;
    CVPixelBufferRef pb = [g_out copyPixelBufferForItemTime:t itemTimeForDisplay:NULL];
    if (!pb) return 0;
    CVPixelBufferLockBaseAddress(pb, kCVPixelBufferLock_ReadOnly);
    size_t w = CVPixelBufferGetWidth(pb), h = CVPixelBufferGetHeight(pb), row = CVPixelBufferGetBytesPerRow(pb);
    uint32_t ok = w * h * 4 <= cap;
    const uint8_t *src = CVPixelBufferGetBaseAddress(pb);
    if (ok) for (size_t y = 0; y < h; y++) memcpy(out + y * w * 4, src + y * row, w * 4);
    CVPixelBufferUnlockBaseAddress(pb, kCVPixelBufferLock_ReadOnly);
    CVPixelBufferRelease(pb);
    return ok;
}

// Memory as Activity Monitor counts it.
uint64_t hemo_footprint(void) {
    struct rusage_info_v4 ri;
    if (proc_pid_rusage(getpid(), RUSAGE_INFO_V4, (rusage_info_t *)&ri) != 0) return 0;
    return ri.ri_phys_footprint;
}

uint64_t hemo_cpu_ns(void) { return clock_gettime_nsec_np(CLOCK_PROCESS_CPUTIME_ID); }
