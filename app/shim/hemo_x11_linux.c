// Files dropped on the window, and files and pictures on the clipboard, under X11. The toolkit reads the window's own
// events and knows neither, so a window of ours stands in for it (XdndProxy) on a connection and a thread of its own.
#include <dlfcn.h>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include <xcb/xcb.h>

extern uint64_t blood_ui_post_event(uint64_t host, uint64_t kind, uint64_t mods, int64_t a, int64_t b);

typedef struct { uint8_t *at; size_t len; } Bytes;

enum { MOST = 256 << 20, WAIT_MS = 3000 };

// Paths waiting for the window loop.
static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;
static char **g_paths;
static size_t g_count, g_room;

static void queue_path(char *path) {
    pthread_mutex_lock(&g_lock);
    if (g_count == g_room) {
        size_t room = g_room ? g_room * 2 : 16;
        char **more = realloc(g_paths, room * sizeof *more);
        if (more) { g_paths = more; g_room = room; }
    }
    if (g_count < g_room) g_paths[g_count++] = path; else free(path);
    pthread_mutex_unlock(&g_lock);
}

// Copies the oldest path into out and returns its length, or 0.
uint32_t hemo_drops_take(uint8_t *out, size_t cap) {
    size_t n = 0;
    pthread_mutex_lock(&g_lock);
    while (g_count && !n) {
        char *path = g_paths[0];
        memmove(g_paths, g_paths + 1, --g_count * sizeof *g_paths);
        // One that is too long is left out, not the ones after it.
        if (strlen(path) <= cap) memcpy(out, path, n = strlen(path));
        free(path);
    }
    pthread_mutex_unlock(&g_lock);
    return (uint32_t)n;
}

// Pictures of other kinds, through GdkPixbuf, which comes with GTK.
static struct {
    void *(*gdk_pixbuf_loader_new)(void);
    int (*gdk_pixbuf_loader_write)(void *, const uint8_t *, size_t, void **);
    int (*gdk_pixbuf_loader_close)(void *, void **);
    void *(*gdk_pixbuf_loader_get_pixbuf)(void *);
    int (*gdk_pixbuf_save_to_bufferv)(void *, char **, size_t *, const char *, char **, char **, void **);
    uint8_t *(*gdk_pixbuf_get_pixels)(void *);
    int (*gdk_pixbuf_get_width)(void *);
    int (*gdk_pixbuf_get_height)(void *);
    int (*gdk_pixbuf_get_rowstride)(void *);
    int (*gdk_pixbuf_get_n_channels)(void *);
    void *(*gdk_pixbuf_new_from_file)(const char *, void **);
    void (*g_object_unref)(void *);
    void (*g_clear_error)(void **);
    void (*g_free)(void *);
} P;
static bool g_pixbuf;
static pthread_once_t g_once = PTHREAD_ONCE_INIT;
static void load_pixbuf(void) {
    void *lib = dlopen("libgdk_pixbuf-2.0.so.0", RTLD_NOW | RTLD_LOCAL);
#define LOAD(name) if (!lib || !(P.name = dlsym(lib, #name))) return;
    LOAD(gdk_pixbuf_loader_new) LOAD(gdk_pixbuf_loader_write) LOAD(gdk_pixbuf_loader_close) LOAD(gdk_pixbuf_loader_get_pixbuf)
    LOAD(gdk_pixbuf_get_pixels) LOAD(gdk_pixbuf_get_width) LOAD(gdk_pixbuf_get_height) LOAD(gdk_pixbuf_get_rowstride) LOAD(gdk_pixbuf_get_n_channels)
    LOAD(gdk_pixbuf_new_from_file) LOAD(gdk_pixbuf_save_to_bufferv) LOAD(g_object_unref) LOAD(g_clear_error) LOAD(g_free)
#undef LOAD
    g_pixbuf = true;
}

static bool is_png(Bytes b) { return b.len > 8 && memcmp(b.at, "\x89PNG\r\n\x1a\n", 8) == 0; }

