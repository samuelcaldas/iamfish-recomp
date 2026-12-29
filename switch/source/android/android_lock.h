/* A lock, a condition and a thread that also exist on the PC, so the Java layer can be tested there. */
#ifndef IAMFISH_ANDROID_LOCK_H
#define IAMFISH_ANDROID_LOCK_H

#include <stdint.h>

#ifdef __SWITCH__
#include <switch.h>

#include "android_pthread.h"

typedef RMutex android_recursive_lock;
#define ANDROID_RECURSIVE_LOCK_INIT {0}
static inline void android_recursive_lock_take(android_recursive_lock *lock) { rmutexLock(lock); }
static inline void android_recursive_lock_give(android_recursive_lock *lock) { rmutexUnlock(lock); }

typedef Mutex android_lock;
typedef CondVar android_condition;
static inline void android_lock_init(android_lock *lock) { mutexInit(lock); }
static inline void android_lock_take(android_lock *lock) { mutexLock(lock); }
static inline void android_lock_give(android_lock *lock) { mutexUnlock(lock); }
static inline void android_condition_init(android_condition *condition) { condvarInit(condition); }
static inline void android_condition_wake(android_condition *condition) { condvarWakeAll(condition); }
static inline void android_condition_wait(android_condition *condition, android_lock *lock, uint64_t timeout_ns)
{
    condvarWaitTimeout(condition, lock, timeout_ns);
}

typedef android_thread *android_worker;
static inline int android_worker_start(android_worker *worker, void *(*run)(void *), void *argument)
{
    return android_pthread_create(worker, NULL, run, argument);
}
static inline void android_worker_join(android_worker worker) { android_pthread_join(worker, NULL); }

#else
#include <pthread.h>
#include <time.h>

typedef pthread_mutex_t android_recursive_lock;
#define ANDROID_RECURSIVE_LOCK_INIT PTHREAD_RECURSIVE_MUTEX_INITIALIZER_NP
static inline void android_recursive_lock_take(android_recursive_lock *lock) { pthread_mutex_lock(lock); }
static inline void android_recursive_lock_give(android_recursive_lock *lock) { pthread_mutex_unlock(lock); }

typedef pthread_mutex_t android_lock;
typedef pthread_cond_t android_condition;
static inline void android_lock_init(android_lock *lock) { pthread_mutex_init(lock, NULL); }
static inline void android_lock_take(android_lock *lock) { pthread_mutex_lock(lock); }
static inline void android_lock_give(android_lock *lock) { pthread_mutex_unlock(lock); }
static inline void android_condition_init(android_condition *condition) { pthread_cond_init(condition, NULL); }
static inline void android_condition_wake(android_condition *condition) { pthread_cond_broadcast(condition); }
static inline void android_condition_wait(android_condition *condition, android_lock *lock, uint64_t timeout_ns)
{
    struct timespec until;
    uint64_t end = 0;
    clock_gettime(CLOCK_REALTIME, &until);
    end = (uint64_t)until.tv_sec * 1000000000ull + (uint64_t)until.tv_nsec + timeout_ns;
    until.tv_sec = (time_t)(end / 1000000000ull);
    until.tv_nsec = (long)(end % 1000000000ull);
    pthread_cond_timedwait(condition, lock, &until);
}

typedef pthread_t android_worker;
static inline int android_worker_start(android_worker *worker, void *(*run)(void *), void *argument)
{
    return pthread_create(worker, NULL, run, argument);
}
static inline void android_worker_join(android_worker worker) { pthread_join(worker, NULL); }
#endif

#endif /* IAMFISH_ANDROID_LOCK_H */
