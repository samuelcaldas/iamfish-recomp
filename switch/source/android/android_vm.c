#include "android_vm.h"

#include <stdlib.h>
#include <string.h>

#include "android_config.h"
#include "android_trace.h"
#include "iamfish_exports.h"

#define ERR_NOMEM 12
#define ERR_INVAL 22
#define MAX_SLABS 1024

typedef struct {
    char *base;
    size_t size;
    size_t live; /* bytes not yet unmapped; callers trim the ends to align a block */
    void *token;
    void **units; /* slab address of each attached unit, or NULL */
} vm_range;

typedef struct {
    char *memory;
    uint64_t used; /* one bit per unit */
} vm_slab;

static vm_range ranges[ANDROID_MAX_MAPPINGS];
static vm_slab slabs[MAX_SLABS];
static size_t slab_count = 0;
static size_t attached_units = 0;

static size_t round_up(size_t value, size_t step)
{
    return (value + step - 1) / step * step;
}

static size_t unit_count(const vm_range *range)
{
    return round_up(range->size, ANDROID_VM_UNIT) / ANDROID_VM_UNIT;
}

static vm_range *range_of(const void *address, size_t size)
{
    uintptr_t at = (uintptr_t)address;
    size_t index = 0;
    for (index = 0; index < ANDROID_MAX_MAPPINGS; index++) {
        uintptr_t base = (uintptr_t)ranges[index].base;
        if (base != 0 && at >= base && at - base < ranges[index].size && size <= ranges[index].size - (at - base)) {
            return &ranges[index];
        }
    }
    return NULL;
}

static void *take_from_slab(vm_slab *slab)
{
    int bit = ~slab->used != 0 ? __builtin_ctzll(~slab->used) : -1;
    if (slab->memory == NULL || bit < 0) {
        return NULL;
    }
    slab->used |= 1ull << bit;
    return slab->memory + (size_t)bit * ANDROID_VM_UNIT;
}

static void *take_unit(const android_vm_ops *ops)
{
    static size_t hint = 0;
    void *unit = NULL;
    size_t step = 0;
    for (step = 0; step < slab_count && unit == NULL; step++) {
        size_t index = (hint + step) % slab_count;
        unit = take_from_slab(&slabs[index]);
        hint = unit != NULL ? index : hint;
    }
    if (unit != NULL || slab_count == MAX_SLABS) {
        return unit;
    }
    slabs[slab_count].memory = ops->new_slab(ANDROID_VM_SLAB_UNITS * ANDROID_VM_UNIT);
    if (slabs[slab_count].memory == NULL) {
        return NULL;
    }
    hint = slab_count++;
    return take_from_slab(&slabs[hint]);
}

static void give_back_unit(void *memory)
{
    size_t index = 0;
    for (index = 0; index < slab_count; index++) {
        ptrdiff_t offset = (char *)memory - slabs[index].memory;
        if (offset >= 0 && (size_t)offset < ANDROID_VM_SLAB_UNITS * ANDROID_VM_UNIT) {
            slabs[index].used &= ~(1ull << ((size_t)offset / ANDROID_VM_UNIT));
            return;
        }
    }
}

/* Attaches as many units as sit next to each other in one slab with a single kernel call. */
static size_t attach_run(const android_vm_ops *ops, vm_range *range, size_t first, size_t end)
{
    size_t count = 0;
    while (first + count < end && range->units[first + count] == NULL) {
        char *unit = take_unit(ops);
        if (unit == NULL) {
            break;
        }
        if (count > 0 && unit != (char *)range->units[first] + count * ANDROID_VM_UNIT) {
            give_back_unit(unit);
            break;
        }
        range->units[first + count++] = unit;
    }
    if (count == 0) {
        return 0;
    }
    memset(range->units[first], 0, count * ANDROID_VM_UNIT);
    if (ops->attach(range->base + first * ANDROID_VM_UNIT, range->units[first], count * ANDROID_VM_UNIT) == 0) {
        attached_units += count;
        return count;
    }
    while (count > 0) {
        give_back_unit(range->units[first + --count]);
        range->units[first + count] = NULL;
    }
    return 0;
}

static void log_out_of_memory(size_t size)
{
    iamfish_log("memory: cannot attach %zu KiB; %zu MiB are attached", size / 1024,
                android_vm_attached_bytes() / (1024 * 1024));
    android_trace_callers("memory request");
}

static void detach_unit(const android_vm_ops *ops, vm_range *range, size_t unit)
{
    void *memory = range->units[unit];
    if (memory == NULL) {
        return;
    }
    if (ops->detach(range->base + unit * ANDROID_VM_UNIT, memory, ANDROID_VM_UNIT) != 0) {
        iamfish_log("memory: a unit could not be detached and stays in use");
        return;
    }
    range->units[unit] = NULL;
    give_back_unit(memory);
    attached_units--;
}

