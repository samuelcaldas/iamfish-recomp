/* "parts:PATH" as a newlib device, so open, fopen, stat and lseek work on a file stored in pieces. */
#include <errno.h>
#include <string.h>
#include <sys/iosupport.h>

#include "android_parts.h"

#define READ_ONLY_MODE (S_IFREG | 0444)

static const char *inner_path(const char *path)
{
    return path + strlen(ANDROID_PARTS_DEVICE ":");
}

/* A device callback reports errors in its own reent structure. */
static int result_of(struct _reent *r, int64_t value)
{
    if (value < 0) {
        r->_errno = errno;
        return -1;
    }
    return 0;
}

static int open_parts(struct _reent *r, void *file, const char *path, int flags, int mode)
{
    (void)flags;
    (void)mode;
    return result_of(r, android_parts_open(file, inner_path(path)));
}

static int close_parts(struct _reent *r, void *file)
{
    (void)r;
    android_parts_close(file);
    return 0;
}

static ssize_t read_parts(struct _reent *r, void *file, char *out, size_t size)
{
    ssize_t got = android_parts_read(file, out, size);
    result_of(r, got);
    return got;
}

static off_t seek_parts(struct _reent *r, void *file, off_t offset, int whence)
{
    int64_t position = android_parts_seek(file, offset, whence);
    result_of(r, position);
    return (off_t)position;
}

static void describe(struct stat *out, int64_t size)
{
    memset(out, 0, sizeof *out);
    out->st_mode = READ_ONLY_MODE;
    out->st_nlink = 1;
    out->st_size = (off_t)size;
}

static int fstat_parts(struct _reent *r, void *file, struct stat *out)
{
    (void)r;
    describe(out, ((const android_parts *)file)->archive->size);
    return 0;
}

static int stat_parts(struct _reent *r, const char *path, struct stat *out)
{
    int64_t size = android_parts_size(inner_path(path));
    describe(out, size);
    return result_of(r, size);
}

void android_parts_install(void)
{
    static const devoptab_t device = {
        .name = ANDROID_PARTS_DEVICE, .structSize = sizeof(android_parts), .open_r = open_parts,
        .close_r = close_parts, .read_r = read_parts, .seek_r = seek_parts, .fstat_r = fstat_parts,
        .stat_r = stat_parts, .lstat_r = stat_parts};
    if (FindDevice(ANDROID_PARTS_DEVICE ":") < 0) {
        AddDevice(&device);
    }
}
