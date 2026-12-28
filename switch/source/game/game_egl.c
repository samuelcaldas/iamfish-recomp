/* Pure EGL state. Plain statics: the EGL wrapper calls these from the thread that owns the binding. */
#include "game_egl.h"
#include <stddef.h>

uint32_t game_egl_window_only_mask(uint32_t requested) {
    uint32_t mask = requested & ~GAME_EGL_PBUFFER_BIT;
    return mask != 0 ? mask : GAME_EGL_WINDOW_BIT;
}

static GameEglFakeSurface g_fake[GAME_EGL_FAKE_SURFACES];

GameEglFakeSurface *game_egl_fake_alloc(int32_t width, int32_t height) {
    if (width <= 0 || height <= 0) {
        return NULL;
    }
    for (int i = 0; i < GAME_EGL_FAKE_SURFACES; i++) {
        if (!g_fake[i].in_use) {
            g_fake[i].in_use = 1;
            g_fake[i].width = width;
            g_fake[i].height = height;
            return &g_fake[i];
        }
    }
    return NULL;
}

int game_egl_fake_owns(const void *handle) {
    for (int i = 0; i < GAME_EGL_FAKE_SURFACES; i++) {
        if (handle == (const void *)&g_fake[i]) {
            return g_fake[i].in_use;
        }
    }
    return 0;
}

void game_egl_fake_release(const void *handle) {
    for (int i = 0; i < GAME_EGL_FAKE_SURFACES; i++) {
        if (handle == (const void *)&g_fake[i]) {
            g_fake[i].in_use = 0;
            return;
        }
    }
}

static GameEglBinding g_bindings[GAME_EGL_BINDINGS];

static GameEglBinding *find_by_context(const void *context) {
    for (int i = 0; i < GAME_EGL_BINDINGS; i++) {
        if (g_bindings[i].context == context && context != NULL) {
            return &g_bindings[i];
        }
    }
    return NULL;
}

static GameEglBinding *find_by_thread(uintptr_t thread) {
    for (int i = 0; i < GAME_EGL_BINDINGS; i++) {
        if (g_bindings[i].context != NULL && g_bindings[i].owner_thread == thread) {
            return &g_bindings[i];
        }
    }
    return NULL;
}

static GameEglBinding *free_slot(void) {
    for (int i = 0; i < GAME_EGL_BINDINGS; i++) {
        if (g_bindings[i].context == NULL) {
            return &g_bindings[i];
        }
    }
    return NULL;
}

int game_egl_binding_check(const void *context, uintptr_t thread) {
    GameEglBinding *held = find_by_context(context);
    if (held == NULL || held->owner_thread == thread) {
        return 0;
    }
    return -1;
}

static void release_thread(uintptr_t thread) {
    GameEglBinding *previous = find_by_thread(thread);
    if (previous != NULL) {
        *previous = (GameEglBinding){ NULL, 0, NULL, NULL };
    }
}

void game_egl_binding_set(uintptr_t thread, const void *context, const void *draw, const void *read) {
    GameEglBinding *slot;
    release_thread(thread);
    if (context == NULL) {
        return;
    }
    slot = find_by_context(context);
    if (slot == NULL) {
        slot = free_slot();
    }
    if (slot == NULL) {
        return;
    }
    *slot = (GameEglBinding){ context, thread, draw, read };
}

const GameEglBinding *game_egl_binding_for_thread(uintptr_t thread) {
    return find_by_thread(thread);
}
