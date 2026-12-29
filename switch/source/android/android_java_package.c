/* PackageManager, ApplicationInfo, Bundle, Build and the device settings Unity reads. */
#include <string.h>

#include "android_java.h"
#include "android_package.h"

#define DEVICE_ID "iamfish-switch"
#define PERMISSION_GRANTED 0
#define BUNDLE_CLASS "android/os/Bundle"

static jvalue plain(const char *class_name) { return java_object(android_jni_new_object(class_name, NULL)); }

JAVA_METHOD(get_package_manager) { JAVA_UNUSED(); return plain("android/content/pm/PackageManager"); }
JAVA_METHOD(get_package_info) { JAVA_UNUSED(); return plain("android/content/pm/PackageInfo"); }
JAVA_METHOD(get_application_info) { JAVA_UNUSED(); return plain("android/content/pm/ApplicationInfo"); }
JAVA_METHOD(get_content_resolver) { JAVA_UNUSED(); return plain("android/content/ContentResolver"); }
JAVA_METHOD(check_permission) { JAVA_UNUSED(); return java_int(PERMISSION_GRANTED); }
JAVA_METHOD(has_system_feature) { JAVA_UNUSED(); return java_bool(0); }
JAVA_METHOD(get_null) { JAVA_UNUSED(); return java_object(NULL); }
JAVA_METHOD(get_zero) { JAVA_UNUSED(); return java_int(0); }
JAVA_METHOD(get_false) { JAVA_UNUSED(); return java_bool(0); }
JAVA_METHOD(get_storage_state) { JAVA_UNUSED(); return java_object(java_string("mounted")); }

/* One bundle stands for the metadata of the package and for the extras of the intent. */
const char *java_bundle_text(const char *key)
{
    if (key == NULL) {
        return NULL;
    }
    if (strcmp(key, "unity") == 0) {
        return android_package_arguments();
    }
    return strcmp(key, "unity.build-id") == 0 ? android_package_get()->build_id : NULL;
}

JAVA_METHOD(get_intent) { JAVA_UNUSED(); return plain("android/content/Intent"); }

JAVA_METHOD(get_extras)
{
    JAVA_UNUSED();
    return android_package_arguments()[0] != '\0' ? plain(BUNDLE_CLASS) : java_object(NULL);
}

JAVA_METHOD(bundle_contains)
{
    (void)self;
    return java_bool(java_bundle_text(android_jni_object_text(args[0].l)) != NULL);
}

JAVA_METHOD(bundle_get)
{
    (void)self;
    return java_object(java_string(java_bundle_text(android_jni_object_text(args[0].l))));
}

JAVA_METHOD(secure_setting) { JAVA_UNUSED(); return java_object(java_string(DEVICE_ID)); }
JAVA_METHOD(system_int) { (void)self; return java_int(args[2].i); }

static jvalue field_meta_data(jobject self) { (void)self; return plain(BUNDLE_CLASS); }
static jvalue field_version_code(jobject self) { (void)self; return java_int(android_package_get()->version_code); }
static jvalue field_null(jobject self) { (void)self; return java_object(NULL); }

static jvalue field_version_name(jobject self)
{
    (void)self;
    return java_object(java_string(android_package_get()->version_name));
}

#define TEXT_FIELD(NAME, TEXT) \
    static jvalue NAME(jobject self) { (void)self; return java_object(java_string(TEXT)); }

TEXT_FIELD(field_device, "Switch")
TEXT_FIELD(field_manufacturer, "Nintendo")
TEXT_FIELD(field_build_id, "homebrew")
TEXT_FIELD(field_tags, "release-keys")
TEXT_FIELD(field_mounted, "mounted")
TEXT_FIELD(field_android_id, "android_id")
TEXT_FIELD(field_audio, "audio")
TEXT_FIELD(field_display, "display")
TEXT_FIELD(field_vibrator, "vibrator")
TEXT_FIELD(field_connectivity, "connectivity")
TEXT_FIELD(field_power, "power")
TEXT_FIELD(field_sample_rate, "android.media.property.OUTPUT_SAMPLE_RATE")
TEXT_FIELD(field_frames, "android.media.property.OUTPUT_FRAMES_PER_BUFFER")

