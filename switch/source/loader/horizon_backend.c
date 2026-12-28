/*
 * Library memory on Horizon. Executable pages cannot be made with svcSetMemoryPermission (it refuses
 * X), so each span is a CodeMemory object (svc 0x4B/0x4C, firmware 4.0.0+): the object is written
 * through an owner alias (RW) and mapped again as a slave with the span's final permission (RX or RW).
 * Both views are contiguous, so the write view and the runtime view keep the library's layout.
 */
#include <malloc.h>
#include <string.h>

#include <switch.h>

#include "iamfish_exports.h"
#include "loader_mem_backend.h"

#define HORIZON_PAGE LOADER_PAGE_SIZE

typedef struct {
    Handle handle[ELF_MAX_PHNUM];
    size_t object_count;
    VirtmemReservation *runtime_reservation;
    VirtmemReservation *owner_reservation;
} HorizonMapState;

static LoaderStatus find_reserved_range(size_t size, void **address, VirtmemReservation **reservation) {
    virtmemLock();
    *address = virtmemFindCodeMemory(size, 0);
    if (*address != NULL) {
        *reservation = virtmemAddReservation(*address, size);
    }
    virtmemUnlock();
    return (*address != NULL && *reservation != NULL) ? LOADER_OK : LOADER_ERR_MEMORY_MAP;
}

static LoaderStatus find_owner_range(size_t size, void **address, VirtmemReservation **reservation) {
    virtmemLock();
    *address = virtmemFindAslr(size, 0);
    if (*address != NULL) {
        *reservation = virtmemAddReservation(*address, size);
    }
    virtmemUnlock();
    return (*address != NULL && *reservation != NULL) ? LOADER_OK : LOADER_ERR_MEMORY_MAP;
}

static LoaderStatus create_object(const ImageSpan *span, Handle *handle, uint8_t *owner_at) {
    size_t size = (size_t)(span->end - span->start);
    void *source = memalign(HORIZON_PAGE, size);
    if (source == NULL) {
        return LOADER_ERR_NO_MEMORY;
    }
    memset(source, 0, size);
    if (R_FAILED(svcCreateCodeMemory(handle, source, size))) {
        return LOADER_ERR_MEMORY_MAP;
    }
    if (R_FAILED(svcControlCodeMemory(*handle, CodeMapOperation_MapOwner, owner_at, size, Perm_Rw))) {
        return LOADER_ERR_MEMORY_MAP;
    }
    return LOADER_OK;
}

static LoaderStatus create_objects(HorizonMapState *state, const ImageLayout *layout, uint8_t *owner) {
    for (size_t i = 0; i < layout->span_count; i++) {
        const ImageSpan *span = &layout->spans[i];
        uint8_t *at = owner + (span->start - layout->min_vaddr);
        LoaderStatus status = create_object(span, &state->handle[i], at);
        if (status != LOADER_OK) {
            return status;
        }
        state->object_count = i + 1;
    }
    return LOADER_OK;
}

/* Reserves the runtime range and the writable owner range, then creates one object per span. */
static LoaderStatus horizon_reserve(LoaderImageMap *map, const ImageLayout *layout) {
    void *runtime = NULL;
    void *owner = NULL;
    HorizonMapState *state = calloc(1, sizeof *state);
    LoaderStatus status;
    if (state == NULL) {
        return LOADER_ERR_NO_MEMORY;
    }
    status = find_reserved_range(layout->size, &runtime, &state->runtime_reservation);
    if (status == LOADER_OK) {
        status = find_owner_range(layout->size, &owner, &state->owner_reservation);
    }
    if (status == LOADER_OK) {
        status = create_objects(state, layout, owner);
    }
    if (status != LOADER_OK) {
        free(state);
        return status;
    }
    map->handle = state;
    map->write_base = owner;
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

static LoaderStatus horizon_commit(LoaderImageMap *map, const ImageLayout *layout) {
    HorizonMapState *state = map->handle;
    LoaderStatus status = LOADER_OK;
    for (size_t i = 0; i < layout->span_count && status == LOADER_OK; i++) {
        const ImageSpan *span = &layout->spans[i];
        uint64_t at = map->runtime_base + (span->start - layout->min_vaddr);
        uint64_t size = span->end - span->start;
        if (R_FAILED(svcControlCodeMemory(state->handle[i], CodeMapOperation_MapSlave, (void *)(uintptr_t)at,
                                          size, span_permission(span->perm)))) {
            iamfish_log("code memory slave mapping refused at 0x%llx (%llu bytes)", (unsigned long long)at,
                        (unsigned long long)size);
            status = LOADER_ERR_MEMORY_MAP;
        }
    }
    free(state);
    map->handle = NULL;
    return status;
}

static void horizon_flush(uint64_t address, uint64_t size) {
    __builtin___clear_cache((char *)(uintptr_t)address, (char *)(uintptr_t)(address + size));
}

const LoaderMemBackend *loader_mem_backend(void) {
    static const LoaderMemBackend backend = {horizon_reserve, horizon_commit, horizon_flush};
    return &backend;
}
