// What Blood's toolkit lacks, on Linux: menus, the folder chooser, Trash and opening files. Main thread only. Drops and
// the clipboard are in hemo_x11_linux.c, videos and emoji in hemo_media_linux.c. There are no system shortcuts to run.
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <spawn.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

uint32_t hemo_menu_test(const uint8_t *lines, size_t len, uint8_t *out, size_t cap) { (void)lines; (void)len; (void)out; (void)cap; return 0; }

void hemo_keys_install(void) {}
void hemo_keys_post(uint32_t ch, uint32_t mods) { (void)ch; (void)mods; }
uint32_t hemo_keys_ran(uint8_t *out, size_t cap) { (void)out; (void)cap; return 0; }

// An absolute path as a C string, or NULL if there is nothing there. The caller frees it.
static char *existing(const uint8_t *path, size_t len) {
    if (len == 0 || path[0] != '/' || memchr(path, 0, len)) return NULL;
    char *p = strndup((const char *)path, len);
    struct stat st;
    if (p && lstat(p, &st) == 0) return p;
    free(p);
    return NULL;
}

// Runs a program without a shell, and waits for it. Returns whether it ended well.
static bool run(char *const argv[]) {
    extern char **environ;
    posix_spawn_file_actions_t quiet;
    if (posix_spawn_file_actions_init(&quiet) != 0) return false;
    posix_spawn_file_actions_addopen(&quiet, 0, "/dev/null", O_RDONLY, 0);
    posix_spawn_file_actions_addopen(&quiet, 1, "/dev/null", O_WRONLY, 0);
    posix_spawn_file_actions_addopen(&quiet, 2, "/dev/null", O_WRONLY, 0);
    pid_t pid;
    int bad = posix_spawn(&pid, argv[0], &quiet, NULL, argv, environ);
    posix_spawn_file_actions_destroy(&quiet);
    int status = 0;
    if (bad) return false;
    while (waitpid(pid, &status, 0) < 0) if (errno != EINTR) return false;
    return WIFEXITED(status) && WEXITSTATUS(status) == 0;
}

// In a session of its own, so that what opens outlives the app.
static void open_with_desktop(char *path) { run((char *[]){"/usr/bin/setsid", "-f", "/usr/bin/xdg-open", path, NULL}); }

void hemo_open_file(const uint8_t *path, size_t len) {
    char *p = existing(path, len);
    if (p) open_with_desktop(p);
    free(p);
}

// Asks the file manager to show a file in its folder, selected. Returns false when it can't.
static bool show_selected(const char *path) {
    char *list = malloc(strlen(path) * 3 + 16);
    if (!list) return false;
    char *to = list + sprintf(list, "['file://");
    // Encoded, so nothing in a name can end the text.
    for (const char *c = path; *c; c++) {
        if ((*c >= 'a' && *c <= 'z') || (*c >= 'A' && *c <= 'Z') || (*c >= '0' && *c <= '9') || strchr("/-_.", *c)) *to++ = *c;
        else to += sprintf(to, "%%%02X", (unsigned char)*c);
    }
    strcpy(to, "']");
    bool ok = run((char *[]){"/usr/bin/gdbus", "call", "--session", "--timeout", "4", "--dest", "org.freedesktop.FileManager1", "--object-path",
        "/org/freedesktop/FileManager1", "--method", "org.freedesktop.FileManager1.ShowItems", list, "", NULL});
    free(list);
    return ok;
}

// Opens a folder, or shows a file in its folder: never opens the file, which could run. Returns 0 if it is gone.
uint32_t hemo_reveal(const uint8_t *path, size_t len) {
    char *p = existing(path, len);
    if (!p) return 0;
    struct stat st;
    if (stat(p, &st) != 0 || !S_ISDIR(st.st_mode)) {
        if (show_selected(p)) { free(p); return 1; }
        char *slash = strrchr(p, '/');
        slash[slash == p ? 1 : 0] = '\0';
    }
    open_with_desktop(p);
    free(p);
    return 1;
}

// Moves a file or folder to the desktop's Trash, where it can be put back. Returns 1 when it did.
uint32_t hemo_trash(const uint8_t *path, size_t len) {
    char *p = existing(path, len);
    bool ok = p && run((char *[]){"/usr/bin/gio", "trash", "--", p, NULL});
    free(p);
    return ok;
}

