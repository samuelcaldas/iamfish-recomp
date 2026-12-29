/* The Java members that Unity reads during start-up. Matched by name and signature, not by
 * class, so the activity, its Context and the managers share one entry. Paths are Android
 * paths; the libc wrappers map them to the SD card when the game opens them. */
#include <stdio.h>
#include <string.h>

#include "android_config.h"
#include "android_hooks.h"
#include "android_java.h"

static char path_buffer[256];

static jobject text_object(const char *class_name, const char *text)
{
    return android_jni_new_object(class_name, text);
}

static jobject package_path(const char *tail)
{
    snprintf(path_buffer, sizeof path_buffer, "/data/data/%s%s", ANDROID_PACKAGE_NAME, tail);
    return text_object("java/io/File", path_buffer);
}

static jvalue as_object(jobject object)
{
    jvalue value;
    value.l = object;
    return value;
}

static jvalue as_int(jint number)
{
    jvalue value;
    value.i = number;
    return value;
}

static jvalue as_float(jfloat number)
{
    jvalue value;
    value.f = number;
    return value;
}

static jvalue get_files_dir(jobject self, const jvalue *args)
{
    (void)self;
    (void)args;
    return as_object(package_path("/files"));
}

static jvalue get_cache_dir(jobject self, const jvalue *args)
{
    (void)self;
    (void)args;
    return as_object(package_path("/cache"));
}

static jvalue get_package_name(jobject self, const jvalue *args)
{
    (void)self;
    (void)args;
    return as_object(text_object("java/lang/String", ANDROID_PACKAGE_NAME));
}

static jvalue get_code_path(jobject self, const jvalue *args)
{
    (void)self;
    (void)args;
    snprintf(path_buffer, sizeof path_buffer, "/data/app/%s-1/base.apk", ANDROID_PACKAGE_NAME);
    return as_object(text_object("java/lang/String", path_buffer));
}

static jvalue get_external_files_dir(jobject self, const jvalue *args)
{
    (void)self;
    (void)args;
    snprintf(path_buffer, sizeof path_buffer, "/storage/emulated/0/Android/data/%s/files",
             ANDROID_PACKAGE_NAME);
    return as_object(text_object("java/io/File", path_buffer));
}

static jvalue get_application_info(jobject self, const jvalue *args)
{
    (void)self;
    (void)args;
    return as_object(text_object("android/content/pm/ApplicationInfo", NULL));
}

static jvalue get_resources(jobject self, const jvalue *args)
{
    (void)self;
    (void)args;
    return as_object(text_object("android/content/res/Resources", NULL));
}

static jvalue get_configuration(jobject self, const jvalue *args)
{
    (void)self;
    (void)args;
    return as_object(text_object("android/content/res/Configuration", NULL));
}

static jvalue get_display_metrics(jobject self, const jvalue *args)
{
    (void)self;
    (void)args;
    return as_object(text_object("android/util/DisplayMetrics", NULL));
}

static jvalue get_default_display(jobject self, const jvalue *args)
{
    (void)self;
    (void)args;
    return as_object(text_object("android/view/Display", NULL));
}

static jvalue get_refresh_rate(jobject self, const jvalue *args)
{
    (void)self;
    (void)args;
    return as_float(60.0f);
}

static jvalue get_system_service(jobject self, const jvalue *args)
{
    const char *service = android_jni_object_text(args[0].l);
    (void)self;
    if (service != NULL && strcmp(service, "audio") == 0) {
        return as_object(text_object("android/media/AudioManager", NULL));
    }
    if (service != NULL && strcmp(service, "window") == 0) {
        return as_object(text_object("android/view/WindowManager", NULL));
    }
    return as_object(NULL);
}

static jvalue get_property(jobject self, const jvalue *args)
{
    const char *key = android_jni_object_text(args[0].l);
    (void)self;
    if (key != NULL && strcmp(key, "android.media.property.OUTPUT_SAMPLE_RATE") == 0) {
        snprintf(path_buffer, sizeof path_buffer, "%d", ANDROID_AUDIO_SAMPLE_RATE);
        return as_object(text_object("java/lang/String", path_buffer));
    }
    if (key != NULL && strcmp(key, "android.media.property.OUTPUT_FRAMES_PER_BUFFER") == 0) {
        snprintf(path_buffer, sizeof path_buffer, "%d", ANDROID_AUDIO_FRAMES_PER_BUFFER);
        return as_object(text_object("java/lang/String", path_buffer));
    }
    return as_object(NULL);
}

