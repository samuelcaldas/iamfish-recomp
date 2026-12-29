#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "android_parts.h"
#include "android_paths.h"

#define PATH_CAPACITY 640

static int piece_name(char *out, const char *path, int index)
{
    int written = snprintf(out, PATH_CAPACITY, "%s.part%03d", path, index);
    return written > 0 && written < PATH_CAPACITY ? 0 : -1;
}

/* Size of one piece, or -1 when it does not exist. */
static int64_t piece_size(const char *path, int index)
{
    char name[PATH_CAPACITY];
    struct stat info;
    if (piece_name(name, path, index) != 0 || stat(name, &info) != 0) {
        return -1;
    }
    return (int64_t)info.st_size;
}

int64_t android_parts_size(const char *path)
{
    int64_t total = 0;
    int64_t size = 0;
    int index = 0;
    while (index < ANDROID_PARTS_MAX && (size = piece_size(path, index)) >= 0) {
        total += size;
        index++;
    }
    if (index == 0) {
        errno = ENOENT;
        return -1;
    }
    return total;
}

/* A short piece in the middle means a copy that did not finish: every later offset would be wrong. */
static int add_piece(android_parts *parts, const char *path, int64_t size)
{
    char name[PATH_CAPACITY];
    if (parts->count == 0) {
        parts->piece_size = size;
    }
    if (size == 0 || size > parts->piece_size || parts->size != parts->piece_size * parts->count) {
        errno = EIO;
        return -1;
    }
    piece_name(name, path, parts->count);
    parts->files[parts->count] = open(name, O_RDONLY);
    if (parts->files[parts->count] < 0) {
        return -1;
    }
    parts->count++;
    parts->size += size;
    return 0;
}

int android_parts_open(android_parts *parts, const char *path)
{
    int64_t size = 0;
    memset(parts, 0, sizeof *parts);
    while (parts->count < ANDROID_PARTS_MAX && (size = piece_size(path, parts->count)) >= 0) {
        if (add_piece(parts, path, size) != 0) {
            android_parts_close(parts);
            return -1;
        }
    }
    if (parts->count == 0) {
        errno = ENOENT;
        return -1;
    }
    return 0;
}

void android_parts_close(android_parts *parts)
{
    int saved = errno;
    while (parts->count > 0) {
        close(parts->files[--parts->count]);
    }
    errno = saved;
}

/* Reads inside the piece that holds the position. Returns 0 at the end of the file. */
static ssize_t read_piece(android_parts *parts, char *out, size_t size)
{
    int index = (int)(parts->position / parts->piece_size);
    int64_t offset = parts->position % parts->piece_size;
    int64_t left = parts->piece_size - offset;
    ssize_t got = 0;
    if (parts->position >= parts->size) {
        return 0;
    }
    if ((int64_t)size > left) {
        size = (size_t)left;
    }
    if (lseek(parts->files[index], (off_t)offset, SEEK_SET) < 0) {
        return -1;
    }
    got = read(parts->files[index], out, size);
    parts->position += got > 0 ? got : 0;
    return got;
}

ssize_t android_parts_read(android_parts *parts, void *out, size_t size)
{
    size_t done = 0;
    while (done < size) {
        ssize_t got = read_piece(parts, (char *)out + done, size - done);
        if (got < 0) {
            return done > 0 ? (ssize_t)done : -1;
        }
        if (got == 0) {
            break;
        }
        done += (size_t)got;
    }
    return (ssize_t)done;
}

int64_t android_parts_seek(android_parts *parts, int64_t offset, int whence)
{
    int64_t base = whence == SEEK_CUR ? parts->position : 0;
    base = whence == SEEK_END ? parts->size : base;
    if (base + offset < 0) {
        errno = EINVAL;
        return -1;
    }
    parts->position = base + offset;
    return parts->position;
}

static int is_archive(const char *path)
{
    size_t length = strlen(path);
    return length > 4 && (strcmp(path + length - 4, ".obb") == 0 || strcmp(path + length - 4, ".apk") == 0);
}

int android_locate_file(const char *path, char *out, size_t out_size)
{
    static const char PREFIX[] = ANDROID_PARTS_DEVICE ":";
    struct stat info;
    size_t length = 0;
    if (android_map_path(path, out, out_size) != 0) {
        return -1;
    }
    if (!is_archive(out) || stat(out, &info) == 0 || piece_size(out, 0) < 0) {
        return 0;
    }
    length = strlen(out);
    if (length + sizeof PREFIX > out_size) {
        return -1;
    }
    memmove(out + sizeof PREFIX - 1, out, length + 1);
    memcpy(out, PREFIX, sizeof PREFIX - 1);
    return 0;
}
