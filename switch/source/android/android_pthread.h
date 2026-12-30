/* pthread over libnx threads. A thread record starts with the libnx Thread so that
 * threadGetSelf() can be mapped back to the pthread_t. */
#ifndef IAMFISH_ANDROID_PTHREAD_H
#define IAMFISH_ANDROID_PTHREAD_H

#include <stddef.h>
#include <stdint.h>
#include <switch.h>

#include "android_bionic.h"
#include "android_signals.h"

#define ANDROID_ERR_AGAIN 11
#define ANDROID_ERR_NOSYS 38
#define ANDROID_ERR_NOTSUP 95
#define ANDROID_ERR_BUSY 16
#define ANDROID_ERR_INVAL 22
#define ANDROID_ERR_PERM 1
#define ANDROID_ERR_TIMEDOUT 110
#define ANDROID_ERR_DEADLK 35
#define ANDROID_ATTR_DETACHED 0x1u
#define ANDROID_MUTEX_NORMAL 0u
#define ANDROID_MUTEX_RECURSIVE 1u
#define ANDROID_MUTEX_ERRORCHECK 2u
#define ANDROID_CLOCK_REALTIME 0u
#define ANDROID_CLOCK_MONOTONIC 1u
#define ANDROID_MAX_KEYS 64
/* Horizon shares a core between equal threads only at this priority. The main thread runs at it too: Unity's spin locks
 * only yield, and on Horizon a yield never lets a thread of lower priority run, so the owner of the lock would starve. */
#define ANDROID_THREAD_PRIORITY 0x3B

typedef struct android_thread {
    Thread handle; /* must stay first */
    void *(*start)(void *);
    void *arg;
    void *result;
    void *stack;
    size_t stack_size;
    uint32_t attributes;
    int in_use;
    int finished;
    char name[16]; /* as Unity gave it, cut like on Android */
    void *specific[ANDROID_MAX_KEYS];
    int errno_value; /* bionic errno of this thread */
    Thread *native; /* the libnx thread; for the main thread it is not `handle` */
    android_signal_state signals;
} android_thread;

/* Returns the record of the calling thread; the main thread has its own record. */
android_thread *android_pthread_self(void);

/* Makes android_pthread_self answer as another thread while its signal handler runs here. NULL ends it. */
void android_pthread_act_as(android_thread *record);

/* Used by the mutex and condition code to track the owner of a recursive lock. */
uint64_t android_thread_token(void);

/* Thread lifecycle, attributes, keys and once (android_pthread_thread.c). */
int android_pthread_create(android_thread **out, const bionic_pthread_attr *attr,
                           void *(*start)(void *), void *arg);
int android_pthread_join(android_thread *record, void **result);
int android_pthread_detach(android_thread *record);
void android_pthread_exit(void *value);
int android_pthread_setname(android_thread *record, const char *name); /* also picks the cores of the thread */
/* Calls back for each living thread of the game, with its place in the table, while no thread can start or go. */
void android_pthread_visit(void (*visit)(void *context, size_t place, const android_thread *record), void *context);
int android_pthread_equal(android_thread *left, android_thread *right);
int android_pthread_attr_init(bionic_pthread_attr *attr);
int android_pthread_attr_destroy(bionic_pthread_attr *attr);
int android_pthread_attr_setdetachstate(bionic_pthread_attr *attr, int state);
int android_pthread_attr_setstacksize(bionic_pthread_attr *attr, size_t size);
int android_pthread_key_create(int *key, void (*destructor)(void *));
int android_pthread_key_delete(int key);
void *android_pthread_getspecific(int key);
int android_pthread_setspecific(int key, const void *value);
int android_pthread_once(int *control, void (*init)(void));

/* The bionic errno slot of the calling thread (what __errno() returns). */
int *android_errno_slot(void);

/* Monotonic and realtime clocks in nanoseconds, for timed waits. */
uint64_t android_now_ns(uint32_t clock_id);

#endif /* IAMFISH_ANDROID_PTHREAD_H */
