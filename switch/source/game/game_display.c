/* Display size choice. The window is sized before the EGL surface exists; a mode change recreates it. */
#include "game_display.h"
#include <stddef.h>

int game_display_size_for_mode(int docked, uint32_t *width, uint32_t *height) {
    if (width == NULL || height == NULL) {
        return -1;
    }
    if (docked) {
        *width = GAME_DISPLAY_DOCKED_WIDTH;
        *height = GAME_DISPLAY_DOCKED_HEIGHT;
    } else {
        *width = GAME_DISPLAY_HANDHELD_WIDTH;
        *height = GAME_DISPLAY_HANDHELD_HEIGHT;
    }
    return 0;
}