// The picture as another kind of file. The caller frees it.
static Bytes convert(Bytes from, const char *kind) {
    pthread_once(&g_once, load_pixbuf);
    Bytes to = {0};
    if (!g_pixbuf || !from.len) return to;
    void *error = NULL, *loader = P.gdk_pixbuf_loader_new();
    bool ok = P.gdk_pixbuf_loader_write(loader, from.at, from.len, &error);
    P.g_clear_error(&error);
    ok = P.gdk_pixbuf_loader_close(loader, &error) && ok;
    P.g_clear_error(&error);
    void *picture = ok ? P.gdk_pixbuf_loader_get_pixbuf(loader) : NULL;
    char *made = NULL;
    size_t len = 0;
    if (picture && P.gdk_pixbuf_save_to_bufferv(picture, &made, &len, kind, NULL, NULL, &error) && (to.at = malloc(len))) {
        memcpy(to.at, made, len);
        to.len = len;
    }
    P.g_clear_error(&error);
    P.g_free(made);
    P.g_object_unref(loader);
    return to;
}

static Bytes read_file(const char *path) {
    Bytes b = {0};
    struct stat st;
    FILE *f = stat(path, &st) == 0 && S_ISREG(st.st_mode) && st.st_size > 0 && st.st_size <= MOST ? fopen(path, "rbe") : NULL;
    if (!f) return b;
    if ((b.at = malloc((size_t)st.st_size))) b.len = fread(b.at, 1, (size_t)st.st_size, f);
    fclose(f);
    return b;
}

// Gives a picture without a file one of its own.
static bool queue_picture(Bytes b, const char *verb) {
    Bytes png = is_png(b) ? b : convert(b, "png");
    if (!png.len) return false;
    const char *dir = getenv("TMPDIR");
    char path[4096];
    int n = snprintf(path, sizeof path, "%s/%s-XXXXXX.png", dir && *dir == '/' ? dir : "/tmp", verb);
    int fd = n > 0 && (size_t)n < sizeof path ? mkstemps(path, 4) : -1;
    bool ok = fd >= 0;
    for (size_t at = 0; ok && at < png.len;) {
        ssize_t wrote = write(fd, png.at + at, png.len - at);
        if (wrote > 0) at += (size_t)wrote; else ok = false;
    }
    if (fd >= 0) close(fd);
    if (fd >= 0 && !ok) unlink(path);
    char *kept = ok ? strdup(path) : NULL;
    if (kept) queue_path(kept);
    if (png.at != b.at) free(png.at);
    return kept;
}

static int hex(char c) { return c >= '0' && c <= '9' ? c - '0' : (c | 32) >= 'a' && (c | 32) <= 'f' ? (c | 32) - 'a' + 10 : -1; }

// Queues the files a list of addresses names, one a line. Other addresses are left out.
static bool queue_uris(Bytes b) {
    bool any = false;
    for (size_t at = 0; at < b.len;) {
        size_t end = at;
        while (end < b.len && b.at[end] != '\n' && b.at[end] != '\r' && b.at[end] != 0) end++;
        const char *line = (const char *)b.at + at;
        size_t len = end - at;
        at = end + 1;
        if (len < 8 || strncasecmp(line, "file://", 7) != 0) continue;
        line += 7; len -= 7;
        if (len > 9 && strncmp(line, "localhost/", 10) == 0) { line += 9; len -= 9; }
        char *path = *line == '/' ? malloc(len + 1) : NULL;
        if (!path) continue;
        size_t n = 0;
        bool ok = true;
        for (size_t i = 0; i < len; i++) {
            if (line[i] == '%' && i + 2 < len && hex(line[i + 1]) >= 0 && hex(line[i + 2]) >= 0) {
                path[n] = (char)(hex(line[i + 1]) << 4 | hex(line[i + 2]));
                i += 2;
            } else path[n] = line[i];
            if (!path[n++]) ok = false;
        }
        path[n] = 0;
        if (ok) { queue_path(path); any = true; } else free(path);
    }
    return any;
}

// What a drop or the clipboard holds: which kinds, and the data of one.
typedef struct Offer {
    bool (*has)(struct Offer *, const char *kind);
    Bytes (*get)(struct Offer *, const char *kind);
} Offer;

static const char *const PICTURES[] = { "image/png", "image/jpeg", "image/tiff", "image/bmp", "image/webp", "image/gif" };
static const char *const TEXTS[] = { "UTF8_STRING", "text/plain;charset=utf-8", "text/plain", "STRING" };

static const char *first_of(Offer *o, const char *const *kinds, size_t n) {
    for (size_t i = 0; i < n; i++) if (o->has(o, kinds[i])) return kinds[i];
    return NULL;
}
#define FIRST(o, kinds) first_of(o, kinds, sizeof kinds / sizeof *kinds)

