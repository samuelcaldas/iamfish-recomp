/* Game module start-up and the entry points the loader calls: iamfish_game_init and iamfish_native_window. */
#include <switch.h>
#include "game_bridge.h"
#include "game_display.h"
#include "iamfish_exports.h"

#include "game_touch_nx.h"

void game_pad_nx_install(void);

static int mount_sdmc(void) {
    /* libnx mounts the card before main, and mounting it twice is an error. */
    if (fsdevGetDeviceFileSystem("sdmc") != NULL) {
        return 0;
    }
    return R_SUCCEEDED(fsdevMountSdmc()) ? 0 : -1;
}

/* Returns 0 when the data root, the window and the pad are ready. Saves need sdmc:, so its absence is fatal. */
int iamfish_game_init(void) {
    if (mount_sdmc() != 0) {
        iamfish_log("game: sdmc: could not be mounted; saves and data are unavailable");
        return -1;
    }
    if (game_display_nx_open() != 0) {
        iamfish_log("game: the default native window could not be created");
        return -1;
    }
    game_pad_nx_install();
    game_touch_nx_install();
    iamfish_log("game: initialized with data root %s", IAMFISH_DATA_ROOT);
    return 0;
}

void *iamfish_native_window(void) {
    return game_display_nx_window();
}
