// What Blood's toolkit lacks, on Linux. Main thread only. Not here yet: video, file drops, and pictures on the
// clipboard. The app shows menus itself, and there are no system shortcuts to run.
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <spawn.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

uint64_t hemo_video_open(const uint8_t *path, size_t len, uint32_t max_w, uint32_t max_h) { (void)path; (void)len; (void)max_w; (void)max_h; return 0; }
void hemo_video_play(uint32_t on) { (void)on; }
uint32_t hemo_video_frame(uint8_t *out, size_t cap) { (void)out; (void)cap; return 0; }

void hemo_drops_install(uint64_t host) { (void)host; }
uint32_t hemo_drops_take(uint8_t *out, size_t cap) { (void)out; (void)cap; return 0; }
uint32_t hemo_drops_test(const uint8_t *path, size_t len) { (void)path; (void)len; return 0; }
uint32_t hemo_paste(void) { return 0; }
uint32_t hemo_paste_test(const uint8_t *what, size_t what_len, const uint8_t *path, size_t len) { (void)what; (void)what_len; (void)path; (void)len; return 0; }
uint32_t hemo_copy_picture(const uint8_t *path, size_t len) { (void)path; (void)len; return 0; }

uint32_t hemo_menu(const uint8_t *lines, size_t len) { (void)lines; (void)len; return 0; }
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

// Opens a folder, or the folder a file is in: never the file, which could run. Returns 0 if it is gone.
uint32_t hemo_reveal(const uint8_t *path, size_t len) {
    char *p = existing(path, len);
    if (!p) return 0;
    struct stat st;
    if (stat(p, &st) != 0 || !S_ISDIR(st.st_mode)) {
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

// Asks for a folder with GTK's chooser, loaded only when it is first needed. Copies the path into out and returns its
// length, or 0 when cancelled or when there is no GTK.
uint32_t hemo_pick_folder(uint8_t *out, size_t cap) {
    static void *gtk;
    if (!gtk) gtk = dlopen("libgtk-3.so.0", RTLD_NOW | RTLD_LOCAL);
    if (!gtk) return 0;
    void (*keep_locale)(void) = dlsym(gtk, "gtk_disable_setlocale");
    int (*init)(int *, char ***) = dlsym(gtk, "gtk_init_check");
    void *(*make)(const char *, void *, int, const char *, ...) = dlsym(gtk, "gtk_file_chooser_dialog_new");
    int (*ask)(void *) = dlsym(gtk, "gtk_dialog_run");
    char *(*chosen)(void *) = dlsym(gtk, "gtk_file_chooser_get_filename");
    void (*destroy)(void *) = dlsym(gtk, "gtk_widget_destroy");
    int (*pending)(void) = dlsym(gtk, "gtk_events_pending");
    int (*step)(void) = dlsym(gtk, "gtk_main_iteration");
    void (*release)(void *) = dlsym(gtk, "g_free");
    if (!keep_locale || !init || !make || !ask || !chosen || !destroy || !pending || !step || !release) return 0;
    static bool ready;
    // The locale also sets how numbers are read, all over the app.
    if (!ready) keep_locale();
    if (!ready && !(ready = init(NULL, NULL))) return 0;
    enum { SELECT_FOLDER = 2, CANCEL = -6, ACCEPT = -3 };
    void *d = make("Add project", NULL, SELECT_FOLDER, "_Cancel", CANCEL, "_Add project", ACCEPT, NULL);
    if (!d) return 0;
    char *path = ask(d) == ACCEPT ? chosen(d) : NULL;
    destroy(d);
    while (pending()) step();
    size_t n = path ? strlen(path) : 0;
    if (n > cap) n = 0;
    if (n) memcpy(out, path, n);
    release(path);
    return (uint32_t)n;
}
