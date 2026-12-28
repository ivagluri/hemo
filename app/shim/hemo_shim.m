// Native gaps in Blood's UI toolkit. Main thread only.
#import <AVFoundation/AVFoundation.h>
#import <AppKit/AppKit.h>
#import <objc/runtime.h>

static AVPlayer *g_player;
static AVPlayerItemVideoOutput *g_out;
static id g_loop;

// Opens a video, paused and looping, replacing the one before it. Frames are scaled to fit in
// max_w by max_h pixels. Returns width << 32 | height of its frames, or 0.
uint64_t hemo_video_open(const uint8_t *path, size_t len, uint32_t max_w, uint32_t max_h) {
    [g_player pause];
    if (g_loop) [NSNotificationCenter.defaultCenter removeObserver:g_loop];
    g_player = nil; g_out = nil; g_loop = nil;
    NSString *p = [[NSString alloc] initWithBytes:path length:len encoding:NSUTF8StringEncoding];
    if (!p || ![NSFileManager.defaultManager fileExistsAtPath:p]) return 0;
    AVURLAsset *asset = [AVURLAsset URLAssetWithURL:[NSURL fileURLWithPath:p] options:nil];
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
    // The replacement is asynchronous; a local file's tracks load fast enough to wait for.
    AVAssetTrack *track = [asset tracksWithMediaType:AVMediaTypeVideo].firstObject;
#pragma clang diagnostic pop
    if (!track) return 0;
    CGRect box = CGRectApplyAffineTransform((CGRect){.size = track.naturalSize}, track.preferredTransform);
    double w = fabs(box.size.width), h = fabs(box.size.height);
    if (!(w >= 1 && h >= 1)) return 0;
    double k = fmin(1.0, fmin(max_w / w, max_h / h));
    uint32_t pw = (uint32_t)fmax(2, round(w * k)), ph = (uint32_t)fmax(2, round(h * k));
    AVPlayerItem *item = [AVPlayerItem playerItemWithAsset:asset];
    g_out = [[AVPlayerItemVideoOutput alloc] initWithPixelBufferAttributes:@{
        (id)kCVPixelBufferPixelFormatTypeKey : @(kCVPixelFormatType_32BGRA),
        (id)kCVPixelBufferWidthKey : @(pw),
        (id)kCVPixelBufferHeightKey : @(ph),
    }];
    [item addOutput:g_out];
    g_player = [AVPlayer playerWithPlayerItem:item];
    g_player.actionAtItemEnd = AVPlayerActionAtItemEndNone;
    __weak AVPlayer *weak = g_player;
    g_loop = [NSNotificationCenter.defaultCenter addObserverForName:AVPlayerItemDidPlayToEndTimeNotification
                                                             object:item queue:NSOperationQueue.mainQueue
                                                         usingBlock:^(NSNotification *n) { (void)n; [weak seekToTime:kCMTimeZero]; }];
    return ((uint64_t)pw << 32) | ph;
}

void hemo_video_play(uint32_t on) { if (on) [g_player play]; else [g_player pause]; }

