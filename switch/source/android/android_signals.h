/* The part of POSIX signals that the C# garbage collector needs, for a system that has none.
 *
 * Delivering a signal pauses the target thread and runs its handler on the target's stack, but on
 * the sender's thread. If the handler calls sigsuspend, control returns to the sender and the target
 * stays paused until another signal lets the handler finish. One sender at a time. */
#ifndef IAMFISH_ANDROID_SIGNALS_H
#define IAMFISH_ANDROID_SIGNALS_H

#include <stdint.h>

/* struct sigaction of 64-bit bionic. */
typedef struct {
    int32_t flags;
    void *handler;
    uint64_t mask;
    void *restorer;
} bionic_sigaction;

/* Signal state of one thread. All zero when no handler is running. */
typedef struct {
    void *handler_stack;
    uint64_t blocked;
    int waiting; /* the handler is inside sigsuspend */
} android_signal_state;

/* What the core needs from the system. `thread` is the pthread_t. */
typedef struct {
    void (*enter)(void);                                /* takes the locks a handler may need; may nest */
    void (*leave)(void);
    void *(*pause)(void *thread);                       /* returns free stack below the saved registers, or NULL */
    void (*resume)(void *thread);
    void (*act_as)(void *thread);                       /* what pthread_self answers; NULL for the truth */
} android_signal_ops;

/* Runs the handler of `signal` for the thread. Returns 0 or a bionic errno, as pthread_kill does. */
int android_signal_deliver(const android_signal_ops *ops, void *thread, android_signal_state *state, int signal);

int android_sigaction(int signal, const bionic_sigaction *action, bionic_sigaction *old);
void *android_signal(int signal, void *handler);
int android_sigsuspend(const uint64_t *mask);

#endif /* IAMFISH_ANDROID_SIGNALS_H */
