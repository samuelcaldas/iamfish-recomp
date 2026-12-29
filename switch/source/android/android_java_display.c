/* The screen, sound volume and system constants Unity asks about. The Switch screen has one orientation
 * and one refresh rate, so requests to change them succeed without effect. */
#include "android_hooks.h"
#include "android_java.h"
#include "android_vsync.h"
#include "android_config.h"

#define APP_VSYNC_OFFSET_NS 1000000
#define MAX_VOLUME 15

JAVA_METHOD(get_width) { JAVA_UNUSED(); return java_int(android_display_side(0)); }
JAVA_METHOD(get_height) { JAVA_UNUSED(); return java_int(android_display_side(1)); }
JAVA_METHOD(get_vsync_offset) { JAVA_UNUSED(); return java_long(APP_VSYNC_OFFSET_NS); }
JAVA_METHOD(get_deadline) { JAVA_UNUSED(); return java_long((jlong)ANDROID_FRAME_NS); }
JAVA_METHOD(get_volume) { JAVA_UNUSED(); return java_int(MAX_VOLUME); }
JAVA_METHOD(get_orientation) { JAVA_UNUSED(); return java_int(0); }
JAVA_METHOD(do_nothing) { JAVA_UNUSED(); return java_nothing(); }
JAVA_METHOD(answer_no) { JAVA_UNUSED(); return java_bool(0); }
JAVA_METHOD(answer_null) { JAVA_UNUSED(); return java_object(NULL); }

JAVA_METHOD(get_modes)
{
    JAVA_UNUSED();
    return java_object(android_jni_new_object_list("[Landroid/view/Display$Mode;", 0));
}

JAVA_METHOD(get_ranges)
{
    JAVA_UNUSED();
    return java_object(android_jni_new_object_list("java/util/List", 0));
}

JAVA_METHOD(get_external_cache)
{
    JAVA_UNUSED();
    return java_object(android_jni_new_object("java/io/File",
                                              "/storage/emulated/0/Android/data/" ANDROID_PACKAGE_NAME "/cache"));
}

static const android_served_method METHODS[] = {
    {"getWidth", "()I", 0, get_width},
    {"getHeight", "()I", 0, get_height},
    {"getRealMetrics", "(Landroid/util/DisplayMetrics;)V", 0, do_nothing},
    {"getSupportedModes", "()[Landroid/view/Display$Mode;", 0, get_modes},
    {"getAppVsyncOffsetNanos", "()J", 0, get_vsync_offset},
    {"getPresentationDeadlineNanos", "()J", 0, get_deadline},
    {"getRequestedOrientation", "()I", 0, get_orientation},
    {"setRequestedOrientation", "(I)V", 0, do_nothing},
    {"getStreamVolume", "(I)I", 0, get_volume},
    {"setThreadPriority", "(II)V", 1, do_nothing},
    {"isSustainedPerformanceModeSupported", "()Z", 0, answer_no},
    {"getMotionRanges", "()Ljava/util/List;", 0, get_ranges},
    {"getExternalCacheDir", "()Ljava/io/File;", 0, get_external_cache},
    {"getExtras", "()Landroid/os/Bundle;", 0, answer_null},
    {"getLaunchURL", "()Ljava/lang/String;", 0, answer_null},
    {"hideSoftInput", "()V", 0, do_nothing},
};

/* Android SDK values. */
#define CONSTANT(NAME, VALUE) \
    static jvalue constant_##NAME(jobject self) { (void)self; return java_int(VALUE); }
CONSTANT(MODE_PRIVATE, 0)
CONSTANT(GET_META_DATA, 0x80)
CONSTANT(STREAM_MUSIC, 3)
CONSTANT(SCREEN_ORIENTATION_UNSPECIFIED, -1)
CONSTANT(SCREEN_ORIENTATION_LANDSCAPE, 0)
CONSTANT(SCREEN_ORIENTATION_PORTRAIT, 1)
CONSTANT(SCREEN_ORIENTATION_REVERSE_LANDSCAPE, 8)
CONSTANT(SCREEN_ORIENTATION_REVERSE_PORTRAIT, 9)
CONSTANT(SCREEN_ORIENTATION_FULL_SENSOR, 10)

#define SERVED_CONSTANT(NAME) {#NAME, "I", 1, constant_##NAME}
static const android_served_field FIELDS[] = {
    SERVED_CONSTANT(MODE_PRIVATE),
    SERVED_CONSTANT(GET_META_DATA),
    SERVED_CONSTANT(STREAM_MUSIC),
    SERVED_CONSTANT(SCREEN_ORIENTATION_UNSPECIFIED),
    SERVED_CONSTANT(SCREEN_ORIENTATION_LANDSCAPE),
    SERVED_CONSTANT(SCREEN_ORIENTATION_PORTRAIT),
    SERVED_CONSTANT(SCREEN_ORIENTATION_REVERSE_LANDSCAPE),
    SERVED_CONSTANT(SCREEN_ORIENTATION_REVERSE_PORTRAIT),
    SERVED_CONSTANT(SCREEN_ORIENTATION_FULL_SENSOR),
};

const android_java_domain ANDROID_JAVA_DISPLAY = {METHODS, ANDROID_COUNT(METHODS), FIELDS, ANDROID_COUNT(FIELDS)};
