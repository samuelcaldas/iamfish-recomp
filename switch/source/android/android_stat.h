/* Builds bionic stat and dirent structs from plain fields, so the translation is host-testable. */
#ifndef IAMFISH_ANDROID_STAT_H
#define IAMFISH_ANDROID_STAT_H

#include <stdint.h>

#include "android_bionic.h"

typedef struct {
    uint64_t dev;
    uint64_t ino;
    uint32_t mode;
    uint32_t nlink;
    uint32_t uid;
    uint32_t gid;
    uint64_t rdev;
    int64_t size;
    int32_t blksize;
    int64_t blocks;
    int64_t atime_sec;
    int64_t atime_nsec;
    int64_t mtime_sec;
    int64_t mtime_nsec;
    int64_t ctime_sec;
    int64_t ctime_nsec;
} android_stat_fields;

void android_stat_from_fields(bionic_stat *destination, const android_stat_fields *source);
void android_dirent_from_fields(bionic_dirent *destination, uint64_t ino, uint8_t type, const char *name);

#endif /* IAMFISH_ANDROID_STAT_H */
