#include <stdint.h>

#include "loader_platform.h"
#include "loader_unresolved.h"

#ifdef __SWITCH__
#include "horizon_stubs.h"
#endif

void loader_platform_init(void) {
#ifdef __SWITCH__
    loader_unresolved_set_stub_table((uintptr_t)&iamfish_stub_table, IAMFISH_STUB_BYTES, IAMFISH_STUB_COUNT);
#endif
}

#ifndef __SWITCH__
#include "loader_mem_backend.h"

const LoaderMemBackend *loader_mem_backend(void) {
    return loader_buffer_backend();
}
#endif
