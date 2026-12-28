#define _POSIX_C_SOURCE 200809L
/* stdio filesystem for game_save: used by the host tests and by Horizon (sdmc: is a stdio device). */
#include "game_save.h"
#include <errno.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>

static int stdio_file_exists(const char *path) {
    struct stat info;
    return stat(path, &info) == 0 && S_ISREG(info.st_mode);
}

static int stdio_make_dir(const char *path) {
    if (mkdir(path, 0777) == 0 || errno == EEXIST) {
        return 0;
    }
    return -1;
}

static int stdio_write_file(const char *path, const void *data, size_t length) {
    FILE *file = fopen(path, "wb");
    size_t written;
    int flushed;
    if (file == NULL) {
        return -1;
    }
    written = fwrite(data, 1, length, file);
    flushed = fflush(file);
#if !defined(__SWITCH__)
    if (flushed == 0 && fsync(fileno(file)) != 0) {
        flushed = -1;
    }
#endif
    if (fclose(file) != 0 || written != length || flushed != 0) {
        return -1;
    }
    return 0;
}

static long stdio_read_file(const char *path, void *buffer, size_t capacity) {
    FILE *file = fopen(path, "rb");
    size_t got;
    int extra;
    if (file == NULL) {
        return -1;
    }
    got = fread(buffer, 1, capacity, file);
    extra = fgetc(file);
    fclose(file);
    if (extra != EOF) {
        return -1;
    }
    return (long)got;
}

/* POSIX rename replaces an existing target, so refuse it here to match the Horizon behaviour the commit assumes. */
static int stdio_rename_file(const char *from, const char *to) {
    if (stdio_file_exists(to)) {
        return -1;
    }
    return rename(from, to);
}

static int stdio_remove_file(const char *path) {
    return remove(path);
}

const GameSaveFs *game_save_stdio_fs(void) {
    static const GameSaveFs fs = {
        stdio_file_exists,
        stdio_make_dir,
        stdio_write_file,
        stdio_read_file,
        stdio_rename_file,
        stdio_remove_file,
    };
    return &fs;
}
