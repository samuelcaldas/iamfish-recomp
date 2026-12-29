#include "android_trace.h"

#include <stdint.h>

#include <switch.h>

#include "../loader/loader_api.h"
#include "android_dl.h"
#include "iamfish_exports.h"

#define SCAN_WORDS 1024
#define MAX_CALLERS 32
#define SEGMENT_LOAD 1
#define SEGMENT_EXECUTABLE 1

static int holds_code(const void *library, size_t size, void *data)
{
    const LoaderPhdrInfo *info = library;
    uint64_t address = *(const uint64_t *)data;
    uint16_t index = 0;
    (void)size;
    for (index = 0; index < info->phnum; index++) {
        const ElfPhdr *segment = &info->phdr[index];
        uint64_t start = info->addr + segment->vaddr;
        if (segment->type == SEGMENT_LOAD && (segment->flags & SEGMENT_EXECUTABLE) && address > start &&
            address < start + segment->memsz) {
            return 1;
        }
    }
    return 0;
}

static const uint64_t *stack_end(const uint64_t *inside)
{
    MemoryInfo info = {0};
    u32 page_info = 0;
    if (R_FAILED(svcQueryMemory(&info, &page_info, (u64)inside))) {
        return inside;
    }
    return (const uint64_t *)(info.addr + info.size);
}

void android_trace_callers(const char *reason)
{
    const uint64_t *word = __builtin_frame_address(0);
    const uint64_t *end = stack_end(word);
    uint64_t previous = 0;
    int found = 0;
    int step = 0;
    iamfish_log("trace: %s", reason);
    for (step = 0; step < SCAN_WORDS && word + step < end && found < MAX_CALLERS; step++) {
        uint64_t value = word[step];
        if (value != previous && value % 4 == 0 && android_dl_iterate_phdr((void *)holds_code, &value) != 0) {
            iamfish_log("trace: 0x%016llx", (unsigned long long)value);
            previous = value;
            found++;
        }
    }
}
