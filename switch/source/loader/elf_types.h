/*
 * ELF64 definitions used by the loader. Own copy on purpose: the Switch C library
 * may not ship <elf.h>, and the loader only needs the subset below.
 */
#ifndef IAMFISH_ELF_TYPES_H
#define IAMFISH_ELF_TYPES_H

#include <stdint.h>

#define ELF_MAGIC_0 0x7fu
#define ELF_CLASS_64 2u
#define ELF_DATA_LSB 1u
#define ELF_VERSION_CURRENT 1u
#define ELF_TYPE_DYN 3u
#define ELF_MACHINE_AARCH64 183u

#define ELF_HEADER_SIZE 64u
#define ELF_PHDR_SIZE 56u
#define ELF_DYN_SIZE 16u
#define ELF_SYM_SIZE 24u
#define ELF_RELA_SIZE 24u
#define ELF_MAX_PHNUM 64u

#define PT_NULL 0u
#define PT_LOAD 1u
#define PT_DYNAMIC 2u
#define PT_TLS 7u
#define PT_GNU_RELRO 0x6474e552u

#define PF_X 0x1u
#define PF_W 0x2u
#define PF_R 0x4u

#define DT_NULL 0
#define DT_NEEDED 1
#define DT_PLTRELSZ 2
#define DT_PLTGOT 3
#define DT_HASH 4
#define DT_STRTAB 5
#define DT_SYMTAB 6
#define DT_RELA 7
#define DT_RELASZ 8
#define DT_RELAENT 9
#define DT_STRSZ 10
#define DT_SYMENT 11
#define DT_INIT 12
#define DT_FINI 13
#define DT_SONAME 14
#define DT_JMPREL 23
#define DT_INIT_ARRAY 25
#define DT_FINI_ARRAY 26
#define DT_INIT_ARRAYSZ 27
#define DT_FINI_ARRAYSZ 28
#define DT_RELRSZ 35
#define DT_RELR 36
#define DT_RELRENT 37
#define DT_GNU_HASH 0x6ffffef5
#define DT_ANDROID_REL 0x6000000fu
#define DT_ANDROID_RELSZ 0x60000010u
#define DT_ANDROID_RELA 0x60000011u
#define DT_ANDROID_RELASZ 0x60000012u

#define STB_LOCAL 0u
#define STB_GLOBAL 1u
#define STB_WEAK 2u
#define STT_NOTYPE 0u
#define STT_OBJECT 1u
#define STT_FUNC 2u
#define SHN_UNDEF 0u

#define R_AARCH64_NONE 0u
#define R_AARCH64_ABS64 257u
#define R_AARCH64_GLOB_DAT 1025u
#define R_AARCH64_JUMP_SLOT 1026u
#define R_AARCH64_RELATIVE 1027u
#define R_AARCH64_TLS_DTPMOD64 1028u
#define R_AARCH64_TLS_DTPREL64 1029u
#define R_AARCH64_TLS_TPREL64 1030u
#define R_AARCH64_TLSDESC 1031u
#define R_AARCH64_IRELATIVE 1032u
#define R_AARCH64_COPY 1024u

typedef struct {
    uint8_t ident[16];
    uint16_t type;
    uint16_t machine;
    uint32_t version;
    uint64_t entry;
    uint64_t phoff;
    uint64_t shoff;
    uint32_t flags;
    uint16_t ehsize;
    uint16_t phentsize;
    uint16_t phnum;
    uint16_t shentsize;
    uint16_t shnum;
    uint16_t shstrndx;
} ElfHeader;

typedef struct {
    uint32_t type;
    uint32_t flags;
    uint64_t offset;
    uint64_t vaddr;
    uint64_t paddr;
    uint64_t filesz;
    uint64_t memsz;
    uint64_t align;
} ElfPhdr;

typedef struct {
    int64_t tag;
    uint64_t value;
} ElfDyn;

typedef struct {
    uint32_t name;
    uint8_t info;
    uint8_t other;
    uint16_t shndx;
    uint64_t value;
    uint64_t size;
} ElfSym;

typedef struct {
    uint64_t offset;
    uint64_t info;
    int64_t addend;
} ElfRela;

#define ELF_SYM_BIND(info) ((uint8_t)((info) >> 4))
#define ELF_SYM_TYPE(info) ((uint8_t)((info) & 0xfu))

#endif /* IAMFISH_ELF_TYPES_H */
