/* Anonymous memory mappings only. Each mapping is a page-aligned allocation tracked here so
 * munmap can release it. File-backed mappings are refused. Protection changes are no-ops. */
#include <stdint.h>
#include <stdlib.h>
#include <malloc.h>
#include <string.h>

#include "android_config.h"
#include "android_hooks.h"
#include "android_libc.h"
#include "android_pthread.h"
#include "iamfish_exports.h"

#define BIONIC_MAP_ANONYMOUS 0x20
#define BIONIC_MAP_FAILED ((void *)-1)
#define ERR_NODEV 19
#define ERR_NOMEM 12
#define ERR_INVAL 22

typedef struct {
    void *address;
    size_t length;
    size_t live; /* bytes not yet unmapped; callers trim the ends to align a block */
} mapping_record;

static mapping_record mappings[ANDROID_MAX_MAPPINGS];
static RMutex mappings_lock;

void android_mappings_lock(void)
{
    rmutexLock(&mappings_lock);
}

void android_mappings_unlock(void)
{
    rmutexUnlock(&mappings_lock);
}

static int fail(int error)
{
    *android_errno_slot() = error;
    return -1;
}

static mapping_record *find_mapping(const void *address)
{
    uintptr_t at = (uintptr_t)address;
    size_t index = 0;
    for (index = 0; index < ANDROID_MAX_MAPPINGS; index++) {
        uintptr_t base = (uintptr_t)mappings[index].address;
        if (base != 0 && at >= base && at - base < mappings[index].length) {
            return &mappings[index];
        }
    }
    return NULL;
}

static mapping_record *free_slot(void)
{
    size_t index = 0;
    for (index = 0; index < ANDROID_MAX_MAPPINGS; index++) {
        if (mappings[index].address == NULL) {
            return &mappings[index];
        }
    }
    return NULL;
}

static size_t round_to_page(size_t length)
{
    return (length + ANDROID_PAGE_SIZE - 1) & ~(ANDROID_PAGE_SIZE - 1);
}

static void *allocate_pages(size_t length)
{
    return memalign(ANDROID_PAGE_SIZE, length);
}

static void *map_locked(size_t length)
{
    mapping_record *slot = free_slot();
    void *memory = NULL;
    if (slot == NULL) {
        iamfish_log("mmap: all %d mapping records are in use", ANDROID_MAX_MAPPINGS);
        return BIONIC_MAP_FAILED;
    }
    memory = allocate_pages(length);
    if (memory == NULL) {
        return BIONIC_MAP_FAILED;
    }
    memset(memory, 0, length);
    slot->address = memory;
    slot->length = length;
    slot->live = length;
    return memory;
}

static void *anonymous_map(size_t length)
{
    void *memory = NULL;
    android_mappings_lock();
    memory = map_locked(length);
    android_mappings_unlock();
    if (memory == BIONIC_MAP_FAILED) {
        fail(ERR_NOMEM);
    }
    return memory;
}

void *android_mmap(void *address, size_t length, int prot, int flags, int fd, int64_t offset)
{
    size_t rounded = 0;
    (void)address;
    (void)prot;
    (void)offset;
    if (length == 0) {
        fail(ERR_INVAL);
        return BIONIC_MAP_FAILED;
    }
    if (!(flags & BIONIC_MAP_ANONYMOUS) || fd != -1) {
        fail(ERR_NODEV);
        return BIONIC_MAP_FAILED;
    }
    rounded = round_to_page(length);
    if (rounded < length) {
        fail(ERR_NOMEM);
        return BIONIC_MAP_FAILED;
    }
    return anonymous_map(rounded);
}

static int unmap_locked(const void *address, size_t length)
{
    mapping_record *record = find_mapping(address);
    if (record == NULL || length == 0) {
        return ERR_INVAL;
    }
    if (length < record->live) {
        record->live -= length;
        return 0;
    }
    free(record->address);
    *record = (mapping_record){0};
    return 0;
}

/* The heap block is released only when all of its pages have been unmapped. */
int android_munmap(void *address, size_t length)
{
    int error = 0;
    android_mappings_lock();
    error = unmap_locked(address, round_to_page(length));
    android_mappings_unlock();
    return error != 0 ? fail(error) : 0;
}

int android_mprotect(void *address, size_t length, int prot)
{
    (void)address;
    (void)length;
    (void)prot;
    return 0;
}

int android_madvise(void *address, size_t length, int advice)
{
    (void)address;
    (void)length;
    (void)advice;
    return 0;
}
