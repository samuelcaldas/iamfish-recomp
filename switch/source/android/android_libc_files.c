/* File and path functions. Android paths are mapped to the SD card folders before the call,
 * and newlib's errno, flags and stat fields are translated back to bionic values. */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include <dirent.h>
#include <utime.h>

#include "android_errno.h"
#include "android_libc.h"
#include "android_parts.h"
#include "android_read_meter.h"
#include "android_pthread.h"
#include "android_stat.h"

#define PATH_CAPACITY 512
#define BIONIC_O_CREAT 0x40
#define OPENS_FOR_WRITING (0x3 | BIONIC_O_CREAT) /* the two write modes, or a new file */
#define BIONIC_F_GETFL 3
#define BIONIC_F_SETFL 4

static bionic_dirent last_entry;

static int fail_with_errno(void)
{
    *android_errno_slot() = android_errno_from_newlib(errno);
    return -1;
}

static int map_or_fail(const char *path, char *out)
{
    if (android_locate_file(path, out, PATH_CAPACITY) != 0) {
        *android_errno_slot() = 36; /* ENAMETOOLONG */
        return -1;
    }
    return 0;
}

static void from_newlib_stat(bionic_stat *out, const struct stat *source)
{
    android_stat_fields fields;
    memset(&fields, 0, sizeof fields);
    fields.dev = source->st_dev;
    fields.ino = source->st_ino;
    fields.mode = source->st_mode;
    fields.nlink = source->st_nlink;
    fields.uid = source->st_uid;
    fields.gid = source->st_gid;
    fields.rdev = source->st_rdev;
    fields.size = source->st_size;
    fields.blksize = (int32_t)source->st_blksize;
    fields.blocks = source->st_blocks;
    fields.atime_sec = source->st_atime;
    fields.mtime_sec = source->st_mtime;
    fields.ctime_sec = source->st_ctime;
    android_stat_from_fields(out, &fields);
}

int android_open(const char *path, int flags, ...)
{
    char mapped[PATH_CAPACITY];
    int mode = 0;
    int fd = -1;
    uint64_t begun = android_read_meter_begin();
    va_list args;
    if (map_or_fail(path, mapped) != 0) {
        return -1;
    }
    if ((flags & OPENS_FOR_WRITING) == 0) {
        android_read_ahead_path(mapped, sizeof mapped);
    }
    if (flags & BIONIC_O_CREAT) {
        va_start(args, flags);
        mode = va_arg(args, int);
        va_end(args);
    }
    fd = open(mapped, android_open_flags_to_newlib(flags), mode);
    android_read_meter_open(begun);
    return fd < 0 ? fail_with_errno() : fd;
}

void *android_fopen(const char *path, const char *mode)
{
    char mapped[PATH_CAPACITY];
    void *file = NULL;
    uint64_t begun = android_read_meter_begin();
    if (map_or_fail(path, mapped) != 0) {
        return NULL;
    }
    if (mode[0] == 'r' && strchr(mode, '+') == NULL) {
        android_read_ahead_path(mapped, sizeof mapped);
    }
    file = fopen(mapped, mode);
    android_read_meter_open(begun);
    if (file == NULL) {
        fail_with_errno();
    }
    return file;
}

int android_stat(const char *path, bionic_stat *out)
{
    char mapped[PATH_CAPACITY];
    struct stat source;
    if (map_or_fail(path, mapped) != 0) {
        return -1;
    }
    if (stat(mapped, &source) != 0) {
        return fail_with_errno();
    }
    from_newlib_stat(out, &source);
    return 0;
}

int android_lstat(const char *path, bionic_stat *out)
{
    char mapped[PATH_CAPACITY];
    struct stat source;
    if (map_or_fail(path, mapped) != 0) {
        return -1;
    }
    if (lstat(mapped, &source) != 0) {
        return fail_with_errno();
    }
    from_newlib_stat(out, &source);
    return 0;
}

int android_fstat(int fd, bionic_stat *out)
{
    struct stat source;
    if (fstat(fd, &source) != 0) {
        return fail_with_errno();
    }
    from_newlib_stat(out, &source);
    return 0;
}

void *android_opendir(const char *path)
{
    char mapped[PATH_CAPACITY];
    DIR *dir = NULL;
    if (map_or_fail(path, mapped) != 0) {
        return NULL;
    }
    dir = opendir(mapped);
    if (dir == NULL) {
        fail_with_errno();
    }
    return dir;
}

