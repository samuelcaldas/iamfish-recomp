/* Hooks the layer calls into other modules. Weak, so the layer links before they exist.
 * A missing hook makes the caller fail with a logged error, never a crash. The loader
 * declarations match switch/source/loader/loader_api.h and thread_block.h. */
#ifndef IAMFISH_ANDROID_HOOKS_H
#define IAMFISH_ANDROID_HOOKS_H

#include <stddef.h>
#include <stdint.h>

/* Loader: address of a symbol exported by one loaded library (by file name), or 0. */
uint64_t loader_symbol_in_library(const char *library, const char *symbol) __attribute__((weak));

/* Loader: calls callback for each loaded library; the first non-zero result stops the walk. */
int loader_iterate_phdr(int (*callback)(const void *info, size_t size, void *data), void *data)
    __attribute__((weak));

/* Loader: thread block for the calling thread (stack guard in TPIDR_EL0). Attach first in a
 * new thread, detach last. */
int iamfish_thread_attach(void) __attribute__((weak));
void iamfish_thread_detach(void) __attribute__((weak));

/* Game module: the native window that EGL and ANativeWindow use. */
void *iamfish_native_window(void) __attribute__((weak));

#endif /* IAMFISH_ANDROID_HOOKS_H */
