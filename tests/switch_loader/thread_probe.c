/*
 * Host check of the thread block: attach is idempotent, the stack guard sits at offset 0x28 of the
 * thread pointer, detach clears it, and every thread gets its own block. Prints key=value lines.
 */
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "thread_block.h"

static void *worker(void *out) {
    uint64_t *slot = out;
    iamfish_thread_attach();
    *slot = iamfish_thread_pointer();
    iamfish_thread_detach();
    return NULL;
}

int main(void) {
    uint64_t before = iamfish_thread_pointer();
    uint64_t guard_a = 0;
    uint64_t guard_b = 0;
    uint64_t other = 0;
    pthread_t thread;
    int rc1 = iamfish_thread_attach();
    uint64_t first = iamfish_thread_pointer();
    int rc2 = iamfish_thread_attach();
    uint64_t second = iamfish_thread_pointer();
    memcpy(&guard_a, (uint8_t *)(uintptr_t)first + 0x28, sizeof guard_a);
    pthread_create(&thread, NULL, worker, &other);
    pthread_join(thread, NULL);
    iamfish_thread_detach();
    memcpy(&guard_b, (uint8_t *)(uintptr_t)second + 0x28, sizeof guard_b);
    printf("before_attach=%llu\n", (unsigned long long)before);
    printf("attach_rc=%d,%d\n", rc1, rc2);
    printf("idempotent=%d\n", first == second);
    printf("nonzero=%d\n", first != 0);
    printf("guard=0x%llx\n", (unsigned long long)guard_a);
    printf("guard_same=%d\n", guard_a == guard_b);
    printf("other_thread_distinct=%d\n", other != 0 && other != first);
    printf("after_detach=%llu\n", (unsigned long long)iamfish_thread_pointer());
    return 0;
}
