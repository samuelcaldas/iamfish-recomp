#include <stdlib.h>
#include <string.h>

#include "elf_bytes.h"
#include "elf_symbols.h"

#define ELF_MAX_SYMBOLS (1u << 20)
#define ELF_MAX_TABLE_BYTES (64u * 1024u * 1024u)
#define GNU_HASH_HEADER 16u

static uint32_t sysv_hash(const char *name) {
    uint32_t h = 0;
    while (*name) {
        h = (h << 4) + (uint8_t)*name++;
        uint32_t g = h & 0xf0000000u;
        if (g) {
            h ^= g >> 24;
        }
        h &= ~g;
    }
    return h;
}

static uint32_t gnu_hash(const char *name) {
    uint32_t h = 5381;
    while (*name) {
        h = h * 33 + (uint8_t)*name++;
    }
    return h;
}

static LoaderStatus read_region(const ElfReader *reader, const ElfFile *file, uint64_t vaddr, size_t size,
                                uint8_t *dst) {
    uint64_t offset = 0;
    if (elf_file_vaddr_to_offset(file, vaddr, size, &offset) != LOADER_OK) {
        return LOADER_ERR_BAD_DYNAMIC;
    }
    return elf_reader_read(reader, offset, dst, size);
}

/* Hash table size. SysV states it in its header; GNU runs up to the symbol table, which follows it. */
static LoaderStatus hash_table_size(const ElfReader *reader, const ElfFile *file, const ElfDynamic *dynamic,
                                    ElfSymbols *symbols, size_t *size) {
    uint8_t head[8];
    if (symbols->hash_is_gnu) {
        if (dynamic->symtab <= dynamic->gnu_hash) {
            return LOADER_ERR_BAD_DYNAMIC;
        }
        *size = (size_t)(dynamic->symtab - dynamic->gnu_hash);
    } else {
        if (read_region(reader, file, dynamic->hash, sizeof head, head) != LOADER_OK) {
            return LOADER_ERR_BAD_DYNAMIC;
        }
        *size = 8 + (size_t)elf_le32(head) * 4 + (size_t)elf_le32(head + 4) * 4;
    }
    if (*size > ELF_MAX_TABLE_BYTES || *size < (symbols->hash_is_gnu ? GNU_HASH_HEADER : 8u)) {
        return LOADER_ERR_BAD_DYNAMIC;
    }
    return LOADER_OK;
}

static size_t gnu_symbol_count(const uint8_t *h, size_t size) {
    uint32_t nbuckets = elf_le32(h);
    uint32_t symoffset = elf_le32(h + 4);
    size_t buckets_at = GNU_HASH_HEADER + (size_t)elf_le32(h + 8) * 8;
    size_t chains_at = buckets_at + (size_t)nbuckets * 4;
    size_t last = symoffset;
    for (uint32_t b = 0; b < nbuckets && buckets_at + (size_t)b * 4 + 4 <= size; b++) {
        uint32_t index = elf_le32(h + buckets_at + (size_t)b * 4);
        if (index < symoffset) {
            continue;
        }
        for (;;) {
            size_t at = chains_at + (size_t)(index - symoffset) * 4;
            if (at + 4 > size) {
                break;
            }
            if (index > last) {
                last = index;
            }
            if (elf_le32(h + at) & 1u) {
                break;
            }
            index++;
        }
    }
    return last + 1;
}

static LoaderStatus read_hash(const ElfReader *reader, const ElfFile *file, const ElfDynamic *dynamic,
                              ElfSymbols *symbols) {
    size_t size = 0;
    uint64_t vaddr = symbols->hash_is_gnu ? dynamic->gnu_hash : dynamic->hash;
    LoaderStatus status = hash_table_size(reader, file, dynamic, symbols, &size);
    if (status != LOADER_OK) {
        return status;
    }
    symbols->hash = malloc(size);
    if (symbols->hash == NULL) {
        return LOADER_ERR_NO_MEMORY;
    }
    symbols->hash_size = size;
    status = read_region(reader, file, vaddr, size, symbols->hash);
    if (status != LOADER_OK) {
        return status;
    }
    symbols->sym_count = symbols->hash_is_gnu ? gnu_symbol_count(symbols->hash, size)
                                              : elf_le32(symbols->hash + 4);
    return LOADER_OK;
}

static LoaderStatus read_strtab(const ElfReader *reader, const ElfFile *file, const ElfDynamic *dynamic,
                                ElfSymbols *symbols) {
    if (dynamic->strsz == 0 || dynamic->strsz > ELF_MAX_TABLE_BYTES) {
        return LOADER_ERR_BAD_DYNAMIC;
    }
    symbols->strtab = malloc(dynamic->strsz);
    if (symbols->strtab == NULL) {
        return LOADER_ERR_NO_MEMORY;
    }
    symbols->strtab_size = dynamic->strsz;
    return read_region(reader, file, dynamic->strtab, dynamic->strsz, (uint8_t *)symbols->strtab);
}

