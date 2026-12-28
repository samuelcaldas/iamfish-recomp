/*
 * Pure EGL state for the Switch wrapper: the window-only config rule, fake pbuffers and the
 * context-binding table. The switch-mesa driver has no pbuffer configs and returns NULL from
 * eglCreatePbufferSurface, but libunity creates pbuffers during start-up. Handles here stand in
 * for them and bind as EGL_NO_SURFACE (the driver advertises KHR_surfaceless_context).
 */
#ifndef IAMFISH_GAME_EGL_H
#define IAMFISH_GAME_EGL_H

#include <stdint.h>

#define GAME_EGL_PBUFFER_BIT 0x0001u
#define GAME_EGL_WINDOW_BIT 0x0004u

/* Returns the requested EGL_SURFACE_TYPE mask without the pbuffer bit, or the window bit when nothing is left. */
uint32_t game_egl_window_only_mask(uint32_t requested);

typedef struct {
    int32_t width;
    int32_t height;
    int in_use;
} GameEglFakeSurface;

#define GAME_EGL_FAKE_SURFACES 8

/* Returns a fake surface handle, or NULL when the pool is full or the size is not positive. */
GameEglFakeSurface *game_egl_fake_alloc(int32_t width, int32_t height);

/* Returns 1 when handle is one of this module's fake surfaces (by identity, never dereferenced otherwise). */
int game_egl_fake_owns(const void *handle);

void game_egl_fake_release(const void *handle);

/* Records which thread holds a context and which surfaces it has. */
typedef struct {
    const void *context;
    uintptr_t owner_thread;
    const void *draw;
    const void *read;
} GameEglBinding;

#define GAME_EGL_BINDINGS 8

/* Returns 0 when the context may be made current on thread, -1 when another thread holds it. */
int game_egl_binding_check(const void *context, uintptr_t thread);

/* Records the binding for thread after a successful make-current. A NULL context releases the thread's binding. */
void game_egl_binding_set(uintptr_t thread, const void *context, const void *draw, const void *read);

/* Returns the current binding of thread, or NULL when it has none. */
const GameEglBinding *game_egl_binding_for_thread(uintptr_t thread);

#endif /* IAMFISH_GAME_EGL_H */
