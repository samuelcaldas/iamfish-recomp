/* Horizon glue for the window: picks the console mode and sizes the default native window. */
#include <switch.h>
#include "game_display.h"
#include "game_bridge.h"
#include "iamfish_exports.h"

static NWindow *g_window = NULL;

/* Creates the default layer and the native window the EGL driver draws into. Returns 0 on success. */
int game_display_nx_open(void) {
    ViDisplay display;
    ViLayer layer;
    uint32_t width = 0;
    uint32_t height = 0;
    int docked = appletGetOperationMode() == AppletOperationMode_Console;
    if (R_FAILED(viInitialize(ViServiceType_Default)) || R_FAILED(viOpenDefaultDisplay(&display))) {
        return -1;
    }
    if (R_FAILED(viCreateLayer(&display, &layer)) || R_FAILED(viSetLayerScalingMode(&layer, ViScalingMode_FitToLayer))) {
        return -1;
    }
    g_window = nwindowGetDefault();
    if (R_FAILED(nwindowCreateFromLayer(g_window, &layer))) {
        return -1;
    }
    if (game_display_size_for_mode(docked, &width, &height) != 0) {
        return -1;
    }
    return R_SUCCEEDED(nwindowSetDimensions(g_window, width, height)) ? 0 : -1;
}

void *game_display_nx_window(void) {
    return g_window;
}