// Queues the files offered, or else the picture. With `text_wins`, text wins over a picture, because many apps put a
// picture of the text beside it. Copied files win over text, which is then only their names.
static bool queue_offer(Offer *o, const char *verb, bool text_wins) {
    if (o->has(o, "text/uri-list")) {
        Bytes b = o->get(o, "text/uri-list");
        bool any = queue_uris(b);
        free(b.at);
        if (any) return true;
    }
    if (text_wins && FIRST(o, TEXTS)) return false;
    const char *kind = FIRST(o, PICTURES);
    if (!kind) return false;
    Bytes b = o->get(o, kind);
    bool any = queue_picture(b, verb);
    free(b.at);
    return any;
}

// A connection with a window to receive data at.
typedef struct { xcb_connection_t *c; xcb_window_t root, win; } Link;

static xcb_atom_t atom(Link *l, const char *name) {
    xcb_intern_atom_reply_t *r = xcb_intern_atom_reply(l->c, xcb_intern_atom(l->c, 0, (uint16_t)strlen(name), name), NULL);
    xcb_atom_t a = r ? r->atom : XCB_ATOM_NONE;
    free(r);
    return a;
}

static bool link_up(Link *l) {
    int screen = 0;
    l->c = xcb_connect(NULL, &screen);
    if (xcb_connection_has_error(l->c)) { xcb_disconnect(l->c); l->c = NULL; return false; }
    xcb_screen_iterator_t it = xcb_setup_roots_iterator(xcb_get_setup(l->c));
    for (; screen > 0 && it.rem > 1; screen--) xcb_screen_next(&it);
    l->root = it.data->root;
    l->win = xcb_generate_id(l->c);
    uint32_t values[] = { 1, XCB_EVENT_MASK_PROPERTY_CHANGE };
    xcb_create_window(l->c, 0, l->win, l->root, -10, -10, 1, 1, 0, XCB_WINDOW_CLASS_INPUT_ONLY, XCB_COPY_FROM_PARENT,
        XCB_CW_OVERRIDE_REDIRECT | XCB_CW_EVENT_MASK, values);
    xcb_flush(l->c);
    return true;
}

static int64_t now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000 + t.tv_nsec / 1000000; }

static void handle(Link *l, xcb_generic_event_t *e);

// The next event that is `kind` and about our window, or NULL when none came in time. Others are handled as ever.
static xcb_generic_event_t *await(Link *l, uint8_t kind, int64_t until) {
    for (;;) {
        xcb_generic_event_t *e;
        while ((e = xcb_poll_for_event(l->c))) {
            if ((e->response_type & 0x7f) == kind) return e;
            handle(l, e);
            free(e);
        }
        int64_t left = until - now_ms();
        if (left <= 0 || xcb_connection_has_error(l->c)) return NULL;
        xcb_flush(l->c);
        poll(&(struct pollfd){ .fd = xcb_get_file_descriptor(l->c), .events = POLLIN }, 1, (int)left);
    }
}

static bool append(Bytes *b, const void *from, size_t n) {
    if (n > MOST - b->len) return false;
    uint8_t *more = realloc(b->at, b->len + n + 1);
    if (!more) return false;
    memcpy(more + b->len, from, n);
    b->at = more;
    b->len += n;
    return true;
}

