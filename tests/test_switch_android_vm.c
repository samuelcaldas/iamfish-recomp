/* Host checks for android_vm.c. A shared memory file stands for the console's heap, so a unit is
 * reachable at one address at a time in the same way: attach maps the file, detach removes the map. */
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#include "android_vm.h"

#define SLAB (ANDROID_VM_SLAB_UNITS * ANDROID_VM_UNIT)
#define MEGABYTE ((size_t)1024 * 1024)

static int file = -1;
static char *heap = NULL;
static size_t slabs_given = 0;
static size_t slab_limit = 8;
static int failures = 0;

#define CHECK(condition)                                                                      \
    do {                                                                                      \
        if (!(condition)) {                                                                   \
            fprintf(stderr, "FAIL %d: %s\n", __LINE__, #condition);                            \
            failures++;                                                                       \
        }                                                                                     \
    } while (0)

static void *reserve(size_t size, void **token)
{
    size_t *entry = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    void *address = mmap(NULL, size, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
    entry[0] = (size_t)address;
    entry[1] = size;
    *token = entry;
    return address;
}

static void release(void *token)
{
    munmap((void *)((size_t *)token)[0], ((size_t *)token)[1]);
    munmap(token, 4096);
}

static void *new_slab(size_t size)
{
    return slabs_given == slab_limit ? NULL : heap + slabs_given++ * size;
}

static int attach(void *address, void *memory, size_t size)
{
    return mmap(address, size, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_FIXED, file, (char *)memory - heap) == address
               ? 0 : -1;
}

static int detach(void *address, void *memory, size_t size)
{
    (void)memory;
    return mmap(address, size, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0) == address ? 0 : -1;
}

static const android_vm_ops OPS = {reserve, release, new_slab, attach, detach};

static void check_reservation_costs_nothing(void)
{
    char *range = android_vm_map(&OPS, 256 * MEGABYTE, 0);
    CHECK(range != NULL && android_vm_attached_bytes() == 0);
    CHECK(android_vm_commit(&OPS, range + 100 * MEGABYTE, 4096) == 0);
    CHECK(android_vm_attached_bytes() == ANDROID_VM_UNIT);
    range[100 * MEGABYTE] = 7;
    CHECK(android_vm_commit(&OPS, range + 100 * MEGABYTE, 3 * ANDROID_VM_UNIT) == 0);
    CHECK(range[100 * MEGABYTE] == 7); /* attaching again keeps the contents */
    CHECK(android_vm_unmap(&OPS, range, 256 * MEGABYTE) == 0 && android_vm_attached_bytes() == 0);
}

static void check_memory_returns_as_zero(void)
{
    char *range = android_vm_map(&OPS, MEGABYTE, 1);
    memset(range, 0x5a, MEGABYTE);
    CHECK(android_vm_decommit(&OPS, range + 4096, MEGABYTE - 4096) == 0);
    CHECK(android_vm_attached_bytes() == ANDROID_VM_UNIT);
    CHECK(range[4095] == 0x5a && range[4096] == 0);
    CHECK(android_vm_commit(&OPS, range, MEGABYTE) == 0);
    CHECK(range[MEGABYTE - 1] == 0 && range[ANDROID_VM_UNIT] == 0);
    CHECK(android_vm_unmap(&OPS, range, MEGABYTE) == 0);
}

static void check_trimmed_ends(void)
{
    char *range = android_vm_map(&OPS, MEGABYTE, 1);
    CHECK(android_vm_unmap(&OPS, range, MEGABYTE / 4) == 0);
    range[MEGABYTE / 4] = 1;
    CHECK(android_vm_unmap(&OPS, range + MEGABYTE / 2, MEGABYTE / 2) == 0);
    CHECK(android_vm_contains(range + MEGABYTE / 4, 1));
    CHECK(android_vm_unmap(&OPS, range + MEGABYTE / 4, MEGABYTE / 4) == 0);
    CHECK(!android_vm_contains(range, 1) && android_vm_attached_bytes() == 0);
}

static void check_out_of_memory(void)
{
    char *range = android_vm_map(&OPS, 2 * slab_limit * SLAB, 0);
    CHECK(android_vm_commit(&OPS, range, 2 * slab_limit * SLAB) != 0);
    CHECK(android_vm_unmap(&OPS, range, 2 * slab_limit * SLAB) == 0 && android_vm_attached_bytes() == 0);
    CHECK(android_vm_map(&OPS, 2 * slab_limit * SLAB, 1) == NULL && android_vm_attached_bytes() == 0);
    range = android_vm_map(&OPS, slab_limit * SLAB, 1);
    CHECK(range != NULL); /* everything given back is available again */
    CHECK(android_vm_unmap(&OPS, range, slab_limit * SLAB) == 0);
    CHECK(android_vm_unmap(&OPS, range, 4096) != 0);
}

int main(void)
{
    file = memfd_create("heap", 0);
    if (ftruncate(file, (off_t)(slab_limit * SLAB)) != 0) {
        return 2;
    }
    heap = mmap(NULL, slab_limit * SLAB, PROT_READ | PROT_WRITE, MAP_SHARED, file, 0);
    check_reservation_costs_nothing();
    check_memory_returns_as_zero();
    check_trimmed_ends();
    check_out_of_memory();
    puts(failures == 0 ? "vm host checks: all passed" : "vm host checks failed");
    return failures != 0;
}
