/* Measures the OpenGL calls of the game. Off unless the player arguments ask for it. */
#ifndef GAME_GL_PROBE_H
#define GAME_GL_PROBE_H

#include <stdint.h>

/* Reads the player arguments once. `ticks` counts at `ticks_per_second`. */
void game_gl_probe_start(const char *arguments, uint64_t (*ticks)(void), uint64_t ticks_per_second);

/* The measured version of a function when the probe is on and knows the name, else `real`. */
void *game_gl_probe_wrap(const char *name, void *real);

/* Called around each frame exchange, on the drawing thread. */
uint64_t game_gl_probe_now(void);
void game_gl_probe_frame(uint64_t swap_started, uint64_t swap_ended);

#endif
