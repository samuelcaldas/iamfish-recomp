/* Files above the 4 GiB limit of FAT32, stored as NAME.part000, NAME.part001... (scripts/switch/package_data.py) and
 * read as one file. Every piece but the last has the same size. Read only.
 *
 * Also reads ahead: the game asks for about 16 KiB at a time, and each request to the card costs almost a millisecond.
 * A small request brings more into a buffer, a lot when the requests follow one another. For the same reason a file
 * stored whole is read through here too, as a single piece. */
#ifndef IAMFISH_ANDROID_PARTS_H
#define IAMFISH_ANDROID_PARTS_H

#include <stddef.h>
#include <stdint.h>
#include <sys/types.h>

#define ANDROID_PARTS_DEVICE "parts"
#define ANDROID_PARTS_MAX 32
#define ANDROID_PARTS_NEAR (64u << 10)   /* read for a small request at a new place */
#define ANDROID_PARTS_AHEAD (512u << 10) /* read when the requests follow one another; size of the buffer */

typedef struct {
    int files[ANDROID_PARTS_MAX];
    int count;
    int64_t piece_size;
    int64_t size;
    int64_t position;
    int64_t expected; /* where the last request ended */
    char *buffer;     /* NULL until the first small request */
    int64_t buffer_start;
    size_t buffer_size;
} android_parts;

/* path is the name without ".partNNN"; a whole file of that name comes first. Returns 0, or -1 with errno set. */
int android_parts_open(android_parts *parts, const char *path);
void android_parts_close(android_parts *parts);
ssize_t android_parts_read(android_parts *parts, void *out, size_t size);
/* Returns the new position, or -1 with errno set. */
int64_t android_parts_seek(android_parts *parts, int64_t offset, int whence);
/* Size of the whole file, or -1 with errno set. */
int64_t android_parts_size(const char *path);

/* Maps an Android path like android_map_path, and puts "parts:" before a file that exists only in pieces. */
int android_locate_file(const char *path, char *out, size_t out_size);

/* Puts "parts:" before the mapped path of a whole archive, so that it is read ahead. Other paths stay. */
void android_read_ahead_path(char *path, size_t capacity);

/* Makes "parts:PATH" a readable file for newlib (android_parts_nx.c). */
void android_parts_install(void);

#endif /* IAMFISH_ANDROID_PARTS_H */
