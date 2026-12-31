#include "android_archive.h"

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "android_read_meter.h"

static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;
static android_archive g_archives[ANDROID_ARCHIVES_MAX];
static int g_count = 0;

static int piece_name(char *out, const char *path, int index)
{
    int written = snprintf(out, ANDROID_ARCHIVE_PATH_MAX, "%s.part%03d", path, index);
    return written > 0 && written < ANDROID_ARCHIVE_PATH_MAX ? 0 : -1;
}

int64_t android_archive_whole_size(const char *path)
{
    struct stat info;
    return stat(path, &info) == 0 ? (int64_t)info.st_size : -1;
}

int64_t android_archive_piece_size(const char *path, int index)
{
    char name[ANDROID_ARCHIVE_PATH_MAX];
    return piece_name(name, path, index) == 0 ? android_archive_whole_size(name) : -1;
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

static int add_file(android_archive *archive, const char *name, int64_t size)
{
    int file = open(name, O_RDONLY);
    if (file < 0) {
        return -1;
    }
    archive->files[archive->count++] = file;
    archive->size += size;
    return 0;
}

/* A short piece in the middle means a copy that did not finish: every later offset would be wrong. */
static int add_piece(android_archive *archive, int64_t size)
{
    char name[ANDROID_ARCHIVE_PATH_MAX];
    if (archive->count == 0) {
        archive->piece_size = size;
    }
    if (size == 0 || size > archive->piece_size || archive->size != archive->piece_size * archive->count) {
        errno = EIO;
        return -1;
    }
    piece_name(name, archive->path, archive->count);
    return add_file(archive, name, size);
}

static int add_pieces(android_archive *archive)
{
    int64_t size = 0;
    archive->in_pieces = 1;
    while (archive->count < ANDROID_ARCHIVE_PIECES_MAX &&
           (size = android_archive_piece_size(archive->path, archive->count)) >= 0) {
        if (add_piece(archive, size) != 0) {
            return -1;
        }
    }
    if (archive->count == 0) {
        errno = ENOENT;
        return -1;
    }
    return 0;
}

static int add_files(android_archive *archive)
{
    int64_t size = android_archive_whole_size(archive->path);
    if (size < 0) {
        return add_pieces(archive);
    }
    archive->piece_size = size > 0 ? size : 1;
    return add_file(archive, archive->path, size);
}

static void close_files(android_archive *archive)
{
    int saved = errno;
    while (archive->count > 0) {
        close(archive->files[--archive->count]);
    }
    errno = saved;
}

/* Both need the lock. */
static android_archive *find(const char *path)
{
    for (int i = 0; i < g_count; i++) {
        if (strcmp(g_archives[i].path, path) == 0) {
            return &g_archives[i];
        }
    }
    return NULL;
}

static android_archive *add(const char *path)
{
    android_archive *archive = &g_archives[g_count];
    if (g_count == ANDROID_ARCHIVES_MAX || strlen(path) >= sizeof archive->path) {
        errno = g_count == ANDROID_ARCHIVES_MAX ? EMFILE : ENAMETOOLONG;
        return NULL;
    }
    memset(archive, 0, sizeof *archive);
    strcpy(archive->path, path);
    if (add_files(archive) != 0) {
        close_files(archive);
        return NULL;
    }
    archive->number = archive_number(path, archive->size);
    pthread_mutex_init(&archive->lock, NULL);
    g_count++;
    return archive;
}

android_archive *android_archive_open(const char *path)
{
    android_archive *archive = NULL;
    pthread_mutex_lock(&g_lock);
    archive = find(path);
    archive = archive != NULL ? archive : add(path);
    pthread_mutex_unlock(&g_lock);
    return archive;
}

const android_archive *android_archive_known(const char *path)
{
    const android_archive *archive = NULL;
    pthread_mutex_lock(&g_lock);
    archive = find(path);
    pthread_mutex_unlock(&g_lock);
    return archive;
}

ssize_t android_archive_read(void *context, int64_t position, char *out, size_t size)
{
    android_archive *archive = context;
    int64_t offset = position % archive->piece_size;
    int64_t left = archive->piece_size - offset;
    int file = -1;
    ssize_t got = -1;
    if (position >= archive->size) {
        return 0;
    }
    file = archive->files[position / archive->piece_size];
    size = (int64_t)size > left ? (size_t)left : size;
    pthread_mutex_lock(&archive->lock);
    if (lseek(file, (off_t)offset, SEEK_SET) >= 0) {
        got = read(file, out, size);
    }
    pthread_mutex_unlock(&archive->lock);
    android_read_meter_card(got > 0 ? (size_t)got : 0);
    return got;
}

void android_archives_forget(void)
{
    pthread_mutex_lock(&g_lock);
    while (g_count > 0) {
        close_files(&g_archives[--g_count]);
    }
    pthread_mutex_unlock(&g_lock);
}
