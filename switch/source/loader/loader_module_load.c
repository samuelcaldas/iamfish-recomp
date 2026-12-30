#include <stdlib.h>
#include <string.h>

#include "elf_bytes.h"
#include "elf_relocate.h"
#include "iamfish_exports.h"
#include "loader_module_load.h"
#include "loader_resolve.h"

static int has_tls_segment(const ElfFile *file) {
    for (uint16_t i = 0; i < file->phnum; i++) {
        if (file->phdrs[i].type == PT_TLS) {
            return 1;
        }
    }
    return 0;
}

static void copy_name(LoaderModule *module, const char *name) {
    strncpy(module->name, name, LOADER_NAME_MAX - 1);
    module->name[LOADER_NAME_MAX - 1] = '\0';
}

static LoaderStatus copy_segments(const ElfReader *reader, const ElfFile *file, const LoaderModule *module,
                                  uint8_t *write_base) {
    for (uint16_t i = 0; i < file->phnum; i++) {
        const ElfPhdr *phdr = &file->phdrs[i];
        if (phdr->type != PT_LOAD || phdr->filesz == 0) {
            continue;
        }
        uint64_t offset = phdr->offset;
        uint8_t *dst = write_base + (phdr->vaddr - module->layout.min_vaddr);
        LoaderStatus status = elf_reader_read(reader, offset, dst, (size_t)phdr->filesz);
        if (status != LOADER_OK) {
            return status;
        }
    }
    return LOADER_OK;
}

static void log_relocation_failure(const LoaderModule *module, LoaderStatus status, const RelocContext *ctx) {
    iamfish_log("%s: relocation failed: %s (%s, symbol '%s')", module->name, loader_status_name(status),
                elf_reloc_type_name(ctx->failed_type), ctx->failed_symbol);
}

static LoaderStatus apply_all(const ElfReader *reader, const ElfFile *file, LoaderModule *module,
                              uint8_t *write_base, const ElfDynamic *dynamic) {
    RelocContext ctx = {0};
    LoaderStatus status;
    ctx.write_base = write_base;
    ctx.min_vaddr = module->layout.min_vaddr;
    ctx.image_size = module->layout.size;
    ctx.bias = module->bias;
    ctx.symbols = &module->symbols;
    ctx.resolve = loader_resolve_symbol;
    status = elf_relocate_rela(reader, file, dynamic->rela, dynamic->rela_size, &ctx);
    if (status == LOADER_OK) {
        status = elf_relocate_rela(reader, file, dynamic->jmprel, dynamic->jmprel_size, &ctx);
    }
    if (status == LOADER_OK) {
        status = elf_relocate_relr(reader, file, dynamic->relr, dynamic->relr_size, &ctx);
    }
    if (status != LOADER_OK) {
        log_relocation_failure(module, status, &ctx);
        return status;
    }
    /* scripts/switch/symbolize.py reads this line to name crash addresses. */
    iamfish_log("%s: bias 0x%llx size 0x%llx", module->name, (unsigned long long)module->bias,
                (unsigned long long)module->layout.size);
    iamfish_log("%s: relocations R_AARCH64_RELATIVE=%zu ABS64=%zu GLOB_DAT=%zu JUMP_SLOT=%zu RELR=%zu",
                module->name, ctx.relative, ctx.abs64, ctx.glob_dat, ctx.jump_slot, ctx.relr);
    return LOADER_OK;
}

/* Reads DT_INIT and DT_INIT_ARRAY from the relocated image. Array entries are already runtime addresses. */
/* The init array must lie inside the image; otherwise reading it would leave the mapping. */
static int init_array_in_image(const LoaderModule *module, const ElfDynamic *dynamic) {
    uint64_t bytes = dynamic->init_array_size;
    uint64_t start = dynamic->init_array;
    uint64_t limit = module->layout.min_vaddr + module->layout.size;
    if (bytes == 0) {
        return 1;
    }
    if (bytes % 8 != 0 || start < module->layout.min_vaddr) {
        return 0;
    }
    return start <= limit && bytes <= limit - start;
}

static LoaderStatus collect_init(LoaderModule *module, const ElfDynamic *dynamic, const uint8_t *write_base) {
    size_t entries = (size_t)(dynamic->init_array_size / 8);
    size_t total = entries + (dynamic->init != 0 ? 1 : 0);
    size_t out = 0;
    if (!init_array_in_image(module, dynamic)) {
        return LOADER_ERR_BAD_DYNAMIC;
    }
    module->init_funcs = calloc(total > 0 ? total : 1, sizeof(uint64_t));
    if (module->init_funcs == NULL) {
        return LOADER_ERR_NO_MEMORY;
    }
    if (dynamic->init != 0) {
        module->init_funcs[out++] = loader_module_address(module, dynamic->init);
    }
    for (size_t i = 0; i < entries; i++) {
        uint64_t value = elf_le64(write_base + (dynamic->init_array - module->layout.min_vaddr) + 8 * i);
        if (value != 0 && value != UINT64_MAX) {
            module->init_funcs[out++] = value;
        }
    }
    module->init_count = out;
    return LOADER_OK;
}

