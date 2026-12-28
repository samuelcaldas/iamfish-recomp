#include <stdlib.h>

#include "elf_bytes.h"
#include "elf_dynamic.h"

static void record_value(ElfDynamic *dynamic, int64_t tag, uint64_t value) {
    switch (tag) {
    case DT_STRTAB: dynamic->strtab = value; break;
    case DT_STRSZ: dynamic->strsz = value; break;
    case DT_SYMTAB: dynamic->symtab = value; break;
    case DT_HASH: dynamic->hash = value; break;
    case DT_GNU_HASH: dynamic->gnu_hash = value; break;
    case DT_RELA: dynamic->rela = value; break;
    case DT_RELASZ: dynamic->rela_size = value; break;
    case DT_JMPREL: dynamic->jmprel = value; break;
    case DT_PLTRELSZ: dynamic->jmprel_size = value; break;
    case DT_RELR: dynamic->relr = value; break;
    case DT_RELRSZ: dynamic->relr_size = value; break;
    case DT_INIT: dynamic->init = value; break;
    case DT_INIT_ARRAY: dynamic->init_array = value; break;
    case DT_INIT_ARRAYSZ: dynamic->init_array_size = value; break;
    case DT_SONAME: dynamic->soname = value; break;
    default: break;
    }
}

static void record_entry(ElfDynamic *dynamic, int64_t tag, uint64_t value) {
    if (tag == DT_NEEDED && dynamic->needed_count < ELF_MAX_NEEDED) {
        dynamic->needed[dynamic->needed_count++] = value;
        return;
    }
    if (tag == DT_ANDROID_REL || tag == DT_ANDROID_RELA) {
        dynamic->has_android_packed_relocs = 1;
        return;
    }
    record_value(dynamic, tag, value);
}

static LoaderStatus read_entries(const ElfReader *reader, uint64_t offset, uint64_t count, ElfDynamic *dynamic) {
    uint8_t raw[ELF_DYN_SIZE];
    for (uint64_t i = 0; i < count; i++) {
        LoaderStatus status = elf_reader_read(reader, offset + i * ELF_DYN_SIZE, raw, sizeof raw);
        if (status != LOADER_OK) {
            return status;
        }
        int64_t tag = (int64_t)elf_le64(raw);
        if (tag == DT_NULL) {
            return LOADER_OK;
        }
        record_entry(dynamic, tag, elf_le64(raw + 8));
    }
    return LOADER_OK;
}

LoaderStatus elf_dynamic_read(const ElfReader *reader, const ElfFile *file, ElfDynamic *dynamic) {
    const ElfPhdr *phdr = elf_file_dynamic(file);
    if (phdr == NULL) {
        return LOADER_ERR_NO_DYNAMIC;
    }
    if (phdr->filesz % ELF_DYN_SIZE != 0 || phdr->filesz / ELF_DYN_SIZE > (1u << 20)) {
        return LOADER_ERR_BAD_DYNAMIC;
    }
    *dynamic = (ElfDynamic){0};
    LoaderStatus status = read_entries(reader, phdr->offset, phdr->filesz / ELF_DYN_SIZE, dynamic);
    if (status != LOADER_OK) {
        return status;
    }
    if (dynamic->strtab == 0 || dynamic->symtab == 0) {
        return LOADER_ERR_BAD_DYNAMIC;
    }
    return LOADER_OK;
}
