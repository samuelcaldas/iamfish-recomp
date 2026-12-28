/* Symbol resolution for relocations: loaded libraries, then the game and Android tables, then unresolved. */
#ifndef IAMFISH_LOADER_RESOLVE_H
#define IAMFISH_LOADER_RESOLVE_H

#include <stdint.h>

#include "elf_relocate.h"

/* Matches SymbolResolver. Unresolved strong symbols are bound to stubs, weak ones to 0. */
LoaderStatus loader_resolve_symbol(void *ctx, const char *name, uint8_t bind, uint8_t type, uint64_t *address);

/* Address of a name in the game table, then the Android table, or 0. Used by iamfish_find_symbol. */
uint64_t loader_resolve_table(const char *name);

#endif /* IAMFISH_LOADER_RESOLVE_H */
