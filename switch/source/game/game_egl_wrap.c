/*
 * EGL wrappers over switch-mesa. Fake pbuffers bind as EGL_NO_SURFACE. Cross-thread binding is
 * refused by Mesa itself (eglcontext.c: EGL_BAD_ACCESS when ctx->Binding is another thread), so the
 * wrapper only adds the fake handling and the thread bookkeeping that GetCurrentSurface needs.
 */
#include "game_egl.h"
#include "game_egl_wrap.h"
#include "game_bridge.h"
#include "iamfish_exports.h"
#include <stdio.h>
#include <string.h>

#define WRAP_MAX_ATTRIBS 64

static uintptr_t current_thread(void) {
    return (uintptr_t)__builtin_thread_pointer();
}

static int is_fake(const void *handle) {
    return game_egl_fake_owns(handle);
}

static void *real_surface(void *handle) {
    return is_fake(handle) ? EGL_NO_SURFACE : handle;
}

/* Copies the attribute list up to EGL_NONE, rewriting EGL_SURFACE_TYPE. Returns 0, or -1 if it does not fit. */
static int copy_choose_attribs(const EGLint *in, EGLint out[WRAP_MAX_ATTRIBS]) {
    int n = 0;
    for (int i = 0; in[i] != EGL_NONE; i += 2) {
        if (n + 3 > WRAP_MAX_ATTRIBS) {
            return -1;
        }
        out[n] = in[i];
        out[n + 1] = in[i + 1];
        if (in[i] == EGL_SURFACE_TYPE) {
            out[n + 1] = (EGLint)game_egl_window_only_mask((uint32_t)in[i + 1]);
        }
        n += 2;
    }
    out[n] = EGL_NONE;
    return 0;
}

EGLBoolean iamfish_egl_choose_config(EGLDisplay dpy, const EGLint *attrib_list, EGLConfig *configs,
                                     EGLint config_size, EGLint *num_config) {
    EGLint attribs[WRAP_MAX_ATTRIBS];
    if (attrib_list == NULL || copy_choose_attribs(attrib_list, attribs) != 0) {
        return eglChooseConfig(dpy, attrib_list, configs, config_size, num_config);
    }
    return eglChooseConfig(dpy, attribs, configs, config_size, num_config);
}

static EGLint dimension_attribute(const EGLint *attrib_list, EGLint wanted, EGLint fallback) {
    for (int i = 0; attrib_list != NULL && attrib_list[i] != EGL_NONE; i += 2) {
        if (attrib_list[i] == wanted) {
            return attrib_list[i + 1];
        }
    }
    return fallback;
}

EGLSurface iamfish_egl_create_pbuffer_surface(EGLDisplay dpy, EGLConfig config, const EGLint *attrib_list) {
    GameEglFakeSurface *fake;
    (void)dpy;
    (void)config;
    fake = game_egl_fake_alloc(dimension_attribute(attrib_list, EGL_WIDTH, 1), dimension_attribute(attrib_list, EGL_HEIGHT, 1));
    if (fake == NULL) {
        return EGL_NO_SURFACE;
    }
    return (EGLSurface)fake;
}

EGLBoolean iamfish_egl_destroy_surface(EGLDisplay dpy, EGLSurface surface) {
    if (is_fake(surface)) {
        game_egl_fake_release(surface);
        return EGL_TRUE;
    }
    return eglDestroySurface(dpy, surface);
}

void game_gl_log_once(void);

EGLBoolean iamfish_egl_make_current(EGLDisplay dpy, EGLSurface draw, EGLSurface read, EGLContext ctx) {
    uintptr_t thread = current_thread();
    EGLBoolean ok;
    if (ctx != EGL_NO_CONTEXT && game_egl_binding_check(ctx, thread) != 0) {
        /* Mesa refuses this with EGL_BAD_ACCESS; the call records the error for eglGetError. */
        return eglMakeCurrent(dpy, real_surface(draw), real_surface(read), ctx);
    }
    ok = eglMakeCurrent(dpy, real_surface(draw), real_surface(read), ctx);
    if (ok == EGL_TRUE) {
        game_egl_binding_set(thread, ctx == EGL_NO_CONTEXT ? NULL : ctx, draw, read);
        if (ctx != EGL_NO_CONTEXT) {
            game_gl_log_once();
        }
    }
    return ok;
}

EGLBoolean iamfish_egl_query_surface(EGLDisplay dpy, EGLSurface surface, EGLint attribute, EGLint *value) {
    GameEglFakeSurface *fake = (GameEglFakeSurface *)surface;
    if (!is_fake(surface)) {
        return eglQuerySurface(dpy, surface, attribute, value);
    }
    if (attribute == EGL_WIDTH) {
        *value = fake->width;
        return EGL_TRUE;
    }
    if (attribute == EGL_HEIGHT) {
        *value = fake->height;
        return EGL_TRUE;
    }
    *value = 0;
    return EGL_TRUE;
}

EGLSurface iamfish_egl_get_current_surface(EGLint readdraw) {
    const GameEglBinding *binding = game_egl_binding_for_thread(current_thread());
    const void *surface = NULL;
    if (binding != NULL) {
        surface = readdraw == EGL_READ ? binding->read : binding->draw;
    }
    if (surface != NULL && is_fake(surface)) {
        return (EGLSurface)surface;
    }
    return eglGetCurrentSurface(readdraw);
}

EGLBoolean iamfish_egl_swap_buffers(EGLDisplay dpy, EGLSurface surface) {
    if (is_fake(surface)) {
        return EGL_TRUE;
    }
    return eglSwapBuffers(dpy, surface);
}

/* Names whose wrapper must be returned, so that a lookup through eglGetProcAddress sees the same behaviour. */
static const struct {
    const char *name;
    __eglMustCastToProperFunctionPointerType address;
} WRAPPED[] = {
    { "eglChooseConfig", (__eglMustCastToProperFunctionPointerType)iamfish_egl_choose_config },
    { "eglCreatePbufferSurface", (__eglMustCastToProperFunctionPointerType)iamfish_egl_create_pbuffer_surface },
    { "eglDestroySurface", (__eglMustCastToProperFunctionPointerType)iamfish_egl_destroy_surface },
    { "eglMakeCurrent", (__eglMustCastToProperFunctionPointerType)iamfish_egl_make_current },
    { "eglQuerySurface", (__eglMustCastToProperFunctionPointerType)iamfish_egl_query_surface },
    { "eglGetCurrentSurface", (__eglMustCastToProperFunctionPointerType)iamfish_egl_get_current_surface },
    { "eglSwapBuffers", (__eglMustCastToProperFunctionPointerType)iamfish_egl_swap_buffers },
};

__eglMustCastToProperFunctionPointerType iamfish_egl_get_proc_address(const char *name) {
    for (size_t i = 0; i < sizeof(WRAPPED) / sizeof(WRAPPED[0]); i++) {
        if (strcmp(WRAPPED[i].name, name) == 0) {
            return WRAPPED[i].address;
        }
    }
    return eglGetProcAddress(name);
}
