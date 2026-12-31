/* Logs each new peak of the heap, which holds everything: Unity, C#, textures and the library images. */
#include <malloc.h>
#include "../android/android_memory_meter.h"
#include "../android/android_vm.h"
#include "game_gl_formats.h"
#include "game_memory_log.h"
#include "iamfish_exports.h"

#define STEP_BYTES (64u << 20)
#define FRAMES_BETWEEN_CHECKS 30u

extern char *fake_heap_start;
extern char *fake_heap_end;

/* What is left after the game's requests and pages: pictures and buffers of the graphics driver, libraries, this layer. */
static void log_holders(size_t used) {
    android_memory_totals game = android_memory_meter_now();
    size_t pages = android_vm_attached_bytes();
    size_t known = game.small + game.medium + game.large + pages;
    iamfish_log("memory: game %zu MiB below 64 KiB, %zu below 1 MiB, %zu larger; pages %zu; graphics and the rest %zu",
                game.small >> 20, game.medium >> 20, game.large >> 20, pages >> 20, used > known ? (used - known) >> 20 : 0);
}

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
    log_holders(used);
    game_gl_log_totals();
    next_peak = used + STEP_BYTES;
}
