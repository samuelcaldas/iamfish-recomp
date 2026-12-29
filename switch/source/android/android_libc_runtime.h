/* C library functions that only the C# runtime (libil2cpp) imports. */
#ifndef IAMFISH_ANDROID_LIBC_RUNTIME_H
#define IAMFISH_ANDROID_LIBC_RUNTIME_H

#include <stddef.h>
#include <stdint.h>
#include <time.h>

#include "android_pthread.h"

typedef struct {
    uint64_t storage[7];
} bionic_pthread_rwlock;
_Static_assert(sizeof(bionic_pthread_rwlock) == 56, "pthread_rwlock_t is 56 bytes");

typedef struct {
    char fields[6][65];
} bionic_utsname;

int android_rwlock_init(bionic_pthread_rwlock *lock, const void *attr);
int android_rwlock_destroy(bionic_pthread_rwlock *lock);
int android_rwlock_rdlock(bionic_pthread_rwlock *lock);
int android_rwlock_wrlock(bionic_pthread_rwlock *lock);
int android_rwlock_unlock(bionic_pthread_rwlock *lock);
int android_pthread_getattr_np(android_thread *record, bionic_pthread_attr *attr);
int android_pthread_attr_getstack(const bionic_pthread_attr *attr, void **base, size_t *size);
int android_pthread_atfork(void (*prepare)(void), void (*parent)(void), void (*child)(void));
int android_pthread_kill(android_thread *record, int signal);
int android_pthread_sigmask(int how, const uint64_t *set, uint64_t *old);
int android_sigsuspend(const uint64_t *mask);
int android_sigfillset(uint64_t *set);
int android_sigaddset(uint64_t *set, int signal);
int android_sigdelset(uint64_t *set, int signal);
void *android_signal(int signal, void *handler);
int android_sem_getvalue(uint32_t *sem, int *value);
int android_sem_timedwait(uint32_t *sem, const struct timespec *absolute);
int android_clock_getres(int clock_id, struct timespec *resolution);
int android_ftruncate(int fd, int64_t length);
int android_gethostname(char *name, size_t size);
int android_isatty(int fd);
int android_posix_memalign(void **out, size_t alignment, size_t size);
int android_uname(bionic_utsname *out);

#endif /* IAMFISH_ANDROID_LIBC_RUNTIME_H */
