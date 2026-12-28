/*
 * Atomic save files under IAMFISH_DATA_ROOT/saves. The commit writes a temporary file,
 * moves the old file aside, renames the temporary file into place and drops the backup.
 * Load recovers a backup left by an interrupted commit. The filesystem is injected so the
 * logic runs on the host with a rename that refuses to overwrite.
 */
#ifndef IAMFISH_GAME_SAVE_H
#define IAMFISH_GAME_SAVE_H

#include <stddef.h>

typedef struct {
    int (*file_exists)(const char *path);
    int (*make_dir)(const char *path);                       /* 0 when the directory exists afterwards */
    int (*write_file)(const char *path, const void *data, size_t length); /* writes, flushes, closes */
    long (*read_file)(const char *path, void *buffer, size_t capacity);   /* bytes, or -1 if too large */
    int (*rename_file)(const char *from, const char *to);    /* must not replace an existing target */
    int (*remove_file)(const char *path);
} GameSaveFs;

#define GAME_SAVE_NAME_MAX 48
#define GAME_SAVE_PATH_MAX 256

/* Returns 0 for a safe file name: [A-Za-z0-9._-], no leading dot, no "..". */
int game_save_validate_name(const char *name);

/* Writes root/saves/name into out. Returns 0, or -1 when the path would not fit. */
int game_save_build_path(const char *root, const char *name, const char *suffix, char *out, size_t capacity);

/* Commits data as the save called name. Returns 0 on success; the old save survives any failure. */
int game_save_commit(const GameSaveFs *fs, const char *root, const char *name, const void *data, size_t length);

/* Loads the save into buffer. Returns the byte count, or -1 when missing, unreadable or too large. */
long game_save_load(const GameSaveFs *fs, const char *root, const char *name, void *buffer, size_t capacity);

/* Returns 1 when a save (or a recoverable backup) exists, 0 otherwise, -1 for an invalid name. */
int game_save_exists(const GameSaveFs *fs, const char *root, const char *name);
int game_save_remove(const GameSaveFs *fs, const char *root, const char *name);

/* The stdio implementation used on the host and on Horizon (sdmc: is mounted as a stdio device). */
const GameSaveFs *game_save_stdio_fs(void);

#endif /* IAMFISH_GAME_SAVE_H */
