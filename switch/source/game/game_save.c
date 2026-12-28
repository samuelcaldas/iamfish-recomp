/* Atomic save commit and recovery over an injected filesystem. */
#include "game_save.h"
#include <stdio.h>
#include <string.h>

static int is_name_char(char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-';
}

int game_save_validate_name(const char *name) {
    size_t length;
    if (name == NULL || name[0] == '.') {
        return -1;
    }
    length = strlen(name);
    if (length == 0 || length > GAME_SAVE_NAME_MAX || strstr(name, "..") != NULL) {
        return -1;
    }
    for (size_t i = 0; i < length; i++) {
        if (!is_name_char(name[i])) {
            return -1;
        }
    }
    return 0;
}

int game_save_build_path(const char *root, const char *name, const char *suffix, char *out, size_t capacity) {
    int written;
    if (root == NULL || name == NULL || suffix == NULL || out == NULL) {
        return -1;
    }
    written = snprintf(out, capacity, "%s/saves/%s%s", root, name, suffix);
    if (written < 0 || (size_t)written >= capacity) {
        return -1;
    }
    return 0;
}

/* One path per role of the commit: the save, its temporary file and its backup. */
typedef struct {
    char final_path[GAME_SAVE_PATH_MAX];
    char temp_path[GAME_SAVE_PATH_MAX];
    char backup_path[GAME_SAVE_PATH_MAX];
} SavePaths;

static int resolve_paths(const char *root, const char *name, SavePaths *paths) {
    if (game_save_validate_name(name) != 0) {
        return -1;
    }
    if (game_save_build_path(root, name, "", paths->final_path, sizeof(paths->final_path)) != 0 ||
        game_save_build_path(root, name, ".tmp", paths->temp_path, sizeof(paths->temp_path)) != 0 ||
        game_save_build_path(root, name, ".bak", paths->backup_path, sizeof(paths->backup_path)) != 0) {
        return -1;
    }
    return 0;
}

static int ensure_saves_dir(const GameSaveFs *fs, const char *root) {
    char dir[GAME_SAVE_PATH_MAX];
    if (snprintf(dir, sizeof(dir), "%s/saves", root) >= (int)sizeof(dir)) {
        return -1;
    }
    return fs->make_dir(root) == 0 && fs->make_dir(dir) == 0 ? 0 : -1;
}

/* Puts the backup back in place after a failed commit. Failure here leaves the backup for load to recover. */
static void restore_backup(const GameSaveFs *fs, const SavePaths *paths) {
    if (fs->file_exists(paths->backup_path)) {
        fs->rename_file(paths->backup_path, paths->final_path);
    }
}

/* A backup next to a final file is stale: the final file was published after the backup was made. */
static int move_old_save_aside(const GameSaveFs *fs, const SavePaths *paths) {
    if (fs->file_exists(paths->backup_path) && fs->remove_file(paths->backup_path) != 0) {
        return -1;
    }
    if (!fs->file_exists(paths->final_path)) {
        return 0;
    }
    return fs->rename_file(paths->final_path, paths->backup_path);
}

static int publish_temp(const GameSaveFs *fs, const SavePaths *paths) {
    if (fs->rename_file(paths->temp_path, paths->final_path) == 0) {
        return 0;
    }
    restore_backup(fs, paths);
    fs->remove_file(paths->temp_path);
    return -1;
}

int game_save_commit(const GameSaveFs *fs, const char *root, const char *name, const void *data, size_t length) {
    SavePaths paths;
    if (fs == NULL || resolve_paths(root, name, &paths) != 0 || ensure_saves_dir(fs, root) != 0) {
        return -1;
    }
    if (fs->write_file(paths.temp_path, data, length) != 0) {
        fs->remove_file(paths.temp_path);
        return -1;
    }
    if (move_old_save_aside(fs, &paths) != 0) {
        fs->remove_file(paths.temp_path);
        return -1;
    }
    if (publish_temp(fs, &paths) != 0) {
        return -1;
    }
    if (fs->file_exists(paths.backup_path)) {
        fs->remove_file(paths.backup_path);
    }
    return 0;
}

/* A backup without a final file means a commit stopped between its two renames. */
static void recover_backup(const GameSaveFs *fs, const SavePaths *paths) {
    if (!fs->file_exists(paths->final_path) && fs->file_exists(paths->backup_path)) {
        fs->rename_file(paths->backup_path, paths->final_path);
    }
}

long game_save_load(const GameSaveFs *fs, const char *root, const char *name, void *buffer, size_t capacity) {
    SavePaths paths;
    if (fs == NULL || buffer == NULL || resolve_paths(root, name, &paths) != 0) {
        return -1;
    }
    recover_backup(fs, &paths);
    if (!fs->file_exists(paths.final_path)) {
        return -1;
    }
    return fs->read_file(paths.final_path, buffer, capacity);
}

static int remove_if_present(const GameSaveFs *fs, const char *path) {
    if (!fs->file_exists(path)) {
        return 0;
    }
    return fs->remove_file(path) == 0 ? 0 : -1;
}

/* Deletes the save and any leftovers of an interrupted commit. Missing files are not an error. */
int game_save_remove(const GameSaveFs *fs, const char *root, const char *name) {
    SavePaths paths;
    if (fs == NULL || resolve_paths(root, name, &paths) != 0) {
        return -1;
    }
    if (remove_if_present(fs, paths.final_path) != 0) {
        return -1;
    }
    if (remove_if_present(fs, paths.backup_path) != 0) {
        return -1;
    }
    return remove_if_present(fs, paths.temp_path);
}

int game_save_exists(const GameSaveFs *fs, const char *root, const char *name) {
    SavePaths paths;
    if (fs == NULL || resolve_paths(root, name, &paths) != 0) {
        return -1;
    }
    return (fs->file_exists(paths.final_path) || fs->file_exists(paths.backup_path)) ? 1 : 0;
}
