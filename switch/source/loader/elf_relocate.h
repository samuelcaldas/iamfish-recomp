/* Applies RELA, JMPREL and RELR relocations to an image held in a write view. */
#ifndef IAMFISH_ELF_RELOCATE_H
#define IAMFISH_ELF_RELOCATE_H

#include <stddef.h>
#include <stdint.h>

#include "elf_file.h"
#include "elf_dynamic.h"
#include "elf_symbols.h"

/* Resolves an undefined symbol to an address. Returns non-OK only for fatal errors. */
typedef LoaderStatus (*SymbolResolver)(void *ctx, const char *name, uint8_t bind, uint8_t type, uint64_t *address);

typedef struct {
    uint8_t *write_base;      /* write view of the image; byte 0 is virtual address min_vaddr */
    uint64_t min_vaddr;
    uint64_t image_size;
    uint64_t bias;            /* runtime address of virtual address v is v + bias */
    const ElfSymbols *symbols;
    SymbolResolver resolve;
    void *resolver_ctx;
    /* Filled on failure so the caller can name the relocation in the log. */
    uint32_t failed_type;
    char failed_symbol[256];
    /* Counts per kind, for the log and the tests. */
    size_t relative;
    size_t abs64;
    size_t glob_dat;
    size_t jump_slot;
    size_t relr;
} RelocContext;

/* Applies every relocation of RELA table at vaddr (size bytes), used for DT_RELA and DT_JMPREL. */
LoaderStatus elf_relocate_rela(const ElfReader *reader, const ElfFile *file, uint64_t vaddr, uint64_t size,
                               RelocContext *ctx);

/* Applies the packed RELR table (DT_RELR): every entry adds the bias to the word it points at. */
LoaderStatus elf_relocate_relr(const ElfReader *reader, const ElfFile *file, uint64_t vaddr, uint64_t size,
                               RelocContext *ctx);

/* Name of an AArch64 relocation type, for log lines. */
const char *elf_reloc_type_name(uint32_t type);

#endif /* IAMFISH_ELF_RELOCATE_H */