static jvalue get_class_loader(jobject self, const jvalue *args)
{
    (void)self;
    (void)args;
    return as_object(text_object("java/lang/ClassLoader", NULL));
}

static jvalue for_name(jobject self, const jvalue *args)
{
    char dotted[256];
    size_t index = 0;
    const char *name = android_jni_object_text(args[0].l);
    (void)self;
    if (name == NULL) {
        return as_object(NULL);
    }
    for (index = 0; name[index] != '\0' && index + 1 < sizeof dotted; index++) {
        dotted[index] = name[index] == '.' ? '/' : name[index];
    }
    dotted[index] = '\0';
    return as_object(android_jni_find_class(dotted));
}

static jvalue get_default_locale(jobject self, const jvalue *args)
{
    (void)self;
    (void)args;
    return as_object(text_object("java/util/Locale", ANDROID_LOCALE_LANGUAGE "_" ANDROID_LOCALE_COUNTRY));
}

static jvalue get_language(jobject self, const jvalue *args)
{
    (void)self;
    (void)args;
    return as_object(text_object("java/lang/String", ANDROID_LOCALE_LANGUAGE));
}

static jvalue get_country(jobject self, const jvalue *args)
{
    (void)self;
    (void)args;
    return as_object(text_object("java/lang/String", ANDROID_LOCALE_COUNTRY));
}

static jvalue get_assets(jobject self, const jvalue *args)
{
    (void)self;
    (void)args;
    return as_object(text_object("android/content/res/AssetManager", NULL));
}

static jvalue field_native_library_dir(jobject self)
{
    (void)self;
    snprintf(path_buffer, sizeof path_buffer, "/data/app/%s-1/lib/arm64", ANDROID_PACKAGE_NAME);
    return as_object(text_object("java/lang/String", path_buffer));
}

static jvalue field_data_dir(jobject self)
{
    (void)self;
    snprintf(path_buffer, sizeof path_buffer, "/data/data/%s", ANDROID_PACKAGE_NAME);
    return as_object(text_object("java/lang/String", path_buffer));
}

static jvalue field_source_dir(jobject self)
{
    (void)self;
    return get_code_path(NULL, NULL);
}

static jvalue field_width(jobject self)
{
    (void)self;
    return as_int(android_display_side(0));
}

static jvalue field_height(jobject self)
{
    (void)self;
    return as_int(android_display_side(1));
}

static jvalue field_density(jobject self)
{
    (void)self;
    return as_float(ANDROID_DENSITY);
}

static jvalue field_density_dpi(jobject self)
{
    (void)self;
    return as_int(ANDROID_DENSITY_DPI);
}

static jvalue field_locale(jobject self)
{
    (void)self;
    return get_default_locale(NULL, NULL);
}

static jvalue field_sdk_int(jobject self)
{
    (void)self;
    return as_int(ANDROID_SDK_INT);
}

static jvalue field_release(jobject self)
{
    (void)self;
    return as_object(text_object("java/lang/String", ANDROID_RELEASE_NAME));
}

static const android_served_method SERVED_METHODS[] = {
    {"getFilesDir", "()Ljava/io/File;", 0, get_files_dir},
    {"getCacheDir", "()Ljava/io/File;", 0, get_cache_dir},
    {"getPackageName", "()Ljava/lang/String;", 0, get_package_name},
    {"getPackageCodePath", "()Ljava/lang/String;", 0, get_code_path},
    {"getPackageResourcePath", "()Ljava/lang/String;", 0, get_code_path},
    {"getApplicationInfo", "()Landroid/content/pm/ApplicationInfo;", 0, get_application_info},
    {"getExternalFilesDir", "(Ljava/lang/String;)Ljava/io/File;", 0, get_external_files_dir},
    {"getResources", "()Landroid/content/res/Resources;", 0, get_resources},
    {"getConfiguration", "()Landroid/content/res/Configuration;", 0, get_configuration},
    {"getDisplayMetrics", "()Landroid/util/DisplayMetrics;", 0, get_display_metrics},
    {"getDefaultDisplay", "()Landroid/view/Display;", 0, get_default_display},
    {"getRefreshRate", "()F", 0, get_refresh_rate},
    {"getSystemService", "(Ljava/lang/String;)Ljava/lang/Object;", 0, get_system_service},
    {"getProperty", "(Ljava/lang/String;)Ljava/lang/String;", 0, get_property},
    {"getClassLoader", "()Ljava/lang/ClassLoader;", 0, get_class_loader},
    {"forName", "(Ljava/lang/String;ZLjava/lang/ClassLoader;)Ljava/lang/Class;", 1, for_name},
    {"getDefault", "()Ljava/util/Locale;", 1, get_default_locale},
    {"getLanguage", "()Ljava/lang/String;", 0, get_language},
    {"getCountry", "()Ljava/lang/String;", 0, get_country},
    {"getAssets", "()Landroid/content/res/AssetManager;", 0, get_assets},
};

