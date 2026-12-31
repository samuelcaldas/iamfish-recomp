/* Notes in the log which depth buffers the game creates: their format decides how close two surfaces may be. */
#ifndef IAMFISH_GAME_GL_FORMATS_H
#define IAMFISH_GAME_GL_FORMATS_H

/* The function to give the game for this name, or real when the name creates no texture. */
void *game_gl_watch_formats(const char *name, void *real);

/* Logs what the game created since the start, by format; what it deleted is still in the sum. */
void game_gl_log_totals(void);

#endif /* IAMFISH_GAME_GL_FORMATS_H */
