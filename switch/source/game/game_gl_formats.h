/* Notes in the log which depth buffers the game creates: their format decides how close two surfaces may be. */
#ifndef IAMFISH_GAME_GL_FORMATS_H
#define IAMFISH_GAME_GL_FORMATS_H

/* The function to give the game for this name, or real when the name creates no texture. */
void *game_gl_watch_formats(const char *name, void *real);

#endif /* IAMFISH_GAME_GL_FORMATS_H */