// Asks the owner of a selection for one kind of data and waits for it, in parts if it is big.
static Bytes fetch(Link *l, xcb_atom_t selection, xcb_atom_t target, xcb_timestamp_t when) {
    Bytes b = {0};
    xcb_atom_t prop = atom(l, "HEMO_DATA"), incr = atom(l, "INCR");
    xcb_delete_property(l->c, l->win, prop);
    xcb_convert_selection(l->c, l->win, selection, target, prop, when);
    int64_t until = now_ms() + WAIT_MS;
    bool got = false;
    while (!got) {
        xcb_selection_notify_event_t *n = (void *)await(l, XCB_SELECTION_NOTIFY, until);
        if (!n) return b;
        // Not an answer to an earlier question that we gave up on.
        bool ours = n->selection == selection && n->target == target, none = n->property == XCB_ATOM_NONE;
        free(n);
        if (ours && none) return b;
        got = ours;
    }
    bool parts = false;
    for (;;) {
        xcb_get_property_reply_t *r = xcb_get_property_reply(l->c, xcb_get_property(l->c, 1, l->win, prop, XCB_ATOM_ANY, 0, MOST / 4), NULL);
        if (!r) break;
        size_t n = (size_t)xcb_get_property_value_length(r);
        bool begins = !parts && r->type == incr, there = r->type != XCB_ATOM_NONE;
        if (!begins && there && n && !append(&b, xcb_get_property_value(r), n)) { free(r); break; }
        free(r);
        if (begins) parts = true; else if (!parts || (there && n == 0)) return b;
        // The next part has come when the property is set again.
        until = now_ms() + WAIT_MS;
        for (bool set = false; !set;) {
            xcb_property_notify_event_t *p = (void *)await(l, XCB_PROPERTY_NOTIFY, until);
            if (!p) { free(b.at); return (Bytes){0}; }
            set = p->window == l->win && p->atom == prop && p->state == XCB_PROPERTY_NEW_VALUE;
            free(p);
        }
    }
    free(b.at);
    return (Bytes){0};
}

// An offer by another program.
typedef struct { Offer o; Link *l; xcb_atom_t selection, *kinds; size_t count; xcb_timestamp_t when; } Selection;
static bool selection_has(Offer *o, const char *kind) {
    Selection *s = (Selection *)o;
    xcb_atom_t a = atom(s->l, kind);
    for (size_t i = 0; i < s->count; i++) if (s->kinds[i] == a) return true;
    return false;
}
static Bytes selection_get(Offer *o, const char *kind) {
    Selection *s = (Selection *)o;
    return fetch(s->l, s->selection, atom(s->l, kind), s->when);
}

// The thread that takes drops and gives out a copied picture.
static Link g_link;
static xcb_window_t g_window;
static uint64_t g_host;
static int g_wake[2] = { -1, -1 };
static pthread_cond_t g_copied = PTHREAD_COND_INITIALIZER;
static Bytes g_new, g_held;
static int g_copy_state;
static struct { xcb_window_t source; xcb_atom_t kinds[256]; size_t count; } g_drag;
static struct { xcb_atom_t enter, position, status, leave, drop, finished, selection, copy, types, clipboard, targets, png; } A;

static void tell(Link *l, xcb_window_t to, xcb_atom_t type, uint32_t one, uint32_t four, uint32_t two) {
    xcb_client_message_event_t m = { .response_type = XCB_CLIENT_MESSAGE, .format = 32, .window = to, .type = type };
    m.data.data32[0] = g_window;
    m.data.data32[1] = one;
    m.data.data32[2] = two;
    m.data.data32[4] = four;
    xcb_send_event(l->c, 0, to, 0, (const char *)&m);
    xcb_flush(l->c);
}

static void answer_request(Link *l, const xcb_selection_request_event_t *q) {
    xcb_selection_notify_event_t n = { .response_type = XCB_SELECTION_NOTIFY, .time = q->time, .requestor = q->requestor, .selection = q->selection, .target = q->target };
    xcb_atom_t prop = q->property ? q->property : q->target;
    if (q->selection == A.clipboard && g_held.len) {
        if (q->target == A.targets) {
            xcb_atom_t kinds[] = { A.targets, A.png };
            xcb_change_property(l->c, XCB_PROP_MODE_REPLACE, q->requestor, prop, XCB_ATOM_ATOM, 32, 2, kinds);
            n.property = prop;
        } else if (q->target == A.png) {
            xcb_change_property(l->c, XCB_PROP_MODE_REPLACE, q->requestor, prop, A.png, 8, (uint32_t)g_held.len, g_held.at);
            n.property = prop;
        }
    }
    xcb_send_event(l->c, 0, q->requestor, 0, (const char *)&n);
    xcb_flush(l->c);
}