/* Attaches what is missing in [first, end) and marks it in added, so a failure can be undone. */
static size_t attach_missing(const android_vm_ops *ops, vm_range *range, size_t first, size_t end, char *added)
{
    size_t unit = first;
    while (unit < end) {
        int present = range->units[unit] != NULL;
        size_t done = present ? 1 : attach_run(ops, range, unit, end);
        if (done == 0) {
            return unit;
        }
        memset(added + (unit - first), !present, done);
        unit += done;
    }
    return end;
}

int android_vm_commit(const android_vm_ops *ops, void *address, size_t size)
{
    vm_range *range = range_of(address, size);
    size_t first = 0;
    size_t end = 0;
    size_t reached = 0;
    char *added = NULL;
    if (range == NULL) {
        return ERR_NOMEM;
    }
    first = (size_t)((char *)address - range->base) / ANDROID_VM_UNIT;
    end = round_up((size_t)((char *)address - range->base) + size, ANDROID_VM_UNIT) / ANDROID_VM_UNIT;
    added = calloc(end - first + 1, 1);
    reached = added != NULL ? attach_missing(ops, range, first, end, added) : first;
    if (reached < end) {
        log_out_of_memory(size);
        for (size_t unit = first; added != NULL && unit < reached; unit++) {
            if (added[unit - first]) {
                detach_unit(ops, range, unit);
            }
        }
    }
    free(added);
    return reached < end ? ERR_NOMEM : 0;
}

/* Zeroes [from, to) of the range where memory is attached. */
static void clear_part(vm_range *range, size_t from, size_t to)
{
    while (from < to) {
        size_t stop = (from / ANDROID_VM_UNIT + 1) * ANDROID_VM_UNIT;
        stop = stop < to ? stop : to;
        if (range->units[from / ANDROID_VM_UNIT] != NULL) {
            memset(range->base + from, 0, stop - from);
        }
        from = stop;
    }
}

void android_vm_clear(void *address, size_t size)
{
    vm_range *range = range_of(address, size);
    if (range != NULL) {
        size_t from = (size_t)((char *)address - range->base);
        clear_part(range, from, from + size);
    }
}

/* Units only partly inside keep their memory, but the part inside reads as zero, as fresh pages would. */
int android_vm_decommit(const android_vm_ops *ops, void *address, size_t size)
{
    vm_range *range = range_of(address, size);
    size_t from = 0;
    size_t to = 0;
    size_t first = 0;
    size_t end = 0;
    if (range == NULL) {
        return ERR_INVAL;
    }
    from = (size_t)((char *)address - range->base);
    to = from + size;
    first = round_up(from, ANDROID_VM_UNIT) / ANDROID_VM_UNIT;
    end = to == range->size ? unit_count(range) : to / ANDROID_VM_UNIT;
    if (first >= end) {
        clear_part(range, from, to);
        return 0;
    }
    clear_part(range, from, first * ANDROID_VM_UNIT);
    for (size_t unit = first; unit < end; unit++) {
        detach_unit(ops, range, unit);
    }
    clear_part(range, end * ANDROID_VM_UNIT, to);
    return 0;
}

static vm_range *free_range(void)
{
    size_t index = 0;
    for (index = 0; index < ANDROID_MAX_MAPPINGS; index++) {
        if (ranges[index].base == NULL) {
            return &ranges[index];
        }
    }
    iamfish_log("memory: all %d mapping records are in use", ANDROID_MAX_MAPPINGS);
    return NULL;
}

static void drop_range(const android_vm_ops *ops, vm_range *range)
{
    size_t unit = 0;
    for (unit = 0; unit < unit_count(range); unit++) {
        detach_unit(ops, range, unit);
    }
    ops->release(range->token);
    free(range->units);
    memset(range, 0, sizeof *range);
}

void *android_vm_map(const android_vm_ops *ops, size_t size, int usable)
{
    vm_range *range = free_range();
    vm_range fresh = {0};
    if (range == NULL) {
        return NULL;
    }
    fresh.size = size;
    fresh.live = size;
    fresh.units = calloc(unit_count(&fresh), sizeof *fresh.units);
    fresh.base = fresh.units != NULL ? ops->reserve(round_up(size, ANDROID_VM_UNIT), &fresh.token) : NULL;
    if (fresh.base == NULL) {
        iamfish_log("memory: cannot reserve %zu MiB of addresses", size / (1024 * 1024));
        free(fresh.units);
        return NULL;
    }
    *range = fresh;
    if (usable && android_vm_commit(ops, fresh.base, size) != 0) {
        drop_range(ops, range);
        return NULL;
    }
    return fresh.base;
}

int android_vm_unmap(const android_vm_ops *ops, void *address, size_t size)
{
    vm_range *range = range_of(address, size);
    if (range == NULL || size == 0) {
        return ERR_INVAL;
    }
    if (size >= range->live) {
        drop_range(ops, range);
        return 0;
    }
    android_vm_decommit(ops, address, size);
    range->live -= size;
    return 0;
}

size_t android_vm_attached_bytes(void)
{
    return attached_units * ANDROID_VM_UNIT;
}

int android_vm_contains(const void *address, size_t size)
{
    return range_of(address, size) != NULL;
}
