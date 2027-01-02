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

// A Mac window keeps its size when its text grows.
void hemo_size_hold(void) {}
void hemo_size_keep(void) {}

// 0 while no part of the window can be seen, such as behind another or in the Dock.
uint32_t hemo_window_seen(void) {
    for (NSWindow *w in NSApp.windows) if (w.isVisible && (w.occlusionState & NSWindowOcclusionStateVisible)) return 1;
    return 0;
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

// Queues the files on a pasteboard, or its picture as a new file. Returns whether there was anything.
static bool queue_files(NSPasteboard *p, NSString *verb) {
    NSUInteger before = g_drops.count;
    for (NSURL *u in dropped_files(p)) if (u.path) [g_drops addObject:u.path];
    if (g_drops.count == before) {
        // A picture from a web page or a screenshot has no file, so give it one.
        NSData *png = [p dataForType:NSPasteboardTypePNG];
        if (!png && [NSImage canInitWithPasteboard:p]) {
            NSData *tiff = [[NSImage alloc] initWithPasteboard:p].TIFFRepresentation;
            png = tiff ? [[NSBitmapImageRep imageRepWithData:tiff] representationUsingType:NSBitmapImageFileTypePNG properties:@{}] : nil;
        }
        // The folder the rest of the app uses, which a test can set.
        const char *temp = getenv("TMPDIR");
        NSString *path = [(temp && *temp ? @(temp) : NSTemporaryDirectory()) stringByAppendingPathComponent:
            [NSString stringWithFormat:@"%@-%@.png", verb, [NSUUID.UUID.UUIDString substringToIndex:8]]];
        if (png && [png writeToFile:path atomically:YES]) [g_drops addObject:path];
    }
    return g_drops.count > before;
}

static BOOL perform_drag(id self, SEL _cmd, id<NSDraggingInfo> info) {
    (void)self; (void)_cmd;
    bool any = queue_files(info.draggingPasteboard, @"dropped");
    blood_ui_post_event(g_host, 0x4002, 0, 0, 0);
    return any;
}

// Text wins over a picture, because many apps put a picture of the text beside it. Copied files win over
// text, which is then only their names.
static bool paste_from(NSPasteboard *p) {
    if (dropped_files(p).count == 0 && [p stringForType:NSPasteboardTypeString].length > 0) return false;
    return queue_files(p, @"pasted");
}

// Takes files or a picture off the clipboard, to be collected like drops. Returns 0 when it holds text or nothing.
uint32_t hemo_paste(void) { return paste_from(NSPasteboard.generalPasteboard); }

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

// For tests: the same from a private pasteboard. `what` has f for the file, p for its data as a PNG, t for
// its data as a TIFF and s for some text.
uint32_t hemo_paste_test(const uint8_t *what, size_t what_len, const uint8_t *path, size_t len) {
    NSString *w = [[NSString alloc] initWithBytes:what length:what_len encoding:NSUTF8StringEncoding];
    NSString *file = [[NSString alloc] initWithBytes:path length:len encoding:NSUTF8StringEncoding];
    NSPasteboard *p = [NSPasteboard pasteboardWithUniqueName];
    NSPasteboardItem *item = [NSPasteboardItem new];
    if ([w containsString:@"f"]) [item setString:[NSURL fileURLWithPath:file].absoluteString forType:NSPasteboardTypeFileURL];
    if ([w containsString:@"p"]) [item setData:[NSData dataWithContentsOfFile:file] forType:NSPasteboardTypePNG];
    if ([w containsString:@"t"]) [item setData:[[NSImage alloc] initWithContentsOfFile:file].TIFFRepresentation forType:NSPasteboardTypeTIFF];
    if ([w containsString:@"s"]) [item setString:@"words" forType:NSPasteboardTypeString];
    [p writeObjects:@[ item ]];
    bool any = paste_from(p);
    [p releaseGlobally];
    return any;
}

// Moves a file or folder to the Trash, where it can be put back. Returns 1 when it did.
uint32_t hemo_trash(const uint8_t *path, size_t len) {
    NSString *p = [[NSString alloc] initWithBytes:path length:len encoding:NSUTF8StringEncoding];
    return p && [NSFileManager.defaultManager trashItemAtURL:[NSURL fileURLWithPath:p] resultingItemURL:nil error:nil];
}

// Runs an open or save panel. Copies the path into out and returns its length, or 0 when cancelled.
static uint32_t run_panel(NSSavePanel *panel, uint8_t *out, size_t cap) {
    if ([panel runModal] != NSModalResponseOK) return 0;
    NSData *d = [panel.URL.path dataUsingEncoding:NSUTF8StringEncoding];
    if (!d || d.length > cap) return 0;
    memcpy(out, d.bytes, d.length);
    return (uint32_t)d.length;
}

// Asks for a folder.
uint32_t hemo_pick_folder(uint8_t *out, size_t cap) {
    NSOpenPanel *panel = [NSOpenPanel openPanel];
    panel.canChooseFiles = NO;
    panel.canChooseDirectories = YES;
    panel.canCreateDirectories = YES;
    panel.prompt = @"Add project";
    return run_panel(panel, out, cap);
}

// Asks where to save a file, with a name and, if it is still there, a folder to start from. Asks before one that exists is replaced.
uint32_t hemo_pick_save(const uint8_t *name, size_t len, const uint8_t *folder, size_t folder_len, uint8_t *out, size_t cap) {
    NSSavePanel *panel = [NSSavePanel savePanel];
    panel.canCreateDirectories = YES;
    panel.nameFieldStringValue = [[NSString alloc] initWithBytes:name length:len encoding:NSUTF8StringEncoding] ?: @"";
    NSString *in = [[NSString alloc] initWithBytes:folder length:folder_len encoding:NSUTF8StringEncoding];
    if (in.length && [NSFileManager.defaultManager fileExistsAtPath:in]) panel.directoryURL = [NSURL fileURLWithPath:in isDirectory:YES];
    return run_panel(panel, out, cap);
}

// Menus. Each line is a depth (0 or 1), a flag (t ticked, g gray, - separator, . plain) and a label.
@interface HemoMenuTarget : NSObject
@property NSInteger chosen;
- (void)choose:(NSMenuItem *)item;
@end
@implementation HemoMenuTarget
- (void)choose:(NSMenuItem *)item { self.chosen = item.tag; }
@end

static NSMenu *build_menu(const uint8_t *lines, size_t len, HemoMenuTarget *target) {
    NSString *all = [[NSString alloc] initWithBytes:lines length:len encoding:NSUTF8StringEncoding];
    NSMenu *menu = [NSMenu new], *sub = nil;
    menu.autoenablesItems = NO;
    NSInteger n = 0;
    for (NSString *line in [all componentsSeparatedByString:@"\n"]) {
        n++;
        if (line.length < 2) continue;
        bool deep = [line characterAtIndex:0] == '1';
        unichar flag = [line characterAtIndex:1];
        if (deep && !sub) {
            sub = [NSMenu new];
            sub.autoenablesItems = NO;
            menu.itemArray.lastObject.submenu = sub;
        }
        if (!deep) sub = nil;
        NSMenu *into = deep ? sub : menu;
        if (flag == '-') {
            [into addItem:NSMenuItem.separatorItem];
            continue;
        }
        NSMenuItem *item = [[NSMenuItem alloc] initWithTitle:[line substringFromIndex:2] action:@selector(choose:) keyEquivalent:@""];
        item.target = target;
        item.tag = n;
        item.enabled = flag != 'g';
        item.state = flag == 't' ? NSControlStateValueOn : NSControlStateValueOff;
        [into addItem:item];
    }
    return menu;
}

// Shows a menu at the pointer and waits. Returns the number of the line chosen, from 1, or 0.
uint32_t hemo_menu(const uint8_t *lines, size_t len) {
    HemoMenuTarget *target = [HemoMenuTarget new];
    NSUInteger held = NSEvent.pressedMouseButtons;
    NSWindow *w = NSApp.keyWindow;
    [build_menu(lines, len, target) popUpMenuPositioningItem:nil atLocation:NSEvent.mouseLocation inView:nil];
    // The menu swallowed the button's release, and the window is still waiting for it.
    for (int b = 0; b < 2; b++) {
        if (!(held & (1u << b)) || !w) continue;
        [NSApp postEvent:[NSEvent mouseEventWithType:b ? NSEventTypeRightMouseUp : NSEventTypeLeftMouseUp location:w.mouseLocationOutsideOfEventStream
                                       modifierFlags:0 timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:w.windowNumber
                                             context:nil eventNumber:0 clickCount:1 pressure:0] atStart:NO];
    }
    return (uint32_t)target.chosen;
}

// For tests: what the menu would hold, without showing it. Submenus are in brackets.
uint32_t hemo_menu_test(const uint8_t *lines, size_t len, uint8_t *out, size_t cap) {
    NSMutableString *s = [NSMutableString string];
    for (NSMenuItem *i in build_menu(lines, len, [HemoMenuTarget new]).itemArray) {
        [s appendFormat:@"%@%@", i.separatorItem ? @"-" : i.title, i.separatorItem ? @"" : !i.enabled ? @"~" : i.state ? @"*" : @""];
        for (NSMenuItem *k in i.submenu.itemArray) [s appendFormat:@"[%@%@]", k.separatorItem ? @"-" : k.title, k.state ? @"*" : @""];
        [s appendString:@"|"];
    }
    NSData *d = [s dataUsingEncoding:NSUTF8StringEncoding];
    size_t n = MIN(d.length, cap);
    memcpy(out, d.bytes, n);
    return (uint32_t)n;
}

static NSURL *file_url(const uint8_t *path, size_t len) {
    NSString *p = [[NSString alloc] initWithBytes:path length:len encoding:NSUTF8StringEncoding];
    return p.length && [NSFileManager.defaultManager fileExistsAtPath:p] ? [NSURL fileURLWithPath:p] : nil;
}

uint32_t hemo_reveal(const uint8_t *path, size_t len) {
    NSURL *u = file_url(path, len);
    if (u) [NSWorkspace.sharedWorkspace activateFileViewerSelectingURLs:@[ u ]];
    return u != nil;
}

void hemo_open_file(const uint8_t *path, size_t len) {
    NSURL *u = file_url(path, len);
    if (u) [NSWorkspace.sharedWorkspace openURL:u];
}

uint32_t hemo_copy_picture(const uint8_t *path, size_t len) {
    NSURL *u = file_url(path, len);
    NSImage *image = u ? [[NSImage alloc] initWithContentsOfURL:u] : nil;
    if (!image) return 0;
    [NSPasteboard.generalPasteboard clearContents];
    return [NSPasteboard.generalPasteboard writeObjects:@[ image ]];
}

// Only for Linux: macOS draws emoji as text.
uint32_t hemo_emoji(const uint8_t *text, size_t len, uint32_t side, uint8_t *out, size_t cap) {
    (void)text; (void)len; (void)side; (void)out; (void)cap;
    return 0;
}
