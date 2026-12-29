/* Logs each new peak of the heap, which holds everything: Unity, C#, textures and the library images. */
#include <malloc.h>
#include "game_memory_log.h"
#include "iamfish_exports.h"

#define STEP_BYTES (64u << 20)
#define FRAMES_BETWEEN_CHECKS 30u

extern char *fake_heap_start;
extern char *fake_heap_end;

void game_memory_log_frame(void) {
    static unsigned frames = 0;
    static size_t next_peak = 0;
    size_t used;
    if (frames++ % FRAMES_BETWEEN_CHECKS != 0) {
        return;
    }
    used = (size_t)mallinfo().uordblks;
    if (used < next_peak) {
        return;
    }
    iamfish_log("memory: %zu of %zu MiB in use", used >> 20, (size_t)(fake_heap_end - fake_heap_start) >> 20);
    next_peak = used + STEP_BYTES;
}
