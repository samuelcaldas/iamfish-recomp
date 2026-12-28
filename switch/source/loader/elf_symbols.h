/* Dynamic symbol table of one library, with name lookup through DT_HASH or DT_GNU_HASH. */
#ifndef IAMFISH_ELF_SYMBOLS_H
#define IAMFISH_ELF_SYMBOLS_H

#include <stddef.h>

#include "elf_dynamic.h"

typedef struct {
    ElfSym *syms;
    size_t sym_count;
    char *strtab;
    size_t strtab_size;
    uint8_t *hash;      /* raw DT_HASH or DT_GNU_HASH table */
    size_t hash_size;
    int hash_is_gnu;
} ElfSymbols;

/* Loads the symbol, string and hash tables into memory. Caller frees with elf_symbols_free. */
LoaderStatus elf_symbols_load(const ElfReader *reader, const ElfFile *file, const ElfDynamic *dynamic,
                              ElfSymbols *symbols);

void elf_symbols_free(ElfSymbols *symbols);

/* Returns the index of a defined, global or weak symbol with this name, or 0 when none. */
size_t elf_symbols_find(const ElfSymbols *symbols, const char *name);

/* The name of symbol index, or "" for an invalid index. */
const char *elf_symbols_name(const ElfSymbols *symbols, size_t index);

#endif /* IAMFISH_ELF_SYMBOLS_H */
