#include <string.h>

#include "elf_bytes.h"
#include "elf_relocate.h"

#define RELA_BATCH 128u

const char *elf_reloc_type_name(uint32_t type) {
    switch (type) {
    case R_AARCH64_NONE: return "R_AARCH64_NONE";
    case R_AARCH64_ABS64: return "R_AARCH64_ABS64";
    case R_AARCH64_GLOB_DAT: return "R_AARCH64_GLOB_DAT";
    case R_AARCH64_JUMP_SLOT: return "R_AARCH64_JUMP_SLOT";
    case R_AARCH64_RELATIVE: return "R_AARCH64_RELATIVE";
    case R_AARCH64_TLS_DTPMOD64: return "R_AARCH64_TLS_DTPMOD64";
    case R_AARCH64_TLS_DTPREL64: return "R_AARCH64_TLS_DTPREL64";
    case R_AARCH64_TLS_TPREL64: return "R_AARCH64_TLS_TPREL64";
    case R_AARCH64_TLSDESC: return "R_AARCH64_TLSDESC";
    case R_AARCH64_IRELATIVE: return "R_AARCH64_IRELATIVE";
    case R_AARCH64_COPY: return "R_AARCH64_COPY";
    default: return "R_AARCH64_UNKNOWN";
    }
}

static void remember_failure(RelocContext *ctx, uint32_t type, const char *symbol) {
    ctx->failed_type = type;
    strncpy(ctx->failed_symbol, symbol, sizeof ctx->failed_symbol - 1);
    ctx->failed_symbol[sizeof ctx->failed_symbol - 1] = '\0';
}

/* Writes one 64-bit word at a virtual address inside the image. */
static LoaderStatus write_word(RelocContext *ctx, uint64_t vaddr, uint64_t value) {
    if (vaddr < ctx->min_vaddr || vaddr - ctx->min_vaddr > ctx->image_size - 8) {
        return LOADER_ERR_BAD_LAYOUT;
    }
    elf_put_le64(ctx->write_base + (vaddr - ctx->min_vaddr), value);
    return LOADER_OK;
}

/* Address of a symbol: defined symbols of this image are local; others go through the resolver. */
static LoaderStatus symbol_address(RelocContext *ctx, uint32_t index, uint64_t *address) {
    if (index == 0) {
        *address = 0;
        return LOADER_OK;
    }
    if (index >= ctx->symbols->sym_count) {
        return LOADER_ERR_BAD_DYNAMIC;
    }
    const ElfSym *sym = &ctx->symbols->syms[index];
    const char *name = elf_symbols_name(ctx->symbols, index);
    if (sym->shndx != SHN_UNDEF) {
        *address = sym->value + ctx->bias;
        return LOADER_OK;
    }
    return ctx->resolve(ctx->resolver_ctx, name, ELF_SYM_BIND(sym->info), ELF_SYM_TYPE(sym->info), address);
}

static LoaderStatus apply_one(RelocContext *ctx, const ElfRela *rela) {
    uint32_t type = (uint32_t)(rela->info & 0xffffffffu);
    uint32_t index = (uint32_t)(rela->info >> 32);
    uint64_t target = rela->offset;
    uint64_t symbol = 0;
    LoaderStatus status;
    switch (type) {
    case R_AARCH64_NONE:
        return LOADER_OK;
    case R_AARCH64_RELATIVE:
        ctx->relative++;
        return write_word(ctx, target, ctx->bias + (uint64_t)rela->addend);
    case R_AARCH64_ABS64:
    case R_AARCH64_GLOB_DAT:
    case R_AARCH64_JUMP_SLOT:
        status = symbol_address(ctx, index, &symbol);
        if (status != LOADER_OK) {
            remember_failure(ctx, type, elf_symbols_name(ctx->symbols, index));
            return status;
        }
        if (type == R_AARCH64_ABS64) {
            ctx->abs64++;
            return write_word(ctx, target, symbol + (uint64_t)rela->addend);
        }
        if (type == R_AARCH64_GLOB_DAT) {
            ctx->glob_dat++;
        } else {
            ctx->jump_slot++;
        }
        return write_word(ctx, target, symbol);
    default:
        remember_failure(ctx, type, elf_symbols_name(ctx->symbols, index));
        return LOADER_ERR_UNSUPPORTED_RELOC;
    }
}

LoaderStatus elf_relocate_rela(const ElfReader *reader, const ElfFile *file, uint64_t vaddr, uint64_t size,
                               RelocContext *ctx) {
    uint8_t raw[RELA_BATCH * ELF_RELA_SIZE];
    uint64_t offset = 0;
    if (size == 0) {
        return LOADER_OK;
    }
    if (size % ELF_RELA_SIZE != 0 || elf_file_vaddr_to_offset(file, vaddr, size, &offset) != LOADER_OK) {
        return LOADER_ERR_BAD_DYNAMIC;
    }
    for (uint64_t done = 0; done < size;) {
        uint64_t left = (size - done) / ELF_RELA_SIZE;
        size_t count = left < RELA_BATCH ? (size_t)left : RELA_BATCH;
        LoaderStatus status = elf_reader_read(reader, offset + done, raw, count * ELF_RELA_SIZE);
        if (status != LOADER_OK) {
            return status;
        }
        for (size_t i = 0; i < count; i++) {
            const uint8_t *p = raw + i * ELF_RELA_SIZE;
            ElfRela rela = {elf_le64(p), elf_le64(p + 8), (int64_t)elf_le64(p + 16)};
            status = apply_one(ctx, &rela);
            if (status != LOADER_OK) {
                return status;
            }
        }
        done += count * ELF_RELA_SIZE;
    }
    return LOADER_OK;
}