static const android_served_method METHODS[] = {
    {"getPackageManager", "()Landroid/content/pm/PackageManager;", 0, get_package_manager},
    {"getPackageInfo", "(Ljava/lang/String;I)Landroid/content/pm/PackageInfo;", 0, get_package_info},
    {"getApplicationInfo", "(Ljava/lang/String;I)Landroid/content/pm/ApplicationInfo;", 0, get_application_info},
    {"getInstallerPackageName", "(Ljava/lang/String;)Ljava/lang/String;", 0, get_null},
    {"hasSystemFeature", "(Ljava/lang/String;)Z", 0, has_system_feature},
    {"checkCallingOrSelfPermission", "(Ljava/lang/String;)I", 0, check_permission},
    {"getContentResolver", "()Landroid/content/ContentResolver;", 0, get_content_resolver},
    {"containsKey", "(Ljava/lang/String;)Z", 0, bundle_contains},
    {"getString", "(Ljava/lang/String;)Ljava/lang/String;", 0, bundle_get},
    {"getString", "(Landroid/content/ContentResolver;Ljava/lang/String;)Ljava/lang/String;", 1, secure_setting},
    {"getInt", "(Landroid/content/ContentResolver;Ljava/lang/String;I)I", 1, system_int},
    {"getExternalStorageState", "()Ljava/lang/String;", 1, get_storage_state},
    {"getIntent", "()Landroid/content/Intent;", 0, get_intent},
    {"getExtras", "()Landroid/os/Bundle;", 0, get_extras},
    {"getWindow", "()Landroid/view/Window;", 0, get_null},
    {"getActiveNetworkInfo", "()Landroid/net/NetworkInfo;", 0, get_null},
    {"getIdentifier", "(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)I", 0, get_zero},
    {"getRequestedOrientation", "()I", 0, get_zero},
    {"getRotation", "()I", 0, get_zero},
    {"getDisplayId", "()I", 0, get_zero},
    {"isWideColorGamut", "()Z", 0, get_false},
    {"isScreenWideColorGamut", "()Z", 0, get_false},
    {"hasVibrator", "()Z", 0, get_false},
    {"isBluetoothA2dpOn", "()Z", 0, get_false},
};

static const android_served_field FIELDS[] = {
    {"metaData", "Landroid/os/Bundle;", 0, field_meta_data},
    {"versionCode", "I", 0, field_version_code},
    {"versionName", "Ljava/lang/String;", 0, field_version_name},
    {"splitPublicSourceDirs", "[Ljava/lang/String;", 0, field_null},
    {"DEVICE", "Ljava/lang/String;", 1, field_device},
    {"MODEL", "Ljava/lang/String;", 1, field_device},
    {"MANUFACTURER", "Ljava/lang/String;", 1, field_manufacturer},
    {"ID", "Ljava/lang/String;", 1, field_build_id},
    {"INCREMENTAL", "Ljava/lang/String;", 1, field_build_id},
    {"TAGS", "Ljava/lang/String;", 1, field_tags},
    {"MEDIA_MOUNTED", "Ljava/lang/String;", 1, field_mounted},
    {"ANDROID_ID", "Ljava/lang/String;", 1, field_android_id},
    {"AUDIO_SERVICE", "Ljava/lang/String;", 1, field_audio},
    {"DISPLAY_SERVICE", "Ljava/lang/String;", 1, field_display},
    {"VIBRATOR_SERVICE", "Ljava/lang/String;", 1, field_vibrator},
    {"CONNECTIVITY_SERVICE", "Ljava/lang/String;", 1, field_connectivity},
    {"POWER_SERVICE", "Ljava/lang/String;", 1, field_power},
    {"PROPERTY_OUTPUT_SAMPLE_RATE", "Ljava/lang/String;", 1, field_sample_rate},
    {"PROPERTY_OUTPUT_FRAMES_PER_BUFFER", "Ljava/lang/String;", 1, field_frames},
};

const android_java_domain ANDROID_JAVA_PACKAGE = {
    METHODS, ANDROID_COUNT(METHODS), FIELDS, ANDROID_COUNT(FIELDS), NULL};
