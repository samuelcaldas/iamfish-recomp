/*
 * EGL wrappers over switch-mesa. Fake pbuffers bind as EGL_NO_SURFACE. Cross-thread binding is
 * refused by Mesa itself (eglcontext.c: EGL_BAD_ACCESS when ctx->Binding is another thread), so the
 * wrapper only adds the fake handling and the thread bookkeeping that GetCurrentSurface needs.
 */
#include "game_egl.h"
#include <GLES3/gl3.h>
#include "game_egl_wrap.h"
#include "game_gl_bench.h"
#include "game_gl_copy.h"
#include "game_gl_formats.h"
#include "game_gl_names.h"
#include "game_gl_probe.h"
#include "game_bridge.h"
#include "game_display.h"
#include "game_memory_log.h"
#include "iamfish_exports.h"
#include <stdio.h>
#include <string.h>
#include <switch.h>

static Mutex g_tables; /* guards the tables of game_egl.c */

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
    mutexLock(&g_tables);
    fake = game_egl_fake_alloc(dimension_attribute(attrib_list, EGL_WIDTH, 1), dimension_attribute(attrib_list, EGL_HEIGHT, 1));
    mutexUnlock(&g_tables);
    if (fake == NULL) {
        return EGL_NO_SURFACE;
    }
    return (EGLSurface)fake;
}

EGLSurface iamfish_egl_create_window_surface(EGLDisplay dpy, EGLConfig config, NativeWindowType window,
                                            const EGLint *attrib_list) {
    EGLSurface surface = EGL_NO_SURFACE;
    game_display_nx_restore_size();
    surface = eglCreateWindowSurface(dpy, config, window, attrib_list);
    iamfish_log("egl: window %p gives surface %p, error 0x%x", (void *)window, surface,
                surface == EGL_NO_SURFACE ? (unsigned)eglGetError() : EGL_SUCCESS);
    return surface;
}

EGLBoolean iamfish_egl_destroy_surface(EGLDisplay dpy, EGLSurface surface) {
    if (is_fake(surface)) {
        mutexLock(&g_tables);
        game_egl_fake_release(surface);
        mutexUnlock(&g_tables);
        return EGL_TRUE;
    }
    return eglDestroySurface(dpy, surface);
}

void game_gl_log_once(void);

static int held_by_another(EGLContext ctx, uintptr_t thread) {
    int held;
    mutexLock(&g_tables);
    held = ctx != EGL_NO_CONTEXT && game_egl_binding_check(ctx, thread) != 0;
    mutexUnlock(&g_tables);
    return held;
}

/* The first changes of thread: the main thread must let go of the context before the drawing thread takes it. */
static void remember_binding(uintptr_t thread, EGLContext ctx, EGLSurface draw, EGLSurface read) {
    static int left = 12;
    mutexLock(&g_tables);
    game_egl_binding_set(thread, ctx == EGL_NO_CONTEXT ? NULL : ctx, draw, read);
    mutexUnlock(&g_tables);
    if (left > 0) {
        left--;
        iamfish_log("egl: thread 0x%lx on core %u has context %p", (unsigned long)thread, svcGetCurrentProcessorNumber(), ctx);
    }
}

static void bench_each_thread(void) {
    static int left = 2; /* the main thread first, then the drawing thread */
    static uintptr_t last = 0;
    if (left > 0 && last != current_thread() && game_gl_probe_now() != 0) {
        left--;
        last = current_thread();
        game_gl_bench();
    }
}

EGLBoolean iamfish_egl_make_current(EGLDisplay dpy, EGLSurface draw, EGLSurface read, EGLContext ctx) {
    uintptr_t thread = current_thread();
    EGLBoolean ok;
    if (held_by_another(ctx, thread)) {
        /* Mesa refuses this with EGL_BAD_ACCESS; the call records the error for eglGetError. */
        return eglMakeCurrent(dpy, real_surface(draw), real_surface(read), ctx);
    }
    ok = eglMakeCurrent(dpy, real_surface(draw), real_surface(read), ctx);
    if (ok == EGL_TRUE) {
        remember_binding(thread, ctx, draw, read);
        if (ctx != EGL_NO_CONTEXT) {
            game_gl_log_once();
            bench_each_thread();
        }
    }
    return ok;
}

/* switch-mesa reports 0x0 until the surface has its first buffer. Unity asks before drawing and would keep
 * a screen without pixels, so the size it will have answers until then. */
