// Native gaps in Blood's UI toolkit. Main thread only.
#import <AVFoundation/AVFoundation.h>
#import <AppKit/AppKit.h>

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
