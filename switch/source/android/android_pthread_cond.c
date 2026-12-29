/* Condition variables and semaphores on libnx. A waiting thread gives up ownership of its
 * mutex for the duration of the wait, as pthread_cond_wait requires. */
#include <stdint.h>

#include "android_pthread.h"
#include "android_libc_runtime.h"
#include "android_pthread_sync.h"

#define NSEC_PER_SEC 1000000000ULL

/* Lives inside the caller's sem_t, so there is no limit on how many exist. */
typedef struct {
    Mutex lock;
    CondVar raised;
    uint32_t count;
} android_semaphore;
_Static_assert(sizeof(android_semaphore) <= 16, "bionic sem_t has 16 bytes");

static uint64_t remaining_ns(uint32_t clock_id, uint64_t abs_ns)
{
    uint64_t now = android_now_ns(clock_id);
    return abs_ns > now ? abs_ns - now : 0;
}

static int wait_with_owner_released(bionic_pthread_cond *cond, bionic_pthread_mutex *mutex,
                                    uint64_t timeout_ns)
{
    uint64_t owner = mutex->owner;
    uint32_t depth = mutex->depth;
    Result waited;
    mutex->owner = 0;
    mutex->depth = 0;
    waited = condvarWaitTimeout((CondVar *)&cond->state, (Mutex *)&mutex->state, timeout_ns);
    mutex->owner = owner;
    mutex->depth = depth;
    return R_FAILED(waited) ? 1 : 0;
}

int android_cond_init(bionic_pthread_cond *cond, const bionic_pthread_condattr *attr)
{
    if (cond == NULL) {
        return ANDROID_ERR_INVAL;
    }
    condvarInit((CondVar *)&cond->state);
    cond->clock_id = attr != NULL ? attr->clock_id : ANDROID_CLOCK_REALTIME;
    return 0;
}

int android_cond_destroy(bionic_pthread_cond *cond)
{
    return cond == NULL ? ANDROID_ERR_INVAL : 0;
}

int android_cond_wait(bionic_pthread_cond *cond, bionic_pthread_mutex *mutex)
{
    if (cond == NULL || mutex == NULL) {
        return ANDROID_ERR_INVAL;
    }
    wait_with_owner_released(cond, mutex, UINT64_MAX);
    return 0;
}

int android_cond_timedwait(bionic_pthread_cond *cond, bionic_pthread_mutex *mutex, uint64_t abs_ns)
{
    uint64_t left = 0;
    if (cond == NULL || mutex == NULL) {
        return ANDROID_ERR_INVAL;
    }
    left = remaining_ns(cond->clock_id, abs_ns);
    if (left == 0) {
        return ANDROID_ERR_TIMEDOUT;
    }
    if (wait_with_owner_released(cond, mutex, left) && android_now_ns(cond->clock_id) >= abs_ns) {
        return ANDROID_ERR_TIMEDOUT;
    }
    return 0;
}

int android_cond_signal(bionic_pthread_cond *cond, int count)
{
    if (cond == NULL) {
        return ANDROID_ERR_INVAL;
    }
    condvarWake((CondVar *)&cond->state, count);
    return 0;
}

int android_sem_init(uint32_t *sem, uint32_t value)
{
    android_semaphore *target = (android_semaphore *)sem;
    if (sem == NULL) {
        return ANDROID_ERR_INVAL;
    }
    mutexInit(&target->lock);
    condvarInit(&target->raised);
    target->count = value;
    return 0;
}

int android_sem_destroy(uint32_t *sem)
{
    return sem == NULL ? ANDROID_ERR_INVAL : 0;
}

int android_sem_wait(uint32_t *sem)
{
    android_semaphore *target = (android_semaphore *)sem;
    if (sem == NULL) {
        return ANDROID_ERR_INVAL;
    }
    mutexLock(&target->lock);
    while (target->count == 0) {
        condvarWait(&target->raised, &target->lock);
    }
    target->count--;
    mutexUnlock(&target->lock);
    return 0;
}

int android_sem_post(uint32_t *sem)
{
    android_semaphore *target = (android_semaphore *)sem;
    if (sem == NULL) {
        return ANDROID_ERR_INVAL;
    }
    mutexLock(&target->lock);
    target->count++;
    condvarWakeOne(&target->raised);
    mutexUnlock(&target->lock);
    return 0;
}

int android_sem_getvalue(uint32_t *sem, int *value)
{
    *value = (int)__atomic_load_n(&((android_semaphore *)sem)->count, __ATOMIC_ACQUIRE);
    return 0;
}

int android_sem_timedwait(uint32_t *sem, const struct timespec *absolute)
{
    android_semaphore *target = (android_semaphore *)sem;
    uint64_t deadline = (uint64_t)absolute->tv_sec * NSEC_PER_SEC + (uint64_t)absolute->tv_nsec;
    uint64_t left = remaining_ns(ANDROID_CLOCK_REALTIME, deadline);
    int taken = 0;
    mutexLock(&target->lock);
    while (target->count == 0 && left > 0) {
        condvarWaitTimeout(&target->raised, &target->lock, left);
        left = remaining_ns(ANDROID_CLOCK_REALTIME, deadline);
    }
    taken = target->count > 0;
    target->count -= (uint32_t)taken;
    mutexUnlock(&target->lock);
    if (!taken) {
        *android_errno_slot() = ANDROID_ERR_TIMEDOUT;
        return -1;
    }
    return 0;
}
