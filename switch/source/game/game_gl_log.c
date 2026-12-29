/* One-time log of the GL strings and limits, taken on the first context binding, so hardware confirms the derived numbers. */
#include <stdio.h>
#include <string.h>
#include <EGL/egl.h>
#include <GLES3/gl3.h>
#include "game_bridge.h"
#include "iamfish_exports.h"

typedef const GLubyte *(*GetStringFn)(GLenum);
typedef void (*GetIntegervFn)(GLenum, GLint *);

static void log_string(GetStringFn get_string, const char *label, GLenum name) {
    const char *value = (const char *)get_string(name);
    iamfish_log("gl %s: %s", label, value != NULL ? value : "(null)");
}

static void log_integer(GetIntegervFn get_integer, const char *label, GLenum name) {
    GLint value = 0;
    get_integer(name, &value);
    iamfish_log("gl %s: %d", label, (int)value);
}

static void log_extension_flags(GetStringFn get_string) {
    const char *extensions = (const char *)get_string(GL_EXTENSIONS);
    static const char *const FLAGS[] = {
        "GL_KHR_texture_compression_astc_ldr", "GL_EXT_texture_compression_bptc", "GL_EXT_color_buffer_float", "GL_EXT_float_blend",
        "GL_OES_texture_float_linear", "GL_ARB_compute_shader", "GL_ARB_shader_atomic_counters",
    };
    if (extensions == NULL) {
        return;
    }
    for (size_t i = 0; i < sizeof(FLAGS) / sizeof(FLAGS[0]); i++) {
        iamfish_log("gl extension %s: %s", FLAGS[i], strstr(extensions, FLAGS[i]) != NULL ? "yes" : "no");
    }
}

/* Called after the first successful binding of a real context. Missing entry points are logged, not fatal. */
void game_gl_log_once(void) {
    static int logged = 0;
    GetStringFn get_string;
    GetIntegervFn get_integer;
    if (logged) {
        return;
    }
    logged = 1;
    get_string = (GetStringFn)eglGetProcAddress("glGetString");
    get_integer = (GetIntegervFn)eglGetProcAddress("glGetIntegerv");
    if (get_string == NULL || get_integer == NULL) {
        iamfish_log("gl introspection unavailable: glGetString or glGetIntegerv missing");
        return;
    }
    log_string(get_string, "version", GL_VERSION);
    log_string(get_string, "renderer", GL_RENDERER);
    log_string(get_string, "shading language", GL_SHADING_LANGUAGE_VERSION);
    log_integer(get_integer, "max texture size", GL_MAX_TEXTURE_SIZE);
    log_integer(get_integer, "fragment texture units", GL_MAX_TEXTURE_IMAGE_UNITS);
    log_integer(get_integer, "vertex texture units", GL_MAX_VERTEX_TEXTURE_IMAGE_UNITS);
    log_integer(get_integer, "combined texture units", GL_MAX_COMBINED_TEXTURE_IMAGE_UNITS);
    log_integer(get_integer, "fragment uniform vectors", GL_MAX_FRAGMENT_UNIFORM_VECTORS);
    log_extension_flags(get_string);
}
