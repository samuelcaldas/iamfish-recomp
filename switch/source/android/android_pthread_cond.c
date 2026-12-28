/* Condition variables and semaphores on libnx. A waiting thread gives up ownership of its
 * mutex for the duration of the wait, as pthread_cond_wait requires. */
#include <stdint.h>

#include "android_pthread.h"
#include "android_pthread_sync.h"

#define SEMAPHORE_SLOTS 64

static Semaphore semaphore_table[SEMAPHORE_SLOTS];
static uint8_t semaphore_used[SEMAPHORE_SLOTS];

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

static Semaphore *semaphore_at(const uint32_t *sem)
{
    uint32_t slot = *sem;
    if (slot == 0 || slot > SEMAPHORE_SLOTS || !semaphore_used[slot - 1]) {
        return NULL;
    }
    return &semaphore_table[slot - 1];
}

int android_sem_init(uint32_t *sem, uint32_t value)
{
    uint32_t index = 0;
    if (sem == NULL) {
        return ANDROID_ERR_INVAL;
    }
    for (index = 0; index < SEMAPHORE_SLOTS; index++) {
        if (!semaphore_used[index]) {
            semaphore_used[index] = 1;
            semaphoreInit(&semaphore_table[index], value);
            *sem = index + 1;
            return 0;
        }
    }
    return ANDROID_ERR_AGAIN;
}

int android_sem_destroy(uint32_t *sem)
{
    Semaphore *target = semaphore_at(sem);
    if (target == NULL) {
        return ANDROID_ERR_INVAL;
    }
    semaphore_used[*sem - 1] = 0;
    *sem = 0;
    return 0;
}

int android_sem_wait(uint32_t *sem)
{
    Semaphore *target = semaphore_at(sem);
    if (target == NULL) {
        return ANDROID_ERR_INVAL;
    }
    semaphoreWait(target);
    return 0;
}

int android_sem_post(uint32_t *sem)
{
    Semaphore *target = semaphore_at(sem);
    if (target == NULL) {
        return ANDROID_ERR_INVAL;
    }
    semaphoreSignal(target);
    return 0;
}
