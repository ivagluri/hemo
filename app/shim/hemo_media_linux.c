// Videos through GStreamer, and emoji in color through Pango, on Linux. Both are loaded only when first needed: without
// them a video is a file to open, and emoji are left to the font. Main thread only.
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static struct {
    int (*gst_init_check)(int *, char ***, void **);
    void *(*gst_element_factory_make)(const char *, const char *);
    void *(*gst_parse_bin_from_description)(const char *, int, void **);
    void *(*gst_bin_get_by_name)(void *, const char *);
    char *(*gst_filename_to_uri)(const char *, void **);
    int (*gst_element_set_state)(void *, int);
    int (*gst_element_get_state)(void *, int *, int *, uint64_t);
    int (*gst_element_seek_simple)(void *, int, int, int64_t);
    void *(*gst_element_get_bus)(void *);
    void *(*gst_bus_pop_filtered)(void *, int);
    void (*gst_mini_object_unref)(void *);
    void (*gst_object_unref)(void *);
    void *(*gst_sample_get_buffer)(void *);
    void *(*gst_sample_get_caps)(void *);
    void *(*gst_caps_get_structure)(void *, unsigned);
    int (*gst_structure_get_int)(void *, const char *, int *);
    size_t (*gst_buffer_extract)(void *, size_t, void *, size_t);
    void (*g_object_set)(void *, const char *, ...);
    void (*g_clear_error)(void **);
    void (*g_free)(void *);
    void *(*gst_app_sink_try_pull_preroll)(void *, uint64_t);
    void *(*gst_app_sink_try_pull_sample)(void *, uint64_t);
} V;

static bool gst_ready(void) {
    static int state;
    if (state) return state > 0;
    state = -1;
    void *lib = dlopen("libgstreamer-1.0.so.0", RTLD_NOW | RTLD_LOCAL), *app = dlopen("libgstapp-1.0.so.0", RTLD_NOW | RTLD_LOCAL);
    if (!lib || !app) return false;
#define LOAD(from, name) if (!(V.name = dlsym(from, #name))) return false;
    LOAD(lib, gst_init_check) LOAD(lib, gst_element_factory_make) LOAD(lib, gst_parse_bin_from_description) LOAD(lib, gst_bin_get_by_name)
    LOAD(lib, gst_filename_to_uri) LOAD(lib, gst_element_set_state) LOAD(lib, gst_element_get_state) LOAD(lib, gst_element_seek_simple)
    LOAD(lib, gst_element_get_bus) LOAD(lib, gst_bus_pop_filtered) LOAD(lib, gst_mini_object_unref) LOAD(lib, gst_object_unref)
    LOAD(lib, gst_sample_get_buffer) LOAD(lib, gst_sample_get_caps) LOAD(lib, gst_caps_get_structure) LOAD(lib, gst_structure_get_int)
    LOAD(lib, gst_buffer_extract) LOAD(lib, g_object_set) LOAD(lib, g_clear_error) LOAD(lib, g_free)
    LOAD(app, gst_app_sink_try_pull_preroll) LOAD(app, gst_app_sink_try_pull_sample)
#undef LOAD
    void *error = NULL;
    if (!V.gst_init_check(NULL, NULL, &error)) { V.g_clear_error(&error); return false; }
    state = 1;
    return true;
}

enum { STATE_NULL = 1, STATE_PAUSED = 3, STATE_PLAYING = 4, FORMAT_TIME = 3, FLUSH_TO_KEY = 1 | 4, MESSAGE_EOS = 1 };
static void *g_player, *g_sink, *g_bus, *g_first;
static size_t g_size;

static void close_video(void) {
    if (g_first) V.gst_mini_object_unref(g_first);
    if (g_player) V.gst_element_set_state(g_player, STATE_NULL);
    if (g_bus) V.gst_object_unref(g_bus);
    if (g_sink) V.gst_object_unref(g_sink);
    if (g_player) V.gst_object_unref(g_player);
    g_player = g_sink = g_bus = g_first = NULL;
}

