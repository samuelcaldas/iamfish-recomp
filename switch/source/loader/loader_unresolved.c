#include <stdlib.h>
#include <string.h>

#include "iamfish_exports.h"
#include "loader_unresolved.h"

#define DATA_BLOCK_BYTES 256u
#define NAME_MAX_BYTES 128u

typedef struct {
    char name[NAME_MAX_BYTES];
    int is_data;
    int hit;
    uint64_t address;
} UnresolvedEntry;

static UnresolvedEntry g_entries[LOADER_MAX_UNRESOLVED];
static size_t g_count = 0;
static uintptr_t g_stub_base = 0;
static size_t g_stub_slot = 0;
static size_t g_stub_count = 0;

void loader_unresolved_set_stub_table(uintptr_t base, size_t slot_bytes, size_t count) {
    g_stub_base = base;
    g_stub_slot = slot_bytes;
    g_stub_count = count;
}

static size_t find_entry(const char *name) {
    for (size_t i = 0; i < g_count; i++) {
        if (strcmp(g_entries[i].name, name) == 0) {
            return i;
        }
    }
    return g_count;
}

static LoaderStatus function_address(size_t index, uint64_t *address) {
    if (g_stub_base == 0) {
        *address = 0;
        return LOADER_OK;
    }
    if (index >= g_stub_count) {
        return LOADER_ERR_STUBS_EXHAUSTED;
    }
    *address = (uint64_t)(g_stub_base + index * g_stub_slot);
    return LOADER_OK;
}

static LoaderStatus data_address(UnresolvedEntry *entry) {
    entry->address = (uint64_t)(uintptr_t)calloc(1, DATA_BLOCK_BYTES);
    return entry->address != 0 ? LOADER_OK : LOADER_ERR_NO_MEMORY;
}

static LoaderStatus record_new(const char *name, int is_data, uint64_t *address) {
    if (g_count >= LOADER_MAX_UNRESOLVED || strlen(name) >= NAME_MAX_BYTES) {
        return LOADER_ERR_STUBS_EXHAUSTED;
    }
    UnresolvedEntry *entry = &g_entries[g_count];
    memcpy(entry->name, name, strlen(name) + 1);
    entry->is_data = is_data;
    entry->hit = 0;
    LoaderStatus status = is_data ? data_address(entry) : function_address(g_count, &entry->address);
    if (status != LOADER_OK) {
        return status;
    }
    g_count++;
    *address = entry->address;
    return LOADER_OK;
}

LoaderStatus loader_unresolved_bind(const char *name, int is_data, uint64_t *address) {
    size_t index = find_entry(name);
    if (index < g_count) {
        *address = g_entries[index].address;
        return LOADER_OK;
    }
    return record_new(name, is_data, address);
}

void loader_unresolved_hit(uint64_t index) {
    if (index >= g_count || g_entries[index].hit) {
        return;
    }
    g_entries[index].hit = 1;
    iamfish_log("unresolved symbol called (stub): %s", g_entries[index].name);
}

size_t loader_unresolved_count(void) {
    return g_count;
}

const char *loader_unresolved_name(size_t index) {
    return index < g_count ? g_entries[index].name : "";
}

void loader_unresolved_log_all(void) {
    iamfish_log("unresolved symbols: %zu", g_count);
    for (size_t i = 0; i < g_count; i++) {
        iamfish_log("  unresolved %s: %s", g_entries[i].is_data ? "data" : "function", g_entries[i].name);
    }
}