static void handle(Link *l, xcb_generic_event_t *e) {
    if (l != &g_link) return;
    uint8_t kind = e->response_type & 0x7f;
    if (kind == XCB_SELECTION_REQUEST) { answer_request(l, (void *)e); return; }
    if (kind == XCB_SELECTION_CLEAR) {
        if (((xcb_selection_clear_event_t *)e)->selection == A.clipboard) { free(g_held.at); g_held = (Bytes){0}; }
        return;
    }
    if (kind != XCB_CLIENT_MESSAGE) return;
    const xcb_client_message_event_t *m = (void *)e;
    const uint32_t *d = m->data.data32;
    if (m->format != 32) return;
    if (m->type == A.enter) {
        g_drag.source = d[0];
        g_drag.count = 0;
        if (d[1] & 1) {
            xcb_get_property_reply_t *r = xcb_get_property_reply(l->c, xcb_get_property(l->c, 0, d[0], A.types, XCB_ATOM_ATOM, 0, 256), NULL);
            if (r) {
                g_drag.count = (size_t)xcb_get_property_value_length(r) / 4;
                memcpy(g_drag.kinds, xcb_get_property_value(r), g_drag.count * 4);
            }
            free(r);
        } else for (int i = 2; i < 5; i++) if (d[i]) g_drag.kinds[g_drag.count++] = d[i];
        return;
    }
    if (!g_drag.source || d[0] != g_drag.source) return;
    Selection s = { { selection_has, selection_get }, l, A.selection, g_drag.kinds, g_drag.count, XCB_CURRENT_TIME };
    if (m->type == A.position) {
        bool ok = selection_has(&s.o, "text/uri-list") || FIRST(&s.o, PICTURES);
        tell(l, d[0], A.status, ok, ok ? A.copy : 0, 0);
    } else if (m->type == A.leave) {
        g_drag.source = 0;
    } else if (m->type == A.drop) {
        s.when = d[2];
        g_drag.source = 0;
        bool ok = queue_offer(&s.o, "dropped", false);
        tell(l, m->data.data32[0], A.finished, ok, 0, ok ? A.copy : 0);
        blood_ui_post_event(g_host, 0x4002, 0, 0, 0);
    }
}

// Becomes the clipboard's owner when the window has a new picture for it.
static void take_copy(Link *l) {
    char gone[16];
    while (read(g_wake[0], gone, sizeof gone) == (ssize_t)sizeof gone) {}
    pthread_mutex_lock(&g_lock);
    if (g_new.len) {
        free(g_held.at);
        g_held = g_new;
        g_new = (Bytes){0};
        xcb_set_selection_owner(l->c, l->win, A.clipboard, XCB_CURRENT_TIME);
        xcb_get_selection_owner_reply_t *r = xcb_get_selection_owner_reply(l->c, xcb_get_selection_owner(l->c, A.clipboard), NULL);
        g_copy_state = r && r->owner == l->win ? 1 : -1;
        free(r);
        pthread_cond_signal(&g_copied);
    }
    pthread_mutex_unlock(&g_lock);
}

// Gives the window the icon that make-app.sh puts beside the program.
static void set_icon(Link *l) {
    char path[4096];
    ssize_t n = readlink("/proc/self/exe", path, sizeof path - 16);
    if (n <= 0) return;
    path[n] = 0;
    strcpy(strrchr(path, '/'), "/hemo.png");
    pthread_once(&g_once, load_pixbuf);
    void *error = NULL, *p = g_pixbuf && access(path, R_OK) == 0 ? P.gdk_pixbuf_new_from_file(path, &error) : NULL;
    if (g_pixbuf) P.g_clear_error(&error);
    if (!p) return;
    int w = P.gdk_pixbuf_get_width(p), h = P.gdk_pixbuf_get_height(p), row = P.gdk_pixbuf_get_rowstride(p);
    uint32_t *data = w <= 256 && h <= 256 && P.gdk_pixbuf_get_n_channels(p) == 4 ? malloc(((size_t)w * (size_t)h + 2) * 4) : NULL;
    if (data) {
        const uint8_t *from = P.gdk_pixbuf_get_pixels(p);
        data[0] = (uint32_t)w;
        data[1] = (uint32_t)h;
        for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
            const uint8_t *c = from + y * row + x * 4;
            data[2 + y * w + x] = (uint32_t)c[3] << 24 | (uint32_t)c[0] << 16 | (uint32_t)c[1] << 8 | c[2];
        }
        xcb_change_property(l->c, XCB_PROP_MODE_REPLACE, g_window, atom(l, "_NET_WM_ICON"), XCB_ATOM_CARDINAL, 32, (uint32_t)(w * h + 2), data);
    }
    free(data);
    P.g_object_unref(p);
}

