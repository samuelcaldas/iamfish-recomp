/* Hooks the layer calls into other modules. Weak, so the layer links before they exist.
 * A missing hook makes the caller fail with a logged error, never a crash. The thread
 * declarations match switch/source/loader/thread_block.h. */
#ifndef IAMFISH_ANDROID_HOOKS_H
#define IAMFISH_ANDROID_HOOKS_H

#include <stddef.h>
#include <stdint.h>

#include "../loader/loader_api.h"
#include "android_config.h"

/* Loader services, described in loader_api.h. */
extern __typeof__(loader_symbol_in_library) loader_symbol_in_library __attribute__((weak));
extern __typeof__(loader_iterate_phdr) loader_iterate_phdr __attribute__((weak));

/* Loader: thread block for the calling thread (stack guard in TPIDR_EL0). Attach first in a
 * new thread, detach last. */
int iamfish_thread_attach(void) __attribute__((weak));
void iamfish_thread_detach(void) __attribute__((weak));

/* Game module: the native window that EGL and ANativeWindow use. */
void *iamfish_native_window(void) __attribute__((weak));

/* Game module: pixels of the screen, which depend on the console mode at start-up. */
void iamfish_display_size(int32_t *width, int32_t *height) __attribute__((weak));

static inline int32_t android_display_side(int wants_height)
{
    int32_t width = ANDROID_DISPLAY_WIDTH;
    int32_t height = ANDROID_DISPLAY_HEIGHT;
    if (iamfish_display_size != NULL) {
        iamfish_display_size(&width, &height);
    }
    return wants_height ? height : width;
}

/* Game module: address of a GL or EGL function by name, or NULL. */
void *iamfish_graphics_symbol(const char *name) __attribute__((weak));

#endif /* IAMFISH_ANDROID_HOOKS_H */
