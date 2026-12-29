/* C library functions that only the C# runtime (libil2cpp) imports: read-write locks, stack
 * bounds for the garbage collector, signal sets and small system queries. Horizon has no
 * signals, so android_pthread_kill fails and says so; see "Garbage collector" in
 * docs/specs/switch-port/android-layer.md. */
#include <errno.h>
#include <malloc.h>
#include <string.h>
#include <switch.h>
#include <unistd.h>

#include "android_errno.h"
#include "android_libc_runtime.h"
#include "iamfish_exports.h"

#define SIGNAL_COUNT 64
#define NSEC_PER_SEC 1000000000ULL
#define ANDROID_ERR_NOMEM 12

_Static_assert(sizeof(RwLock) <= sizeof(bionic_pthread_rwlock), "RwLock must fit in pthread_rwlock_t");

static int fail(int bionic_error)
{
    *android_errno_slot() = bionic_error;
    return -1;
}

int android_rwlock_init(bionic_pthread_rwlock *lock, const void *attr)
{
    (void)attr;
    rwlockInit((RwLock *)lock);
    return 0;
}

int android_rwlock_destroy(bionic_pthread_rwlock *lock)
{
    (void)lock;
    return 0;
}

int android_rwlock_rdlock(bionic_pthread_rwlock *lock)
{
    rwlockReadLock((RwLock *)lock);
    return 0;
}

int android_rwlock_wrlock(bionic_pthread_rwlock *lock)
{
    rwlockWriteLock((RwLock *)lock);
    return 0;
}

int android_rwlock_unlock(bionic_pthread_rwlock *lock)
{
    if (rwlockIsWriteLockHeldByCurrentThread((RwLock *)lock)) {
        rwlockWriteUnlock((RwLock *)lock);
        return 0;
    }
    rwlockReadUnlock((RwLock *)lock);
    return 0;
}

/* libnx runs a thread on a mirror of the memory it was given, so the mirror is the real stack. */
int android_pthread_getattr_np(android_thread *record, bionic_pthread_attr *attr)
{
    MemoryInfo info;
    u32 page = 0;
    memset(attr, 0, sizeof *attr);
    if (record->stack != NULL) {
        attr->stack_base = record->handle.stack_mirror;
        attr->stack_size = record->stack_size;
        return 0;
    }
    if (record != android_pthread_self()) {
        return ANDROID_ERR_INVAL;
    }
    if (R_FAILED(svcQueryMemory(&info, &page, (u64)__builtin_frame_address(0)))) {
        return ANDROID_ERR_INVAL;
    }
    attr->stack_base = (void *)info.addr;
    attr->stack_size = info.size;
    return 0;
}

int android_pthread_attr_getstack(const bionic_pthread_attr *attr, void **base, size_t *size)
{
    *base = attr->stack_base;
    *size = attr->stack_size;
    return 0;
}

/* There is no fork, so the handlers can never run. */
int android_pthread_atfork(void (*prepare)(void), void (*parent)(void), void (*child)(void))
{
    (void)prepare;
    (void)parent;
    (void)child;
    return 0;
}

int android_pthread_kill(android_thread *record, int signal)
{
    if (signal == 0) {
        return 0;
    }
    iamfish_log("pthread_kill: signal %d to %p is not supported, the garbage collector will stop", signal,
                (void *)record);
    return ANDROID_ERR_NOSYS;
}

int android_sigsuspend(const uint64_t *mask)
{
    (void)mask;
    iamfish_log("sigsuspend: not supported");
    return fail(ANDROID_ERR_NOSYS);
}

int android_pthread_sigmask(int how, const uint64_t *set, uint64_t *old)
{
    (void)how;
    (void)set;
    if (old != NULL) {
        *old = 0;
    }
    return 0;
}

int android_sigfillset(uint64_t *set)
{
    *set = UINT64_MAX;
    return 0;
}

int android_sigaddset(uint64_t *set, int signal)
{
    if (signal < 1 || signal > SIGNAL_COUNT) {
        return fail(ANDROID_ERR_INVAL);
    }
    *set |= 1ULL << (signal - 1);
    return 0;
}

int android_sigdelset(uint64_t *set, int signal)
{
    if (signal < 1 || signal > SIGNAL_COUNT) {
        return fail(ANDROID_ERR_INVAL);
    }
    *set &= ~(1ULL << (signal - 1));
    return 0;
}

void *android_signal(int signal, void *handler)
{
    (void)signal;
    (void)handler;
    return NULL;
}

int android_clock_getres(int clock_id, struct timespec *resolution)
{
    (void)clock_id;
    if (resolution != NULL) {
        resolution->tv_sec = 0;
        resolution->tv_nsec = (long)(NSEC_PER_SEC / armGetSystemTickFreq());
    }
    return 0;
}

int android_ftruncate(int fd, int64_t length)
{
    return ftruncate(fd, (off_t)length) == 0 ? 0 : fail(android_errno_from_newlib(errno));
}

int android_gethostname(char *name, size_t size)
{
    strlcpy(name, "switch", size);
    return 0;
}

int android_isatty(int fd)
{
    (void)fd;
    return 0;
}

int android_posix_memalign(void **out, size_t alignment, size_t size)
{
    void *memory = NULL;
    if (alignment < sizeof(void *) || (alignment & (alignment - 1)) != 0) {
        return ANDROID_ERR_INVAL;
    }
    memory = memalign(alignment, size);
    if (memory == NULL) {
        return ANDROID_ERR_NOMEM;
    }
    *out = memory;
    return 0;
}

int android_uname(bionic_utsname *out)
{
    static const char *const VALUES[6] = {"Linux", "switch", "4.9.0", "iamfish", "aarch64", ""};
    size_t index = 0;
    for (index = 0; index < 6; index++) {
        strlcpy(out->fields[index], VALUES[index], sizeof out->fields[index]);
    }
    return 0;
}
