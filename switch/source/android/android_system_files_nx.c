#include <malloc.h>
#include <switch.h>

#include "android_system_files.h"
#include "iamfish_exports.h"

extern char *fake_heap_start;
extern char *fake_heap_end;

/* libnx gives the whole heap to newlib at the start, so the free part is what malloc has not handed out. */
void android_system_files_prepare(void)
{
    u64 total = 0;
    size_t heap = (size_t)(fake_heap_end - fake_heap_start);
    svcGetInfo(&total, InfoType_TotalMemorySize, CUR_PROCESS_HANDLE, 0);
    android_system_files_write(IAMFISH_DATA_ROOT, total, heap - (size_t)mallinfo().uordblks);
}
