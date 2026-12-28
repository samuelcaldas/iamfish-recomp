/* bionic-signature adapters for the pthread and semaphore names Unity imports. The core
 * objects live in android_pthread_*.c; these only translate argument shapes. */
#include <stdint.h>
#include <time.h>

#include "android_config.h"
#include "android_pthread.h"
#include "android_pthread_sync.h"

#define NSEC_PER_SEC_LL 1000000000LL

int android_pthread_mutexattr_init(bionic_pthread_mutexattr *attr)
{
    if (attr == NULL) {
        return ANDROID_ERR_INVAL;
    }
    attr->type = ANDROID_MUTEX_TYPE_NORMAL;
    return 0;
}

int android_pthread_mutexattr_destroy(bionic_pthread_mutexattr *attr)
{
    return attr == NULL ? ANDROID_ERR_INVAL : 0;
}

int android_pthread_mutexattr_settype(bionic_pthread_mutexattr *attr, int type)
{
    if (attr == NULL || type < 0 || type > (int)ANDROID_MUTEX_TYPE_ERRORCHECK) {
        return ANDROID_ERR_INVAL;
    }
    attr->type = (uint32_t)type;
    return 0;
}

int android_pthread_condattr_init(bionic_pthread_condattr *attr)
{
    if (attr == NULL) {
        return ANDROID_ERR_INVAL;
    }
    attr->clock_id = ANDROID_CLOCK_REALTIME;
    return 0;
}

int android_pthread_condattr_destroy(bionic_pthread_condattr *attr)
{
    return attr == NULL ? ANDROID_ERR_INVAL : 0;
}

int android_pthread_condattr_setclock(bionic_pthread_condattr *attr, int clock_id)
{
    if (attr == NULL || (clock_id != ANDROID_CLOCK_REALTIME && clock_id != ANDROID_CLOCK_MONOTONIC)) {
        return ANDROID_ERR_INVAL;
    }
    attr->clock_id = (uint32_t)clock_id;
    return 0;
}

int android_pthread_cond_signal(bionic_pthread_cond *cond)
{
    return android_cond_signal(cond, 1);
}

int android_pthread_cond_broadcast(bionic_pthread_cond *cond)
{
    return android_cond_signal(cond, -1);
}

int android_pthread_cond_timedwait(bionic_pthread_cond *cond, bionic_pthread_mutex *mutex,
                                   const struct timespec *absolute)
{
    uint64_t abs_ns = 0;
    if (absolute == NULL || absolute->tv_sec < 0) {
        return ANDROID_ERR_INVAL;
    }
    abs_ns = (uint64_t)absolute->tv_sec * (uint64_t)NSEC_PER_SEC_LL + (uint64_t)absolute->tv_nsec;
    return android_cond_timedwait(cond, mutex, abs_ns);
}

int android_sem_init_bionic(uint32_t *sem, int pshared, unsigned int value)
{
    (void)pshared;
    return android_sem_init(sem, (uint32_t)value);
}
