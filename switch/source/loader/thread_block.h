/*
 * Thread block for library code. Unity reads TPIDR_EL0 at offset 0x28 for the stack guard
 * (bionic TLS slot 5), so every thread that runs library code needs one.
 *
 * The Android layer's pthread wrapper calls iamfish_thread_attach() first thing in each new
 * thread and iamfish_thread_detach() last. The main thread is attached by main.c.
 */
#ifndef IAMFISH_THREAD_BLOCK_H
#define IAMFISH_THREAD_BLOCK_H

#include <stdint.h>

/* Installs a zeroed block with the stack guard in TPIDR_EL0. Idempotent: returns 0 if already attached. */
int iamfish_thread_attach(void);

/* Frees the calling thread's block and clears TPIDR_EL0. Safe to call when not attached. */
void iamfish_thread_detach(void);

/* The thread pointer of the calling thread, or 0 when not attached. */
uint64_t iamfish_thread_pointer(void);

#endif /* IAMFISH_THREAD_BLOCK_H */
