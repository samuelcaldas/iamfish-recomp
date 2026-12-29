/* Drives switch/source/game/game_gl_copy.c with a small imitation of OpenGL whose own copy does nothing. */
#include "game_gl_copy.h"

#include <GLES3/gl32.h>
#include <assert.h>
#include <stdio.h>

typedef void (*copy_function)(GLuint, GLenum, GLint, GLint, GLint, GLint, GLuint, GLenum, GLint, GLint, GLint, GLint,
                              GLsizei, GLsizei, GLsizei);

enum { COMPRESSED = 9 };

static int pixels[10] = {0, 11, 22};
static GLuint attached[100];
static GLuint bound_read = 7;
static GLuint bound_draw = 8;
static GLuint next_name = 50;
static int scissor = 1;
static int driver_copies = 0;
static int living = 0;

void iamfish_log(const char *format, ...) { (void)format; }
void glGetIntegerv(GLenum name, GLint *value) { *value = (GLint)(name == GL_READ_FRAMEBUFFER_BINDING ? bound_read : bound_draw); }
GLboolean glIsEnabled(GLenum name) { (void)name; return (GLboolean)scissor; }
void glEnable(GLenum name) { (void)name; scissor = 1; }
void glDisable(GLenum name) { (void)name; scissor = 0; }
void glGenFramebuffers(GLsizei count, GLuint *names) { for (int i = 0; i < count; i++) { names[i] = next_name++; living++; } }
void glDeleteFramebuffers(GLsizei count, const GLuint *names) { (void)names; living -= count; }

void glBindFramebuffer(GLenum target, GLuint name)
{
    if (target == GL_READ_FRAMEBUFFER) {
        bound_read = name;
        return;
    }
    bound_draw = name;
}

static GLuint bound(GLenum target) { return target == GL_READ_FRAMEBUFFER ? bound_read : bound_draw; }

void glFramebufferTexture2D(GLenum target, GLenum attachment, GLenum kind, GLuint texture, GLint level)
{
    (void)attachment; (void)kind; (void)level;
    attached[bound(target)] = texture;
}

GLenum glCheckFramebufferStatus(GLenum target)
{
    return attached[bound(target)] == COMPRESSED ? GL_FRAMEBUFFER_UNSUPPORTED : GL_FRAMEBUFFER_COMPLETE;
}

void glBlitFramebuffer(GLint a, GLint b, GLint c, GLint d, GLint e, GLint f, GLint g, GLint h, GLbitfield mask, GLenum filter)
{
    (void)a; (void)b; (void)c; (void)d; (void)mask; (void)filter;
    assert(!scissor);
    assert(e == 3 && f == 4 && g == 19 && h == 12);
    pixels[attached[bound_draw]] = pixels[attached[bound_read]];
}

static void lazy_driver(GLuint a, GLenum b, GLint c, GLint d, GLint e, GLint f, GLuint g, GLenum h, GLint i, GLint j,
                        GLint k, GLint l, GLsizei m, GLsizei n, GLsizei o)
{
    (void)a; (void)b; (void)c; (void)d; (void)e; (void)f; (void)g; (void)h; (void)i; (void)j; (void)k; (void)l;
    (void)m; (void)n; (void)o;
    driver_copies++;
}

static void check_state(void)
{
    assert(bound_read == 7 && bound_draw == 8 && scissor == 1 && living == 0);
}

int main(void)
{
    int other = 0;
    copy_function copy = (copy_function)game_gl_replace_copy("glCopyImageSubDataEXT", (void *)lazy_driver);
    assert(game_gl_replace_copy("glCopyImageSubData", NULL) == NULL);
    assert(game_gl_replace_copy("glClear", &other) == &other);

    copy(1, GL_TEXTURE_2D, 0, 0, 0, 0, 2, GL_TEXTURE_2D, 0, 3, 4, 0, 16, 8, 1);
    assert(pixels[2] == 11 && driver_copies == 0);
    check_state();

    copy(COMPRESSED, GL_TEXTURE_2D, 0, 0, 0, 0, 2, GL_TEXTURE_2D, 0, 3, 4, 0, 16, 8, 1);
    assert(driver_copies == 1);
    check_state();

    copy(1, GL_TEXTURE_CUBE_MAP, 0, 0, 0, 0, 2, GL_TEXTURE_CUBE_MAP, 0, 3, 4, 0, 16, 8, 6);
    assert(driver_copies == 2);
    check_state();
    puts("gl copy: ok");
    return 0;
}
