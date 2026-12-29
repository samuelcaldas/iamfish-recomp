/* java.io.File, AssetManager, Scanner and the expansion file folder. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "android_config.h"
#include "android_java.h"
#include "android_paths.h"

#define OBB_FOLDER "/storage/emulated/0/Android/obb/" ANDROID_PACKAGE_NAME
#define ASSET_ROOT "/data/app/" ANDROID_PACKAGE_NAME "-1/base.apk/assets/"
#define MAX_TEXT_ASSET (1024 * 1024)

JAVA_METHOD(construct_with_text)
{
    android_jni_set_text(self, android_jni_object_text(args[0].l));
    return java_nothing();
}

JAVA_METHOD(get_text)
{
    (void)args;
    return java_object(java_string(android_jni_object_text(self)));
}

JAVA_METHOD(get_parent)
{
    const char *path = android_jni_object_text(self);
    const char *slash = path != NULL ? strrchr(path, '/') : NULL;
    char folder[512];
    (void)args;
    if (slash == NULL || slash == path) {
        return java_object(NULL);
    }
    snprintf(folder, sizeof folder, "%.*s", (int)(slash - path), path);
    return java_object(java_string(folder));
}

static jobject obb_folder(void)
{
    return android_jni_new_object("java/io/File", OBB_FOLDER);
}

JAVA_METHOD(get_obb_dir)
{
    JAVA_UNUSED();
    return java_object(obb_folder());
}

JAVA_METHOD(get_obb_dirs)
{
    jobject folders = android_jni_new_object_list("[Ljava/io/File;", 1);
    jobject folder = obb_folder();
    JAVA_UNUSED();
    android_jni_list_set(folders, 0, folder);
    android_jni_release(folder);
    return java_object(folders);
}

static char *read_asset(const char *name)
{
    char android_path[512];
    char path[512];
    char *text = NULL;
    FILE *file = NULL;
    size_t length = 0;
    snprintf(android_path, sizeof android_path, ASSET_ROOT "%s", name);
    if (android_map_path(android_path, path, sizeof path) != 0) {
        return NULL;
    }
    file = fopen(path, "rb");
    text = file != NULL ? malloc(MAX_TEXT_ASSET + 1) : NULL;
    if (text != NULL) {
        length = fread(text, 1, MAX_TEXT_ASSET, file);
        text[length] = '\0';
    }
    if (file != NULL) {
        fclose(file);
    }
    return text;
}

/* The stream object holds the whole text, because Unity only reads small text files this way. */
JAVA_METHOD(open_asset)
{
    const char *name = android_jni_object_text(args[0].l);
    char *text = name != NULL ? read_asset(name) : NULL;
    jobject stream = NULL;
    (void)self;
    if (text == NULL) {
        android_jni_throw("java/io/FileNotFoundException", name);
        return java_object(NULL);
    }
    stream = android_jni_new_object("java/io/InputStream", text);
    free(text);
    return java_object(stream);
}

JAVA_METHOD(use_delimiter)
{
    (void)args; /* Unity only uses "\\A", which means the whole text */
    return java_self(self);
}

JAVA_METHOD(next_line)
{
    const char *text = android_jni_object_text(self);
    size_t length = text != NULL ? strcspn(text, "\r\n") : 0;
    char *rest = NULL;
    char *line = NULL;
    jobject result = NULL;
    (void)args;
    if (text == NULL || *text == '\0') {
        android_jni_throw("java/util/NoSuchElementException", "no line");
        return java_object(NULL);
    }
    line = strndup(text, length);
    rest = strdup(text + length + strspn(text + length, "\r\n"));
    result = java_string(line);
    android_jni_set_text(self, rest);
    free(line);
    free(rest);
    return java_object(result);
}

static const android_served_method METHODS[] = {
    {"<init>", "(Ljava/lang/String;)V", 0, construct_with_text},
    {"<init>", "(Ljava/io/InputStream;Ljava/lang/String;)V", 0, construct_with_text},
    {"getAbsolutePath", "()Ljava/lang/String;", 0, get_text},
    {"getPath", "()Ljava/lang/String;", 0, get_text},
    {"getParent", "()Ljava/lang/String;", 0, get_parent},
    {"getObbDir", "()Ljava/io/File;", 0, get_obb_dir},
    {"getObbDirs", "()[Ljava/io/File;", 0, get_obb_dirs},
    {"open", "(Ljava/lang/String;)Ljava/io/InputStream;", 0, open_asset},
    {"useDelimiter", "(Ljava/lang/String;)Ljava/util/Scanner;", 0, use_delimiter},
    {"next", "()Ljava/lang/String;", 0, get_text},
    {"nextLine", "()Ljava/lang/String;", 0, next_line},
};

const android_java_domain ANDROID_JAVA_FILES = {METHODS, ANDROID_COUNT(METHODS), NULL, 0, NULL};
