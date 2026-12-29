/*
 * Library memory on Horizon. The image is written into page-aligned heap memory, then moved to the code
 * region with svcMapProcessCodeMemory, the call that also loads .nro files, on our own process handle.
 * Each span gets its final permission afterwards. CodeMemory objects do not fit here: the kernel maps
 * their slave view as R or RX only, and libraries need writable data next to their code.
 */
#include <malloc.h>
#include <string.h>

#include <switch.h>

#include "iamfish_exports.h"
#include "loader_mem_backend.h"
#include "process_handle.h"

#define SVC_SET_PROCESS_MEMORY_PERMISSION 0x73
#define SVC_MAP_PROCESS_CODE_MEMORY 0x77

static bool can_map_code(void) {
    return process_handle_own() != INVALID_HANDLE && envIsSyscallHinted(SVC_SET_PROCESS_MEMORY_PERMISSION) &&
           envIsSyscallHinted(SVC_MAP_PROCESS_CODE_MEMORY);
}

static VirtmemReservation *reserve_runtime_range(size_t size, void **address) {
    VirtmemReservation *reservation = NULL;
    virtmemLock();
    *address = virtmemFindCodeMemory(size, LOADER_PAGE_SIZE);
    if (*address != NULL) {
        reservation = virtmemAddReservation(*address, size);
    }
    virtmemUnlock();
    return reservation;
}

static void release_runtime_range(VirtmemReservation *reservation) {
    virtmemLock();
    virtmemRemoveReservation(reservation);
    virtmemUnlock();
}

/* The heap copy stays allocated for good: the kernel keeps it as the backing of the mapped image. */
static LoaderStatus horizon_reserve(LoaderImageMap *map, const ImageLayout *layout) {
    void *runtime = NULL;
    uint8_t *source;
    if (!can_map_code()) {
        iamfish_log("this homebrew launcher does not allow mapping code");
        return LOADER_ERR_MEMORY_MAP;
    }
    source = memalign(LOADER_PAGE_SIZE, layout->size);
    if (source == NULL) {
        return LOADER_ERR_NO_MEMORY;
    }
    memset(source, 0, layout->size);
    map->handle = reserve_runtime_range(layout->size, &runtime);
    if (map->handle == NULL) {
        free(source);
        return LOADER_ERR_MEMORY_MAP;
    }
    map->write_base = source;
    map->runtime_base = (uint64_t)(uintptr_t)runtime;
    map->size = layout->size;
    return LOADER_OK;
}

static Permission span_permission(ImagePerm perm) {
    if (perm & IMAGE_PERM_EXEC) {
        return Perm_Rx;
    }
    return (perm & IMAGE_PERM_WRITE) ? Perm_Rw : Perm_R;
}

static LoaderStatus protect_span(const LoaderImageMap *map, const ImageLayout *layout, const ImageSpan *span) {
    uint64_t at = map->runtime_base + (span->start - layout->min_vaddr);
    Result result = svcSetProcessMemoryPermission(process_handle_own(), at, span->end - span->start,
                                                  span_permission(span->perm));
    if (R_SUCCEEDED(result)) {
        return LOADER_OK;
    }
    iamfish_log("permission refused at 0x%llx: 0x%x", (unsigned long long)at, result);
    return LOADER_ERR_MEMORY_MAP;
}

static LoaderStatus horizon_commit(LoaderImageMap *map, const ImageLayout *layout) {
    LoaderStatus status = LOADER_OK;
    Result result = svcMapProcessCodeMemory(process_handle_own(), map->runtime_base,
                                            (uint64_t)(uintptr_t)map->write_base, map->size);
    release_runtime_range(map->handle);
    map->handle = NULL;
    if (R_FAILED(result)) {
        iamfish_log("code mapping refused at 0x%llx: 0x%x", (unsigned long long)map->runtime_base, result);
        return LOADER_ERR_MEMORY_MAP;
    }
    map->write_base = NULL; /* the kernel took the heap view away */
    for (size_t i = 0; i < layout->span_count && status == LOADER_OK; i++) {
        status = protect_span(map, layout, &layout->spans[i]);
    }
    return status;
}

static void horizon_flush(uint64_t address, uint64_t size) {
    __builtin___clear_cache((char *)(uintptr_t)address, (char *)(uintptr_t)(address + size));
}

const LoaderMemBackend *loader_mem_backend(void) {
    static const LoaderMemBackend backend = {horizon_reserve, horizon_commit, horizon_flush};
    return &backend;
}
