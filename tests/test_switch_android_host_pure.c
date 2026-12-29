/* Host checks for the pure Android layer modules: paths, errno and flags, stat and dirent
 * layouts, log lines and dl routing. Exit 0 when every check passes. */
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "android_bionic.h"
#include "android_dl.h"
#include "android_errno.h"
#include "android_log.h"
#include "android_paths.h"
#include "android_stat.h"

static int failures = 0;

#define CHECK(condition)                                                    \
    do {                                                                    \
        if (!(condition)) {                                                 \
            fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #condition); \
            failures++;                                                     \
        }                                                                   \
    } while (0)

#define MAP_BUFFER 256
#define APP "/data/data/com.example.iamfishport"
#define APK "/data/app/com.example.iamfishport-1"

static void check_mapping(const char *input, const char *expected)
{
    char out[MAP_BUFFER];
    CHECK(android_map_path(input, out, sizeof out) == 0);
    if (strcmp(out, expected) != 0) {
        fprintf(stderr, "FAIL map '%s' -> '%s', expected '%s'\n", input, out, expected);
        failures++;
    }
}

static void test_paths(void)
{
    char out[MAP_BUFFER];
    check_mapping(APP "/files/save.sav", "sdmc:/switch/iamfish/saves/save.sav");
    check_mapping(APP "/cache", "sdmc:/switch/iamfish/cache");
    check_mapping(APP "/filesystem", "sdmc:/switch/iamfish/appdata/filesystem");
    check_mapping(APP "/other", "sdmc:/switch/iamfish/appdata/other");
    check_mapping(APK "/base.apk/assets/data.bin", "sdmc:/switch/iamfish/base.apk/assets/data.bin");
    check_mapping(APK "/lib/arm64/libunity.so", "sdmc:/switch/iamfish/lib/libunity.so");
    check_mapping("/storage/emulated/0/Android/x", "sdmc:/switch/iamfish/external/Android/x");
    check_mapping("/storage/emulated/0/Android/obb/com.example.iamfishport/main.obb", "sdmc:/switch/iamfish/obb/main.obb");
    check_mapping("/proc/meminfo", "sdmc:/switch/iamfish/system/proc/meminfo");
    check_mapping("/sys/devices/system/cpu/present", "sdmc:/switch/iamfish/system/sys/devices/system/cpu/present");
    check_mapping("/dev/urandom", "random:");
    check_mapping("/tmp/passthrough", "/tmp/passthrough");
    CHECK(android_map_path(NULL, out, sizeof out) != 0);
    CHECK(android_map_path(APP "/files/x", out, 8) != 0);
}

static void test_errno_and_flags(void)
{
    CHECK(android_errno_from_newlib(88) == 38);
    CHECK(android_errno_from_newlib(45) == 35);
    CHECK(android_errno_from_newlib(1000) == 1000);
    CHECK(android_open_flags_to_newlib(0x40 | 0x2) == (0x200 | 0x2));
    CHECK(android_open_flags_to_newlib(0x800) == 0x4000);
    CHECK(android_open_flags_from_newlib(0x4000) == 0x800);
    CHECK(android_open_flags_from_newlib(android_open_flags_to_newlib(0x400 | 0x2)) == (0x400 | 0x2));
}

static void test_stat_and_dirent_layout(void)
{
    android_stat_fields fields;
    bionic_stat stat_out;
    bionic_dirent entry;
    int64_t size = 0;
    int64_t mtime = 0;
    memset(&fields, 0, sizeof fields);
    fields.size = 1234;
    fields.mtime_sec = 99;
    fields.mode = 0100644;
    android_stat_from_fields(&stat_out, &fields);
    memcpy(&size, (const unsigned char *)&stat_out + offsetof(bionic_stat, st_size), sizeof size);
    memcpy(&mtime, (const unsigned char *)&stat_out + 88, sizeof mtime);
    CHECK(size == 1234);
    CHECK(mtime == 99);
    CHECK(stat_out.st_mode == 0100644);
    android_dirent_from_fields(&entry, 7, 4, "file.bin");
    CHECK(entry.d_ino == 7);
    CHECK(strcmp(entry.d_name, "file.bin") == 0);
    CHECK(entry.d_reclen == sizeof entry);
}

extern size_t test_logged_characters;

static void test_long_log_is_kept(void)
{
    char text[5000];
    memset(text, 'x', sizeof text - 1);
    text[sizeof text - 1] = '\0';
    test_logged_characters = 0;
    android_log_write(ANDROID_LOG_INFO, "tag", text);
    CHECK(test_logged_characters >= sizeof text - 1);
}

static void test_log_line(void)
{
    char line[64];
    CHECK(android_format_log_line(line, sizeof line, ANDROID_LOG_INFO, "tag", "msg") > 0);
    CHECK(strcmp(line, "I/tag: msg") == 0);
    CHECK(android_format_log_line(line, 4, ANDROID_LOG_INFO, "tag", "message") < 0);
}

static void test_dl_routing(void)
{
    void *unity = android_dlopen(APK "/lib/arm64/libunity.so", ANDROID_RTLD_NOW);
    void *libc = android_dlopen("libc.so", ANDROID_RTLD_LAZY);
    CHECK(unity != NULL);
    CHECK(android_dlsym(unity, "JNI_OnLoad") == (void *)(uintptr_t)0x1234);
    CHECK(android_dlsym(unity, "missing_symbol") == NULL);
    CHECK(android_dlerror() != NULL);
    CHECK(libc != NULL);
    CHECK(android_dlsym(libc, "strlen") == (void *)strlen);
    CHECK(android_dlopen("libMGD.so", ANDROID_RTLD_NOW) == NULL); /* Unity keeps whatever opens */
    CHECK(android_dlopen("libvulkan.so", ANDROID_RTLD_LAZY) == NULL);
    CHECK(android_dlerror() != NULL);
}

static int phdr_callback(const void *info, size_t size, void *data)
{
    (void)info;
    (void)size;
    (void)data;
    return 42;
}

static void test_phdr_passthrough(void)
{
    CHECK(android_dl_iterate_phdr((void *)phdr_callback, NULL) == 42);
}

int main(void)
{
    test_paths();
    test_errno_and_flags();
    test_stat_and_dirent_layout();
    test_log_line();
    test_long_log_is_kept();
    test_dl_routing();
    test_phdr_passthrough();
    if (failures == 0) {
        printf("pure host checks: all passed\n");
    }
    return failures == 0 ? 0 : 1;
}
