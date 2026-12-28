#include <stdint.h>

#include "android_boot.h"
#include "android_jni.h"
#include "android_log.h"

#define UNITY_PLAYER_CLASS "com/unity3d/player/UnityPlayer"
#define INIT_JNI_SIGNATURE "(Landroid/content/Context;)V"
#define ACTIVITY_CLASS "com/unity3d/player/UnityPlayerActivity"
#define MAX_NATIVE_ARGS 4

typedef int64_t (*native_fn)(JNIEnv *env, jobject self, int64_t a, int64_t b, int64_t c, int64_t d);

jobject android_boot_activity(void)
{
    static jobject activity = NULL;
    if (activity == NULL) {
        activity = android_jni_new_object(ACTIVITY_CLASS, NULL);
        android_jni_pin_object(activity);
    }
    return activity;
}

int android_boot_init_player(void)
{
    jobject activity = android_boot_activity();
    int64_t args[1];
    args[0] = (int64_t)(uintptr_t)activity;
    if (android_jni_find_native(UNITY_PLAYER_CLASS, "initJni", INIT_JNI_SIGNATURE) == NULL) {
        android_log_write(ANDROID_LOG_ERROR, "boot", "UnityPlayer.initJni is not registered");
        return -1;
    }
    android_call_native(UNITY_PLAYER_CLASS, "initJni", INIT_JNI_SIGNATURE, activity, args, 1);
    return 0;
}

int64_t android_call_native(const char *class_name, const char *name, const char *signature,
                            jobject self, const int64_t *args, int count)
{
    native_fn function = (native_fn)android_jni_find_native(class_name, name, signature);
    int64_t values[MAX_NATIVE_ARGS] = {0, 0, 0, 0};
    int index = 0;
    if (function == NULL) {
        android_log_once(name, "native is not registered, call skipped");
        return 0;
    }
    for (index = 0; index < count && index < MAX_NATIVE_ARGS; index++) {
        values[index] = args[index];
    }
    return function(android_jni_env(), self, values[0], values[1], values[2], values[3]);
}
