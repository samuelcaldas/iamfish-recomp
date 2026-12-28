/* Memory for a library image: a writable view used while loading, and the final runtime address. */
#ifndef IAMFISH_LOADER_MEM_BACKEND_H
#define IAMFISH_LOADER_MEM_BACKEND_H

#include "elf_layout.h"
#include "loader_status.h"

typedef struct {
    uint8_t *write_base;   /* writable view; byte 0 is the lowest page of the image (min_vaddr) */
    uint64_t runtime_base; /* address where byte 0 of the image executes */
    uint64_t size;
    void *handle;          /* backend private state */
} LoaderImageMap;

typedef struct {
    /* Allocates the image with a writable view. The contents are zero. */
    LoaderStatus (*reserve)(LoaderImageMap *map, const ImageLayout *layout);
    /* Gives every span its final permission. The write view must not be used for code after this. */
    LoaderStatus (*commit)(LoaderImageMap *map, const ImageLayout *layout);
    /* Makes the instruction cache see the code written through the write view. */
    void (*flush_icache)(uint64_t address, uint64_t size);
} LoaderMemBackend;

/* The backend for this build: Horizon code memory on the Switch, a plain buffer elsewhere. */
const LoaderMemBackend *loader_mem_backend(void);

/* Plain-buffer backend: runs no code, so runtime_base can differ from the buffer. Used by host tests. */
const LoaderMemBackend *loader_buffer_backend(void);

/* Test hook: the write view of the last image the buffer backend reserved. Returns 0 if none. */
int loader_buffer_last_view(const uint8_t **view, uint64_t *size);

#endif /* IAMFISH_LOADER_MEM_BACKEND_H */
