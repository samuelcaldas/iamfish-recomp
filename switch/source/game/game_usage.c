#include "game_usage.h"

#include <stdio.h>

#define LATE_PER_SECOND 27u /* 37 ms: a frame at 30 per second that missed its turn */

double game_usage_percent(UsageCounter *counter, uint64_t now, uint64_t elapsed)
{
    uint64_t before = counter->last;
    int usable = counter->known && now >= before && elapsed > 0;
    counter->last = now;
    counter->known = 1;
    return usable ? (double)(now - before) * 100.0 / (double)elapsed : 0.0;
}

void game_frame_times_add(FrameTimes *times, uint64_t now, uint64_t ticks_per_second)
{
    uint64_t length = now - times->last;
    int first = times->last == 0;
    times->last = now;
    if (first) {
        return;
    }
    times->sum += length;
    times->frames++;
    times->worst = length > times->worst ? length : times->worst;
    times->late += length * LATE_PER_SECOND > ticks_per_second ? 1u : 0u;
}

void game_frame_times_take(FrameTimes *times, uint64_t ticks_per_second, char *out, size_t size)
{
    double seconds = (double)times->sum / (double)ticks_per_second;
    double rate = seconds > 0.0 ? times->frames / seconds : 0.0;
    snprintf(out, size, "%.1f frames/s, worst %.1f ms, %u of %u late", rate,
             (double)times->worst * 1000.0 / (double)ticks_per_second, times->late, times->frames);
    *times = (FrameTimes){.last = times->last};
}
