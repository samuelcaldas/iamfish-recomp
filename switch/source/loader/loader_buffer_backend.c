#include <stdlib.h>
#include <string.h>

#include "iamfish_exports.h"
#include "loader_mem_backend.h"

#define LOADER_TEST_RUNTIME_BASE 0x7100000000ull

static uint8_t *g_last_view = NULL;
static uint64_t g_last_size = 0;

static LoaderStatus buffer_reserve(LoaderImageMap *map, const ImageLayout *layout) {
    map->write_base = calloc(1, layout->size);
    if (map->write_base == NULL) {
        return LOADER_ERR_NO_MEMORY;
    }
    map->size = layout->size;
    map->runtime_base = LOADER_TEST_RUNTIME_BASE;
    g_last_view = map->write_base;
    g_last_size = layout->size;
    return LOADER_OK;
}

int loader_buffer_last_view(const uint8_t **view, uint64_t *size) {
    if (g_last_view == NULL) {
        return 0;
    }
    *view = g_last_view;
    *size = g_last_size;
    return 1;
}

static LoaderStatus buffer_commit(LoaderImageMap *map, const ImageLayout *layout) {
    (void)layout;
    map->write_base = NULL; /* as on Horizon, so a late use of the write view fails in host tests */
    return LOADER_OK;
}

static void buffer_flush(uint64_t address, uint64_t size) {
    iamfish_log("flush 0x%llx size 0x%llx", (unsigned long long)address, (unsigned long long)size);
}

const LoaderMemBackend *loader_buffer_backend(void) {
    static const LoaderMemBackend backend = {buffer_reserve, buffer_commit, buffer_flush};
    return &backend;
}