// Frames as RGBA, turned the way the file says, and no larger than asked.
static void *make_sink(uint32_t max_w, uint32_t max_h) {
    char text[400];
    for (int turned = 1; turned >= 0; turned--) {
        snprintf(text, sizeof text, "%s videoconvertscale ! video/x-raw,format=RGBA,pixel-aspect-ratio=1/1,width=[2,%u],height=[2,%u] ! appsink name=out max-buffers=2 drop=true",
            turned ? "videoflip video-direction=auto !" : "", max_w, max_h);
        void *error = NULL, *bin = V.gst_parse_bin_from_description(text, 1, &error);
        bool bad = error;
        V.g_clear_error(&error);
        if (bin && !bad) return bin;
        if (bin) V.gst_object_unref(bin);
    }
    return NULL;
}

// Opens a video, paused and looping, replacing the one before it. Frames are scaled to fit in max_w by max_h pixels.
// Returns width << 32 | height of its frames, or 0.
uint64_t hemo_video_open(const uint8_t *path, size_t len, uint32_t max_w, uint32_t max_h) {
    if (!gst_ready()) return 0;
    close_video();
    char *p = len && path[0] == '/' ? strndup((const char *)path, len) : NULL, *uri = p ? V.gst_filename_to_uri(p, NULL) : NULL;
    free(p);
    void *sink = uri ? make_sink(max_w, max_h) : NULL;
    g_player = sink ? V.gst_element_factory_make("playbin", NULL) : NULL;
    if (!g_player) {
        if (sink) V.gst_object_unref(sink);
        V.g_free(uri);
        return 0;
    }
    g_sink = V.gst_bin_get_by_name(sink, "out");
    V.g_object_set(g_player, "uri", uri, "video-sink", sink, NULL);
    V.g_free(uri);
    g_bus = V.gst_element_get_bus(g_player);
    V.gst_element_set_state(g_player, STATE_PAUSED);
    // A local file is ready in well under a second. One without a picture never is.
    int w = 0, h = 0;
    if (V.gst_element_get_state(g_player, NULL, NULL, 5000000000u) == 1) g_first = V.gst_app_sink_try_pull_preroll(g_sink, 0);
    if (g_first) {
        void *shape = V.gst_caps_get_structure(V.gst_sample_get_caps(g_first), 0);
        if (!V.gst_structure_get_int(shape, "width", &w) || !V.gst_structure_get_int(shape, "height", &h)) w = 0;
    }
    if (w < 1 || h < 1) { close_video(); return 0; }
    g_size = (size_t)w * (size_t)h * 4;
    return ((uint64_t)w << 32) | (uint32_t)h;
}

void hemo_video_play(uint32_t on) { if (g_player) V.gst_element_set_state(g_player, on ? STATE_PLAYING : STATE_PAUSED); }

// Copies the current frame, tightly packed, when a new one is due. Returns 1 when it did.
uint32_t hemo_video_frame(uint8_t *out, size_t cap) {
    if (!g_player) return 0;
    void *end = V.gst_bus_pop_filtered(g_bus, MESSAGE_EOS);
    if (end) {
        V.gst_mini_object_unref(end);
        V.gst_element_seek_simple(g_player, FORMAT_TIME, FLUSH_TO_KEY, 0);
    }
    void *sample = g_first ? g_first : V.gst_app_sink_try_pull_sample(g_sink, 0);
    g_first = NULL;
    if (!sample) return 0;
    bool ok = g_size <= cap && V.gst_buffer_extract(V.gst_sample_get_buffer(sample), 0, out, g_size) == g_size;
    V.gst_mini_object_unref(sample);
    return ok;
}

static struct {
    void *(*cairo_image_surface_create)(int, int, int);
    uint8_t *(*cairo_image_surface_get_data)(void *);
    int (*cairo_image_surface_get_stride)(void *);
    void (*cairo_surface_flush)(void *);
    void (*cairo_surface_destroy)(void *);
    void *(*cairo_create)(void *);
    void (*cairo_destroy)(void *);
    void (*cairo_scale)(void *, double, double);
    void (*cairo_translate)(void *, double, double);
    void (*cairo_set_source_rgb)(void *, double, double, double);
    void *(*pango_cairo_create_layout)(void *);
    void (*pango_cairo_show_layout)(void *, void *);
    void *(*pango_font_description_from_string)(const char *);
    void (*pango_font_description_free)(void *);
    void (*pango_layout_set_font_description)(void *, const void *);
    void (*pango_layout_set_text)(void *, const char *, int);
    void (*pango_layout_get_pixel_extents)(void *, int *, int *);
    int (*pango_layout_get_unknown_glyphs_count)(void *);
    void (*g_object_unref)(void *);
} E;

