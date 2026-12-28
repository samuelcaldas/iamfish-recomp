/* Calls into the Unity natives once libunity.so is loaded. The loader loads libunity and
 * libil2cpp and runs JNI_OnLoad, which registers the UnityPlayer natives; the Java side
 * (initJni, the surface and render loop) is then driven by the game module through these. */
#ifndef IAMFISH_ANDROID_BOOT_H
#define IAMFISH_ANDROID_BOOT_H

#include <stdint.h>

#include "android_jni.h"

/* The UnityPlayerActivity stand-in that natives receive as their Context and self. */
jobject android_boot_activity(void);

/* Calls UnityPlayer.initJni(context). Fails with a logged error when libunity has not
 * registered the native yet. Must run after the loader has loaded libunity. */
int android_boot_init_player(void);

/* Calls a native registered by a library, with up to four integer-class arguments.
 * Floats and doubles are not supported. Returns the raw result register. */
int64_t android_call_native(const char *class_name, const char *name, const char *signature,
                            jobject self, const int64_t *args, int count);

#endif /* IAMFISH_ANDROID_BOOT_H */