static LoaderStatus check_supported(const ElfFile *file, const ElfDynamic *dynamic, const char *name) {
    if (has_tls_segment(file)) {
        iamfish_log("%s: has PT_TLS, thread-local storage is not supported", name);
        return LOADER_ERR_UNSUPPORTED_TLS;
    }
    if (dynamic->has_android_packed_relocs) {
        iamfish_log("%s: packed Android relocations (DT_ANDROID_REL/RELA) are not supported", name);
        return LOADER_ERR_UNSUPPORTED_TAG;
    }
    return LOADER_OK;
}

static void fill_module_header(LoaderModule *module, const ElfFile *file) {
    memcpy(module->phdrs, file->phdrs, sizeof module->phdrs);
    module->phnum = file->phnum;
}

/* Header, layout, dynamic table, support checks and symbol tables. Nothing is mapped yet. */
static LoaderStatus parse_library(const ElfReader *reader, const char *name, ElfFile *file, LoaderModule *module) {
    LoaderStatus status = elf_file_read(reader, file);
    if (status == LOADER_OK) {
        status = elf_layout_compute(file, &module->layout);
    }
    if (status != LOADER_OK) {
        iamfish_log("%s: not loadable: %s", name, loader_status_name(status));
        return status;
    }
    fill_module_header(module, file);
    status = elf_dynamic_read(reader, file, &module->dynamic);
    if (status == LOADER_OK) {
        status = check_supported(file, &module->dynamic, name);
    }
    if (status == LOADER_OK) {
        status = elf_symbols_load(reader, file, &module->dynamic, &module->symbols);
    }
    if (status != LOADER_OK) {
        iamfish_log("%s: dynamic section: %s", name, loader_status_name(status));
    }
    return status;
}

/* Reserves the image and copies the file bytes of every PT_LOAD into the write view. */
static LoaderStatus map_library(const ElfReader *reader, const ElfFile *file, const LoaderMemBackend *mem,
                                LoaderModule *module, LoaderImageMap *map) {
    LoaderStatus status = mem->reserve(map, &module->layout);
    if (status != LOADER_OK) {
        iamfish_log("%s: cannot reserve %llu bytes: %s", module->name,
                    (unsigned long long)module->layout.size, loader_status_name(status));
        return status;
    }
    module->bias = map->runtime_base - module->layout.min_vaddr;
    return copy_segments(reader, file, module, map->write_base);
}

/* Only the code. The pages between spans have no permission, and a console stops when they are flushed. */
static void flush_code(const LoaderMemBackend *mem, const LoaderModule *module) {
    for (size_t i = 0; i < module->layout.span_count; i++) {
        const ImageSpan *span = &module->layout.spans[i];
        if (span->perm & IMAGE_PERM_EXEC) {
            mem->flush_icache(loader_module_address(module, span->start), span->end - span->start);
        }
    }
}

/* Relocations, the initializer list, the permission change and the instruction cache. */
static LoaderStatus finish_library(const ElfReader *reader, const ElfFile *file, const LoaderMemBackend *mem,
                                   LoaderModule *module, LoaderImageMap *map) {
    LoaderStatus status = apply_all(reader, file, module, map->write_base, &module->dynamic);
    if (status == LOADER_OK) {
        status = collect_init(module, &module->dynamic, map->write_base);
    }
    if (status == LOADER_OK) {
        status = mem->commit(map, &module->layout); /* the write view is gone after this */
    }
    if (status == LOADER_OK) {
        flush_code(mem, module);
    }
    return status;
}

LoaderStatus loader_module_load(FILE *stream, uint64_t size, const char *name, const LoaderMemBackend *mem,
                                LoaderModule *module) {
    ElfReader reader = {NULL, stream, size};
    ElfFile file;
    LoaderImageMap map = {0};
    LoaderStatus status;
    *module = (LoaderModule){0};
    copy_name(module, name);
    status = parse_library(&reader, name, &file, module);
    if (status == LOADER_OK) {
        status = map_library(&reader, &file, mem, module, &map);
    }
    if (status == LOADER_OK) {
        status = finish_library(&reader, &file, mem, module, &map);
    }
    if (status != LOADER_OK) {
        iamfish_log("%s: load failed: %s", name, loader_status_name(status));
        elf_symbols_free(&module->symbols);
    }
    return status;
}
