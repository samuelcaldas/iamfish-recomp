/* pthread_kill on Horizon: pauses the thread with libnx and leaves its registers on its own stack,
 * where the garbage collector finds the references they hold. */
#include <string.h>
#include <sys/reent.h>
#include <malloc.h>

#include "android_libc.h"
#include "android_libc_runtime.h"
#include "android_pthread.h"
#include "android_signals.h"

#define SKIPPED_STACK 256 /* the paused function may have data just below its stack pointer */
#define STACK_ALIGNMENT 16
#define DUMP_ATTEMPTS 1000
#define DUMP_RETRY_NS 10000

extern void __malloc_lock(struct _reent *reent);
extern void __malloc_unlock(struct _reent *reent);

/* The collector maps memory while the others are paused. Holding both locks means none of them owns one. */
static void enter(void)
{
    android_mappings_lock();
    __malloc_lock(_REENT);
}

static void leave(void)
{
    __malloc_unlock(_REENT);
    android_mappings_unlock();
}

static bool dump_registers(ThreadContext *registers, Thread *thread)
{
    int attempt = 0;
    for (attempt = 0; attempt < DUMP_ATTEMPTS; attempt++) {
        if (R_SUCCEEDED(threadDumpContext(registers, thread))) {
            return true;
        }
        svcSleepThread(DUMP_RETRY_NS); /* the thread may still be leaving its core */
    }
    return false;
}

static void *pause_thread(void *thread)
{
    android_thread *record = thread;
    ThreadContext registers;
    uintptr_t top = 0;
    if (record->native == NULL || __atomic_load_n(&record->finished, __ATOMIC_ACQUIRE) ||
        R_FAILED(threadPause(record->native))) {
        return NULL;
    }
    if (!dump_registers(&registers, record->native)) {
        threadResume(record->native);
        return NULL;
    }
    top = (registers.sp - SKIPPED_STACK - sizeof registers) & ~(uintptr_t)(STACK_ALIGNMENT - 1);
    memcpy((void *)top, &registers, sizeof registers);
    return (void *)top;
}

static void resume_thread(void *thread)
{
    threadResume(((android_thread *)thread)->native);
}

static void act_as(void *thread)
{
    android_pthread_act_as(thread);
}

int android_pthread_kill(android_thread *record, int signal)
{
    static const android_signal_ops OPS = {enter, leave, pause_thread, resume_thread, act_as};
    return android_signal_deliver(&OPS, record, &record->signals, signal);
}
