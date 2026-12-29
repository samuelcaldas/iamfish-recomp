/* Runs Unity's garbage collector over the Switch signal layer (AArch64, under qemu-aarch64).
 *
 * The linker wraps pthread_kill, sigaction, sigsuspend and pthread_self. Only the pause is real: a Linux
 * signal parks the target thread, as svcSetThreadActivity does on Horizon. Each worker keeps its list
 * only in local variables, so a wrong stack pointer or a lost register frees live objects. */
#include <errno.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

#include "android_signals.h"

#define GC_THREADS
#include "gc.h"
#undef dlopen

#define WORKERS 6
#define ROUNDS 60
#define LENGTH 400
#define PARK_SIGNAL SIGURG /* qemu keeps the last real-time signals for itself */

typedef struct node {
    struct node *next;
    uint64_t check;
} node;

typedef struct {
    pthread_t id;
    android_signal_state state;
    void *volatile stack;
    volatile int parked;
} target;

static target targets[WORKERS + 1];
static int target_count;
static int interrupts;
/* Not thread-local: the NDK allocates thread-locals with malloc, and malloc calls pthread_self. */
static pthread_t acting_as;
static pthread_t sender;
static pthread_mutex_t delivery = PTHREAD_RECURSIVE_MUTEX_INITIALIZER_NP;

static void check(int condition, const char *what)
{
    if (!condition) {
        fprintf(stderr, "FAILED: %s\n", what);
        _exit(1);
    }
}

pthread_t __real_pthread_self(void);
int __real_pthread_kill(pthread_t thread, int signal);
int __real_sigaction(int signal, const struct sigaction *action, struct sigaction *old);

/* The collector refers to it, but a static program never loads a library. */
void *dlopen(const char *path, int mode)
{
    (void)path;
    (void)mode;
    return NULL;
}

int *android_errno_slot(void) { return &errno; }

pthread_t __wrap_pthread_self(void)
{
    pthread_t self = __real_pthread_self();
    return self == sender ? acting_as : self;
}

static target *find_target(pthread_t thread)
{
    int index = 0;
    for (index = 0; index < target_count; index++) {
        if (pthread_equal(targets[index].id, thread)) { return &targets[index]; }
    }
    return NULL;
}

int __wrap_sigsuspend(const sigset_t *mask) { return android_sigsuspend((const uint64_t *)mask); }

int __wrap_sigaction(int signal, const struct sigaction *action, struct sigaction *old)
{
    return android_sigaction(signal, (const bionic_sigaction *)action, (bionic_sigaction *)old);
}

static void park(int signal)
{
    int local = signal;
    target *self = find_target(__real_pthread_self());
    self->stack = (void *)(((uintptr_t)&local - 4096) & ~(uintptr_t)15);
    __atomic_store_n(&self->parked, 1, __ATOMIC_RELEASE);
    while (__atomic_load_n(&self->parked, __ATOMIC_ACQUIRE)) { sched_yield(); }
}

static void enter(void) { pthread_mutex_lock(&delivery); }
static void leave(void) { pthread_mutex_unlock(&delivery); }
static void resume(void *thread) { __atomic_store_n(&((target *)thread)->parked, 0, __ATOMIC_RELEASE); }

static void act_as(void *thread)
{
    sender = 0;
    if (thread != NULL) {
        acting_as = ((target *)thread)->id;
        sender = __real_pthread_self();
    }
}

static void *pause_target(void *thread)
{
    target *victim = thread;
    check(__real_pthread_kill(victim->id, PARK_SIGNAL) == 0, "the park signal was refused");
    while (!__atomic_load_n(&victim->parked, __ATOMIC_ACQUIRE)) { sched_yield(); }
    interrupts++;
    return victim->stack;
}

int __wrap_pthread_kill(pthread_t thread, int signal)
{
    static const android_signal_ops OPS = {enter, leave, pause_target, resume, act_as};
    target *found = find_target(thread);
    return found != NULL ? android_signal_deliver(&OPS, found, &found->state, signal) : ESRCH;
}

static void register_target(void)
{
    static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
    pthread_mutex_lock(&lock);
    targets[target_count].id = __real_pthread_self();
    __atomic_store_n(&target_count, target_count + 1, __ATOMIC_RELEASE);
    pthread_mutex_unlock(&lock);
}

static void build_and_verify(uint64_t seed)
{
    node *head = NULL;
    node *at = NULL;
    uint64_t index = 0;
    for (index = 0; index < LENGTH; index++) {
        at = GC_MALLOC(sizeof *at);
        at->next = head;
        at->check = seed ^ index;
        head = at;
        GC_MALLOC(200);
    }
    for (at = head; at != NULL; at = at->next) {
        index--;
        check(at->check == (seed ^ index), "a live object was freed or overwritten");
    }
    check(index == 0, "the list lost objects");
}

static void *worker(void *argument)
{
    int round = 0;
    for (round = 0; round < ROUNDS; round++) {
        build_and_verify(((uint64_t)(uintptr_t)argument << 32) | (uint64_t)round);
    }
    return NULL;
}

static void *registered_worker(void *argument)
{
    register_target();
    pthread_barrier_wait(argument);
    return worker(argument);
}

int main(void)
{
    struct sigaction parking = {0};
    pthread_t threads[WORKERS];
    pthread_barrier_t ready;
    int index = 0;
    parking.sa_handler = park;
    parking.sa_flags = SA_RESTART;
    check(__real_sigaction(PARK_SIGNAL, &parking, NULL) == 0, "park signal");
    register_target();
    GC_INIT();
    GC_allow_register_threads();
    pthread_barrier_init(&ready, NULL, WORKERS + 1);
    for (index = 0; index < WORKERS; index++) {
        check(GC_pthread_create(&threads[index], NULL, registered_worker, &ready) == 0, "pthread_create");
    }
    pthread_barrier_wait(&ready);
    for (index = 0; index < 20; index++) { GC_gcollect(); }
    for (index = 0; index < WORKERS; index++) {
        check(GC_pthread_join(threads[index], NULL) == 0, "pthread_join");
    }
    check(interrupts > WORKERS, "the collector never paused the workers");
    printf("collections=%lu pauses=%d\n", (unsigned long)GC_get_gc_no(), interrupts);
    return 0;
}
