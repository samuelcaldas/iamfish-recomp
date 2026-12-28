#include "elf_layout.h"

static uint64_t page_floor(uint64_t value) {
    return value & ~(uint64_t)(LOADER_PAGE_SIZE - 1);
}

static uint64_t page_ceil(uint64_t value) {
    return page_floor(value + LOADER_PAGE_SIZE - 1);
}

static ImagePerm segment_perm(uint32_t flags) {
    ImagePerm perm = IMAGE_PERM_READ;
    if (flags & PF_W) {
        perm = (ImagePerm)(perm | IMAGE_PERM_WRITE);
    }
    if (flags & PF_X) {
        perm = (ImagePerm)(perm | IMAGE_PERM_EXEC);
    }
    return perm;
}

static int align_is_valid(uint64_t align) {
    return align <= 1 || (align & (align - 1)) == 0;
}

/* Limits that keep page arithmetic away from overflow; real libraries are far below them. */
#define LOADER_MAX_VADDR (1ull << 40)
#define LOADER_MAX_MEMSZ (1ull << 32)

static int is_writable_and_executable(ImagePerm perm) {
    return (perm & IMAGE_PERM_WRITE) && (perm & IMAGE_PERM_EXEC);
}

static LoaderStatus check_load_segment(const ElfPhdr *phdr, uint64_t prev_end) {
    if (phdr->filesz > phdr->memsz || !align_is_valid(phdr->align)) {
        return LOADER_ERR_BAD_LAYOUT;
    }
    if (phdr->memsz > LOADER_MAX_MEMSZ || phdr->vaddr > LOADER_MAX_VADDR) {
        return LOADER_ERR_BAD_LAYOUT;
    }
    if (is_writable_and_executable(segment_perm(phdr->flags))) {
        return LOADER_ERR_BAD_LAYOUT;
    }
    if (phdr->vaddr < prev_end) {
        return LOADER_ERR_BAD_LAYOUT;
    }
    return LOADER_OK;
}

/* Adds a span, merging it into the previous one when they share a page. */
static LoaderStatus add_span(ImageLayout *layout, uint64_t start, uint64_t end, ImagePerm perm) {
    ImageSpan *last = layout->span_count > 0 ? &layout->spans[layout->span_count - 1] : NULL;
    if (last != NULL && start < last->end) {
        ImagePerm merged = (ImagePerm)(last->perm | perm);
        if (is_writable_and_executable(merged)) {
            return LOADER_ERR_BAD_LAYOUT;
        }
        last->perm = merged;
        if (end > last->end) {
            last->end = end;
        }
        return LOADER_OK;
    }
    layout->spans[layout->span_count].start = start;
    layout->spans[layout->span_count].end = end;
    layout->spans[layout->span_count].perm = perm;
    layout->span_count++;
    return LOADER_OK;
}

LoaderStatus elf_layout_compute(const ElfFile *file, ImageLayout *layout) {
    uint64_t prev_end = 0;
    int have_load = 0;
    layout->span_count = 0;
    layout->min_vaddr = 0;
    for (uint16_t i = 0; i < file->phnum; i++) {
        const ElfPhdr *phdr = &file->phdrs[i];
        if (phdr->type != PT_LOAD || phdr->memsz == 0) {
            continue;
        }
        LoaderStatus status = check_load_segment(phdr, prev_end);
        if (status != LOADER_OK) {
            return status;
        }
        if (!have_load) {
            layout->min_vaddr = page_floor(phdr->vaddr);
            have_load = 1;
        }
        status = add_span(layout, page_floor(phdr->vaddr), page_ceil(phdr->vaddr + phdr->memsz),
                          segment_perm(phdr->flags));
        if (status != LOADER_OK) {
            return status;
        }
        prev_end = phdr->vaddr + phdr->memsz;
    }
    if (!have_load) {
        return LOADER_ERR_BAD_LAYOUT;
    }
    layout->size = layout->spans[layout->span_count - 1].end - layout->min_vaddr;
    return LOADER_OK;
}
