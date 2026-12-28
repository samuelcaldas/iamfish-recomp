/* DT_RELR packed relative relocations: an even entry is an address, an odd entry is a bitmap of the
 * next 63 words after the previous address. Both kinds add the load bias to the word they point at. */
#include "elf_bytes.h"
#include "elf_relocate.h"

#define RELR_BATCH 256u
#define RELR_BITS_PER_ENTRY 63u

static LoaderStatus add_bias_at(RelocContext *ctx, uint64_t vaddr) {
    uint8_t *word = NULL;
    if (vaddr < ctx->min_vaddr || vaddr - ctx->min_vaddr > ctx->image_size - 8) {
        return LOADER_ERR_BAD_LAYOUT;
    }
    word = ctx->write_base + (vaddr - ctx->min_vaddr);
    elf_put_le64(word, elf_le64(word) + ctx->bias);
    ctx->relr++;
    return LOADER_OK;
}

/* Applies one RELR entry; *where is the address the next bitmap bit refers to. */
static LoaderStatus apply_entry(RelocContext *ctx, uint64_t entry, uint64_t *where) {
    LoaderStatus status;
    if ((entry & 1u) == 0) {
        status = add_bias_at(ctx, entry);
        *where = entry + 8;
        return status;
    }
    uint64_t bits = entry >> 1;
    for (uint64_t i = 0; i < RELR_BITS_PER_ENTRY; i++) {
        if ((bits >> i) & 1u) {
            status = add_bias_at(ctx, *where + 8 * i);
            if (status != LOADER_OK) {
                return status;
            }
        }
    }
    *where += 8 * RELR_BITS_PER_ENTRY;
    return LOADER_OK;
}

LoaderStatus elf_relocate_relr(const ElfReader *reader, const ElfFile *file, uint64_t vaddr, uint64_t size,
                               RelocContext *ctx) {
    uint8_t raw[RELR_BATCH * 8];
    uint64_t offset = 0;
    uint64_t where = 0;
    if (size == 0) {
        return LOADER_OK;
    }
    if (size % 8 != 0 || elf_file_vaddr_to_offset(file, vaddr, size, &offset) != LOADER_OK) {
        return LOADER_ERR_BAD_DYNAMIC;
    }
    for (uint64_t done = 0; done < size;) {
        uint64_t left = (size - done) / 8;
        size_t count = left < RELR_BATCH ? (size_t)left : RELR_BATCH;
        LoaderStatus status = elf_reader_read(reader, offset + done, raw, count * 8);
        if (status != LOADER_OK) {
            return status;
        }
        for (size_t i = 0; i < count; i++) {
            status = apply_entry(ctx, elf_le64(raw + i * 8), &where);
            if (status != LOADER_OK) {
                return status;
            }
        }
        done += count * 8;
    }
    return LOADER_OK;
}
