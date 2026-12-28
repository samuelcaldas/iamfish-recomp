/* Address-space layout of the PT_LOAD segments: page-aligned spans with one permission each. */
#ifndef IAMFISH_ELF_LAYOUT_H
#define IAMFISH_ELF_LAYOUT_H

#include <stddef.h>
#include <stdint.h>

#include "elf_file.h"

#define LOADER_PAGE_SIZE 0x1000u

typedef enum {
    IMAGE_PERM_READ = 1,
    IMAGE_PERM_WRITE = 2,
    IMAGE_PERM_EXEC = 4,
} ImagePerm;

typedef struct {
    uint64_t start; /* virtual address, page aligned */
    uint64_t end;   /* virtual address, page aligned, exclusive */
    ImagePerm perm; /* the final permission of the span */
} ImageSpan;

typedef struct {
    uint64_t min_vaddr; /* lowest page of the image; runtime address = bias + vaddr */
    uint64_t size;      /* bytes, page multiple, covering every span */
    ImageSpan spans[ELF_MAX_PHNUM];
    size_t span_count;
} ImageLayout;

/* Validates the PT_LOAD segments and computes the spans. Writable and executable on one page is refused. */
LoaderStatus elf_layout_compute(const ElfFile *file, ImageLayout *layout);

#endif /* IAMFISH_ELF_LAYOUT_H */
