/* Says who holds the memory: the game's own requests, or everything else in the heap (graphics driver, this layer).
 * On the console all of it comes from one heap, so its total alone does not tell what to make smaller. */
#ifndef IAMFISH_ANDROID_MEMORY_METER_H
#define IAMFISH_ANDROID_MEMORY_METER_H

#include <stddef.h>

typedef struct {
    size_t small;  /* requests below 64 KiB */
    size_t medium; /* below 1 MiB */
    size_t large;
} android_memory_totals;

/* The game's malloc family, with the count. What they return is freed with android_counted_free or free. */
void *android_counted_malloc(size_t size);
void *android_counted_calloc(size_t count, size_t size);
void *android_counted_realloc(void *memory, size_t size);
void *android_counted_memalign(size_t alignment, size_t size);
void android_counted_free(void *memory);

/* Counts memory that the game got in another way and gives back with free. */
void android_memory_meter_add(void *memory);

/* Bytes that the game holds now, by the size of the request. */
android_memory_totals android_memory_meter_now(void);

#endif /* IAMFISH_ANDROID_MEMORY_METER_H */
