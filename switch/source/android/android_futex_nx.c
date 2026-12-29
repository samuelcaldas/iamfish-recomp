/* Futex on Horizon's address arbiter, which has the same meaning: sleep only while the value is unchanged. */
#include <switch.h>
#include <time.h>

#include "android_errno.h"
#include "android_futex.h"
#include "android_pthread.h"

#define WAIT_FOR_EVER (-1)
#define ALL_THREADS (-1)
#define NS_PER_SECOND 1000000000LL

static long fail(int error)
{
    *android_errno_slot() = error;
    return -1;
}

static s64 timeout_ns(const struct timespec *timeout)
{
    return timeout != NULL ? (s64)timeout->tv_sec * NS_PER_SECOND + timeout->tv_nsec : WAIT_FOR_EVER;
}

long android_futex_wait(uint32_t *address, uint32_t expected, const void *timeout)
{
    Result result = svcWaitForAddress(address, ArbitrationType_WaitIfEqual, (s64)(int32_t)expected, timeout_ns(timeout));
    if (R_SUCCEEDED(result)) {
        return 0;
    }
    return fail(R_DESCRIPTION(result) == KernelError_TimedOut ? ANDROID_ERR_TIMEDOUT : ANDROID_ERR_AGAIN);
}

/* Linux returns how many threads woke; Horizon does not say, and Unity ignores it. */
long android_futex_wake(uint32_t *address, uint32_t count)
{
    svcSignalToAddress(address, SignalType_Signal, 0, count >= INT32_MAX ? ALL_THREADS : (s32)count);
    return 0;
}
