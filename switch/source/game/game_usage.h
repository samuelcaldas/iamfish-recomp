/* Turns counters that only grow into shares of an interval, and collects frame times. No console calls, so the host tests it. */
#ifndef IAMFISH_GAME_USAGE_H
#define IAMFISH_GAME_USAGE_H

#include <stddef.h>
#include <stdint.h>

typedef struct {
    uint64_t last;
    int known;
} UsageCounter;

/* Percent of `elapsed` that the counter grew since the last call. The first call, or a counter that fell (a new thread
 * in an old place), gives 0. */
double game_usage_percent(UsageCounter *counter, uint64_t now, uint64_t elapsed);

typedef struct {
    uint64_t last;
    uint64_t sum;
    uint64_t worst;
    unsigned frames;
    unsigned late; /* longer than a thirtieth of a second, with 10 % of tolerance */
} FrameTimes;

/* Call once per frame with the time now. */
void game_frame_times_add(FrameTimes *times, uint64_t now, uint64_t ticks_per_second);

/* Writes "29.8 frames/s, worst 41.0 ms, 3 of 149 late" and starts again. */
void game_frame_times_take(FrameTimes *times, uint64_t ticks_per_second, char *out, size_t size);

#endif /* IAMFISH_GAME_USAGE_H */
