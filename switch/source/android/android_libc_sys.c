/* Process, identity, scheduling and signal functions. Switch has one process, no signals and
 * no user accounts, so most calls answer with a fixed value or a logged ENOSYS. */
#include <errno.h>
#include <stdarg.h>
#include <stdint.h>
#include <string.h>

#include <switch.h>

#include "android_config.h"
#include "android_futex.h"
#include "android_libc.h"
#include "android_log.h"
#include "android_pthread.h"
#include "iamfish_exports.h"

/* tests/test_switch_bionic_constants.py compares every BIONIC_, ANDROID_ERR_ and SYSCALL_ value with the NDK. */
#define BIONIC_SC_CLK_TCK 6
#define BIONIC_SC_PAGESIZE 39
#define BIONIC_SC_PAGE_SIZE 40
#define PRCTL_SET_NAME 15
#define BIONIC_SC_NPROCESSORS_CONF 96
#define BIONIC_SC_NPROCESSORS_ONLN 97
#define BIONIC_SC_PHYS_PAGES 98
#define SYSCALL_GETTID 178
#define SYSCALL_FUTEX 98
#define SYSCALL_SCHED_SETAFFINITY 122
#define SYSCALL_SCHED_GETAFFINITY 123
#define FUTEX_WAIT 0
#define FUTEX_WAKE 1
#define FUTEX_PRIVATE_FLAG 128
#define CLOCKS_PER_SECOND_BIONIC 100
#define CPU_SET_BYTES 128
#define FD_SET_LONGS 16
#define BITS_PER_LONG 64

static int fail(int error)
{
    *android_errno_slot() = error;
    return -1;
}

static int not_supported(const char *name)
{
    android_log_once(name, "not supported on Switch");
    return fail(ANDROID_ERR_NOSYS);
}

static long physical_pages(void)
{
    u64 total = 0;
    svcGetInfo(&total, InfoType_TotalMemorySize, CUR_PROCESS_HANDLE, 0);
    return (long)(total / ANDROID_PAGE_SIZE);
}

long android_sysconf(int name)
{
    switch (name) {
    case BIONIC_SC_PAGESIZE:
    case BIONIC_SC_PAGE_SIZE:
        return (long)ANDROID_PAGE_SIZE;
    case BIONIC_SC_CLK_TCK:
        return CLOCKS_PER_SECOND_BIONIC;
    case BIONIC_SC_NPROCESSORS_CONF:
    case BIONIC_SC_NPROCESSORS_ONLN:
        return ANDROID_GAME_CORES;
    case BIONIC_SC_PHYS_PAGES:
        return physical_pages();
    default:
        android_log_once("sysconf", "a question without an answer was asked");
        fail(ANDROID_ERR_INVAL);
        return -1;
    }
}

int *android_errno_location(void)
{
    return android_errno_slot();
}

int android_getpagesize(void)
{
    return (int)ANDROID_PAGE_SIZE;
}

int android_getpid(void)
{
    return 1;
}

int android_gettid(void)
{
    uintptr_t self = (uintptr_t)android_pthread_self();
    return (int)((self >> 4) & 0x7fff) + 1;
}

int android_getuid(void)
{
    return 0;
}

int android_getpriority(int which, int who)
{
    (void)which;
    (void)who;
    return 0;
}

int android_setpriority(int which, int who, int value)
{
    (void)which;
    (void)who;
    (void)value;
    return 0;
}

int android_getrusage(int who, void *usage)
{
    (void)who;
    (void)usage;
    return not_supported("getrusage");
}

/* Unity names its threads through this call. */
int android_prctl(int option, ...)
{
    va_list args;
    const char *name = NULL;
    if (option != PRCTL_SET_NAME) {
        return 0;
    }
    va_start(args, option);
    name = va_arg(args, const char *);
    va_end(args);
    android_pthread_setname(android_pthread_self(), name);
    return 0;
}

static long futex_syscall(uint32_t *address, int operation, uint32_t value, const void *timeout)
{
    switch (operation & ~FUTEX_PRIVATE_FLAG) {
    case FUTEX_WAIT:
        return android_futex_wait(address, value, timeout);
    case FUTEX_WAKE:
        return android_futex_wake(address, value);
    default:
        return fail(ANDROID_ERR_NOSYS);
    }
}

static long affinity_syscall(long number, va_list args)
{
    int pid = va_arg(args, int);
    size_t size = va_arg(args, size_t);
    void *mask = va_arg(args, void *);
    (void)pid;
    if (number == SYSCALL_SCHED_GETAFFINITY) {
        return android_sched_getaffinity(0, size, mask);
    }
    return android_sched_setaffinity(0, size, mask);
}

long android_syscall(long number, ...)
{
    va_list args;
    long result = 0;
    va_start(args, number);
    if (number == SYSCALL_FUTEX) {
        uint32_t *address = va_arg(args, uint32_t *);
        int operation = va_arg(args, int);
        uint32_t value = va_arg(args, uint32_t);
        const void *timeout = va_arg(args, const void *);
        result = futex_syscall(address, operation, value, timeout);
    } else if (number == SYSCALL_GETTID) {
        result = android_gettid();
    } else if (number == SYSCALL_SCHED_GETAFFINITY || number == SYSCALL_SCHED_SETAFFINITY) {
        result = affinity_syscall(number, args);
    } else {
        android_log_once("syscall", "unknown syscall number ignored");
        result = fail(ANDROID_ERR_NOSYS);
    }
    va_end(args);
    return result;
}

int android_sched_getaffinity(int pid, size_t size, void *mask)
{
    unsigned char *bits = mask;
    size_t index = 0;
    (void)pid;
    if (size > CPU_SET_BYTES) {
        size = CPU_SET_BYTES;
    }
    memset(bits, 0, size);
    for (index = 0; index < ANDROID_GAME_CORES && index < size * 8; index++) {
        bits[index / 8] |= (unsigned char)(1u << (index % 8));
    }
    return 0;
}

int android_sched_setaffinity(int pid, size_t size, const void *mask)
{
    (void)pid;
    (void)size;
    (void)mask;
    return 0;
}

int android_sigemptyset(void *set)
{
    memset(set, 0, 8);
    return 0;
}

int android_sigaltstack(const void *stack, void *old)
{
    (void)stack;
    (void)old;
    return 0;
}

int android_raise(int signal)
{
    (void)signal;
    return 0;
}

void android_fd_set_check(int fd, void *set, size_t size)
{
    unsigned long *words = set;
    size_t word = (size_t)fd / BITS_PER_LONG;
    if (fd < 0 || word >= size / sizeof(unsigned long)) {
        iamfish_log("select: descriptor %d outside the set", fd);
        return;
    }
    words[word] |= 1UL << ((size_t)fd % BITS_PER_LONG);
}

int android_fd_isset_check(int fd, const void *set, size_t size)
{
    const unsigned long *words = set;
    size_t word = (size_t)fd / BITS_PER_LONG;
    if (fd < 0 || word >= size / sizeof(unsigned long)) {
        return 0;
    }
    return (words[word] >> ((size_t)fd % BITS_PER_LONG)) & 1UL;
}
