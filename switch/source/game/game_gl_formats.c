#include "game_gl_formats.h"
#include "iamfish_exports.h"

#include <GLES3/gl3.h>
#include <stddef.h>
#include <string.h>

#define MAX_NOTED 24

typedef void (*storage_function)(GLenum, GLsizei, GLenum, GLsizei, GLsizei);
typedef void (*image_function)(GLenum, GLint, GLint, GLsizei, GLsizei, GLint, GLenum, GLenum, const void *);
typedef void (*renderbuffer_function)(GLenum, GLenum, GLsizei, GLsizei);

static storage_function real_storage = NULL;
static image_function real_image = NULL;
static renderbuffer_function real_renderbuffer = NULL;

static int is_depth(GLenum format)
{
    static const GLenum DEPTH[] = {GL_DEPTH_COMPONENT, GL_DEPTH_COMPONENT16, GL_DEPTH_COMPONENT24,
                                   GL_DEPTH_COMPONENT32F, GL_DEPTH_STENCIL, GL_DEPTH24_STENCIL8, GL_DEPTH32F_STENCIL8};
    size_t index = 0;
    for (index = 0; index < sizeof DEPTH / sizeof DEPTH[0]; index++) {
        if (DEPTH[index] == format) {
            return 1;
        }
    }
    return 0;
}

static void note(const char *kind, GLenum format, GLsizei width, GLsizei height)
{
    static int noted = 0;
    if (is_depth(format) && __atomic_load_n(&noted, __ATOMIC_RELAXED) < MAX_NOTED) {
        __atomic_fetch_add(&noted, 1, __ATOMIC_RELAXED);
        iamfish_log("gl: depth %s 0x%x %dx%d", kind, format, (int)width, (int)height);
    }
}

static void watch_storage(GLenum target, GLsizei levels, GLenum format, GLsizei width, GLsizei height)
{
    note("storage", format, width, height);
    real_storage(target, levels, format, width, height);
}

static void watch_image(GLenum target, GLint level, GLint format, GLsizei width, GLsizei height, GLint border,
                        GLenum layout, GLenum type, const void *data)
{
    note(type == GL_UNSIGNED_SHORT ? "image of 16 bits" : "image", (GLenum)format, width, height);
    real_image(target, level, format, width, height, border, layout, type, data);
}

static void watch_renderbuffer(GLenum target, GLenum format, GLsizei width, GLsizei height)
{
    note("renderbuffer", format, width, height);
    real_renderbuffer(target, format, width, height);
}

void *game_gl_watch_formats(const char *name, void *real)
{
    if (real != NULL && strcmp(name, "glTexStorage2D") == 0) {
        real_storage = (storage_function)real;
        return (void *)watch_storage;
    }
    if (real != NULL && strcmp(name, "glTexImage2D") == 0) {
        real_image = (image_function)real;
        return (void *)watch_image;
    }
    if (real != NULL && strcmp(name, "glRenderbufferStorage") == 0) {
        real_renderbuffer = (renderbuffer_function)real;
        return (void *)watch_renderbuffer;
    }
    return real;
}
