/* Horizon glue for the window: sizes the default native window for handheld or docked mode. */
#include <switch.h>
#include "game_display.h"
#include "game_bridge.h"
#include "iamfish_exports.h"

static NWindow *g_window = NULL;

/* libnx opens the default window before main. The text console must be closed by now, since its
 * buffers would keep the window at the console size. Returns 0 on success. */
int game_display_nx_open(void) {
    uint32_t width = 0;
    uint32_t height = 0;
    int docked = appletGetOperationMode() == AppletOperationMode_Console;
    if (game_display_size_for_mode(docked, &width, &height) != 0) {
        return -1;
    }
    g_window = nwindowGetDefault();
    return R_SUCCEEDED(nwindowSetDimensions(g_window, width, height)) ? 0 : -1;
}

void *game_display_nx_window(void) {
    return g_window;
}
