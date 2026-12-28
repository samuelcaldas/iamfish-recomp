/* Maps Android file paths that Unity uses onto the folders of the SD card. */
#ifndef IAMFISH_ANDROID_PATHS_H
#define IAMFISH_ANDROID_PATHS_H

#include <stddef.h>

/* Writes the mapped path to out. Returns 0, or -1 when path is NULL or does not fit. */
int android_map_path(const char *path, char *out, size_t out_size);

/* Writes the folder that replaces an Android directory: saves, cache, lib, assets, ... */
int android_map_directory(const char *android_dir, char *out, size_t out_size);

#endif /* IAMFISH_ANDROID_PATHS_H */
