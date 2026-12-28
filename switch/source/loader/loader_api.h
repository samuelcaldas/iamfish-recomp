/* Loader services for the Android layer: the dl_iterate_phdr data and the symbol search. */
#ifndef IAMFISH_LOADER_API_H
#define IAMFISH_LOADER_API_H

#include <stddef.h>
#include <stdint.h>

#include "elf_types.h"

/* Same fields and meaning as bionic's dl_phdr_info, so a dl_iterate_phdr wrapper can pass it through.
 * phdr points at ELF64 program headers in memory (ABI-identical to Elf64_Phdr). */
typedef struct {
    uint64_t addr;          /* load bias: runtime address minus link address */
    const char *name;       /* the library name as given to the loader */
    const ElfPhdr *phdr;
    uint16_t phnum;
} LoaderPhdrInfo;

typedef int (*LoaderPhdrCallback)(const LoaderPhdrInfo *info, size_t size, void *data);

/* Calls callback for each loaded library in load order. Stops and returns the first non-zero result. */
int loader_iterate_phdr(LoaderPhdrCallback callback, void *data);

/* Address of a symbol exported by one loaded library (by its file name), or 0. For dlsym-style lookups. */
uint64_t loader_symbol_in_library(const char *library, const char *symbol);

#endif /* IAMFISH_LOADER_API_H */
