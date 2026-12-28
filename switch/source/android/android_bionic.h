/* Bionic (Android libc) data layouts for AArch64. Unity's libraries read and write these
 * structs directly, so the sizes below are part of the ABI. Checked by static asserts. */
#ifndef IAMFISH_ANDROID_BIONIC_H
#define IAMFISH_ANDROID_BIONIC_H

#include <stddef.h>
#include <stdint.h>

typedef struct {
    uint64_t st_dev;
    uint64_t st_ino;
    uint32_t st_mode;
    uint32_t st_nlink;
    uint32_t st_uid;
    uint32_t st_gid;
    uint64_t st_rdev;
    uint64_t __pad1;
    int64_t st_size;
    int32_t st_blksize;
    int32_t __pad2;
    int64_t st_blocks;
    int64_t st_atim_sec;
    int64_t st_atim_nsec;
    int64_t st_mtim_sec;
    int64_t st_mtim_nsec;
    int64_t st_ctim_sec;
    int64_t st_ctim_nsec;
    uint32_t __unused4;
    uint32_t __unused5;
} bionic_stat;

typedef struct {
    uint64_t d_ino;
    int64_t d_off;
    uint16_t d_reclen;
    uint8_t d_type;
    char d_name[256];
} bionic_dirent;

/* pthread objects are caller-owned storage; only the first bytes are used by the layer. */
typedef struct {
    uint32_t state;
    uint32_t type;
    uint64_t owner;
    uint32_t depth;
    uint32_t reserved[5];
} bionic_pthread_mutex;

typedef struct {
    uint32_t state;
    uint32_t clock_id;
    uint32_t reserved[10];
} bionic_pthread_cond;

typedef struct {
    uint32_t flags;
    uint32_t reserved0;
    void *stack_base;
    size_t stack_size;
    size_t guard_size;
    int32_t sched_policy;
    int32_t sched_priority;
    char reserved[16];
} bionic_pthread_attr;

/* Android's FILE is about 152 bytes on LP64. libunity only computes addresses of
 * __sF[0..2] with this stride; the layer never reads the fields. Unverified, see docs. */
#define BIONIC_FILE_SIZE 152

_Static_assert(sizeof(bionic_stat) == 128, "bionic struct stat is 128 bytes on AArch64");
_Static_assert(offsetof(bionic_stat, st_size) == 48, "st_size offset");
_Static_assert(offsetof(bionic_stat, st_mtim_sec) == 88, "st_mtim offset");
_Static_assert(sizeof(bionic_dirent) == 280, "bionic dirent size");
_Static_assert(offsetof(bionic_dirent, d_name) == 19, "d_name offset");
_Static_assert(sizeof(bionic_pthread_mutex) == 40, "pthread_mutex_t is 40 bytes");
_Static_assert(sizeof(bionic_pthread_cond) == 48, "pthread_cond_t is 48 bytes");
_Static_assert(sizeof(bionic_pthread_attr) == 56, "pthread_attr_t is 56 bytes");

#endif /* IAMFISH_ANDROID_BIONIC_H */
