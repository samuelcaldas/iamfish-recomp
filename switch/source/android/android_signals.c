/* Signal delivery without a kernel that has signals. See android_signals.h and "Garbage collector"
 * in docs/specs/switch-port/android-layer.md. Nothing here may log or allocate: other threads are paused. */
#include <stddef.h>
#include <string.h>

#include "android_errno.h"
#include "android_signals.h"
#include "android_stack_switch.h"

#define SIGNAL_COUNT 64
#define DEFAULT_ACTION ((void *)0)
#define IGNORE_ACTION ((void *)1)
#define ERR_SRCH 3
#define ERR_INTR 4
#define ERR_INVAL 22
#define ERR_NOSYS 38

int *android_errno_slot(void);

typedef void (*signal_handler)(int signal, void *info, void *context);

static bionic_sigaction actions[SIGNAL_COUNT + 1];
/* The delivery in progress. Guarded by ops->enter. */
static android_signal_state *running;
static void *sender_stack;
static int running_signal;

static int fail(int error)
{
    *android_errno_slot() = error;
    return -1;
}

static int is_signal(int signal)
{
    return signal >= 1 && signal <= SIGNAL_COUNT;
}

static int is_blocked(const android_signal_state *state, int signal)
{
    return (int)((state->blocked >> (signal - 1)) & 1u);
}

static void call_handler(int signal)
{
    uint64_t info[16] = {(uint64_t)signal};
    ((signal_handler)actions[signal].handler)(signal, info, NULL);
}

/* First function on the borrowed stack. The last switch never comes back. */
static void handler_entry(void)
{
    void *finished = NULL;
    call_handler(running_signal);
    running->handler_stack = NULL;
    android_stack_switch(&finished, sender_stack);
}

static void continue_handler(android_signal_state *state)
{
    running = state;
    android_stack_switch(&sender_stack, state->handler_stack);
    running = NULL;
}

static void release_if_finished(const android_signal_ops *ops, void *thread, android_signal_state *state)
{
    ops->act_as(NULL);
    if (state->handler_stack != NULL) {
        return;
    }
    ops->resume(thread);
    ops->leave();
}

static int interrupt(const android_signal_ops *ops, void *thread, android_signal_state *state, int signal)
{
    void *stack = NULL;
    ops->enter();
    stack = ops->pause(thread);
    if (stack == NULL) {
        ops->leave();
        return ERR_SRCH;
    }
    ops->act_as(thread);
    running_signal = signal;
    state->handler_stack = android_stack_prepare(stack, handler_entry);
    continue_handler(state);
    release_if_finished(ops, thread, state);
    return 0;
}

int android_signal_deliver(const android_signal_ops *ops, void *thread, android_signal_state *state, int signal)
{
    if (signal == 0) {
        return 0;
    }
    if (!is_signal(signal)) {
        return ERR_INVAL;
    }
    if (actions[signal].handler == DEFAULT_ACTION || actions[signal].handler == IGNORE_ACTION) {
        return 0;
    }
    if (!state->waiting) {
        return interrupt(ops, thread, state, signal);
    }
    if (is_blocked(state, signal)) {
        return 0;
    }
    ops->act_as(thread);
    call_handler(signal);
    continue_handler(state);
    release_if_finished(ops, thread, state);
    return 0;
}

int android_sigsuspend(const uint64_t *mask)
{
    android_signal_state *state = running;
    if (state == NULL) {
        return fail(ERR_NOSYS);
    }
    state->blocked = *mask;
    state->waiting = 1;
    android_stack_switch(&state->handler_stack, sender_stack);
    state->waiting = 0;
    return fail(ERR_INTR);
}

int android_sigaction(int signal, const bionic_sigaction *action, bionic_sigaction *old)
{
    if (!is_signal(signal)) {
        return fail(ERR_INVAL);
    }
    if (old != NULL) {
        *old = actions[signal];
    }
    if (action != NULL) {
        actions[signal] = *action;
    }
    return 0;
}

void *android_signal(int signal, void *handler)
{
    bionic_sigaction action = {0};
    bionic_sigaction old = {0};
    action.handler = handler;
    return android_sigaction(signal, &action, &old) == 0 ? old.handler : (void *)-1;
}