static EGLBoolean query_window_surface(EGLDisplay dpy, EGLSurface surface, EGLint attribute, EGLint *value) {
    EGLBoolean ok = eglQuerySurface(dpy, surface, attribute, value);
    int32_t width = 0;
    int32_t height = 0;
    if (ok != EGL_TRUE || *value != 0 || (attribute != EGL_WIDTH && attribute != EGL_HEIGHT)) {
        return ok;
    }
    iamfish_display_size(&width, &height);
    *value = (EGLint)(attribute == EGL_WIDTH ? width : height);
    return ok;
}

EGLBoolean iamfish_egl_query_surface(EGLDisplay dpy, EGLSurface surface, EGLint attribute, EGLint *value) {
    GameEglFakeSurface *fake = (GameEglFakeSurface *)surface;
    if (!is_fake(surface)) {
        return query_window_surface(dpy, surface, attribute, value);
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

/* Frames 1, 10, 100, ... and every new kind of failure go to the log. */
static void log_swap(EGLSurface surface, EGLBoolean ok) {
    static unsigned long frames = 0;
    static unsigned long next_logged = 1;
    static EGLint last_error = EGL_SUCCESS;
    EGLint error = ok == EGL_TRUE ? EGL_SUCCESS : eglGetError();
    frames++;
    if (frames == next_logged || error != last_error) {
        iamfish_log("egl: frame %lu shown on surface %p, error 0x%x", frames, surface, (unsigned)error);
    }
    next_logged *= frames == next_logged ? 10 : 1;
    last_error = error;
}

EGLBoolean iamfish_egl_swap_buffers(EGLDisplay dpy, EGLSurface surface) {
    EGLBoolean ok = EGL_FALSE;
    uint64_t started = 0;
    if (is_fake(surface)) {
        return EGL_TRUE;
    }
    started = game_gl_probe_now();
    ok = eglSwapBuffers(dpy, surface);
    game_gl_probe_frame(started, game_gl_probe_now());
    log_swap(surface, ok);
    game_memory_log_frame();
    return ok;
}

static const GLubyte *get_string_i(GLenum name, GLuint index) {
    typedef const GLubyte *(*GetStringiFn)(GLenum, GLuint);
    static GetStringiFn driver_function = NULL;
    const GLubyte *text;
    if (driver_function == NULL) {
        driver_function = (GetStringiFn)eglGetProcAddress("glGetStringi");
    }
    text = driver_function != NULL ? driver_function(name, index) : NULL;
    return name == GL_EXTENSIONS ? (const GLubyte *)game_gl_name_for_unity((const char *)text) : text;
}

/* Names whose wrapper must be returned, so that a lookup through eglGetProcAddress sees the same behaviour. */
static const struct {
    const char *name;
    __eglMustCastToProperFunctionPointerType address;
} WRAPPED[] = {
    { "eglChooseConfig", (__eglMustCastToProperFunctionPointerType)iamfish_egl_choose_config },
    { "eglCreateWindowSurface", (__eglMustCastToProperFunctionPointerType)iamfish_egl_create_window_surface },
    { "eglCreatePbufferSurface", (__eglMustCastToProperFunctionPointerType)iamfish_egl_create_pbuffer_surface },
    { "eglDestroySurface", (__eglMustCastToProperFunctionPointerType)iamfish_egl_destroy_surface },
    { "eglMakeCurrent", (__eglMustCastToProperFunctionPointerType)iamfish_egl_make_current },
    { "eglQuerySurface", (__eglMustCastToProperFunctionPointerType)iamfish_egl_query_surface },
    { "eglGetCurrentSurface", (__eglMustCastToProperFunctionPointerType)iamfish_egl_get_current_surface },
    { "eglSwapBuffers", (__eglMustCastToProperFunctionPointerType)iamfish_egl_swap_buffers },
    { "glGetStringi", (__eglMustCastToProperFunctionPointerType)get_string_i },
};

__eglMustCastToProperFunctionPointerType iamfish_egl_get_proc_address(const char *name) {
    for (size_t i = 0; i < sizeof(WRAPPED) / sizeof(WRAPPED[0]); i++) {
        if (strcmp(WRAPPED[i].name, name) == 0) {
            return WRAPPED[i].address;
        }
    }
    void *real = game_gl_replace_copy(name, (void *)eglGetProcAddress(name));
    real = game_gl_watch_formats(name, real);
    return (__eglMustCastToProperFunctionPointerType)game_gl_probe_wrap(name, real);
}

void *iamfish_graphics_symbol(const char *name) {
    if (strncmp(name, "gl", 2) != 0 && strncmp(name, "egl", 3) != 0) {
        return NULL;
    }
    return (void *)iamfish_egl_get_proc_address(name);
}
