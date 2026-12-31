#include "game_gl_formats.h"
#include "iamfish_exports.h"

#include <GLES3/gl3.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#define MAX_NOTED 24
#define TOTALS 32

typedef void (*storage_function)(GLenum, GLsizei, GLenum, GLsizei, GLsizei);
typedef void (*storage3d_function)(GLenum, GLsizei, GLenum, GLsizei, GLsizei, GLsizei);
typedef void (*buffer_function)(GLenum, GLsizeiptr, const void *, GLenum);
typedef void (*image_function)(GLenum, GLint, GLint, GLsizei, GLsizei, GLint, GLenum, GLenum, const void *);
typedef void (*renderbuffer_function)(GLenum, GLenum, GLsizei, GLsizei);

static storage_function real_storage = NULL;
static storage3d_function real_storage3d = NULL;
static buffer_function real_buffer = NULL;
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

typedef struct {
    GLenum format; /* 0: free */
    unsigned count;
    uint64_t texels; /* with all levels */
} FormatTotal;

static FormatTotal totals[TOTALS];
static uint64_t buffer_bytes = 0;

static uint64_t texels_of(GLsizei levels, GLsizei width, GLsizei height, GLsizei layers)
{
    uint64_t sum = 0;
    for (GLsizei level = 0; level < levels; level++) {
        uint64_t across = (uint64_t)(width >> level > 0 ? width >> level : 1);
        sum += across * (uint64_t)(height >> level > 0 ? height >> level : 1);
    }
    return sum * (uint64_t)layers;
}

/* Only the drawing thread creates pictures, so no lock. */
static void add_texels(GLenum format, uint64_t texels)
{
    for (int index = 0; index < TOTALS; index++) {
        if (totals[index].format == 0 || totals[index].format == format) {
            totals[index].format = format;
            totals[index].count++;
            totals[index].texels += texels;
            return;
        }
    }
}

void game_gl_log_totals(void)
{
    iamfish_log("gl: buffers created %llu MiB", (unsigned long long)(buffer_bytes >> 20));
    for (int index = 0; index < TOTALS && totals[index].format != 0; index++) {
        iamfish_log("gl: created 0x%x: %u pictures, %.1f million texels", totals[index].format, totals[index].count,
                    (double)totals[index].texels / 1e6);
    }
}

static void watch_buffer(GLenum target, GLsizeiptr size, const void *data, GLenum usage)
{
    buffer_bytes += (uint64_t)size;
    real_buffer(target, size, data, usage);
}

static void watch_storage3d(GLenum target, GLsizei levels, GLenum format, GLsizei width, GLsizei height, GLsizei depth)
{
    add_texels(format, texels_of(levels, width, height, depth));
    real_storage3d(target, levels, format, width, height, depth);
}

static void watch_storage(GLenum target, GLsizei levels, GLenum format, GLsizei width, GLsizei height)
{
    note("storage", format, width, height);
    add_texels(format, texels_of(levels, width, height, target == GL_TEXTURE_CUBE_MAP ? 6 : 1));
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
    if (real != NULL && strcmp(name, "glTexStorage3D") == 0) {
        real_storage3d = (storage3d_function)real;
        return (void *)watch_storage3d;
    }
    if (real != NULL && strcmp(name, "glBufferData") == 0) {
        real_buffer = (buffer_function)real;
        return (void *)watch_buffer;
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
