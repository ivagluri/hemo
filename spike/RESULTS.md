# Stage 0 results (2026-12-28, Blood 0.0.25)

Recommendation: stay with Blood for the interface. Nothing here calls for the SwiftUI fallback.

Run it by hand from the repository root: `./build/spike`. Run it by itself: `spike/run-auto.sh build/out [SECTIONS] [CHARS_PER_SECOND]`.

| Measurement | 233 rows | 19,005 rows |
|---|---|---|
| Program size (assets separate) | 2.6 MB | same |
| Start of `main` to first frame, including decoding the picture | 200 ms | 180 ms |
| Memory footprint | 101 MB | 115 MB |
| Adding a chunk of streamed text, median / worst | 0.02 / 0.1 ms | 0.1 / 2.0 ms |
| Building a frame, median / worst | 0.2 / 0.8 ms | 0.2 / 1.5 ms |
| Gap between frames while scrolling, median / p99 / worst | 13.3 / 17.1 / 17.1 ms | 13.3 / 17.2 / 29.7 ms |
| Laying everything out again at a new width | 0.2 ms | 16 ms |
| CPU while idle | 0.6% | 0.2% |

One run each, on a 75 Hz display, where a frame lasts 13.3 ms.

## Where each feature came from

- Pure Blood: Markdown rows, wrapping, syntax colors, selection, copying, scrolling, picture decoding.
- Shim (`shim/hemo_shim.m`): file drops, which Blood lists as reserved but not active, and video frames through AVFoundation.

## Tried by hand

Ivan confirmed smooth scrolling, dragging in a file, copying, typing and pasting. Copying on selection was added afterwards and has only been run with simulated input.

## Not proven yet

- The message box is a single-line field. The multi-line editor stage 2 needs was not tried.
- One picture and one video at a time. Video was muted, with no controls.
- Tables, links, light mode and VoiceOver were not tried.

## Learned

- Pause video when it is off screen; left playing, it used about 4% CPU.
- Read Blood's source at the `v0.0.25` tag. The default branch already has functions that release lacks.
- Lint warnings remain in this throwaway code: dropped picture-loading errors and an unused service.
