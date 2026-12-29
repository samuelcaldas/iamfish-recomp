/* Horizon part of android_vm.h. A unit of heap memory is moved to its address with the call that loads
 * .nro files (svcMapProcessCodeMemory), then made writable. Homebrew has no other way to place memory. */
#include <malloc.h>
#include <switch.h>

#include "../loader/process_handle.h"
#include "android_vm.h"
#include "iamfish_exports.h"

#define PAGE_BYTES 0x1000

static void *reserve(size_t size, void **token)
{
    void *address = NULL;
    virtmemLock();
    address = virtmemFindCodeMemory(size, PAGE_BYTES);
    *token = address != NULL ? virtmemAddReservation(address, size) : NULL;
    virtmemUnlock();
    return *token != NULL ? address : NULL;
}

static void release(void *token)
{
    virtmemLock();
    virtmemRemoveReservation(token);
    virtmemUnlock();
}

static void *new_slab(size_t size)
{
    return memalign(PAGE_BYTES, size);
}

static int attach(void *address, void *memory, size_t size)
{
    Handle process = process_handle_own();
    Result result = svcMapProcessCodeMemory(process, (u64)address, (u64)memory, size);
    if (R_FAILED(result)) {
        iamfish_log("memory: mapping refused at %p: 0x%x", address, result);
        return -1;
    }
    result = svcSetProcessMemoryPermission(process, (u64)address, size, Perm_Rw);
    if (R_FAILED(result)) {
        iamfish_log("memory: write permission refused at %p: 0x%x", address, result);
        svcUnmapProcessCodeMemory(process, (u64)address, (u64)memory, size);
        return -1;
    }
    return 0;
}

static int detach(void *address, void *memory, size_t size)
{
    return R_SUCCEEDED(svcUnmapProcessCodeMemory(process_handle_own(), (u64)address, (u64)memory, size)) ? 0 : -1;
}

const android_vm_ops *android_vm_platform(void)
{
    static const android_vm_ops ops = {reserve, release, new_slab, attach, detach};
    return &ops;
}
