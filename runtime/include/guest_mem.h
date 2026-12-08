#ifndef IAMFISH_GUEST_MEM_H
#define IAMFISH_GUEST_MEM_H

#include "iamfish_platform.h"

#ifdef __cplusplus
extern "C" {
#endif

/**
 * Initialize guest virtual memory pool.
 * @param pool_size_bytes Size in bytes of the backing guest memory arena.
 * @return true on success, false on allocation failure.
 */
bool guest_mem_init(size_t pool_size_bytes);

/**
 * Shutdown and free guest virtual memory pool.
 */
void guest_mem_shutdown(void);

/**
 * Map a guest address to a host pointer within the backing pool.
 * @param addr Guest virtual address.
 * @param size Access size in bytes.
 * @return Host pointer or NULL if out of bounds.
 */
void *guest_mem_translate(guest_addr_t addr, size_t size);

/**
 * Return the configured guest pool size in bytes.
 */
size_t guest_mem_size(void);

#ifdef __cplusplus
}
#endif

#endif /* IAMFISH_GUEST_MEM_H */
