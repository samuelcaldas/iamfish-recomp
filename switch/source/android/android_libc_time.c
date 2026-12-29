/* Clocks and sleeps. Bionic clock ids are mapped onto newlib's: 0 realtime, 1 monotonic and
 * 7 boottime (treated as monotonic). Other ids fail with EINVAL. */
#include <errno.h>
#include <stdint.h>
#include <time.h>

#include <switch.h>

#include "android_libc.h"
#include "android_pthread.h"

#define BIONIC_CLOCK_REALTIME 0
#define BIONIC_CLOCK_MONOTONIC 1
#define BIONIC_CLOCK_BOOTTIME 7
#define NSEC_PER_SEC 1000000000ULL
#define NSEC_PER_USEC 1000ULL
#define EINVAL_CODE 22

static int sleep_for_ns(uint64_t nanoseconds)
{
    svcSleepThread((s64)nanoseconds);
    return 0;
}

static int newlib_clock_for(int clock_id)
{
    switch (clock_id) {
    case BIONIC_CLOCK_REALTIME:
        return CLOCK_REALTIME;
    case BIONIC_CLOCK_MONOTONIC:
    case BIONIC_CLOCK_BOOTTIME:
        return CLOCK_MONOTONIC;
    default:
        return -1;
    }
}

int android_clock_gettime(int clock_id, void *timespec)
{
    int newlib_id = newlib_clock_for(clock_id);
    if (newlib_id < 0) {
        *android_errno_slot() = EINVAL_CODE;
        return -1;
    }
    return clock_gettime((clockid_t)newlib_id, (struct timespec *)timespec);
}

uint64_t android_now_ns(uint32_t clock_id)
{
    struct timespec now;
    if (android_clock_gettime((int)clock_id, &now) != 0) {
        return 0;
    }
    return (uint64_t)now.tv_sec * NSEC_PER_SEC + (uint64_t)now.tv_nsec;
}

int android_usleep(unsigned int microseconds)
{
    return sleep_for_ns((uint64_t)microseconds * NSEC_PER_USEC);
}

int android_sched_yield(void)
{
    svcSleepThread(YieldType_WithCoreMigration);
    return 0;
}
