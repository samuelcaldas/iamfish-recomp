#include "android_memory_meter.h"

#include <malloc.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdlib.h>

#define MEDIUM ((size_t)64 << 10)
#define LARGE ((size_t)1 << 20)

static _Atomic int64_t g_held[3];

/* The size that malloc gave, so the same number comes back when it is freed. */
static void count(size_t size, int sign)
{
    int class = (size >= MEDIUM) + (size >= LARGE);
    atomic_fetch_add_explicit(&g_held[class], sign * (int64_t)size, memory_order_relaxed);
}

void android_memory_meter_add(void *memory)
{
    if (memory != NULL) {
        count(malloc_usable_size(memory), 1);
    }
}

static void *counted(void *memory)
{
    android_memory_meter_add(memory);
    return memory;
}

void *android_counted_malloc(size_t size)
{
    return counted(malloc(size));
}

void *android_counted_calloc(size_t amount, size_t size)
{
    return counted(calloc(amount, size));
}

void *android_counted_memalign(size_t alignment, size_t size)
{
    return counted(memalign(alignment, size));
}

void *android_counted_realloc(void *memory, size_t size)
{
    size_t before = memory != NULL ? malloc_usable_size(memory) : 0;
    void *moved = realloc(memory, size);
    if (moved == NULL && size > 0) {
        return NULL; /* the old memory is still held */
    }
    count(before, -1);
    return counted(moved);
}

void android_counted_free(void *memory)
{
    if (memory != NULL) {
        count(malloc_usable_size(memory), -1);
    }
    free(memory);
}

static size_t held(int class)
{
    int64_t bytes = atomic_load_explicit(&g_held[class], memory_order_relaxed);
    return bytes > 0 ? (size_t)bytes : 0; /* memory from this layer that the game frees was never counted */
}

android_memory_totals android_memory_meter_now(void)
{
    return (android_memory_totals){held(0), held(1), held(2)};
}
