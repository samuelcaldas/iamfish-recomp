/* Writes every OpenGL call of single frames to a file, to see what changes between two draws. */
#ifndef GAME_GL_FRAMES_H
#define GAME_GL_FRAMES_H

#include <stdint.h>

/* Files are `folder`/gl_frame_<number>.txt, one line for each call: name and first five arguments. */
void game_gl_frames_start(const char *folder);

/* Records the next frame when `wanted`; writes the one before, if any. Call between two frames. */
void game_gl_frames_turn(int wanted);

void game_gl_frames_add(const char *name, const uint64_t arguments[5]);

#endif
