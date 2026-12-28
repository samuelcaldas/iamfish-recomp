/* Mutexes, condition variables and semaphores on libnx primitives. Each object keeps its
 * libnx state in the first bytes of the caller's storage, as bionic does. */
#ifndef IAMFISH_ANDROID_PTHREAD_SYNC_H
#define IAMFISH_ANDROID_PTHREAD_SYNC_H

#include <stdint.h>
#include <time.h>

#include "android_bionic.h"

#define ANDROID_MUTEX_TYPE_NORMAL 0u
#define ANDROID_MUTEX_TYPE_RECURSIVE 1u
#define ANDROID_MUTEX_TYPE_ERRORCHECK 2u

typedef struct {
    uint32_t type;
} bionic_pthread_mutexattr;

typedef struct {
    uint32_t clock_id;
} bionic_pthread_condattr;

int android_mutex_init(bionic_pthread_mutex *mutex, const bionic_pthread_mutexattr *attr);
int android_mutex_destroy(bionic_pthread_mutex *mutex);
int android_mutex_lock(bionic_pthread_mutex *mutex);
int android_mutex_trylock(bionic_pthread_mutex *mutex);
int android_mutex_unlock(bionic_pthread_mutex *mutex);

int android_cond_init(bionic_pthread_cond *cond, const bionic_pthread_condattr *attr);
int android_cond_destroy(bionic_pthread_cond *cond);
int android_cond_wait(bionic_pthread_cond *cond, bionic_pthread_mutex *mutex);
int android_cond_timedwait(bionic_pthread_cond *cond, bionic_pthread_mutex *mutex, uint64_t abs_ns);
int android_cond_signal(bionic_pthread_cond *cond, int count);

/* Semaphores keep a 1-based slot number in the first four bytes of sem_t. */
int android_sem_init(uint32_t *sem, uint32_t value);
/* sem_init has an int pshared argument that is ignored; the adapter takes it. */
int android_sem_init_bionic(uint32_t *sem, int pshared, unsigned int value);

/* Signature adapters for the bionic pthread names (android_pthread_api.c). */
int android_pthread_mutexattr_init(bionic_pthread_mutexattr *attr);
int android_pthread_mutexattr_destroy(bionic_pthread_mutexattr *attr);
int android_pthread_mutexattr_settype(bionic_pthread_mutexattr *attr, int type);
int android_pthread_condattr_init(bionic_pthread_condattr *attr);
int android_pthread_condattr_destroy(bionic_pthread_condattr *attr);
int android_pthread_condattr_setclock(bionic_pthread_condattr *attr, int clock_id);
int android_pthread_cond_signal(bionic_pthread_cond *cond);
int android_pthread_cond_broadcast(bionic_pthread_cond *cond);
int android_pthread_cond_timedwait(bionic_pthread_cond *cond, bionic_pthread_mutex *mutex,
                                   const struct timespec *absolute);
int android_sem_destroy(uint32_t *sem);
int android_sem_wait(uint32_t *sem);
int android_sem_post(uint32_t *sem);

#endif /* IAMFISH_ANDROID_PTHREAD_SYNC_H */
