/* Loader entry points named in iamfish_exports.h, plus the dl_iterate_phdr data for the Android layer. */
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "elf_symbols.h"
#include "iamfish_exports.h"
#include "loader_api.h"
#include "loader_registry.h"
#include "loader_resolve.h"

void *iamfish_find_symbol(const char *name) {
    uint64_t address;
    if (name == NULL) {
        return NULL;
    }
    address = loader_registry_find(name);
    if (address == 0) {
        address = loader_resolve_table(name);
    }
    return (void *)(uintptr_t)address;
}

uint64_t loader_symbol_in_library(const char *library, const char *symbol) {
    for (size_t i = 0; i < loader_registry_count(); i++) {
        const LoaderModule *module = loader_registry_at(i);
        if (library != NULL && symbol != NULL && strcmp(module->name, library) == 0) {
            size_t index = elf_symbols_find(&module->symbols, symbol);
            return index == 0 ? 0 : loader_module_address(module, module->symbols.syms[index].value);
        }
    }
    return 0;
}

int loader_iterate_phdr(LoaderPhdrCallback callback, void *data) {
    for (size_t i = 0; i < loader_registry_count(); i++) {
        const LoaderModule *module = loader_registry_at(i);
        LoaderPhdrInfo info = {module->bias, module->name, module->phdrs, module->phnum};
        int rc = callback(&info, sizeof info, data);
        if (rc != 0) {
            return rc;
        }
    }
    return 0;
}
