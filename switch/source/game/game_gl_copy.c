#include "game_gl_copy.h"
#include "iamfish_exports.h"

#include <GLES3/gl32.h>
#include <stddef.h>
#include <string.h>

typedef void (*copy_function)(GLuint, GLenum, GLint, GLint, GLint, GLint, GLuint, GLenum, GLint, GLint, GLint, GLint,
                              GLsizei, GLsizei, GLsizei);

static copy_function real_copy = NULL;

/* What a framebuffer blit changes or obeys, kept so that the game's own state stays as Unity remembers it. */
typedef struct {
    GLint read;
    GLint draw;
    GLboolean scissor;
} SavedState;

static SavedState save_state(void)
{
    SavedState state = {0, 0, GL_FALSE};
    glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING, &state.read);
    glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING, &state.draw);
    state.scissor = glIsEnabled(GL_SCISSOR_TEST);
    return state;
}

static void restore_state(const SavedState *state)
{
    glBindFramebuffer(GL_READ_FRAMEBUFFER, (GLuint)state->read);
    glBindFramebuffer(GL_DRAW_FRAMEBUFFER, (GLuint)state->draw);
    if (state->scissor) {
        glEnable(GL_SCISSOR_TEST);
    }
}

static int attach(GLenum target, GLuint framebuffer, GLuint texture, GLint level)
{
    glBindFramebuffer(target, framebuffer);
    glFramebufferTexture2D(target, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, texture, level);
    return glCheckFramebufferStatus(target) == GL_FRAMEBUFFER_COMPLETE;
}

static void note_once(const char *how)
{
    static int noted = 0;
    if (__atomic_exchange_n(&noted, 1, __ATOMIC_RELAXED) == 0) {
        iamfish_log("gl: texture copies %s", how);
    }
}

/* Textures that cannot be drawn to, such as compressed ones, and copies of several layers stay with the driver. */
static void copy_by_blit(GLuint source, GLenum source_target, GLint source_level, GLint source_x, GLint source_y,
                         GLint source_z, GLuint target, GLenum target_target, GLint target_level, GLint target_x,
                         GLint target_y, GLint target_z, GLsizei width, GLsizei height, GLsizei depth)
{
    GLuint framebuffers[2] = {0, 0};
    SavedState state;
    int ready = 0;
    if (source_target != GL_TEXTURE_2D || target_target != GL_TEXTURE_2D || depth != 1) {
        real_copy(source, source_target, source_level, source_x, source_y, source_z, target, target_target, target_level,
                  target_x, target_y, target_z, width, height, depth);
        return;
    }
    state = save_state();
    glGenFramebuffers(2, framebuffers);
    ready = attach(GL_READ_FRAMEBUFFER, framebuffers[0], source, source_level)
        && attach(GL_DRAW_FRAMEBUFFER, framebuffers[1], target, target_level);
    if (ready) {
        glDisable(GL_SCISSOR_TEST);
        glBlitFramebuffer(source_x, source_y, source_x + width, source_y + height, target_x, target_y, target_x + width,
                          target_y + height, GL_COLOR_BUFFER_BIT, GL_NEAREST);
        note_once("go through a framebuffer");
    }
    restore_state(&state);
    glDeleteFramebuffers(2, framebuffers);
    if (!ready) {
        real_copy(source, source_target, source_level, source_x, source_y, source_z, target, target_target, target_level,
                  target_x, target_y, target_z, width, height, depth);
    }
}

void *game_gl_replace_copy(const char *name, void *real)
{
    if (real == NULL || strncmp(name, "glCopyImageSubData", strlen("glCopyImageSubData")) != 0) {
        return real;
    }
    real_copy = (copy_function)real;
    return (void *)copy_by_blit;
}
