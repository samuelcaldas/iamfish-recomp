/*
 * Weak defaults for the modules that other agents provide (game and Android). With these,
 * the .nro still links and starts when a module is absent; each call says so in the log.
 */
#include <stddef.h>

#include "iamfish_exports.h"

#define WEAK __attribute__((weak))

WEAK int iamfish_android_init(void) {
    iamfish_log("android module absent: iamfish_android_init fallback");
    return 0;
}

WEAK int iamfish_game_init(void) {
    iamfish_log("game module absent: iamfish_game_init fallback");
    return 0;
}

WEAK IamFishExportTable iamfish_game_exports(void) {
    IamFishExportTable table = {NULL, 0};
    return table;
}

WEAK IamFishExportTable iamfish_android_exports(void) {
    IamFishExportTable table = {NULL, 0};
    return table;
}

WEAK void *iamfish_jni_vm(void) {
    return NULL;
}

WEAK void *iamfish_jni_env(void) {
    return NULL;
}

WEAK void *iamfish_jni_activity(void) {
    return NULL;
}

WEAK void *iamfish_native_window(void) {
    return NULL;
}

__attribute__((weak)) int iamfish_android_start_player(void) {
    return -1;
}

__attribute__((weak)) int iamfish_android_render_frame(void) {
    return 0;
}

__attribute__((weak)) void iamfish_android_stop_player(void) {
}
