#include <string.h>

#include "iamfish_exports.h"
#include "loader_registry.h"
#include "loader_resolve.h"
#include "loader_unresolved.h"

static uint64_t find_in_table(IamFishExportTable table, const char *name) {
    for (size_t i = 0; i < table.count; i++) {
        if (table.entries[i].name != NULL && strcmp(table.entries[i].name, name) == 0) {
            return (uint64_t)(uintptr_t)table.entries[i].address;
        }
    }
    return 0;
}

uint64_t loader_resolve_table(const char *name) {
    uint64_t address = find_in_table(iamfish_game_exports(), name);
    if (address == 0) {
        address = find_in_table(iamfish_android_exports(), name);
    }
    return address;
}

static int is_data_symbol(uint8_t type) {
    return type == STT_OBJECT;
}

LoaderStatus loader_resolve_symbol(void *ctx, const char *name, uint8_t bind, uint8_t type, uint64_t *address) {
    (void)ctx;
    *address = loader_registry_find(name);
    if (*address != 0) {
        return LOADER_OK;
    }
    *address = loader_resolve_table(name);
    if (*address != 0) {
        return LOADER_OK;
    }
    if (bind == STB_WEAK) {
        *address = 0;
        return LOADER_OK;
    }
    return loader_unresolved_bind(name, is_data_symbol(type), address);
}
