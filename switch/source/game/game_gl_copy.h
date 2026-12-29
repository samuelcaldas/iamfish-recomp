/* Copies between textures for the game: the driver's own glCopyImageSubData returns without copying anything. */
#ifndef IAMFISH_GAME_GL_COPY_H
#define IAMFISH_GAME_GL_COPY_H

/* The function to give the game for this name, or real when the name is not a texture copy. */
void *game_gl_replace_copy(const char *name, void *real);

#endif /* IAMFISH_GAME_GL_COPY_H */