// GTK, loaded only when it is first needed, so that nothing else depends on it.
static struct {
    void (*gtk_disable_setlocale)(void);
    int (*gtk_init_check)(int *, char ***);
    int (*gtk_events_pending)(void);
    int (*gtk_main_iteration)(void);
    void (*gtk_widget_destroy)(void *);
    void (*gtk_widget_show_all)(void *);
    void (*gtk_widget_set_sensitive)(void *, int);
    int (*gtk_widget_get_visible)(void *);
    void *(*gtk_file_chooser_dialog_new)(const char *, void *, int, const char *, ...);
    int (*gtk_dialog_run)(void *);
    char *(*gtk_file_chooser_get_filename)(void *);
    void (*gtk_file_chooser_set_current_name)(void *, const char *);
    int (*gtk_file_chooser_set_current_folder)(void *, const char *);
    void (*gtk_file_chooser_set_do_overwrite_confirmation)(void *, int);
    void *(*gtk_menu_new)(void);
    void *(*gtk_menu_item_new_with_label)(const char *);
    void *(*gtk_check_menu_item_new_with_label)(const char *);
    void (*gtk_check_menu_item_set_active)(void *, int);
    void *(*gtk_separator_menu_item_new)(void);
    void (*gtk_menu_item_set_submenu)(void *, void *);
    void (*gtk_menu_shell_append)(void *, void *);
    void (*gtk_menu_popup)(void *, void *, void *, void *, void *, unsigned, uint32_t);
    unsigned long (*g_signal_connect_data)(void *, const char *, void (*)(void), void *, void *, int);
    void *(*g_object_ref_sink)(void *);
    void (*g_object_unref)(void *);
    void (*g_free)(void *);
} G;

static bool gtk_ready(void) {
    static int state;
    if (state) return state > 0;
    state = -1;
    void *lib = dlopen("libgtk-3.so.0", RTLD_NOW | RTLD_LOCAL);
    if (!lib) return false;
#define LOAD(name) if (!(G.name = dlsym(lib, #name))) return false;
    LOAD(gtk_disable_setlocale) LOAD(gtk_init_check) LOAD(gtk_events_pending) LOAD(gtk_main_iteration)
    LOAD(gtk_widget_destroy) LOAD(gtk_widget_show_all) LOAD(gtk_widget_set_sensitive) LOAD(gtk_widget_get_visible)
    LOAD(gtk_file_chooser_dialog_new) LOAD(gtk_dialog_run) LOAD(gtk_file_chooser_get_filename)
    LOAD(gtk_file_chooser_set_current_name) LOAD(gtk_file_chooser_set_current_folder) LOAD(gtk_file_chooser_set_do_overwrite_confirmation)
    LOAD(gtk_menu_new) LOAD(gtk_menu_item_new_with_label) LOAD(gtk_check_menu_item_new_with_label) LOAD(gtk_check_menu_item_set_active)
    LOAD(gtk_separator_menu_item_new) LOAD(gtk_menu_item_set_submenu) LOAD(gtk_menu_shell_append) LOAD(gtk_menu_popup)
    LOAD(g_signal_connect_data) LOAD(g_object_ref_sink) LOAD(g_object_unref) LOAD(g_free)
#undef LOAD
    // The locale also sets how numbers are read, all over the app.
    G.gtk_disable_setlocale();
    if (!G.gtk_init_check(NULL, NULL)) return false;
    state = 1;
    return true;
}

static void gtk_settle(void) { while (G.gtk_events_pending()) G.gtk_main_iteration(); }

enum { CHOOSE_SAVE = 1, CHOOSE_FOLDER = 2, CANCEL = -6, ACCEPT = -3 };

// Runs a file chooser. Copies the path into out and returns its length, or 0 when cancelled.
static uint32_t run_chooser(void *d, uint8_t *out, size_t cap) {
    char *path = G.gtk_dialog_run(d) == ACCEPT ? G.gtk_file_chooser_get_filename(d) : NULL;
    G.gtk_widget_destroy(d);
    gtk_settle();
    size_t n = path ? strlen(path) : 0;
    if (n > cap) n = 0;
    if (n) memcpy(out, path, n);
    G.g_free(path);
    return (uint32_t)n;
}

// Asks for a folder with GTK's chooser. Copies the path into out and returns its length, or 0 when cancelled or when
// there is no GTK.
uint32_t hemo_pick_folder(uint8_t *out, size_t cap) {
    if (!gtk_ready()) return 0;
    void *d = G.gtk_file_chooser_dialog_new("Add project", NULL, CHOOSE_FOLDER, "_Cancel", CANCEL, "_Add project", ACCEPT, NULL);
    return d ? run_chooser(d, out, cap) : 0;
}

