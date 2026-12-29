#include "android_system_files.h"

#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>

#include "android_config.h"
#include "iamfish_exports.h"

#define CORE_MAX_KILOHERTZ 1020000
#define CORE_CAPACITY 1024
#define CORTEX_A57 "0xd07"
#define PATH_CAPACITY 512

static int make_parents(char *path, size_t from)
{
    char *slash = strchr(path + from, '/');
    while (slash != NULL) {
        *slash = '\0';
        mkdir(path, 0777); /* an existing folder is fine; fopen reports the rest */
        *slash = '/';
        slash = strchr(slash + 1, '/');
    }
    return 0;
}

__attribute__((format(printf, 3, 4)))
static int write_file(const char *root, const char *name, const char *format, ...)
{
    char path[PATH_CAPACITY];
    FILE *file = NULL;
    va_list args;
    snprintf(path, sizeof path, "%s/system/%s", root, name);
    make_parents(path, strlen(root) + 1);
    file = fopen(path, "wb");
    if (file == NULL) {
        iamfish_log("system files: cannot write %s", path);
        return -1;
    }
    va_start(args, format);
    vfprintf(file, format, args);
    va_end(args);
    return fclose(file);
}

static int write_core(const char *root, int core)
{
    char name[128];
    int failed = 0;
    snprintf(name, sizeof name, "sys/devices/system/cpu/cpu%d/cpu_capacity", core);
    failed |= write_file(root, name, "%d\n", CORE_CAPACITY);
    snprintf(name, sizeof name, "sys/devices/system/cpu/cpu%d/cpufreq/cpuinfo_max_freq", core);
    failed |= write_file(root, name, "%d\n", CORE_MAX_KILOHERTZ);
    return failed;
}

static int write_cpuinfo(const char *root)
{
    char text[1024];
    size_t used = 0;
    int core = 0;
    for (core = 0; core < ANDROID_GAME_CORES; core++) {
        used += (size_t)snprintf(text + used, sizeof text - used,
                                 "processor\t: %d\nFeatures\t: fp asimd aes pmull sha1 sha2 crc32\n"
                                 "CPU implementer\t: 0x41\nCPU architecture: 8\nCPU variant\t: 0x1\n"
                                 "CPU part\t: " CORTEX_A57 "\nCPU revision\t: 1\n\n", core);
    }
    return write_file(root, "proc/cpuinfo", "%s", text);
}

int android_system_files_write(const char *root, unsigned long long total_bytes, unsigned long long free_bytes)
{
    int failed = write_cpuinfo(root);
    int core = 0;
    failed |= write_file(root, "proc/meminfo", "MemTotal:       %llu kB\nMemFree:        %llu kB\n",
                         total_bytes / 1024, free_bytes / 1024);
    failed |= write_file(root, "sys/devices/system/cpu/possible", "0-%d\n", ANDROID_GAME_CORES - 1);
    failed |= write_file(root, "sys/devices/system/cpu/present", "0-%d\n", ANDROID_GAME_CORES - 1);
    for (core = 0; core < ANDROID_GAME_CORES; core++) {
        failed |= write_core(root, core);
    }
    return failed == 0 ? 0 : -1;
}
