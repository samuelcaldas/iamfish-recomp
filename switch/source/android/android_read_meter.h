/* Counts what the game reads from files and how long its threads wait for it, for the console report. */
#ifndef IAMFISH_ANDROID_READ_METER_H
#define IAMFISH_ANDROID_READ_METER_H

#include <stddef.h>
#include <stdint.h>
#include <sys/types.h>

typedef struct {
    uint64_t bytes;
    uint64_t nanoseconds; /* of all threads together, so it can pass the time of the interval */
    unsigned reads;
    unsigned card_reads; /* of archives only */
    uint64_t card_bytes;
    unsigned opens;
    uint64_t open_nanoseconds;
} android_read_totals;

/* `read` with the count. */
ssize_t android_read(int fd, void *buffer, size_t size);

/* Time now, to give to android_read_meter_add when the read is over. */
uint64_t android_read_meter_begin(void);
void android_read_meter_add(uint64_t begun, size_t bytes);

/* Counts one opened file, from the time that android_read_meter_begin gave. */
void android_read_meter_open(uint64_t begun);

/* Counts one request that reached the card through the archive reader (android_parts.c). */
void android_read_meter_card(size_t bytes);

/* What was counted since the last call. */
android_read_totals android_read_meter_take(void);

#endif /* IAMFISH_ANDROID_READ_METER_H */