static const android_served_field SERVED_FIELDS[] = {
    {"nativeLibraryDir", "Ljava/lang/String;", 0, field_native_library_dir},
    {"dataDir", "Ljava/lang/String;", 0, field_data_dir},
    {"sourceDir", "Ljava/lang/String;", 0, field_source_dir},
    {"publicSourceDir", "Ljava/lang/String;", 0, field_source_dir},
    {"widthPixels", "I", 0, field_width},
    {"heightPixels", "I", 0, field_height},
    {"density", "F", 0, field_density},
    {"densityDpi", "I", 0, field_density_dpi},
    {"xdpi", "F", 0, field_density},
    {"ydpi", "F", 0, field_density},
    {"scaledDensity", "F", 0, field_density},
    {"locale", "Ljava/util/Locale;", 0, field_locale},
    {"SDK_INT", "I", 1, field_sdk_int},
    {"RELEASE", "Ljava/lang/String;", 1, field_release},
};

static const android_java_domain SERVED = {
    SERVED_METHODS, ANDROID_COUNT(SERVED_METHODS), SERVED_FIELDS, ANDROID_COUNT(SERVED_FIELDS), NULL};

static const android_java_domain *const DOMAINS[] = {
    &ANDROID_JAVA_AUDIO, &SERVED, &ANDROID_JAVA_PACKAGE, &ANDROID_JAVA_FILES, &ANDROID_JAVA_INPUT,
    &ANDROID_JAVA_PREFERENCES, &ANDROID_JAVA_PROXY, &ANDROID_JAVA_LOOPER, &ANDROID_JAVA_DISPLAY,
    &ANDROID_JAVA_LANGUAGE,
};

static int matches(const char *left, const char *right)
{
    return strcmp(left, right) == 0;
}

static const android_served_method *method_in(const android_java_domain *domain, const char *name,
                                              const char *signature)
{
    size_t index = 0;
    for (index = 0; index < domain->method_count; index++) {
        const android_served_method *method = &domain->methods[index];
        if (matches(method->name, name) && matches(method->signature, signature)) {
            return method;
        }
    }
    return NULL;
}

static const android_served_field *field_in(const android_java_domain *domain, const char *name,
                                            const char *signature)
{
    size_t index = 0;
    for (index = 0; index < domain->field_count; index++) {
        const android_served_field *field = &domain->fields[index];
        if (matches(field->name, name) && matches(field->signature, signature)) {
            return field;
        }
    }
    return NULL;
}

static int serves(const android_java_domain *domain, const char *class_name)
{
    return domain->class_name == NULL || (class_name != NULL && matches(domain->class_name, class_name));
}

const android_served_method *android_jni_find_method(const char *class_name, const char *name, const char *signature)
{
    const android_served_method *found = NULL;
    size_t index = 0;
    for (index = 0; index < ANDROID_COUNT(DOMAINS) && found == NULL; index++) {
        found = serves(DOMAINS[index], class_name) ? method_in(DOMAINS[index], name, signature) : NULL;
    }
    return found;
}

const android_served_field *android_jni_find_field(const char *name, const char *signature)
{
    const android_served_field *found = NULL;
    size_t index = 0;
    for (index = 0; index < ANDROID_COUNT(DOMAINS) && found == NULL; index++) {
        found = field_in(DOMAINS[index], name, signature);
    }
    return found;
}
