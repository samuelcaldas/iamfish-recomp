/* Horizon glue for the window: sizes the default native window for handheld or docked mode. */
#include <switch.h>
#include "game_display.h"
#include "game_bridge.h"
#include "iamfish_exports.h"

static NWindow *g_window = NULL;
static uint32_t g_width = 0;
static uint32_t g_height = 0;

/* libnx opens the default window before main. The text console must be closed by now, since its
 * buffers would keep the window at the console size. Returns 0 on success. */
int game_display_nx_open(void) {
    int docked = appletGetOperationMode() == AppletOperationMode_Console;
    if (game_display_size_for_mode(docked, &g_width, &g_height) != 0) {
        return -1;
    }
    g_window = nwindowGetDefault();
    return game_display_nx_restore_size();
}

/* switch-mesa leaves the window at 1x1 when it destroys a surface, so each new surface needs this first. */
int game_display_nx_restore_size(void) {
    Result result = nwindowSetDimensions(g_window, g_width, g_height);
    if (R_FAILED(result)) {
        iamfish_log("display: window size refused: 0x%x", result);
        return -1;
    }
    return 0;
}

void iamfish_display_size(int32_t *width, int32_t *height) {
    *width = (int32_t)g_width;
    *height = (int32_t)g_height;
}

void *game_display_nx_window(void) {
    return g_window;
}
