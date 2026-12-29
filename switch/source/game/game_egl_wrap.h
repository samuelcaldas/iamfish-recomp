/*
 * EGL wrappers for the Switch. Names carry an iamfish_ prefix so they never clash with the
 * switch-mesa definitions they call. The export table maps the EGL names libunity imports to these.
 */
#ifndef IAMFISH_GAME_EGL_WRAP_H
#define IAMFISH_GAME_EGL_WRAP_H

#include <EGL/egl.h>

EGLBoolean iamfish_egl_choose_config(EGLDisplay dpy, const EGLint *attrib_list, EGLConfig *configs,
                                     EGLint config_size, EGLint *num_config);
EGLSurface iamfish_egl_create_pbuffer_surface(EGLDisplay dpy, EGLConfig config, const EGLint *attrib_list);
EGLSurface iamfish_egl_create_window_surface(EGLDisplay dpy, EGLConfig config, NativeWindowType window,
                                            const EGLint *attrib_list);
EGLBoolean iamfish_egl_destroy_surface(EGLDisplay dpy, EGLSurface surface);
EGLBoolean iamfish_egl_make_current(EGLDisplay dpy, EGLSurface draw, EGLSurface read, EGLContext ctx);
EGLBoolean iamfish_egl_query_surface(EGLDisplay dpy, EGLSurface surface, EGLint attribute, EGLint *value);
EGLSurface iamfish_egl_get_current_surface(EGLint readdraw);
EGLBoolean iamfish_egl_swap_buffers(EGLDisplay dpy, EGLSurface surface);
__eglMustCastToProperFunctionPointerType iamfish_egl_get_proc_address(const char *name);

/* The same lookup for dlsym: only gl and egl names, NULL for anything else. */
void *iamfish_graphics_symbol(const char *name);

#endif /* IAMFISH_GAME_EGL_WRAP_H */
