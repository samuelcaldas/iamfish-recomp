/* Archives of the game, opened once and kept open. The engine opens the same archive again for almost every asset, and on
 * the console each open costs milliseconds: several requests to the card for a file that is already known.
 * An archive is one file, or pieces of equal size named PATH.part000, PATH.part001... Any thread may call this. */
#ifndef IAMFISH_ANDROID_ARCHIVE_H
#define IAMFISH_ANDROID_ARCHIVE_H

#include <pthread.h>
#include <stddef.h>
#include <stdint.h>
#include <sys/types.h>

#define ANDROID_ARCHIVES_MAX 8
#define ANDROID_ARCHIVE_PIECES_MAX 32
#define ANDROID_ARCHIVE_PATH_MAX 640

typedef struct {
    char path[ANDROID_ARCHIVE_PATH_MAX];
    int files[ANDROID_ARCHIVE_PIECES_MAX];
    int count;
    int in_pieces;
    int64_t piece_size;
    int64_t size;
    uint64_t number;      /* names it in the read cache */
    pthread_mutex_t lock; /* the position of a file belongs to all its readers */
} android_archive;

/* The open archive of that path, opened now when it is new. NULL with errno set. Never closed. */
android_archive *android_archive_open(const char *path);

/* The archive when it is open already, or NULL. Asks nothing of the card. */
const android_archive *android_archive_known(const char *path);

/* Reads inside the piece that holds the position; `archive` is an android_archive. 0 at the end, -1 on an error. */
ssize_t android_archive_read(void *archive, int64_t position, char *out, size_t size);

/* Size of the file at path, or of one piece of it; -1 when there is none. */
int64_t android_archive_whole_size(const char *path);
int64_t android_archive_piece_size(const char *path, int index);

/* Closes everything, for tests that change the files. Nobody may be reading. */
void android_archives_forget(void);

#endif /* IAMFISH_ANDROID_ARCHIVE_H */
