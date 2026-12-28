#include "loader_status.h"

const char *loader_status_name(LoaderStatus status) {
    switch (status) {
    case LOADER_OK: return "ok";
    case LOADER_ERR_IO: return "file read failed or file is truncated";
    case LOADER_ERR_BAD_MAGIC: return "not an ELF file";
    case LOADER_ERR_BAD_CLASS: return "not ELF64 little endian";
    case LOADER_ERR_BAD_MACHINE: return "not an AArch64 library";
    case LOADER_ERR_BAD_TYPE: return "not a shared object";
    case LOADER_ERR_BAD_LAYOUT: return "bad program headers or segment layout";
    case LOADER_ERR_NO_DYNAMIC: return "no dynamic section";
    case LOADER_ERR_BAD_DYNAMIC: return "dynamic tables are missing or point outside the file";
    case LOADER_ERR_UNSUPPORTED_RELOC: return "unsupported relocation type";
    case LOADER_ERR_UNSUPPORTED_TAG: return "unsupported dynamic tag";
    case LOADER_ERR_UNSUPPORTED_TLS: return "thread-local storage (PT_TLS) is not supported";
    case LOADER_ERR_NO_MEMORY: return "out of memory";
    case LOADER_ERR_MEMORY_MAP: return "the kernel refused the memory mapping";
    case LOADER_ERR_TOO_MANY_MODULES: return "too many libraries loaded";
    case LOADER_ERR_STUBS_EXHAUSTED: return "too many unresolved functions for the stub table";
    case LOADER_ERR_INIT_FAILED: return "an initializer or JNI_OnLoad failed";
    }
    return "unknown loader error";
}
