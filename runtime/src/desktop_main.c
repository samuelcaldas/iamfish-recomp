#include "iamfish_platform.h"
#include "guest_mem.h"
#include <stdio.h>
#include <stdint.h>

int main(void) {
    const size_t pool_bytes = 1024 * 1024;
    if (!guest_mem_init(pool_bytes)) {
        fprintf(stderr, "[iamfish_test] failed to initialize guest memory\n");
        return 1;
    }

    uint32_t *slot = (uint32_t *)guest_mem_translate(0x100, sizeof(uint32_t));
    if (slot == NULL) {
        fprintf(stderr, "[iamfish_test] guest_mem_translate returned NULL\n");
        guest_mem_shutdown();
        return 1;
    }
    *slot = 0x46495348u; /* "FISH" */

    if (guest_mem_translate(pool_bytes, 4) != NULL) {
        fprintf(stderr, "[iamfish_test] out-of-bounds translation should fail\n");
        guest_mem_shutdown();
        return 1;
    }

    printf("[iamfish_test] platform=%s guest_pool=%zu bytes OK\n",
           IAMFISH_PLATFORM_NAME, guest_mem_size());
    guest_mem_shutdown();
    return 0;
}
