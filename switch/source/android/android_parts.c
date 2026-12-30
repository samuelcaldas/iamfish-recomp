#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "android_parts.h"
#include "android_paths.h"
#include "android_read_cache.h"
#include "android_read_meter.h"
#include "android_read_trace.h"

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

static int64_t whole_size(const char *path)
{
    struct stat info;
    return stat(path, &info) == 0 ? (int64_t)info.st_size : -1;
}

int64_t android_parts_size(const char *path)
{
    int64_t total = whole_size(path);
    int64_t size = 0;
    int index = 0;
    if (total >= 0) {
        return total;
    }
    total = 0;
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

/* The size is part of it, so that a new version of a file does not get the blocks of the old one. */
static uint64_t archive_number(const char *path, int64_t size)
{
    uint64_t number = 14695981039346656037u ^ (uint64_t)size;
    while (*path != '\0') {
        number = (number ^ (unsigned char)*path++) * 1099511628211u;
    }
    return number;
}

static int open_whole(android_parts *parts, const char *path, int64_t size)
{
    parts->files[0] = open(path, O_RDONLY);
    if (parts->files[0] < 0) {
        return -1;
    }
    parts->count = 1;
    parts->size = size;
    parts->piece_size = size > 0 ? size : 1;
    parts->archive = archive_number(path, size);
    return 0;
}

int android_parts_open(android_parts *parts, const char *path)
{
    int64_t size = whole_size(path);
    memset(parts, 0, sizeof *parts);
    parts->expected = -1;
    if (size >= 0) {
        return open_whole(parts, path, size);
    }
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
    parts->archive = archive_number(path, parts->size);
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
static ssize_t read_piece(void *context, int64_t position, char *out, size_t size)
{
    android_parts *parts = context;
    int index = (int)(position / parts->piece_size);
    int64_t offset = position % parts->piece_size;
    int64_t left = parts->piece_size - offset;
    ssize_t got = 0;
    if (position >= parts->size) {
        return 0;
    }
    if ((int64_t)size > left) {
        size = (size_t)left;
    }
    if (lseek(parts->files[index], (off_t)offset, SEEK_SET) < 0) {
        return -1;
    }
    got = read(parts->files[index], out, size);
    android_read_meter_card(got > 0 ? (size_t)got : 0);
    return got;
}

static ssize_t read_some(android_parts *parts, char *out, size_t size)
{
    ssize_t got = 0;
    if (parts->position >= parts->size) {
        return 0;
    }
    got = android_read_cache_get(parts->archive, parts->position, out, size, android_read_cache_block(parts->run),
                                 read_piece, parts);
    return got > 0 ? got : read_piece(parts, parts->position, out, size);
}

ssize_t android_parts_read(android_parts *parts, void *out, size_t size)
{
    size_t done = 0;
    android_read_trace_add(parts, parts->position, size);
    parts->run = parts->position == parts->expected ? parts->run + 1 : 0;
    parts->expected = parts->position + (int64_t)size;
    while (done < size) {
        ssize_t got = read_some(parts, (char *)out + done, size - done);
        if (got < 0) {
            return done > 0 ? (ssize_t)done : -1;
        }
        if (got == 0) {
            break;
        }
        done += (size_t)got;
        parts->position += got;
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

static int put_device_before(char *path, size_t capacity)
{
    static const char PREFIX[] = ANDROID_PARTS_DEVICE ":";
    size_t length = strlen(path);
    if (length + sizeof PREFIX > capacity) {
        return -1;
    }
    memmove(path + sizeof PREFIX - 1, path, length + 1);
    memcpy(path, PREFIX, sizeof PREFIX - 1);
    return 0;
}

void android_read_ahead_path(char *path, size_t capacity)
{
    if (is_archive(path) && whole_size(path) >= 0) {
        put_device_before(path, capacity); /* without room the file is read as it is */
    }
}

int android_locate_file(const char *path, char *out, size_t out_size)
{
    if (android_map_path(path, out, out_size) != 0) {
        return -1;
    }
    if (!is_archive(out) || whole_size(out) >= 0 || piece_size(out, 0) < 0) {
        return 0;
    }
    return put_device_before(out, out_size);
}
