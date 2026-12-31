/* Short reads of the game's archives, remembered. Before each asset the engine reads the 30 bytes that stand before a file
 * in a zip archive, scattered over the whole archive, and it asks for most of them several times: 12 632 such reads
 * at 4697 places from the start to level 1. Any thread may call this. */
#ifndef IAMFISH_ANDROID_READ_HEADS_H
#define IAMFISH_ANDROID_READ_HEADS_H

#include <stddef.h>
#include <stdint.h>

#define ANDROID_READ_HEAD_SIZE 30   /* only reads of exactly this size are kept */
#define ANDROID_READ_HEADS 16384    /* power of two; 768 KiB */

/* Copies the bytes at that place. Returns 1, or 0 when they are not held. */
int android_read_head_get(uint64_t archive, int64_t position, char *out);
void android_read_head_put(uint64_t archive, int64_t position, const char *bytes);

#endif /* IAMFISH_ANDROID_READ_HEADS_H */
