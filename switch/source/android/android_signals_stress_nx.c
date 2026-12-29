/* Stops and restarts busy threads as the C# garbage collector does, thousands of times, while they
 * allocate memory. Started by -iamfish-gc-stress in arguments.txt, before any game library is loaded. */
#include <malloc.h>
#include <stdlib.h>
#include <string.h>

#include "android_package.h"
#include "android_pthread.h"
#include "android_signals.h"
#include "android_signals_stress.h"
#include "iamfish_exports.h"
#include "android_libc_runtime.h"

#define ARGUMENT "-iamfish-gc-stress"
#define WORKERS 6
#define KEPT_BLOCKS 64
#define SIGNAL_STOP 30
#define SIGNAL_RESTART 33
#define RUN_NS 80000000000ull
#define REPORT_NS 10000000000ull
#define ROUNDS_PER_CHECK 20
#define PATIENCE_NS 2000000000ull
#define PAUSE_NS 100000ll
#define STEP_NS 1000000ll

static android_thread *workers[WORKERS];
static uint64_t steps[WORKERS];
static int quit;

static void on_stop(int signal, void *info, void *context)
{
    uint64_t mask = ~(1ull << (SIGNAL_RESTART - 1));
    (void)signal;
    (void)info;
    (void)context;
    android_sigsuspend(&mask);
}

static void on_restart(int signal, void *info, void *context)
{
    (void)signal;
    (void)info;
    (void)context;
}

static void *work(void *argument)
{
    size_t index = (size_t)argument;
    void *blocks[KEPT_BLOCKS] = {0};
    size_t turn = index;
    while (!__atomic_load_n(&quit, __ATOMIC_ACQUIRE)) {
        size_t slot = turn * 7 % KEPT_BLOCKS;
        free(blocks[slot]);
        blocks[slot] = memalign(16, 64 + turn * 97 % 6000);
        turn++;
        __atomic_fetch_add(&steps[index], 1, __ATOMIC_RELAXED);
    }
    for (turn = 0; turn < KEPT_BLOCKS; turn++) {
        free(blocks[turn]);
    }
    return NULL;
}

static void signal_all(int signal)
{
    int index = 0;
    for (index = 0; index < WORKERS; index++) {
        android_pthread_kill(workers[index], signal);
    }
}

/* Counts steps, so a thread that is paused, starved or caught in a loop shows the same way. */
static int is_stuck(int index)
{
    uint64_t before = __atomic_load_n(&steps[index], __ATOMIC_RELAXED);
    uint64_t start = armTicksToNs(armGetSystemTick());
    while (__atomic_load_n(&steps[index], __ATOMIC_RELAXED) == before) {
        if (armTicksToNs(armGetSystemTick()) - start > PATIENCE_NS) {
            return 1;
        }
        svcSleepThread(STEP_NS);
    }
    return 0;
}

/* A second resume tells a paused thread from one that waits or loops. */
static void report_stuck(int index, int round)
{
    ThreadContext registers = {0};
    Result paused = threadPause(workers[index]->native);
    Result dumped = threadDumpContext(&registers, workers[index]->native);
    Result resumed = threadResume(workers[index]->native);
    iamfish_log("gc stress: worker %d stuck after %d rounds; pause 0x%x, dump 0x%x, resume 0x%x, pc 0x%llx, lr 0x%llx",
                index, round, paused, dumped, resumed, (unsigned long long)registers.pc.x, (unsigned long long)registers.lr);
    iamfish_log("gc stress: worker %d %s", index, is_stuck(index) ? "still stuck" : "runs again");
}

static int check_workers(int round)
{
    int index = 0;
    int stuck = 0;
    for (index = 0; index < WORKERS; index++) {
        if (is_stuck(index)) {
            stuck++;
            report_stuck(index, round);
        }
    }
    return stuck;
}

static uint64_t now_ns(void)
{
    return armTicksToNs(armGetSystemTick());
}

static int run_rounds(void)
{
    uint64_t start = now_ns();
    uint64_t reported = start;
    int round = 0;
    int stuck = 0;
    while (stuck == 0 && now_ns() - start < RUN_NS) {
        signal_all(SIGNAL_STOP);
        signal_all(SIGNAL_RESTART);
        svcSleepThread(PAUSE_NS);
        round++;
        if (round % ROUNDS_PER_CHECK == 0) {
            stuck = check_workers(round);
        }
        if (now_ns() - reported > REPORT_NS) {
            reported = now_ns();
            iamfish_log("gc stress: %d rounds", round);
        }
    }
    return stuck;
}

int android_signals_stress_asked(void)
{
    return strstr(android_package_arguments(), ARGUMENT) != NULL;
}

int android_signals_stress(void)
{
    bionic_sigaction stop = {.handler = on_stop};
    bionic_sigaction restart = {.handler = on_restart};
    size_t index = 0;
    int stuck = 0;
    android_sigaction(SIGNAL_STOP, &stop, NULL);
    android_sigaction(SIGNAL_RESTART, &restart, NULL);
    for (index = 0; index < WORKERS; index++) {
        if (android_pthread_create(&workers[index], NULL, work, (void *)index) != 0) {
            iamfish_log("gc stress: worker %zu did not start", index);
            return -1;
        }
    }
    stuck = run_rounds();
    iamfish_log("gc stress: %s", stuck == 0 ? "passed" : "FAILED");
    if (stuck != 0) {
        return -1; /* joining a stuck worker would never end */
    }
    __atomic_store_n(&quit, 1, __ATOMIC_RELEASE);
    for (index = 0; index < WORKERS; index++) {
        android_pthread_join(workers[index], NULL);
    }
    return 0;
}
