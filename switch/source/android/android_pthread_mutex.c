/* Mutex and recursive-mutex behaviour on top of libnx mutexes. Owner tracking is needed
 * for recursion and for ERRORCHECK, which must report a relock as EDEADLK. */
#include <stdint.h>

#include "android_pthread.h"
#include "android_pthread_sync.h"

static int is_owner(const bionic_pthread_mutex *mutex)
{
    return mutex->owner == android_thread_token();
}

static int claim_recursive(bionic_pthread_mutex *mutex)
{
    if (is_owner(mutex)) {
        mutex->depth++;
        return 1;
    }
    return 0;
}

static void take_ownership(bionic_pthread_mutex *mutex)
{
    mutex->owner = android_thread_token();
    mutex->depth = 1;
}

int android_mutex_init(bionic_pthread_mutex *mutex, const bionic_pthread_mutexattr *attr)
{
    if (mutex == NULL) {
        return ANDROID_ERR_INVAL;
    }
    mutexInit((Mutex *)&mutex->state);
    mutex->type = attr != NULL ? attr->type : ANDROID_MUTEX_TYPE_NORMAL;
    mutex->owner = 0;
    mutex->depth = 0;
    return 0;
}

int android_mutex_destroy(bionic_pthread_mutex *mutex)
{
    if (mutex == NULL || mutex->owner != 0) {
        return ANDROID_ERR_BUSY;
    }
    return 0;
}

int android_mutex_lock(bionic_pthread_mutex *mutex)
{
    if (mutex == NULL) {
        return ANDROID_ERR_INVAL;
    }
    if (mutex->type == ANDROID_MUTEX_TYPE_RECURSIVE && claim_recursive(mutex)) {
        return 0;
    }
    if (mutex->type == ANDROID_MUTEX_TYPE_ERRORCHECK && mutex->owner != 0 && is_owner(mutex)) {
        return ANDROID_ERR_DEADLK;
    }
    mutexLock((Mutex *)&mutex->state);
    take_ownership(mutex);
    return 0;
}

int android_mutex_trylock(bionic_pthread_mutex *mutex)
{
    if (mutex == NULL) {
        return ANDROID_ERR_INVAL;
    }
    if (mutex->type == ANDROID_MUTEX_TYPE_RECURSIVE && claim_recursive(mutex)) {
        return 0;
    }
    if (!mutexTryLock((Mutex *)&mutex->state)) {
        return ANDROID_ERR_BUSY;
    }
    take_ownership(mutex);
    return 0;
}

int android_mutex_unlock(bionic_pthread_mutex *mutex)
{
    if (mutex == NULL || !is_owner(mutex)) {
        return ANDROID_ERR_PERM;
    }
    if (mutex->depth > 1) {
        mutex->depth--;
        return 0;
    }
    mutex->owner = 0;
    mutex->depth = 0;
    mutexUnlock((Mutex *)&mutex->state);
    return 0;
}
