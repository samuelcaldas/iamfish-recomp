/* Header and program headers of an ELF shared object, read and validated. */
#ifndef IAMFISH_ELF_FILE_H
#define IAMFISH_ELF_FILE_H

#include "elf_reader.h"
#include "elf_types.h"

typedef struct {
    ElfHeader header;
    ElfPhdr phdrs[ELF_MAX_PHNUM];
    uint16_t phnum;
} ElfFile;

/* Reads and checks the header (magic, class, endianness, AArch64, shared object) and the program headers. */
LoaderStatus elf_file_read(const ElfReader *reader, ElfFile *file);

/* Finds the PT_DYNAMIC segment; returns NULL when absent. */
const ElfPhdr *elf_file_dynamic(const ElfFile *file);

/* Translates a virtual address range into a file offset, using the file-backed part of the PT_LOADs. */
LoaderStatus elf_file_vaddr_to_offset(const ElfFile *file, uint64_t vaddr, uint64_t size, uint64_t *offset);

#endif /* IAMFISH_ELF_FILE_H */
