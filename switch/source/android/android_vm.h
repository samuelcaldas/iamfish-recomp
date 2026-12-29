/* Address ranges whose memory is attached on demand, as mmap and mprotect give on Linux.
 * Unity reserves 256 MiB at a time and uses a few pages of it, so a range must cost nothing until used.
 * Memory comes in units taken from large slabs; the platform part maps a unit into a range. */
#ifndef IAMFISH_ANDROID_VM_H
#define IAMFISH_ANDROID_VM_H

#include <stddef.h>
#include <stdint.h>

#define ANDROID_VM_UNIT ((size_t)64 * 1024)
#define ANDROID_VM_SLAB_UNITS 64

/* Functions return 0 on success. A unit's memory is reachable at its slab address only while unmapped. */
typedef struct {
    void *(*reserve)(size_t size, void **token);
    void (*release)(void *token);
    void *(*new_slab)(size_t size);
    int (*attach)(void *address, void *memory, size_t size);
    int (*detach)(void *address, void *memory, size_t size);
} android_vm_ops;

/* The caller holds the mapping lock for every call. Errors are bionic errno values. */
void *android_vm_map(const android_vm_ops *ops, size_t size, int usable);
int android_vm_commit(const android_vm_ops *ops, void *address, size_t size);
int android_vm_decommit(const android_vm_ops *ops, void *address, size_t size);
int android_vm_unmap(const android_vm_ops *ops, void *address, size_t size);
void android_vm_clear(void *address, size_t size); /* zeroes the attached part */
int android_vm_contains(const void *address, size_t size);
size_t android_vm_attached_bytes(void);

/* The Horizon implementation (android_vm_nx.c). */
const android_vm_ops *android_vm_platform(void);

#endif /* IAMFISH_ANDROID_VM_H */
