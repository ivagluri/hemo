// Turns hemo.png into hemo.icns: Apple's rounded shape, 824 of 1024 points wide, with a soft shadow.
// clang -fobjc-arc -framework AppKit make-icon.m -o /tmp/make-icon && /tmp/make-icon hemo.png hemo.iconset
#import <AppKit/AppKit.h>
int main(int argc, char **argv) {
    if (argc != 3) return 2;
    @autoreleasepool {
        NSImage *art = [[NSImage alloc] initWithContentsOfFile:@(argv[1])];
        if (!art) return 3;
        [NSFileManager.defaultManager createDirectoryAtPath:@(argv[2]) withIntermediateDirectories:YES attributes:nil error:nil];
        for (int pt = 16; pt <= 512; pt *= 2) for (int scale = 1; scale <= 2; scale++) {
            int px = pt * scale;
            NSBitmapImageRep *rep = [[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL pixelsWide:px pixelsHigh:px bitsPerSample:8
                samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSCalibratedRGBColorSpace bytesPerRow:0 bitsPerPixel:0];
            [NSGraphicsContext saveGraphicsState];
            NSGraphicsContext.currentContext = [NSGraphicsContext graphicsContextWithBitmapImageRep:rep];
            NSGraphicsContext.currentContext.imageInterpolation = NSImageInterpolationHigh;
            double k = px / 1024.0;
            NSRect box = NSMakeRect(100 * k, 100 * k, 824 * k, 824 * k);
            NSBezierPath *shape = [NSBezierPath bezierPathWithRoundedRect:box xRadius:185 * k yRadius:185 * k];
            [NSGraphicsContext saveGraphicsState];
            NSShadow *shadow = [NSShadow new];
            shadow.shadowColor = [NSColor colorWithWhite:0 alpha:0.35];
            shadow.shadowBlurRadius = 20 * k;
            shadow.shadowOffset = NSMakeSize(0, -10 * k);
            [shadow set];
            [[NSColor colorWithRed:0.1 green:0 blue:0.01 alpha:1] setFill];
            [shape fill];
            [NSGraphicsContext restoreGraphicsState];
            [shape addClip];
            [art drawInRect:box];
            [NSGraphicsContext restoreGraphicsState];
            NSString *name = [NSString stringWithFormat:@"%s/icon_%dx%d%@.png", argv[2], pt, pt, scale == 2 ? @"@2x" : @""];
            [[rep representationUsingType:NSBitmapImageFileTypePNG properties:@{}] writeToFile:name atomically:YES];
        }
    }
    return 0;
}
