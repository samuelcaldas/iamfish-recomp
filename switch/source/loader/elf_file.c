#include <string.h>

#include "elf_bytes.h"
#include "elf_file.h"

static LoaderStatus check_identity(const uint8_t *ident) {
    if (ident[0] != ELF_MAGIC_0 || ident[1] != 'E' || ident[2] != 'L' || ident[3] != 'F') {
        return LOADER_ERR_BAD_MAGIC;
    }
    if (ident[4] != ELF_CLASS_64 || ident[5] != ELF_DATA_LSB || ident[6] != ELF_VERSION_CURRENT) {
        return LOADER_ERR_BAD_CLASS;
    }
    return LOADER_OK;
}

static void decode_header(const uint8_t *raw, ElfHeader *header) {
    memcpy(header->ident, raw, 16);
    header->type = elf_le16(raw + 16);
    header->machine = elf_le16(raw + 18);
    header->version = elf_le32(raw + 20);
    header->entry = elf_le64(raw + 24);
    header->phoff = elf_le64(raw + 32);
    header->shoff = elf_le64(raw + 40);
    header->flags = elf_le32(raw + 48);
    header->ehsize = elf_le16(raw + 52);
    header->phentsize = elf_le16(raw + 54);
    header->phnum = elf_le16(raw + 56);
    header->shentsize = elf_le16(raw + 58);
    header->shnum = elf_le16(raw + 60);
    header->shstrndx = elf_le16(raw + 62);
}

static LoaderStatus check_header(const ElfHeader *header) {
    if (header->machine != ELF_MACHINE_AARCH64) {
        return LOADER_ERR_BAD_MACHINE;
    }
    if (header->type != ELF_TYPE_DYN) {
        return LOADER_ERR_BAD_TYPE;
    }
    if (header->phentsize != ELF_PHDR_SIZE || header->phnum == 0 || header->phnum > ELF_MAX_PHNUM) {
        return LOADER_ERR_BAD_LAYOUT;
    }
    return LOADER_OK;
}

static void decode_phdr(const uint8_t *raw, ElfPhdr *phdr) {
    phdr->type = elf_le32(raw);
    phdr->flags = elf_le32(raw + 4);
    phdr->offset = elf_le64(raw + 8);
    phdr->vaddr = elf_le64(raw + 16);
    phdr->paddr = elf_le64(raw + 24);
    phdr->filesz = elf_le64(raw + 32);
    phdr->memsz = elf_le64(raw + 40);
    phdr->align = elf_le64(raw + 48);
}

/* A PT_LOAD whose file bytes run past the end of the file means a truncated library. */
static LoaderStatus check_file_backing(const ElfReader *reader, const ElfFile *file) {
    for (uint16_t i = 0; i < file->phnum; i++) {
        const ElfPhdr *phdr = &file->phdrs[i];
        if (phdr->type != PT_LOAD || phdr->filesz == 0) {
            continue;
        }
        if (phdr->offset > reader->size || phdr->filesz > reader->size - phdr->offset) {
            return LOADER_ERR_IO;
        }
    }
    return LOADER_OK;
}

static LoaderStatus read_phdrs(const ElfReader *reader, ElfFile *file) {
    uint8_t raw[ELF_MAX_PHNUM * ELF_PHDR_SIZE];
    size_t bytes = (size_t)file->phnum * ELF_PHDR_SIZE;
    LoaderStatus status = elf_reader_read(reader, file->header.phoff, raw, bytes);
    if (status != LOADER_OK) {
        return LOADER_ERR_BAD_LAYOUT;
    }
    for (uint16_t i = 0; i < file->phnum; i++) {
        decode_phdr(raw + (size_t)i * ELF_PHDR_SIZE, &file->phdrs[i]);
    }
    return LOADER_OK;
}

LoaderStatus elf_file_read(const ElfReader *reader, ElfFile *file) {
    uint8_t raw[ELF_HEADER_SIZE];
    if (elf_reader_read(reader, 0, raw, sizeof raw) != LOADER_OK) {
        return LOADER_ERR_IO;
    }
    LoaderStatus status = check_identity(raw);
    if (status != LOADER_OK) {
        return status;
    }
    decode_header(raw, &file->header);
    status = check_header(&file->header);
    if (status != LOADER_OK) {
        return status;
    }
    file->phnum = file->header.phnum;
    status = read_phdrs(reader, file);
    if (status != LOADER_OK) {
        return status;
    }
    return check_file_backing(reader, file);
}

const ElfPhdr *elf_file_dynamic(const ElfFile *file) {
    for (uint16_t i = 0; i < file->phnum; i++) {
        if (file->phdrs[i].type == PT_DYNAMIC) {
            return &file->phdrs[i];
        }
    }
    return NULL;
}

static int inside_segment(const ElfPhdr *phdr, uint64_t vaddr, uint64_t size) {
    if (vaddr < phdr->vaddr || size > phdr->filesz) {
        return 0;
    }
    return vaddr - phdr->vaddr <= phdr->filesz - size;
}

LoaderStatus elf_file_vaddr_to_offset(const ElfFile *file, uint64_t vaddr, uint64_t size, uint64_t *offset) {
    for (uint16_t i = 0; i < file->phnum; i++) {
        const ElfPhdr *phdr = &file->phdrs[i];
        if (phdr->type == PT_LOAD && inside_segment(phdr, vaddr, size)) {
            *offset = phdr->offset + (vaddr - phdr->vaddr);
            return LOADER_OK;
        }
    }
    return LOADER_ERR_BAD_DYNAMIC;
}