bionic_dirent *android_readdir(void *dir)
{
    struct dirent *entry = readdir((DIR *)dir);
    if (entry == NULL) {
        return NULL;
    }
    android_dirent_from_fields(&last_entry, (uint64_t)entry->d_ino, 0, entry->d_name);
    return &last_entry;
}

int android_mkdir(const char *path, unsigned int mode)
{
    char mapped[PATH_CAPACITY];
    if (map_or_fail(path, mapped) != 0) {
        return -1;
    }
    return mkdir(mapped, (mode_t)mode) != 0 ? fail_with_errno() : 0;
}

int android_rmdir(const char *path)
{
    char mapped[PATH_CAPACITY];
    if (map_or_fail(path, mapped) != 0) {
        return -1;
    }
    return rmdir(mapped) != 0 ? fail_with_errno() : 0;
}

int android_unlink(const char *path)
{
    char mapped[PATH_CAPACITY];
    if (map_or_fail(path, mapped) != 0) {
        return -1;
    }
    return unlink(mapped) != 0 ? fail_with_errno() : 0;
}

int android_remove(const char *path)
{
    char mapped[PATH_CAPACITY];
    if (map_or_fail(path, mapped) != 0) {
        return -1;
    }
    return remove(mapped) != 0 ? fail_with_errno() : 0;
}

int android_rename(const char *from, const char *to)
{
    char mapped_from[PATH_CAPACITY];
    char mapped_to[PATH_CAPACITY];
    if (map_or_fail(from, mapped_from) != 0 || map_or_fail(to, mapped_to) != 0) {
        return -1;
    }
    return rename(mapped_from, mapped_to) != 0 ? fail_with_errno() : 0;
}

int android_access(const char *path, int mode)
{
    char mapped[PATH_CAPACITY];
    if (map_or_fail(path, mapped) != 0) {
        return -1;
    }
    return access(mapped, mode) != 0 ? fail_with_errno() : 0;
}

int android_chmod(const char *path, unsigned int mode)
{
    char mapped[PATH_CAPACITY];
    if (map_or_fail(path, mapped) != 0) {
        return -1;
    }
    return chmod(mapped, (mode_t)mode) != 0 ? fail_with_errno() : 0;
}

int android_truncate(const char *path, int64_t length)
{
    char mapped[PATH_CAPACITY];
    if (map_or_fail(path, mapped) != 0) {
        return -1;
    }
    return truncate(mapped, (off_t)length) != 0 ? fail_with_errno() : 0;
}

int android_utime(const char *path, const void *times)
{
    char mapped[PATH_CAPACITY];
    if (map_or_fail(path, mapped) != 0) {
        return -1;
    }
    return utime(mapped, (const struct utimbuf *)times) != 0 ? fail_with_errno() : 0;
}

char *android_realpath(const char *path, char *resolved)
{
    char mapped[PATH_CAPACITY];
    char *result = NULL;
    if (map_or_fail(path, mapped) != 0) {
        return NULL;
    }
    result = realpath(mapped, resolved);
    if (result == NULL) {
        fail_with_errno();
    }
    return result;
}

int android_statfs(const char *path, void *out)
{
    (void)path;
    (void)out;
    *android_errno_slot() = 38; /* ENOSYS: no filesystem statistics on Switch */
    return -1;
}

int64_t android_lseek64(int fd, int64_t offset, int whence)
{
    off_t position = lseek(fd, (off_t)offset, whence);
    if (position < 0) {
        fail_with_errno();
        return -1;
    }
    return (int64_t)position;
}

static int translate_fcntl_result(int command, int value)
{
    if (command == BIONIC_F_GETFL) {
        return android_open_flags_from_newlib(value);
    }
    return value;
}

int android_fcntl(int fd, int command, ...)
{
    int argument = 0;
    int result = 0;
    va_list args;
    va_start(args, command);
    argument = va_arg(args, int);
    va_end(args);
    if (command == BIONIC_F_SETFL) {
        argument = android_open_flags_to_newlib(argument);
    }
    result = fcntl(fd, command, argument);
    if (result < 0) {
        return fail_with_errno();
    }
    return translate_fcntl_result(command, result);
}
