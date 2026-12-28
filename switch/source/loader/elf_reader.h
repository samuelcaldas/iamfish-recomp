/* Byte source for an ELF file: an in-memory buffer or a stdio stream. */
#ifndef IAMFISH_ELF_READER_H
#define IAMFISH_ELF_READER_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#include "loader_status.h"

typedef struct ElfReader {
    const uint8_t *memory; /* set for an in-memory file, otherwise NULL */
    FILE *stream;          /* used when memory is NULL */
    uint64_t size;         /* file size in bytes */
} ElfReader;

/* Reads count bytes at offset. Fails with LOADER_ERR_IO when the range leaves the file. */
LoaderStatus elf_reader_read(const ElfReader *reader, uint64_t offset, void *dst, size_t count);

#endif /* IAMFISH_ELF_READER_H */
