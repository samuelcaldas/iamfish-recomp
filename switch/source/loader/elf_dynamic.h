/* The PT_DYNAMIC table: addresses of the tables the loader needs, read once per library. */
#ifndef IAMFISH_ELF_DYNAMIC_H
#define IAMFISH_ELF_DYNAMIC_H

#include "elf_file.h"

#define ELF_MAX_NEEDED 64

typedef struct {
    uint64_t strtab;       /* virtual address */
    uint64_t strsz;
    uint64_t symtab;       /* virtual address */
    uint64_t hash;         /* SysV DT_HASH, virtual address, 0 when absent */
    uint64_t gnu_hash;     /* DT_GNU_HASH, virtual address, 0 when absent */
    uint64_t rela;
    uint64_t rela_size;
    uint64_t jmprel;
    uint64_t jmprel_size;
    uint64_t relr;
    uint64_t relr_size;
    uint64_t init;
    uint64_t init_array;
    uint64_t init_array_size;
    uint64_t needed[ELF_MAX_NEEDED]; /* offsets of names inside strtab */
    size_t needed_count;
    uint64_t soname;
    int has_android_packed_relocs;   /* DT_ANDROID_REL/RELA: not supported */
} ElfDynamic;

/* Reads PT_DYNAMIC through the reader. Fails when the table or a required address is outside the file. */
LoaderStatus elf_dynamic_read(const ElfReader *reader, const ElfFile *file, ElfDynamic *dynamic);

#endif /* IAMFISH_ELF_DYNAMIC_H */
