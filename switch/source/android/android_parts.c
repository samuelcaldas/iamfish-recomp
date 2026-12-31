#include <errno.h>
#include <stdio.h>
#include <string.h>

#include "android_parts.h"
#include "android_paths.h"
#include "android_read_cache.h"
#include "android_read_heads.h"
#include "android_read_trace.h"

int64_t android_parts_size(const char *path)
{
    const android_archive *known = android_archive_known(path);
    int64_t total = known != NULL ? known->size : android_archive_whole_size(path);
    int64_t size = 0;
    int index = 0;
    if (total >= 0) {
        return total;
    }
    total = 0;
    while (index < ANDROID_ARCHIVE_PIECES_MAX && (size = android_archive_piece_size(path, index)) >= 0) {
        total += size;
        index++;
    }
    if (index == 0) {
        errno = ENOENT;
        return -1;
    }
    return total;
}

int android_parts_open(android_parts *parts, const char *path)
{
    memset(parts, 0, sizeof *parts);
    parts->expected = -1;
    parts->archive = android_archive_open(path);
    return parts->archive != NULL ? 0 : -1;
}

void android_parts_close(android_parts *parts)
{
    parts->archive = NULL; /* the archive stays open for the next one */
}

static ssize_t read_some(android_parts *parts, char *out, size_t size)
{
    android_archive *archive = parts->archive;
    ssize_t got = 0;
    if (parts->position >= archive->size) {
        return 0;
    }
    got = android_read_cache_get(archive->number, parts->position, out, size, android_read_cache_block(parts->run),
                                 android_archive_read, archive);
    return got > 0 ? got : android_archive_read(archive, parts->position, out, size);
}

static ssize_t read_all(android_parts *parts, char *out, size_t size)
{
    size_t done = 0;
    while (done < size) {
        ssize_t got = read_some(parts, out + done, size - done);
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

static ssize_t read_head(android_parts *parts, char *out)
{
    int64_t position = parts->position;
    ssize_t got = ANDROID_READ_HEAD_SIZE;
    if (android_read_head_get(parts->archive->number, position, out)) {
        parts->position += got;
        return got;
    }
    got = read_all(parts, out, ANDROID_READ_HEAD_SIZE);
    if (got == ANDROID_READ_HEAD_SIZE) {
        android_read_head_put(parts->archive->number, position, out);
    }
    return got;
}

ssize_t android_parts_read(android_parts *parts, void *out, size_t size)
{
    android_read_trace_add(parts, parts->position, size);
    parts->run = parts->position == parts->expected ? parts->run + 1 : 0;
    parts->expected = parts->position + (int64_t)size;
    return size == ANDROID_READ_HEAD_SIZE ? read_head(parts, out) : read_all(parts, out, size);
}

int64_t android_parts_seek(android_parts *parts, int64_t offset, int whence)
{
    int64_t base = whence == SEEK_CUR ? parts->position : 0;
    base = whence == SEEK_END ? parts->archive->size : base;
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

static int has_device(const char *path)
{
    return strncmp(path, ANDROID_PARTS_DEVICE ":", sizeof ANDROID_PARTS_DEVICE) == 0;
}

/* Only in pieces, so no other reader can open it. Asks the card only about an archive that is not open yet. */
static int is_in_pieces(const char *path)
{
    const android_archive *known = android_archive_known(path);
    if (known != NULL) {
        return known->in_pieces;
    }
    return android_archive_whole_size(path) < 0 && android_archive_piece_size(path, 0) >= 0;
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
    if (is_archive(path) && !has_device(path) &&
        (android_archive_known(path) != NULL || android_archive_whole_size(path) >= 0)) {
        put_device_before(path, capacity); /* without room the file is read as it is */
    }
}

int android_locate_file(const char *path, char *out, size_t out_size)
{
    if (android_map_path(path, out, out_size) != 0) {
        return -1;
    }
    if (!is_archive(out) || !is_in_pieces(out)) {
        return 0;
    }
    return put_device_before(out, out_size);
}
