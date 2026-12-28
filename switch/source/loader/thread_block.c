#include <stdlib.h>
#include <string.h>

#include "thread_block.h"

#define BLOCK_BYTES 512u
#define BLOCK_THREAD_POINTER_OFFSET 256u /* slots below the pointer stay valid for bionic-style negative indexes */
#define STACK_GUARD_OFFSET 0x28u

/* One value for the whole process: every frame of a library must see the same guard when it returns. */
static const uint64_t g_stack_guard = 0x2b6e8a1d4f93c507ull;

#if defined(__aarch64__)
static uint64_t read_thread_pointer(void) {
    uint64_t value;
    __asm__ volatile("mrs %0, tpidr_el0" : "=r"(value));
    return value;
}

static void write_thread_pointer(uint64_t value) {
    __asm__ volatile("msr tpidr_el0, %0" : : "r"(value) : "memory");
}
#else
/* Host builds (tests) keep the pointer per thread in C. */
static _Thread_local uint64_t g_host_thread_pointer = 0;
static uint64_t read_thread_pointer(void) { return g_host_thread_pointer; }
static void write_thread_pointer(uint64_t value) { g_host_thread_pointer = value; }
#endif

uint64_t iamfish_thread_pointer(void) {
    return read_thread_pointer();
}

int iamfish_thread_attach(void) {
    uint8_t *block;
    uint64_t *slots;
    if (read_thread_pointer() != 0) {
        return 0;
    }
    block = calloc(1, BLOCK_BYTES);
    if (block == NULL) {
        return -1;
    }
    slots = (uint64_t *)(void *)(block + BLOCK_THREAD_POINTER_OFFSET);
    slots[0] = (uint64_t)(uintptr_t)slots;
    memcpy((uint8_t *)slots + STACK_GUARD_OFFSET, &g_stack_guard, sizeof g_stack_guard);
    write_thread_pointer((uint64_t)(uintptr_t)slots);
    return 0;
}

void iamfish_thread_detach(void) {
    uint64_t pointer = read_thread_pointer();
    if (pointer == 0) {
        return;
    }
    write_thread_pointer(0);
    free((void *)(uintptr_t)(pointer - BLOCK_THREAD_POINTER_OFFSET));
}
