#include <stdlib.h>

#include "loader_registry.h"

static LoaderModule g_modules[LOADER_MAX_MODULES];
static size_t g_module_count = 0;

LoaderStatus loader_registry_add(const LoaderModule *module, LoaderModule **stored) {
    if (g_module_count >= LOADER_MAX_MODULES) {
        return LOADER_ERR_TOO_MANY_MODULES;
    }
    g_modules[g_module_count] = *module;
    *stored = &g_modules[g_module_count];
    g_module_count++;
    return LOADER_OK;
}

static uint64_t find_in_module(const LoaderModule *module, const char *name) {
    size_t index = elf_symbols_find(&module->symbols, name);
    if (index == 0) {
        return 0;
    }
    return loader_module_address(module, module->symbols.syms[index].value);
}

uint64_t loader_registry_find(const char *name) {
    for (size_t i = 0; i < g_module_count; i++) {
        uint64_t address = find_in_module(&g_modules[i], name);
        if (address != 0) {
            return address;
        }
    }
    return 0;
}

size_t loader_registry_count(void) {
    return g_module_count;
}

const LoaderModule *loader_registry_at(size_t index) {
    return index < g_module_count ? &g_modules[index] : NULL;
}

void loader_registry_clear(void) {
    for (size_t i = 0; i < g_module_count; i++) {
        elf_symbols_free(&g_modules[i].symbols);
        free(g_modules[i].init_funcs);
    }
    g_module_count = 0;
}