// The same for where to save a file, with a name and, if it is still there, a folder to start from. Asks before one that exists is replaced.
uint32_t hemo_pick_save(const uint8_t *name, size_t len, const uint8_t *folder, size_t folder_len, uint8_t *out, size_t cap) {
    if (!gtk_ready()) return 0;
    char *start = strndup((const char *)name, len);
    if (!start) return 0;
    void *d = G.gtk_file_chooser_dialog_new("Save as", NULL, CHOOSE_SAVE, "_Cancel", CANCEL, "_Save", ACCEPT, NULL);
    if (d) {
        G.gtk_file_chooser_set_do_overwrite_confirmation(d, 1);
        char *in = existing(folder, folder_len);
        if (in) G.gtk_file_chooser_set_current_folder(d, in);
        free(in);
        G.gtk_file_chooser_set_current_name(d, start);
    }
    free(start);
    return d ? run_chooser(d, out, cap) : 0;
}

// Menus. Each line is a depth (0 or 1), a flag (t ticked, g gray, - separator, . plain) and a label.
static uint32_t g_chosen;
static bool g_menu_done;
static void on_choose(void *item, void *line) { (void)item; g_chosen = (uint32_t)(uintptr_t)line; }
static void on_menu_done(void *menu, void *data) { (void)menu; (void)data; g_menu_done = true; }

static void *build_menu(char *all) {
    void *menu = G.gtk_menu_new(), *sub = NULL, *last = NULL;
    uintptr_t n = 0;
    for (char *line = all, *next; line; line = next) {
        if ((next = strchr(line, '\n'))) *next++ = '\0';
        n++;
        if (strlen(line) < 2) continue;
        bool deep = line[0] == '1';
        if (deep && !sub && last) G.gtk_menu_item_set_submenu(last, sub = G.gtk_menu_new());
        if (!deep) sub = NULL;
        void *item;
        if (line[1] == '-') item = G.gtk_separator_menu_item_new();
        else if (line[1] == 't') {
            item = G.gtk_check_menu_item_new_with_label(line + 2);
            // Before it is connected, because this counts as choosing it.
            G.gtk_check_menu_item_set_active(item, 1);
        } else item = G.gtk_menu_item_new_with_label(line + 2);
        if (line[1] == 'g') G.gtk_widget_set_sensitive(item, 0);
        if (line[1] != '-') G.g_signal_connect_data(item, "activate", (void (*)(void))on_choose, (void *)n, NULL, 0);
        G.gtk_menu_shell_append(deep && sub ? sub : menu, item);
        if (!deep) last = item;
    }
    return menu;
}

// Shows a menu at the pointer and waits. Returns the number of the line chosen, from 1, 0 for none, or UINT32_MAX when
// a menu can't be shown, as under Wayland, where only the toolkit knows the pointer's place.
uint32_t hemo_menu(const uint8_t *lines, size_t len) {
    const char *wayland = getenv("WAYLAND_DISPLAY");
    if ((wayland && *wayland) || !gtk_ready()) return UINT32_MAX;
    char *all = strndup((const char *)lines, len);
    if (!all) return UINT32_MAX;
    void *menu = G.g_object_ref_sink(build_menu(all));
    free(all);
    g_chosen = 0;
    g_menu_done = false;
    G.g_signal_connect_data(menu, "selection-done", (void (*)(void))on_menu_done, NULL, NULL, 0);
    G.gtk_widget_show_all(menu);
    // The window holds the pointer until the button is let go, and GTK shows no menu before it can have it.
    bool shown = false;
    for (int i = 0; i < 200 && !shown; i++) {
        G.gtk_menu_popup(menu, NULL, NULL, NULL, NULL, 0, 0);
        gtk_settle();
        shown = G.gtk_widget_get_visible(menu) && !g_menu_done;
        if (!shown) usleep(10000);
    }
    while (shown && !g_menu_done && G.gtk_widget_get_visible(menu)) G.gtk_main_iteration();
    // The choice comes just after the menu has gone.
    gtk_settle();
    G.gtk_widget_destroy(menu);
    G.g_object_unref(menu);
    gtk_settle();
    return shown ? g_chosen : UINT32_MAX;
}