static void *serve(void *none) {
    (void)none;
    Link *l = &g_link;
    set_icon(l);
    while (!xcb_connection_has_error(l->c)) {
        xcb_generic_event_t *e;
        while ((e = xcb_poll_for_event(l->c))) { handle(l, e); free(e); }
        struct pollfd fds[] = { { .fd = xcb_get_file_descriptor(l->c), .events = POLLIN }, { .fd = g_wake[0], .events = POLLIN } };
        xcb_flush(l->c);
        poll(fds, 2, -1);
        if (fds[1].revents) take_copy(l);
    }
    return NULL;
}

// The toolkit's window: this process's, at or below `at`.
static xcb_window_t find_window(Link *l, xcb_window_t at, xcb_atom_t pid, int depth) {
    xcb_get_property_reply_t *r = xcb_get_property_reply(l->c, xcb_get_property(l->c, 0, at, pid, XCB_ATOM_CARDINAL, 0, 1), NULL);
    bool ours = r && xcb_get_property_value_length(r) == 4 && *(uint32_t *)xcb_get_property_value(r) == (uint32_t)getpid();
    free(r);
    if (ours) return at;
    xcb_query_tree_reply_t *t = depth ? xcb_query_tree_reply(l->c, xcb_query_tree(l->c, at), NULL) : NULL;
    xcb_window_t found = 0;
    for (int i = 0; t && !found && i < xcb_query_tree_children_length(t); i++) found = find_window(l, xcb_query_tree_children(t)[i], pid, depth - 1);
    free(t);
    return found;
}

// Off-screen windows, and windows under Wayland, get no drops.
void hemo_drops_install(uint64_t host) {
    const char *wayland = getenv("WAYLAND_DISPLAY");
    if (g_host || (wayland && *wayland) || !link_up(&g_link)) return;
    Link *l = &g_link;
    g_window = find_window(l, l->root, atom(l, "_NET_WM_PID"), 3);
    if (!g_window || pipe2(g_wake, O_CLOEXEC | O_NONBLOCK) != 0) { xcb_disconnect(l->c); g_window = 0; return; }
    A.enter = atom(l, "XdndEnter"); A.position = atom(l, "XdndPosition"); A.status = atom(l, "XdndStatus"); A.leave = atom(l, "XdndLeave");
    A.drop = atom(l, "XdndDrop"); A.finished = atom(l, "XdndFinished"); A.selection = atom(l, "XdndSelection"); A.copy = atom(l, "XdndActionCopy");
    A.types = atom(l, "XdndTypeList"); A.clipboard = atom(l, "CLIPBOARD"); A.targets = atom(l, "TARGETS"); A.png = atom(l, "image/png");
    uint32_t version = 5;
    xcb_atom_t aware = atom(l, "XdndAware"), proxy = atom(l, "XdndProxy");
    xcb_window_t both[] = { l->win, g_window };
    for (int i = 0; i < 2; i++) {
        xcb_change_property(l->c, XCB_PROP_MODE_REPLACE, both[i], aware, XCB_ATOM_ATOM, 32, 1, &version);
        xcb_change_property(l->c, XCB_PROP_MODE_REPLACE, both[i], proxy, XCB_ATOM_WINDOW, 32, 1, &l->win);
    }
    xcb_flush(l->c);
    g_host = host;
    pthread_t t;
    if (pthread_create(&t, NULL, serve, NULL) == 0) pthread_detach(t); else g_host = 0;
}

// The toolkit makes the window larger along with its text, which can push its lower end off the screen. These two put
// back the size it had, and the toolkit takes what fits from what the window manager then reports.
static uint32_t g_size[2];
void hemo_size_hold(void) {
    g_size[0] = 0;
    if (!g_host) return;
    xcb_get_geometry_reply_t *r = xcb_get_geometry_reply(g_link.c, xcb_get_geometry(g_link.c, g_window), NULL);
    if (r) { g_size[0] = r->width; g_size[1] = r->height; }
    free(r);
}

void hemo_size_keep(void) {
    if (!g_host || !g_size[0]) return;
    // The toolkit asked over a connection of its own, and this has to come after it.
    usleep(20000);
    xcb_configure_window(g_link.c, g_window, XCB_CONFIG_WINDOW_WIDTH | XCB_CONFIG_WINDOW_HEIGHT, g_size);
    xcb_flush(g_link.c);
}

// Whether the window can be seen is not known here.
uint32_t hemo_window_seen(void) { return 1; }