// Copies the current frame, tightly packed, when a new one is due. Returns 1 when it did.
uint32_t hemo_video_frame(uint8_t *out, size_t cap) {
    if (!g_out) return 0;
    CMTime t = [g_out itemTimeForHostTime:CACurrentMediaTime()];
    if (![g_out hasNewPixelBufferForItemTime:t]) return 0;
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

// macOS puts Emoji & Symbols, Start Dictation and others in the menus with Fn (Globe) shortcuts.
// Blood's event loop offers only Command shortcuts to the menus, and never those in Edit, so these
// are run here as the events are fetched.
static bool g_keys_test;
static NSString *g_keys_ran = @"";

static const NSEventModifierFlags MODS = NSEventModifierFlagCommand | NSEventModifierFlagOption |
    NSEventModifierFlagControl | NSEventModifierFlagShift | NSEventModifierFlagFunction;

static NSMenuItem *find_item(NSMenu *menu, NSString *key, NSEventModifierFlags mods) {
    for (NSMenuItem *i in menu.itemArray) {
        if (i.submenu) {
            NSMenuItem *in = find_item(i.submenu, key, mods);
            if (in) return in;
        } else if (i.action && (i.keyEquivalentModifierMask & MODS) == mods && [i.keyEquivalent.lowercaseString isEqualToString:key]) {
            return i;
        }
    }
    return nil;
}

static bool run_system_key(NSEvent *e) {
    NSEventModifierFlags mods = e.modifierFlags & MODS;
    NSString *key = e.charactersIgnoringModifiers.lowercaseString;
    // Arrows, Home and the like also carry the Fn flag. Those are the app's.
    if (key.length != 1 || [key characterAtIndex:0] < 32 || [key characterAtIndex:0] >= 0xF700) return false;
    bool fn = (mods & NSEventModifierFlagFunction) && !(mods & NSEventModifierFlagCommand);
    bool palette = mods == (NSEventModifierFlagCommand | NSEventModifierFlagControl) && [key isEqualToString:@" "];
    if (!fn && !palette) return false;
    NSMenuItem *i = find_item(NSApp.mainMenu, key, mods);
    if (!i) return false;
    if (g_keys_test) g_keys_ran = NSStringFromSelector(i.action);
    // After this event fetch, because dictation asks the app questions before it returns. Not through
    // the main queue: it would stay blocked until the action is over, and answers may need it.
    else if (!e.isARepeat) {
        CFRunLoopPerformBlock(CFRunLoopGetMain(), kCFRunLoopCommonModes, ^{ [NSApp sendAction:i.action to:i.target from:i]; });
        CFRunLoopWakeUp(CFRunLoopGetMain());
    }
    return true;
}

void hemo_keys_install(void) {
    static bool done;
    if (done) return;
    done = true;
    SEL sel = @selector(nextEventMatchingMask:untilDate:inMode:dequeue:);
    Method m = class_getInstanceMethod(NSApplication.class, sel);
    typedef NSEvent *(*Next)(id, SEL, NSEventMask, NSDate *, NSRunLoopMode, BOOL);
    Next next = (Next)method_getImplementation(m);
    method_setImplementation(m, imp_implementationWithBlock(^NSEvent *(id app, NSEventMask mask, NSDate *until, NSRunLoopMode mode, BOOL take) {
        NSEvent *e = next(app, sel, mask, until, mode, take);
        // To the loop, nil means that nothing came.
        if (take && e.type == NSEventTypeKeyDown && run_system_key(e)) return nil;
        // AppKit watches these for shortcuts such as pressing Control twice. Blood keeps them to itself.
        if (take && e.type == NSEventTypeFlagsChanged) [app sendEvent:e];
        return e;
    }));
}

// For tests: sends a key through the app's own queue. From then on, menu actions are noted, not run.
void hemo_keys_post(uint32_t ch, uint32_t mods) {
    g_keys_test = true;
    g_keys_ran = @"";
    NSString *s = [NSString stringWithFormat:@"%C", (unichar)ch];
    [NSApp postEvent:[NSEvent keyEventWithType:NSEventTypeKeyDown location:NSZeroPoint modifierFlags:mods timestamp:0
                                  windowNumber:0 context:nil characters:s charactersIgnoringModifiers:s isARepeat:NO keyCode:0] atStart:NO];
}

uint32_t hemo_keys_ran(uint8_t *out, size_t cap) {
    NSData *d = [g_keys_ran dataUsingEncoding:NSUTF8StringEncoding];
    size_t n = MIN(d.length, cap);
    memcpy(out, d.bytes, n);
    return (uint32_t)n;
}

// Files dropped on the window.
extern uint64_t blood_ui_post_event(uint64_t host, uint64_t kind, uint64_t mods, int64_t a, int64_t b);
static uint64_t g_host;
static NSView *g_view;
static NSMutableArray<NSString *> *g_drops;

static NSArray<NSURL *> *dropped_files(NSPasteboard *p) {
    return [p readObjectsForClasses:@[ NSURL.class ] options:@{NSPasteboardURLReadingFileURLsOnlyKey : @YES}];
}

static NSDragOperation drag_entered(id self, SEL _cmd, id<NSDraggingInfo> info) {
    (void)self; (void)_cmd;
    NSPasteboard *p = info.draggingPasteboard;
    bool ok = dropped_files(p).count > 0 || [p availableTypeFromArray:@[ NSPasteboardTypePNG, NSPasteboardTypeTIFF ]];
    return ok ? NSDragOperationCopy : NSDragOperationNone;
}

static BOOL perform_drag(id self, SEL _cmd, id<NSDraggingInfo> info) {
    (void)self; (void)_cmd;
    NSPasteboard *p = info.draggingPasteboard;
    NSUInteger before = g_drops.count;
    for (NSURL *u in dropped_files(p)) if (u.path) [g_drops addObject:u.path];
    if (g_drops.count == before) {
        // A picture dragged out of a web page has no file, so give it one.
        NSData *data = [p dataForType:NSPasteboardTypePNG] ?: [p dataForType:NSPasteboardTypeTIFF];
        NSBitmapImageRep *rep = data ? [NSBitmapImageRep imageRepWithData:data] : nil;
        NSData *png = [rep representationUsingType:NSBitmapImageFileTypePNG properties:@{}];
        NSString *path = [NSTemporaryDirectory() stringByAppendingPathComponent:
            [NSString stringWithFormat:@"dropped-%@.png", [NSUUID.UUID.UUIDString substringToIndex:8]]];
        if (png && [png writeToFile:path atomically:YES]) [g_drops addObject:path];
    }
    blood_ui_post_event(g_host, 0x4002, 0, 0, 0);
    return g_drops.count > before;
}

static NSView *metal_view(NSView *v) {
    if ([NSStringFromClass(v.class) isEqualToString:@"UiMetalView"]) return v;
    for (NSView *s in v.subviews) {
        NSView *hit = metal_view(s);
        if (hit) return hit;
    }
    return nil;
}

// Adds drop handlers to the toolkit's view. Off-screen windows have no view and get none.
void hemo_drops_install(uint64_t host) {
    g_host = host;
    g_drops = [NSMutableArray array];
    for (NSWindow *w in NSApp.windows) {
        NSView *v = metal_view(w.contentView.superview ?: w.contentView);
        if (!v) continue;
        class_addMethod(v.class, @selector(draggingEntered:), (IMP)drag_entered, "Q@:@");
        class_addMethod(v.class, @selector(draggingUpdated:), (IMP)drag_entered, "Q@:@");
        class_addMethod(v.class, @selector(performDragOperation:), (IMP)perform_drag, "c@:@");
        [v registerForDraggedTypes:@[ NSPasteboardTypeFileURL, NSPasteboardTypePNG, NSPasteboardTypeTIFF ]];
        g_view = v;
        return;
    }
}

// Copies the oldest dropped path into out and returns its length, or 0.
uint32_t hemo_drops_take(uint8_t *out, size_t cap) {
    if (g_drops.count == 0) return 0;
    NSData *d = [g_drops[0] dataUsingEncoding:NSUTF8StringEncoding];
    [g_drops removeObjectAtIndex:0];
    if (d.length > cap) return 0;
    memcpy(out, d.bytes, d.length);
    return (uint32_t)d.length;
}

@interface HemoFakeDrag : NSObject
@property NSPasteboard *draggingPasteboard;
@end
@implementation HemoFakeDrag
@end

// For tests: a drop from a private pasteboard. A path starting with "data:" is dropped as bare
// picture data, as a browser does.
uint32_t hemo_drops_test(const uint8_t *path, size_t len) {
    NSString *p = [[NSString alloc] initWithBytes:path length:len encoding:NSUTF8StringEncoding];
    HemoFakeDrag *f = [HemoFakeDrag new];
    f.draggingPasteboard = [NSPasteboard pasteboardWithUniqueName];
    if ([p hasPrefix:@"data:"]) [f.draggingPasteboard setData:[NSData dataWithContentsOfFile:[p substringFromIndex:5]] forType:NSPasteboardTypePNG];
    else [f.draggingPasteboard writeObjects:@[ [NSURL fileURLWithPath:p].absoluteURL ]];
    id<NSDraggingInfo> info = (id)f;
    BOOL ok = [g_view respondsToSelector:@selector(performDragOperation:)] && [(id)g_view draggingEntered:info] == NSDragOperationCopy
        && [(id)g_view performDragOperation:info];
    [f.draggingPasteboard releaseGlobally];
    return ok;
}

// Moves a file or folder to the Trash, where it can be put back. Returns 1 when it did.
uint32_t hemo_trash(const uint8_t *path, size_t len) {
    NSString *p = [[NSString alloc] initWithBytes:path length:len encoding:NSUTF8StringEncoding];
    return p && [NSFileManager.defaultManager trashItemAtURL:[NSURL fileURLWithPath:p] resultingItemURL:nil error:nil];
}

// Asks for a folder. Copies its path into out and returns its length, or 0 when cancelled.
uint32_t hemo_pick_folder(uint8_t *out, size_t cap) {
    NSOpenPanel *panel = [NSOpenPanel openPanel];
    panel.canChooseFiles = NO;
    panel.canChooseDirectories = YES;
    panel.canCreateDirectories = YES;
    panel.prompt = @"Add project";
    if ([panel runModal] != NSModalResponseOK) return 0;
    NSData *d = [panel.URL.path dataUsingEncoding:NSUTF8StringEncoding];
    if (!d || d.length > cap) return 0;
    memcpy(out, d.bytes, d.length);
    return (uint32_t)d.length;
}
