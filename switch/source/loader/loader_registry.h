/* Libraries already loaded, in load order. Symbol lookups search them in that order. */
#ifndef IAMFISH_LOADER_REGISTRY_H
#define IAMFISH_LOADER_REGISTRY_H

#include <stddef.h>
#include <stdint.h>

#include "loader_module.h"
#include "loader_status.h"

#define LOADER_MAX_MODULES 8u

/* Adds a loaded module. The registry takes ownership of the module's symbol tables. */
LoaderStatus loader_registry_add(const LoaderModule *module, LoaderModule **stored);

/* Address of a symbol defined by a loaded library, or 0. */
uint64_t loader_registry_find(const char *name);

size_t loader_registry_count(void);
const LoaderModule *loader_registry_at(size_t index);

/* Frees the tables of every module and empties the registry (test and shutdown use). */
void loader_registry_clear(void);

#endif /* IAMFISH_LOADER_REGISTRY_H */
