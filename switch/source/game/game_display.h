/* Display size choice for handheld and docked play. Pure, host-testable. */
#ifndef IAMFISH_GAME_DISPLAY_H
#define IAMFISH_GAME_DISPLAY_H

#include <stdint.h>

#define GAME_DISPLAY_HANDHELD_WIDTH 1280u
#define GAME_DISPLAY_HANDHELD_HEIGHT 720u
#define GAME_DISPLAY_DOCKED_WIDTH 1920u
#define GAME_DISPLAY_DOCKED_HEIGHT 1080u

/* Writes the window size for the console mode. Returns 0, or -1 for a NULL output. */
int game_display_size_for_mode(int docked, uint32_t *width, uint32_t *height);

#endif /* IAMFISH_GAME_DISPLAY_H */
