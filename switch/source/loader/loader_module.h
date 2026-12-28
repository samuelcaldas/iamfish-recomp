/* One loaded library: where it runs, its symbols and its initializers. */
#ifndef IAMFISH_LOADER_MODULE_H
#define IAMFISH_LOADER_MODULE_H

#include <stddef.h>
#include <stdint.h>

#include "elf_dynamic.h"
#include "elf_layout.h"
#include "elf_symbols.h"

#define LOADER_NAME_MAX 64

typedef struct {
    char name[LOADER_NAME_MAX];
    ImageLayout layout;
    ElfDynamic dynamic;
    ElfSymbols symbols;
    ElfPhdr phdrs[ELF_MAX_PHNUM]; /* copy with the ELF64 phdr layout, for dl_iterate_phdr */
    uint16_t phnum;
    uint64_t bias;                /* runtime address = virtual address + bias */
    uint64_t *init_funcs;         /* DT_INIT then DT_INIT_ARRAY entries, as runtime addresses */
    size_t init_count;
    int has_jni_onload;           /* the library exports JNI_OnLoad */
} LoaderModule;

/* Runtime address of a virtual address of this module. */
static inline uint64_t loader_module_address(const LoaderModule *module, uint64_t vaddr) {
    return vaddr + module->bias;
}

#endif /* IAMFISH_LOADER_MODULE_H */
