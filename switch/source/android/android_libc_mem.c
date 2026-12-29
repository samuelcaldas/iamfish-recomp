/* mmap, munmap, mprotect and madvise. A file mapping is a private copy of that part of the file, which
 * is what IL2CPP needs for its metadata; writes never reach the file. */
#include <errno.h>
#include <switch.h>
#include <unistd.h>

#include "android_config.h"
#include "android_errno.h"
#include "android_hooks.h"
#include "android_libc.h"
#include "android_log.h"
#include "android_pthread.h"
#include "android_vm.h"

#define BIONIC_PROT_WRITE 0x2
#define BIONIC_MAP_SHARED 0x1
#define BIONIC_MAP_FIXED 0x10
#define BIONIC_MAP_ANONYMOUS 0x20
#define BIONIC_MAP_FAILED ((void *)-1)
#define BIONIC_MADV_DONTNEED 4
#define ERR_NOMEM 12
#define ERR_INVAL 22

static RMutex mappings_lock;

void android_mappings_lock(void)
{
    rmutexLock(&mappings_lock);
}

void android_mappings_unlock(void)
{
    rmutexUnlock(&mappings_lock);
}

static int finish(int error)
{
    if (error == 0) {
        return 0;
    }
    *android_errno_slot() = error;
    return -1;
}

static size_t round_to_page(size_t length)
{
    return (length + ANDROID_PAGE_SIZE - 1) & ~(ANDROID_PAGE_SIZE - 1);
}

/* No access means the memory may go; any access needs it attached. */
static int set_access(void *address, size_t length, int prot)
{
    int error = 0;
    android_mappings_lock();
    error = prot == 0 ? android_vm_decommit(android_vm_platform(), address, length)
                      : android_vm_commit(android_vm_platform(), address, length);
    android_mappings_unlock();
    return error;
}

/* Mapping over a range that exists replaces its pages with fresh ones. */
static void *map_fixed(void *address, size_t length, int prot)
{
    int error = set_access(address, length, 0);
    if (error == 0 && prot != 0) {
        error = set_access(address, length, prot);
    }
    return finish(error) == 0 ? address : BIONIC_MAP_FAILED;
}

static void *map_fresh(size_t length, int usable)
{
    void *memory = NULL;
    android_mappings_lock();
    memory = android_vm_map(android_vm_platform(), length, usable);
    android_mappings_unlock();
    if (memory == NULL) {
        finish(ERR_NOMEM);
        return BIONIC_MAP_FAILED;
    }
    return memory;
}

/* Fills memory from the file and keeps the descriptor's position. The rest past the end stays zero. */
static int read_part(int fd, char *memory, size_t length, off_t offset)
{
    off_t position = lseek(fd, 0, SEEK_CUR);
    size_t done = 0;
    ssize_t count = 1;
    if (position < 0 || lseek(fd, offset, SEEK_SET) < 0) {
        return android_errno_from_newlib(errno);
    }
    while (done < length && count > 0) {
        count = read(fd, memory + done, length - done);
        done += count > 0 ? (size_t)count : 0;
    }
    lseek(fd, position, SEEK_SET);
    return count < 0 ? android_errno_from_newlib(errno) : 0;
}

static void *map_file(size_t length, int prot, int flags, int fd, off_t offset)
{
    void *memory = map_fresh(length, 1);
    int error = 0;
    if (memory == BIONIC_MAP_FAILED) {
        return memory;
    }
    if ((flags & BIONIC_MAP_SHARED) && (prot & BIONIC_PROT_WRITE)) {
        android_log_once("mmap", "a file is mapped for writing; its changes will not be saved");
    }
    error = read_part(fd, memory, length, offset);
    if (error != 0) {
        android_munmap(memory, length);
        finish(error);
        return BIONIC_MAP_FAILED;
    }
    return memory;
}

void *android_mmap(void *address, size_t length, int prot, int flags, int fd, int64_t offset)
{
    size_t rounded = round_to_page(length);
    if (rounded == 0 || rounded < length) {
        finish(ERR_INVAL);
        return BIONIC_MAP_FAILED;
    }
    if (!(flags & BIONIC_MAP_ANONYMOUS)) {
        return (flags & BIONIC_MAP_FIXED) ? (finish(ERR_INVAL), BIONIC_MAP_FAILED)
                                          : map_file(rounded, prot, flags, fd, (off_t)offset);
    }
    if (flags & BIONIC_MAP_FIXED) {
        return map_fixed(address, rounded, prot);
    }
    return map_fresh(rounded, prot != 0);
}

int android_munmap(void *address, size_t length)
{
    int error = 0;
    android_mappings_lock();
    error = android_vm_unmap(android_vm_platform(), address, round_to_page(length));
    android_mappings_unlock();
    return finish(error);
}

/* Libraries also protect memory of their own image, which is not in a range here and needs no change. */
int android_mprotect(void *address, size_t length, int prot)
{
    size_t rounded = round_to_page(length);
    int known = 0;
    android_mappings_lock();
    known = android_vm_contains(address, rounded);
    android_mappings_unlock();
    return known ? finish(set_access(address, rounded, prot)) : 0;
}

int android_madvise(void *address, size_t length, int advice)
{
    if (advice != BIONIC_MADV_DONTNEED) {
        return 0;
    }
    android_mappings_lock();
    android_vm_clear(address, length);
    android_mappings_unlock();
    return 0;
}
