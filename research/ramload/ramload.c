/* ramload: takes memory the way a GPU does (dma-buf system heap, not movable, so it can
 * only come from the Normal zone), in steps, holds it, then gives it back.
 *   ramload <target MB> <hold s> [step MB] [floor MB]
 * Stops early if an allocation fails or Normal free drops below <floor MB> (default 200).
 * Everything is freed when it exits. */
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

struct dma_heap_allocation_data { uint64_t len; uint32_t fd; uint32_t fd_flags; uint64_t heap_flags; };
#define DMA_HEAP_IOCTL_ALLOC _IOWR('H', 0x0, struct dma_heap_allocation_data)

static long zone_free_mb(const char *zone) {
    FILE *f = fopen("/proc/zoneinfo", "r");
    char line[256]; int in = 0; long pages = -1;
    if (!f) return -1;
    while (fgets(line, sizeof line, f)) {
        if (!strncmp(line, "Node", 4)) in = strstr(line, zone) != NULL;
        else if (in && sscanf(line, " pages free %ld", &pages) == 1) break;
    }
    fclose(f);
    return pages < 0 ? -1 : pages / 256;
}

static long long psi_full_us(void) {
    FILE *f = fopen("/proc/pressure/memory", "r");
    char line[256]; long long t = -1;
    if (!f) return -1;
    while (fgets(line, sizeof line, f))
        if (!strncmp(line, "full", 4)) { char *p = strstr(line, "total="); if (p) t = atoll(p + 6); }
    fclose(f);
    return t;
}

static double now(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec + ts.tv_nsec / 1e9; }

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: ramload <target MB> <hold s> [step MB] [floor MB]\n"); return 2; }
    long target = atol(argv[1]), hold = atol(argv[2]);
    long step = argc > 3 ? atol(argv[3]) : 64, floor_mb = argc > 4 ? atol(argv[4]) : 200;
    const char *heaps[] = { "/dev/dma_heap/qcom,system", "/dev/dma_heap/system", NULL };
    int heap = -1;
    for (int i = 0; heaps[i] && heap < 0; i++)
        if ((heap = open(heaps[i], O_RDONLY | O_CLOEXEC)) >= 0) printf("heap %s\n", heaps[i]);
    if (heap < 0) { perror("no dma heap"); return 1; }
    double t0 = now(); long long s0 = psi_full_us();
    long have = 0; const char *why = "target reached";
    static int held[8192]; int nheld = 0;   /* the buffers taken, to give them back before the last line */
    printf("   t(s)  taken MB  Normal free  Movable free  stall ms\n");
    printf("%7.1f %9ld %12ld %13ld %9lld\n", 0.0, have, zone_free_mb("Normal"), zone_free_mb("Movable"), 0LL);
    while (have < target) {
        long nfree = zone_free_mb("Normal");
        if (nfree >= 0 && nfree < floor_mb) { why = "Normal free below the floor"; break; }
        struct dma_heap_allocation_data d = { .len = (uint64_t)step << 20, .fd_flags = O_RDWR | O_CLOEXEC };
        if (ioctl(heap, DMA_HEAP_IOCTL_ALLOC, &d) < 0) { why = "allocation failed"; perror("alloc"); break; }
        have += step;  /* the fd is kept open on purpose: that holds the memory */
        if (nheld < 8192) held[nheld++] = (int)d.fd;
        printf("%7.1f %9ld %12ld %13ld %9lld\n", now() - t0, have, zone_free_mb("Normal"),
               zone_free_mb("Movable"), (psi_full_us() - s0) / 1000);
        fflush(stdout);
        usleep(200000);
    }
    printf("stopped: %s, holding %ld MB for %ld s\n", why, have, hold);
    fflush(stdout);
    for (long i = 0; i < hold; i++) sleep(1);
    /* Given back here, so that the numbers in the last line are those after the release. They
     * used to be read while everything was still held. */
    for (int i = 0; i < nheld; i++) close(held[i]);
    usleep(500000);
    printf("%7.1f released; Normal free %ld, Movable free %ld, stall total %lld ms\n", now() - t0,
           zone_free_mb("Normal"), zone_free_mb("Movable"), (psi_full_us() - s0) / 1000);
    return 0;
}
