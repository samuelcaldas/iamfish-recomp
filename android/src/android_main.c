#include "iamfish_platform.h"
#include "guest_mem.h"
#include <android/log.h>

#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, "iamfish", __VA_ARGS__)

void iamfish_android_init(void) {
    if (guest_mem_init(64 * 1024 * 1024)) {
        LOGI("iamfish runtime initialized on %s", IAMFISH_PLATFORM_NAME);
    }
}
