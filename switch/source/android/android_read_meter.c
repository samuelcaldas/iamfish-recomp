#include "android_read_meter.h"

#include <errno.h>
#include <stdatomic.h>
#include <time.h>
#include <unistd.h>

#define NANOSECONDS 1000000000ull

static _Atomic uint64_t g_bytes;
static _Atomic uint64_t g_nanoseconds;
static _Atomic unsigned g_reads;
static _Atomic unsigned g_card_reads;
static _Atomic uint64_t g_card_bytes;
static _Atomic unsigned g_opens;
static _Atomic uint64_t g_open_nanoseconds;

uint64_t android_read_meter_begin(void)
{
    struct timespec now = {0, 0};
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (uint64_t)now.tv_sec * NANOSECONDS + (uint64_t)now.tv_nsec;
}

void android_read_meter_add(uint64_t begun, size_t bytes)
{
    atomic_fetch_add_explicit(&g_bytes, bytes, memory_order_relaxed);
    atomic_fetch_add_explicit(&g_nanoseconds, android_read_meter_begin() - begun, memory_order_relaxed);
    atomic_fetch_add_explicit(&g_reads, 1, memory_order_relaxed);
}

void android_read_meter_open(uint64_t begun)
{
    atomic_fetch_add_explicit(&g_open_nanoseconds, android_read_meter_begin() - begun, memory_order_relaxed);
    atomic_fetch_add_explicit(&g_opens, 1, memory_order_relaxed);
}

void android_read_meter_card(size_t bytes)
{
    atomic_fetch_add_explicit(&g_card_reads, 1, memory_order_relaxed);
    atomic_fetch_add_explicit(&g_card_bytes, bytes, memory_order_relaxed);
}

ssize_t android_read(int fd, void *buffer, size_t size)
{
    uint64_t begun = android_read_meter_begin();
    ssize_t got = read(fd, buffer, size);
    int saved = errno;
    android_read_meter_add(begun, got > 0 ? (size_t)got : 0);
    errno = saved;
    return got;
}

android_read_totals android_read_meter_take(void)
{
    android_read_totals totals = {atomic_exchange(&g_bytes, 0), atomic_exchange(&g_nanoseconds, 0),
                                  atomic_exchange(&g_reads, 0), atomic_exchange(&g_card_reads, 0),
                                  atomic_exchange(&g_card_bytes, 0), atomic_exchange(&g_opens, 0),
                                  atomic_exchange(&g_open_nanoseconds, 0)};
    return totals;
}
