#include <string.h>

#include "android_stat.h"

void android_stat_from_fields(bionic_stat *destination, const android_stat_fields *source)
{
    memset(destination, 0, sizeof *destination);
    destination->st_dev = source->dev;
    destination->st_ino = source->ino;
    destination->st_mode = source->mode;
    destination->st_nlink = source->nlink;
    destination->st_uid = source->uid;
    destination->st_gid = source->gid;
    destination->st_rdev = source->rdev;
    destination->st_size = source->size;
    destination->st_blksize = source->blksize;
    destination->st_blocks = source->blocks;
    destination->st_atim_sec = source->atime_sec;
    destination->st_atim_nsec = source->atime_nsec;
    destination->st_mtim_sec = source->mtime_sec;
    destination->st_mtim_nsec = source->mtime_nsec;
    destination->st_ctim_sec = source->ctime_sec;
    destination->st_ctim_nsec = source->ctime_nsec;
}

void android_dirent_from_fields(bionic_dirent *destination, uint64_t ino, uint8_t type, const char *name)
{
    memset(destination, 0, sizeof *destination);
    destination->d_ino = ino;
    destination->d_off = 0;
    destination->d_reclen = sizeof *destination;
    destination->d_type = type;
    strncpy(destination->d_name, name, sizeof destination->d_name - 1);
}
