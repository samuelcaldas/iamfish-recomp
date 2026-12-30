#include "android_read_cache.h"

#include <pthread.h>
#include <stdlib.h>
#include <string.h>

#define PAGE_MASK ((int64_t)4095)

typedef struct {
    uint64_t archive;
    int64_t start;
    size_t size; /* 0: holds nothing */
    uint64_t used;
    int busy; /* a thread is filling it without the lock */
    char *bytes;
} Block;

static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;
static Block g_blocks[ANDROID_READ_CACHE_BLOCKS];
static uint64_t g_clock = 0;

size_t android_read_cache_block(unsigned run)
{
    size_t block = ANDROID_READ_CACHE_FIRST;
    while (run-- > 0 && block < ANDROID_READ_CACHE_MOST) {
        block *= 2;
    }
    return block;
}

static int holds(const Block *block, uint64_t archive, int64_t position)
{
    return !block->busy && block->archive == archive && position >= block->start &&
           position < block->start + (int64_t)block->size;
}

/* All three below need the lock. */
static size_t copy_held(uint64_t archive, int64_t position, char *out, size_t size)
{
    for (int i = 0; i < ANDROID_READ_CACHE_BLOCKS; i++) {
        Block *block = &g_blocks[i];
        if (holds(block, archive, position)) {
            size_t offset = (size_t)(position - block->start);
            size_t left = block->size - offset;
            size = size < left ? size : left;
            memcpy(out, block->bytes + offset, size);
            block->used = ++g_clock;
            return size;
        }
    }
    return 0;
}

static Block *oldest_block(void)
{
    Block *oldest = NULL;
    for (int i = 0; i < ANDROID_READ_CACHE_BLOCKS; i++) {
        Block *block = &g_blocks[i];
        if (!block->busy && (oldest == NULL || block->used < oldest->used)) {
            oldest = block;
        }
    }
    return oldest;
}

static Block *claim_block(void)
{
    Block *block = oldest_block();
    if (block == NULL) {
        return NULL;
    }
    if (block->bytes == NULL) {
        block->bytes = malloc(ANDROID_READ_CACHE_MOST);
    }
    if (block->bytes == NULL) {
        return NULL;
    }
    block->busy = 1;
    block->size = 0;
    return block;
}

ssize_t android_read_cache_get(uint64_t archive, int64_t position, char *out, size_t size, size_t block_size,
                               android_card_read read_card, void *context)
{
    Block *block = NULL;
    int64_t start = position & ~PAGE_MASK;
    ssize_t got = 0;
    size_t copied = 0;
    pthread_mutex_lock(&g_lock);
    copied = copy_held(archive, position, out, size);
    block = copied == 0 && size < block_size ? claim_block() : NULL;
    pthread_mutex_unlock(&g_lock);
    if (block == NULL) {
        return (ssize_t)copied;
    }
    got = read_card(context, start, block->bytes, block_size);
    pthread_mutex_lock(&g_lock);
    block->archive = archive;
    block->start = start;
    block->size = got > 0 ? (size_t)got : 0;
    block->busy = 0;
    copied = copy_held(archive, position, out, size);
    pthread_mutex_unlock(&g_lock);
    return (ssize_t)copied;
}
