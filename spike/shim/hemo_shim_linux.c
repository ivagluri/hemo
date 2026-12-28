// The test window's shim on Linux: real measurements, no file drops or video yet.
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <time.h>
#include <unistd.h>

int32_t hemo_drop_install(uint64_t host) { (void)host; return 0; }
uint64_t hemo_drop_take(uint8_t *out, size_t cap) { (void)out; (void)cap; return 0; }
int32_t hemo_drop_selftest(const uint8_t *path, size_t len) { (void)path; (void)len; return 0; }

int32_t hemo_video_open(const uint8_t *path, size_t len, uint32_t w, uint32_t h) {
    (void)path; (void)len; (void)w; (void)h;
    return 0;
}
void hemo_video_play(uint32_t on) { (void)on; }
uint32_t hemo_video_frame(uint8_t *out, size_t cap) { (void)out; (void)cap; return 0; }

// Resident memory. Includes shared libraries, so it reads higher than the Mac's footprint.
uint64_t hemo_footprint(void) {
    unsigned long long total = 0, resident = 0;
    FILE *f = fopen("/proc/self/statm", "re");
    if (!f) return 0;
    int n = fscanf(f, "%llu %llu", &total, &resident);
    fclose(f);
    return n == 2 ? resident * (uint64_t)sysconf(_SC_PAGESIZE) : 0;
}

uint64_t hemo_cpu_ns(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t) != 0) return 0;
    return (uint64_t)t.tv_sec * 1000000000u + (uint64_t)t.tv_nsec;
}
