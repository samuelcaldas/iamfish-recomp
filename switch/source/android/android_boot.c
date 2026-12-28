#include <stdint.h>

#include "android_boot.h"
#include "android_jni.h"
#include "android_log.h"
#include "iamfish_exports.h"

#define UNITY_PLAYER_CLASS "com/unity3d/player/UnityPlayer"
#define INIT_JNI_SIGNATURE "(Landroid/content/Context;)V"
#define ACTIVITY_CLASS "com/unity3d/player/UnityPlayerActivity"
#define SURFACE_CLASS "android/view/Surface"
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

static jobject unity_player(void)
{
    static jobject player = NULL;
    if (player == NULL) {
        player = android_jni_new_object(UNITY_PLAYER_CLASS, NULL);
        android_jni_pin_object(player);
    }
    return player;
}

static int64_t call_player(const char *name, const char *signature, const int64_t *args, int count)
{
    return android_call_native(UNITY_PLAYER_CLASS, name, signature, unity_player(), args, count);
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
    android_call_native(UNITY_PLAYER_CLASS, "initJni", INIT_JNI_SIGNATURE, unity_player(), args, 1);
    return 0;
}

/* The order Unity's Java activity uses once its surface exists. */
int iamfish_android_start_player(void)
{
    jobject surface = NULL;
    int64_t display_and_surface[2] = {0, 0};
    int64_t focused = 1;
    if (android_boot_init_player() != 0) {
        return -1;
    }
    surface = android_jni_new_object(SURFACE_CLASS, NULL);
    android_jni_pin_object(surface);
    display_and_surface[1] = (int64_t)(uintptr_t)surface;
    call_player("nativeRecreateGfxState", "(ILandroid/view/Surface;)V", display_and_surface, 2);
    call_player("nativeSendSurfaceChangedEvent", "()V", NULL, 0);
    call_player("nativeResume", "()V", NULL, 0);
    call_player("nativeFocusChanged", "(Z)V", &focused, 1);
    return 0;
}

/* A jboolean fills only the low byte of the result register. */
int iamfish_android_render_frame(void)
{
    return (call_player("nativeRender", "()Z", NULL, 0) & 0xff) != 0;
}

void iamfish_android_stop_player(void)
{
    call_player("nativePause", "()Z", NULL, 0);
    call_player("nativeDone", "()Z", NULL, 0);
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
