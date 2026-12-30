/* Blocks of the game's archives that were read ahead, shared by all open files: the engine opens the same archive
 * hundreds of times, so a buffer for each would need too much memory. Any thread may call this. */
#ifndef IAMFISH_ANDROID_READ_CACHE_H
#define IAMFISH_ANDROID_READ_CACHE_H

#include <stddef.h>
#include <stdint.h>
#include <sys/types.h>

#define ANDROID_READ_CACHE_BLOCKS 8
#define ANDROID_READ_CACHE_FIRST (16u << 10) /* block for a read at a new place */
#define ANDROID_READ_CACHE_MOST (512u << 10) /* largest block; the sizes come from scripts/switch/replay_reads.py */

/* Reads from the card. Returns the bytes read, or -1. */
typedef ssize_t (*android_card_read)(void *context, int64_t position, char *out, size_t size);

/* Size of the block for a read that follows `run` others without a gap. */
size_t android_read_cache_block(unsigned run);

/* Copies what the blocks hold from position on. When they hold nothing, reads one block of that size first.
 * Returns the bytes copied, or 0 when the caller must read for itself. */
ssize_t android_read_cache_get(uint64_t archive, int64_t position, char *out, size_t size, size_t block,
                               android_card_read read_card, void *context);

#endif /* IAMFISH_ANDROID_READ_CACHE_H */