static bool pango_ready(void) {
    static int state;
    if (state) return state > 0;
    state = -1;
    void *lib = dlopen("libpangocairo-1.0.so.0", RTLD_NOW | RTLD_LOCAL);
    if (!lib) return false;
#define LOAD(name) if (!(E.name = dlsym(lib, #name))) return false;
    LOAD(cairo_image_surface_create) LOAD(cairo_image_surface_get_data) LOAD(cairo_image_surface_get_stride) LOAD(cairo_surface_flush)
    LOAD(cairo_surface_destroy) LOAD(cairo_create) LOAD(cairo_destroy) LOAD(cairo_scale) LOAD(cairo_translate) LOAD(cairo_set_source_rgb)
    LOAD(pango_cairo_create_layout) LOAD(pango_cairo_show_layout) LOAD(pango_font_description_from_string) LOAD(pango_font_description_free)
    LOAD(pango_layout_set_font_description) LOAD(pango_layout_set_text) LOAD(pango_layout_get_pixel_extents) LOAD(pango_layout_get_unknown_glyphs_count)
    LOAD(g_object_unref)
#undef LOAD
    state = 1;
    return true;
}

// Draws one emoji, however many code points it takes, into a square of `side` pixels as RGBA. Returns 1 when it did.
uint32_t hemo_emoji(const uint8_t *text, size_t len, uint32_t side, uint8_t *out, size_t cap) {
    if (!side || side > 512 || len > 256 || cap < (size_t)side * side * 4 || !pango_ready()) return 0;
    void *surface = E.cairo_image_surface_create(0, (int)side, (int)side), *c = E.cairo_create(surface), *layout = E.pango_cairo_create_layout(c);
    void *font = E.pango_font_description_from_string("Noto Color Emoji 64");
    E.pango_layout_set_font_description(layout, font);
    E.pango_font_description_free(font);
    E.pango_layout_set_text(layout, (const char *)text, (int)len);
    int ink[4] = {0};
    E.pango_layout_get_pixel_extents(layout, ink, NULL);
    bool ok = ink[2] > 0 && ink[3] > 0 && E.pango_layout_get_unknown_glyphs_count(layout) == 0;
    if (ok) {
        double k = (double)side / (ink[2] > ink[3] ? ink[2] : ink[3]);
        E.cairo_translate(c, (side - ink[2] * k) / 2, (side - ink[3] * k) / 2);
        E.cairo_scale(c, k, k);
        E.cairo_translate(c, -ink[0], -ink[1]);
        // For a font without colors.
        E.cairo_set_source_rgb(c, 0.85, 0.86, 0.85);
        E.pango_cairo_show_layout(c, layout);
        E.cairo_surface_flush(surface);
        const uint8_t *data = E.cairo_image_surface_get_data(surface);
        int row = E.cairo_image_surface_get_stride(surface);
        for (uint32_t y = 0; y < side; y++) for (uint32_t x = 0; x < side; x++) {
            uint32_t p, a;
            memcpy(&p, data + y * (size_t)row + x * 4, 4);
            a = p >> 24;
            uint8_t *to = out + (y * (size_t)side + x) * 4;
            // Cairo's colors are already multiplied by the alpha.
            for (int i = 0; i < 3; i++) to[i] = a ? (uint8_t)(((p >> (16 - 8 * i) & 255) * 255 + a / 2) / a) : 0;
            to[3] = (uint8_t)a;
        }
    }
    E.g_object_unref(layout);
    E.cairo_destroy(c);
    E.cairo_surface_destroy(surface);
    return ok;
}
