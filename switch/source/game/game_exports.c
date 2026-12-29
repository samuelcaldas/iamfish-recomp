/*
 * Export table of the game module: the EGL names libunity imports (each one either a wrapper or the
 * switch-mesa function itself) and the C ABI for pad and saves. The loader searches this table first.
 */
#include <EGL/egl.h>
#include "game_bridge.h"
#include "game_egl_wrap.h"
#include "iamfish_exports.h"

static const IamFishExport GAME_EXPORTS[] = {
    { "eglGetDisplay", (const void *)eglGetDisplay },
    { "eglInitialize", (const void *)eglInitialize },
    { "eglTerminate", (const void *)eglTerminate },
    { "eglGetError", (const void *)eglGetError },
    { "eglQueryString", (const void *)eglQueryString },
    { "eglGetConfigAttrib", (const void *)eglGetConfigAttrib },
    { "eglGetConfigs", (const void *)eglGetConfigs },
    { "eglBindAPI", (const void *)eglBindAPI },
    { "eglQueryAPI", (const void *)eglQueryAPI },
    { "eglCreateContext", (const void *)eglCreateContext },
    { "eglDestroyContext", (const void *)eglDestroyContext },
    { "eglCreateWindowSurface", (const void *)iamfish_egl_create_window_surface },
    { "eglSurfaceAttrib", (const void *)eglSurfaceAttrib },
    { "eglSwapInterval", (const void *)eglSwapInterval },
    { "eglGetCurrentContext", (const void *)eglGetCurrentContext },
    { "eglGetProcAddress", (const void *)iamfish_egl_get_proc_address },
    { "eglWaitClient", (const void *)eglWaitClient },
    { "eglWaitGL", (const void *)eglWaitGL },
    { "eglWaitNative", (const void *)eglWaitNative },
    { "eglReleaseThread", (const void *)eglReleaseThread },
    { "eglChooseConfig", (const void *)iamfish_egl_choose_config },
    { "eglCreatePbufferSurface", (const void *)iamfish_egl_create_pbuffer_surface },
    { "eglDestroySurface", (const void *)iamfish_egl_destroy_surface },
    { "eglMakeCurrent", (const void *)iamfish_egl_make_current },
    { "eglQuerySurface", (const void *)iamfish_egl_query_surface },
    { "eglGetCurrentSurface", (const void *)iamfish_egl_get_current_surface },
    { "eglSwapBuffers", (const void *)iamfish_egl_swap_buffers },
    { "iamfish_pad_read", (const void *)iamfish_pad_read },
    { "iamfish_pad_rumble", (const void *)iamfish_pad_rumble },
    { "iamfish_save_read", (const void *)iamfish_save_read },
    { "iamfish_save_write", (const void *)iamfish_save_write },
    { "iamfish_save_exists", (const void *)iamfish_save_exists },
    { "iamfish_save_remove", (const void *)iamfish_save_remove },
};

IamFishExportTable iamfish_game_exports(void) {
    IamFishExportTable table = { GAME_EXPORTS, sizeof(GAME_EXPORTS) / sizeof(GAME_EXPORTS[0]) };
    return table;
}
