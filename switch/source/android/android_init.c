/* Module entry points the loader calls. iamfish_android_init runs once, before the loader
 * loads libunity.so, so the JNI tables must be valid when JNI_OnLoad receives the VM. */
#include <stdlib.h>

#include <switch.h>

#include "android_boot.h"
#include "android_config.h"
#include "android_jni.h"
#include "android_log.h"
#include "android_pthread.h"
#include "iamfish_exports.h"

static void start_time_service(void)
{
    Result result = timeInitialize();
    if (R_FAILED(result)) {
        android_log_write(ANDROID_LOG_WARN, "init", "time service unavailable, clocks may fail");
    }
}

static void share_core_with_game_threads(void)
{
    Result result = svcSetThreadPriority(CUR_THREAD_HANDLE, ANDROID_THREAD_PRIORITY);
    if (R_FAILED(result)) {
        android_log_write(ANDROID_LOG_WARN, "init", "main thread keeps its priority, spin locks may hang");
    }
}

int iamfish_android_init(void)
{
    share_core_with_game_threads();
    android_jni_init_tables();
    if (setenv("TZ", ANDROID_TIME_ZONE, 1) != 0) {
        android_log_write(ANDROID_LOG_WARN, "init", "could not set TZ");
    }
    start_time_service();
    return 0;
}

void *iamfish_jni_vm(void)
{
    return android_jni_vm();
}

void *iamfish_jni_env(void)
{
    return android_jni_env();
}

void *iamfish_jni_activity(void)
{
    return android_boot_activity();
}
