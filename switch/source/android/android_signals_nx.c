/* pthread_kill on Horizon: pauses the thread with libnx and leaves its registers on its own stack,
 * where the garbage collector finds the references they hold. */
#include <string.h>
#include <sys/reent.h>
#include <malloc.h>

#include "android_libc.h"
#include "android_libc_runtime.h"
#include "android_pthread.h"
#include "android_signals.h"

/* The emulator reports a pause while the thread still runs up to its next check, so its stack may go on growing below
 * the pointer it reported. Writing right there overwrites live data. */
#define SKIPPED_STACK 0x4000
#define STACK_ALIGNMENT 16
#define DUMP_ATTEMPTS 1000
#define DUMP_RETRY_NS 10000
#define SETTLE_NS 50000
#define SETTLE_ATTEMPTS 100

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

static bool same_place(const ThreadContext *first, const ThreadContext *second)
{
    return first->sp == second->sp && first->pc.x == second->pc.x && first->lr == second->lr;
}

/* Two equal readings some time apart mean that the thread has stopped. */
static bool dump_settled(ThreadContext *registers, Thread *thread)
{
    ThreadContext earlier;
    int attempt = 0;
    if (!dump_registers(registers, thread)) {
        return false;
    }
    for (attempt = 0; attempt < SETTLE_ATTEMPTS; attempt++) {
        earlier = *registers;
        svcSleepThread(SETTLE_NS);
        if (!dump_registers(registers, thread)) {
            return false;
        }
        if (same_place(&earlier, registers)) {
            return true;
        }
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
    if (!dump_settled(&registers, record->native)) {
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
