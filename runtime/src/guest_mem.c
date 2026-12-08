#include "guest_mem.h"
#include <stdlib.h>
#include <string.h>

static uint8_t *g_guest_pool = NULL;
static size_t g_guest_pool_size = 0;

bool guest_mem_init(size_t pool_size_bytes) {
    if (pool_size_bytes == 0) {
        return false;
    }
    if (g_guest_pool != NULL) {
        guest_mem_shutdown();
    }
    g_guest_pool = (uint8_t *)calloc(1, pool_size_bytes);
    if (g_guest_pool == NULL) {
        g_guest_pool_size = 0;
        return false;
    }
    g_guest_pool_size = pool_size_bytes;
    return true;
}

void guest_mem_shutdown(void) {
    free(g_guest_pool);
    g_guest_pool = NULL;
    g_guest_pool_size = 0;
}

void *guest_mem_translate(guest_addr_t addr, size_t size) {
    if (g_guest_pool == NULL || size == 0) {
        return NULL;
    }
    if (addr > g_guest_pool_size || size > (g_guest_pool_size - (size_t)addr)) {
        return NULL;
    }
    return g_guest_pool + (size_t)addr;
}

size_t guest_mem_size(void) {
    return g_guest_pool_size;
}