// Takes files or a picture off the clipboard, to be collected like drops. Returns 0 when it holds text or nothing.
uint32_t hemo_paste(void) {
    static Link l;
    if (!g_host || (!l.c && !link_up(&l))) return 0;
    xcb_atom_t clipboard = atom(&l, "CLIPBOARD");
    xcb_get_selection_owner_reply_t *r = xcb_get_selection_owner_reply(l.c, xcb_get_selection_owner(l.c, clipboard), NULL);
    xcb_window_t owner = r ? r->owner : 0;
    free(r);
    // The toolkit holds only text, and couldn't answer while we wait for it.
    if (!owner || owner == g_window) return 0;
    Bytes kinds = fetch(&l, clipboard, atom(&l, "TARGETS"), XCB_CURRENT_TIME);
    Selection s = { { selection_has, selection_get }, &l, clipboard, (void *)kinds.at, kinds.len / 4, XCB_CURRENT_TIME };
    bool any = queue_offer(&s.o, "pasted", true);
    free(kinds.at);
    return any;
}

uint32_t hemo_copy_picture(const uint8_t *path, size_t len) {
    char *p = g_host && len && path[0] == '/' ? strndup((const char *)path, len) : NULL;
    if (!p) return 0;
    Bytes b = read_file(p);
    free(p);
    if (!is_png(b)) {
        Bytes png = convert(b, "png");
        free(b.at);
        b = png;
    }
    // It is given out in one piece.
    if (!b.len || b.len + 1024 > (size_t)xcb_get_maximum_request_length(g_link.c) * 4) { free(b.at); return 0; }
    struct timespec until;
    clock_gettime(CLOCK_REALTIME, &until);
    until.tv_sec += 2;
    pthread_mutex_lock(&g_lock);
    free(g_new.at);
    g_new = b;
    g_copy_state = 0;
    bool ok = write(g_wake[1], "c", 1) == 1;
    while (ok && !g_copy_state) if (pthread_cond_timedwait(&g_copied, &g_lock, &until) != 0) break;
    ok = g_copy_state == 1;
    pthread_mutex_unlock(&g_lock);
    return ok;
}

// For tests: an offer made up from a file. `what` has f for the file, p for its data as a PNG, t for its data as a TIFF
// and s for some text.
typedef struct { Offer o; const char *what, *path; } Pretend;
static bool pretend_has(Offer *o, const char *kind) {
    const char *what = ((Pretend *)o)->what;
    return strchr(what, strcmp(kind, "text/uri-list") == 0 ? 'f' : strcmp(kind, "image/png") == 0 ? 'p' : strcmp(kind, "image/tiff") == 0 ? 't' : strcmp(kind, "UTF8_STRING") == 0 ? 's' : '?');
}
static Bytes pretend_get(Offer *o, const char *kind) {
    const char *path = ((Pretend *)o)->path;
    if (strcmp(kind, "text/uri-list") == 0) {
        Bytes b = {0};
        append(&b, "file://", 7);
        for (; *path; path++) {
            char c[4];
            append(&b, c, (size_t)snprintf(c, sizeof c, *path == '/' || (*path > 32 && *path < 127 && *path != '%') ? "%c" : "%%%02X", (unsigned char)*path));
        }
        append(&b, "\r\n", 2);
        return b;
    }
    Bytes b = read_file(path);
    if (strcmp(kind, "image/png") == 0) return b;
    Bytes other = convert(b, "tiff");
    free(b.at);
    return other;
}

static uint32_t pretend(const char *what, const uint8_t *path, size_t len, const char *verb, bool text_wins) {
    char *p = strndup((const char *)path, len);
    Pretend o = { { pretend_has, pretend_get }, what, p };
    bool any = p && queue_offer(&o.o, verb, text_wins);
    free(p);
    return any;
}

// A path starting with "data:" is dropped as bare picture data, as a browser does.
uint32_t hemo_drops_test(const uint8_t *path, size_t len) {
    bool data = len > 5 && memcmp(path, "data:", 5) == 0;
    return pretend(data ? "p" : "f", data ? path + 5 : path, data ? len - 5 : len, "dropped", false);
}

uint32_t hemo_paste_test(const uint8_t *what, size_t what_len, const uint8_t *path, size_t len) {
    char w[8] = {0};
    memcpy(w, what, what_len < 7 ? what_len : 7);
    return pretend(w, path, len, "pasted", true);
}