static LoaderStatus read_symbols(const ElfReader *reader, const ElfFile *file, const ElfDynamic *dynamic,
                                 ElfSymbols *symbols) {
    uint8_t raw[ELF_SYM_SIZE];
    size_t count = symbols->sym_count;
    if (count == 0 || count > ELF_MAX_SYMBOLS) {
        return LOADER_ERR_BAD_DYNAMIC;
    }
    symbols->syms = calloc(count, sizeof(ElfSym));
    if (symbols->syms == NULL) {
        return LOADER_ERR_NO_MEMORY;
    }
    symbols->sym_count = count;
    for (size_t i = 0; i < count; i++) {
        LoaderStatus status = read_region(reader, file, dynamic->symtab + i * ELF_SYM_SIZE, ELF_SYM_SIZE, raw);
        if (status != LOADER_OK) {
            return status;
        }
        symbols->syms[i] = (ElfSym){elf_le32(raw), raw[4], raw[5], elf_le16(raw + 6), elf_le64(raw + 8),
                                    elf_le64(raw + 16)};
    }
    return LOADER_OK;
}

void elf_symbols_free(ElfSymbols *symbols) {
    free(symbols->syms);
    free(symbols->strtab);
    free(symbols->hash);
    *symbols = (ElfSymbols){0};
}

LoaderStatus elf_symbols_load(const ElfReader *reader, const ElfFile *file, const ElfDynamic *dynamic,
                              ElfSymbols *symbols) {
    LoaderStatus status;
    *symbols = (ElfSymbols){0};
    if (dynamic->hash == 0 && dynamic->gnu_hash == 0) {
        return LOADER_ERR_BAD_DYNAMIC;
    }
    symbols->hash_is_gnu = dynamic->gnu_hash != 0;
    status = read_strtab(reader, file, dynamic, symbols);
    if (status == LOADER_OK) {
        status = read_hash(reader, file, dynamic, symbols);
    }
    if (status == LOADER_OK) {
        status = read_symbols(reader, file, dynamic, symbols);
    }
    if (status != LOADER_OK) {
        elf_symbols_free(symbols);
    }
    return status;
}

static int name_matches(const ElfSymbols *symbols, const ElfSym *sym, const char *name) {
    if (sym->name >= symbols->strtab_size) {
        return 0;
    }
    return strcmp(symbols->strtab + sym->name, name) == 0;
}

static int is_exported(const ElfSym *sym) {
    uint8_t bind = ELF_SYM_BIND(sym->info);
    return sym->shndx != SHN_UNDEF && (bind == STB_GLOBAL || bind == STB_WEAK);
}

static size_t find_sysv(const ElfSymbols *symbols, const char *name) {
    const uint8_t *h = symbols->hash;
    uint32_t nbucket = elf_le32(h);
    uint32_t bucket = sysv_hash(name) % nbucket;
    size_t chain_at = 8 + (size_t)nbucket * 4;
    size_t index = elf_le32(h + 8 + (size_t)bucket * 4);
    while (index != 0 && index < symbols->sym_count && chain_at + index * 4 + 4 <= symbols->hash_size) {
        const ElfSym *sym = &symbols->syms[index];
        if (is_exported(sym) && name_matches(symbols, sym, name)) {
            return index;
        }
        index = elf_le32(h + chain_at + index * 4);
    }
    return 0;
}

static size_t find_gnu(const ElfSymbols *symbols, const char *name) {
    const uint8_t *h = symbols->hash;
    uint32_t nbuckets = elf_le32(h);
    uint32_t symoffset = elf_le32(h + 4);
    uint32_t bloom_words = elf_le32(h + 8);
    uint32_t shift = elf_le32(h + 12);
    uint32_t hash = gnu_hash(name);
    uint64_t word = elf_le64(h + GNU_HASH_HEADER + (size_t)((hash / 64) % bloom_words) * 8);
    uint64_t mask = ((uint64_t)1 << (hash % 64)) | ((uint64_t)1 << ((hash >> shift) % 64));
    size_t buckets_at = GNU_HASH_HEADER + (size_t)bloom_words * 8;
    size_t chains_at = buckets_at + (size_t)nbuckets * 4;
    if ((word & mask) != mask) {
        return 0;
    }
    size_t index = elf_le32(h + buckets_at + (size_t)(hash % nbuckets) * 4);
    if (index < symoffset) {
        return 0;
    }
    for (;;) {
        size_t at = chains_at + (index - symoffset) * 4;
        if (at + 4 > symbols->hash_size) {
            return 0;
        }
        uint32_t chain = elf_le32(h + at);
        if ((chain & ~1u) == (hash & ~1u) && index < symbols->sym_count &&
            is_exported(&symbols->syms[index]) && name_matches(symbols, &symbols->syms[index], name)) {
            return index;
        }
        if (chain & 1u) {
            return 0;
        }
        index++;
    }
}

size_t elf_symbols_find(const ElfSymbols *symbols, const char *name) {
    if (symbols->hash == NULL || symbols->syms == NULL || name == NULL || name[0] == '\0') {
        return 0;
    }
    return symbols->hash_is_gnu ? find_gnu(symbols, name) : find_sysv(symbols, name);
}

const char *elf_symbols_name(const ElfSymbols *symbols, size_t index) {
    if (index == 0 || index >= symbols->sym_count || symbols->syms[index].name >= symbols->strtab_size) {
        return "";
    }
    return symbols->strtab + symbols->syms[index].name;
}
