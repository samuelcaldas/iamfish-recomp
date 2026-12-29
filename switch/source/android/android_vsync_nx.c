#include <switch.h>

#include "android_vsync.h"
#include "iamfish_exports.h"

/* One thread waits for frames (the one with the Choreographer), so no lock is needed. */
static Event *vsync_event(void)
{
    static Event event;
    static ViDisplay display;
    static int state = 0;
    if (state == 0) {
        Result result = viOpenDefaultDisplay(&display);
        result = R_SUCCEEDED(result) ? viGetDisplayVsyncEvent(&display, &event) : result;
        state = R_SUCCEEDED(result) ? 1 : -1;
        if (state < 0) {
            iamfish_log("vsync: no display event (0x%x), a timer is used", result);
        }
    }
    return state > 0 ? &event : NULL;
}

void android_vsync_wait(void)
{
    Event *event = vsync_event();
    if (event == NULL) {
        svcSleepThread((s64)ANDROID_FRAME_NS);
        return;
    }
    eventWait(event, 2 * ANDROID_FRAME_NS);
}
