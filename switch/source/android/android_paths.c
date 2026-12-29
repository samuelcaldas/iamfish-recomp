/* Path rules: the first matching rule wins; anything unmatched is copied unchanged. */
#include <stdio.h>
#include <string.h>

#include "android_config.h"
#include "android_paths.h"
#include "android_random.h"
#include "iamfish_exports.h"

#define ROOT IAMFISH_DATA_ROOT

static const char *rest_after(const char *path, const char *prefix)
{
    size_t length = strlen(prefix);
    if (strncmp(path, prefix, length) != 0) {
        return NULL;
    }
    if (path[length] != '\0' && path[length] != '/') {
        return NULL;
    }
    return path + length;
}

static int write_joined(char *out, size_t out_size, const char *folder, const char *rest)
{
    int written = snprintf(out, out_size, "%s%s", folder, rest);
    return (written < 0 || (size_t)written >= out_size) ? -1 : 0;
}

static int map_package_folder(const char *path, const char *package_tail, const char *folder,
                              char *out, size_t out_size, int *matched)
{
    char prefix[256];
    const char *rest = NULL;
    snprintf(prefix, sizeof prefix, "/data/data/%s%s", ANDROID_PACKAGE_NAME, package_tail);
    rest = rest_after(path, prefix);
    if (rest == NULL) {
        snprintf(prefix, sizeof prefix, "/data/user/0/%s%s", ANDROID_PACKAGE_NAME, package_tail);
        rest = rest_after(path, prefix);
    }
    if (rest == NULL) {
        return 0;
    }
    *matched = 1;
    return write_joined(out, out_size, folder, rest);
}

static int map_apk_path(const char *path, char *out, size_t out_size, int *matched)
{
    const char *apk = NULL;
    const char *rest = NULL;
    if (strncmp(path, "/data/app/", 10) != 0) {
        return 0;
    }
    apk = strstr(path, "/base.apk");
    if (apk == NULL) {
        return 0;
    }
    rest = apk + strlen("/base.apk");
    *matched = 1;
    return write_joined(out, out_size, ROOT "/base.apk", rest);
}

static int map_native_library_path(const char *path, char *out, size_t out_size, int *matched)
{
    const char *rest = NULL;
    if (strncmp(path, "/data/app/", 10) != 0) {
        return 0;
    }
    rest = strstr(path, "/lib/arm64");
    if (rest == NULL) {
        return 0;
    }
    rest += strlen("/lib/arm64");
    if (*rest != '\0' && *rest != '/') {
        return 0;
    }
    *matched = 1;
    return write_joined(out, out_size, ROOT "/lib", rest);
}

/* The expansion files, which Unity opens as zip archives. */
static int map_expansion_path(const char *path, char *out, size_t out_size, int *matched)
{
    const char *rest = rest_after(path, "/storage/emulated/0/Android/obb/" ANDROID_PACKAGE_NAME);
    if (rest == NULL) {
        return 0;
    }
    *matched = 1;
    return write_joined(out, out_size, ROOT "/obb", rest);
}

static int map_external_path(const char *path, char *out, size_t out_size, int *matched)
{
    const char *rest = rest_after(path, "/storage/emulated/0");
    if (rest == NULL) {
        rest = rest_after(path, "/sdcard");
    }
    if (rest == NULL) {
        return 0;
    }
    *matched = 1;
    return write_joined(out, out_size, ROOT "/external", rest);
}

static int map_random_device(const char *path, char *out, size_t out_size, int *matched)
{
    if (strcmp(path, "/dev/urandom") != 0 && strcmp(path, "/dev/random") != 0) {
        return 0;
    }
    *matched = 1;
    return write_joined(out, out_size, ANDROID_RANDOM_DEVICE, ":");
}

/* Written by android_system_files.c. */
static int map_system_path(const char *path, char *out, size_t out_size, int *matched)
{
    if (rest_after(path, "/proc") == NULL && rest_after(path, "/sys") == NULL) {
        return 0;
    }
    *matched = 1;
    return write_joined(out, out_size, ROOT "/system", path);
}

int android_map_path(const char *path, char *out, size_t out_size)
{
    int matched = 0;
    int status = 0;
    if (path == NULL || out == NULL || out_size == 0) {
        return -1;
    }
    status = map_package_folder(path, "/files", ROOT "/saves", out, out_size, &matched);
    if (!matched) {
        status = map_package_folder(path, "/cache", ROOT "/cache", out, out_size, &matched);
    }
    if (!matched) {
        status = map_package_folder(path, "", ROOT "/appdata", out, out_size, &matched);
    }
    if (!matched) {
        status = map_apk_path(path, out, out_size, &matched);
    }
    if (!matched) {
        status = map_native_library_path(path, out, out_size, &matched);
    }
    if (!matched) {
        status = map_expansion_path(path, out, out_size, &matched);
    }
    if (!matched) {
        status = map_external_path(path, out, out_size, &matched);
    }
    if (!matched) {
        status = map_system_path(path, out, out_size, &matched);
    }
    if (!matched) {
        status = map_random_device(path, out, out_size, &matched);
    }
    if (!matched) {
        status = write_joined(out, out_size, "", path);
    }
    return status;
}

int android_map_directory(const char *android_dir, char *out, size_t out_size)
{
    if (android_dir == NULL) {
        return -1;
    }
    return android_map_path(android_dir, out, out_size);
}
