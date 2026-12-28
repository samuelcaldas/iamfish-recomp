/* Save ABI behind iamfish_save_*: names only, rooted at IAMFISH_DATA_ROOT. */
#include "game_bridge.h"
#include "game_save.h"
#include "iamfish_exports.h"
#include <stdint.h>

int32_t iamfish_save_read(const char *name, void *buffer, size_t capacity) {
    long bytes = game_save_load(game_save_stdio_fs(), IAMFISH_DATA_ROOT, name, buffer, capacity);
    return bytes > INT32_MAX ? -1 : (int32_t)bytes;
}

int32_t iamfish_save_write(const char *name, const void *data, size_t length) {
    if (length > INT32_MAX) {
        return -1;
    }
    if (game_save_commit(game_save_stdio_fs(), IAMFISH_DATA_ROOT, name, data, length) != 0) {
        return -1;
    }
    return (int32_t)length;
}

int32_t iamfish_save_exists(const char *name) {
    return game_save_exists(game_save_stdio_fs(), IAMFISH_DATA_ROOT, name);
}

int32_t iamfish_save_remove(const char *name) {
    return game_save_remove(game_save_stdio_fs(), IAMFISH_DATA_ROOT, name) == 0 ? 0 : -1;
}
