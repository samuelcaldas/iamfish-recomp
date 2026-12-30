/* Records where the game reads its archives, to choose the block sizes of android_parts.c on the PC
 * (scripts/switch/replay_reads.py). Off unless "-iamfish-read-trace" is in the arguments. */
#ifndef IAMFISH_ANDROID_READ_TRACE_H
#define IAMFISH_ANDROID_READ_TRACE_H

#include <stddef.h>
#include <stdint.h>

typedef struct {
    uint64_t file; /* the same number means the same open file */
    int64_t position;
    uint64_t size;
} android_read_place;

/* Starts to write records to path. Does nothing without the argument, and when the file cannot be made. */
void android_read_trace_start(const char *arguments, const char *path);
void android_read_trace_add(const void *file, int64_t position, size_t size);

#endif /* IAMFISH_ANDROID_READ_TRACE_H */
