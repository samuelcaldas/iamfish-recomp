#include <limits.h>
#include <string.h>

#include "elf_reader.h"

/* long is 64 bits on AArch64 LP64 targets, so fseek covers every file size the loader accepts. */
static LoaderStatus read_stream(FILE *stream, uint64_t offset, void *dst, size_t count) {
    if (offset > (uint64_t)LONG_MAX || fseek(stream, (long)offset, SEEK_SET) != 0) {
        return LOADER_ERR_IO;
    }
    return fread(dst, 1, count, stream) == count ? LOADER_OK : LOADER_ERR_IO;
}

LoaderStatus elf_reader_read(const ElfReader *reader, uint64_t offset, void *dst, size_t count) {
    if (reader == NULL || dst == NULL) {
        return LOADER_ERR_IO;
    }
    if (offset > reader->size || count > reader->size - offset) {
        return LOADER_ERR_IO;
    }
    if (reader->memory != NULL) {
        memcpy(dst, reader->memory + offset, count);
        return LOADER_OK;
    }
    if (reader->stream == NULL) {
        return LOADER_ERR_IO;
    }
    return read_stream(reader->stream, offset, dst, count);
}
